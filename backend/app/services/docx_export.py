from __future__ import annotations

import base64
from io import BytesIO
from typing import Any

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Mm, Pt, RGBColor

from app.schemas.resume_document import ResumeDocument, ResumeElement
from app.schemas.templates import TemplateConfig


def _parse_hex_rgb(hex_color: str | None, fallback: tuple[int, int, int]) -> RGBColor:
    if not hex_color:
        return RGBColor(*fallback)
    raw = hex_color.strip().lstrip("#")
    if len(raw) == 3:
        raw = "".join(ch * 2 for ch in raw)
    if len(raw) >= 6:
        try:
            return RGBColor(int(raw[0:2], 16), int(raw[2:4], 16), int(raw[4:6], 16))
        except ValueError:
            pass
    return RGBColor(*fallback)


def _decode_docx_image_stream(data_url: str) -> BytesIO | None:
    if not data_url or not data_url.startswith("data:image/"):
        return None
    header, _, b64 = data_url.partition(",")
    if not b64 or ";base64" not in header:
        return None
    # python-docx natively inserts PNG/JPEG/GIF/BMP/TIFF without needing Pillow.
    mime = header.split(";")[0].replace("data:", "").lower()
    if mime not in {"image/png", "image/jpeg", "image/jpg", "image/gif", "image/bmp", "image/tiff"}:
        return None
    try:
        raw = base64.b64decode(b64, validate=False)
    except Exception:
        return None
    if not raw:
        return None
    return BytesIO(raw)


def _remove_table_borders(table: Any) -> None:
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "none")
        borders.append(el)
    tbl_pr.append(borders)


def _add_bottom_border(paragraph: Any, hex_color: str = "1e3a5f") -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    p_bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    bottom.set(qn("w:val"), "single")
    bottom.set(qn("w:sz"), "6")
    bottom.set(qn("w:space"), "3")
    bottom.set(qn("w:color"), hex_color.lstrip("#")[:6] or "1e3a5f")
    p_bdr.append(bottom)
    p_pr.append(p_bdr)


def _primary_font_name(font_family: str) -> str:
    first = font_family.split(",")[0].strip().strip("'\"")
    return first or "Calibri"


def _format_date_range(start: str | None, end: str | None, is_current: bool, language: str) -> str:
    present = "heute" if language.lower().startswith("de") else "Present"
    s = (start or "").strip()
    if is_current:
        return f"{s} – {present}" if s else present
    e = (end or "").strip()
    if s and e:
        return f"{s} – {e}"
    return s or e


class DocxResumeExporter:
    """Generate clean, ATS-compatible Word (.docx) resumes preserving structure and assets."""

    def export(
        self,
        doc: ResumeDocument,
        template_config: TemplateConfig,
        *,
        asset_data_urls: dict[str, str] | None = None,
        fallback_candidate_name: str = "",
        fallback_role: str = "",
    ) -> bytes:
        resolved_assets = asset_data_urls or {}
        word = Document()

        # Page dimensions & margins
        section = word.sections[0]
        dims = doc.page_config.dimensions
        margins = doc.page_config.margins
        section.page_width = Mm(dims.width_mm)
        section.page_height = Mm(dims.height_mm)
        section.top_margin = Mm(margins.top_mm)
        section.bottom_margin = Mm(margins.bottom_mm)
        section.left_margin = Mm(margins.left_mm)
        section.right_margin = Mm(margins.right_mm)

        g = doc.layout_config.global_settings
        opts = doc.template_options
        layout = template_config.layout

        font_name = _primary_font_name(
            g.font_family or opts.font_family or template_config.typography.font_family
        )
        base_pt = (
            g.font_size_pt
            if g.font_size_pt is not None
            else (
                opts.base_font_size_pt
                if opts.base_font_size_pt is not None
                else template_config.typography.base_font_size_pt
            )
        )
        accent_hex = g.accent_color or opts.accent_color or template_config.typography.accent_color
        text_hex = g.text_color or opts.text_color or template_config.typography.text_color
        muted_hex = g.muted_color or template_config.typography.muted_color

        accent_rgb = _parse_hex_rgb(accent_hex, (30, 58, 95))
        text_rgb = _parse_hex_rgb(text_hex, (17, 24, 39))
        muted_rgb = _parse_hex_rgb(muted_hex, (75, 85, 99))

        normal_style = word.styles["Normal"]
        normal_style.font.name = font_name
        normal_style.font.size = Pt(base_pt)
        normal_style.font.color.rgb = text_rgb

        visible_sections = [s for s in doc.sections if s.visible]
        header_section = next(
            (s for s in visible_sections if s.section_type == "header"),
            None,
        )
        body_sections = [s for s in visible_sections if s.section_type != "header"]

        has_explicit_hidden_header = any(
            s.section_type == "header" and not s.visible for s in doc.sections
        )

        # Candidate name/role must come strictly from header content or Career Vault,
        # never from internal document metadata/filenames (doc.metadata.title).
        name_text = ""
        role_text = ""
        contacts: list[str] = []
        header_image_src = ""
        if header_section:
            for blk in header_section.blocks:
                if not blk.visible:
                    continue
                if blk.element_type == "image":
                    if blk.asset_ref and blk.asset_ref.asset_id:
                        header_image_src = resolved_assets.get(blk.asset_ref.asset_id, "")
                    if not header_image_src and blk.content.fields.get("data_url"):
                        header_image_src = str(blk.content.fields["data_url"])
                    continue
                if blk.content.text and blk.content.text.strip():
                    name_text = blk.content.text.strip()
                if blk.content.label and blk.content.label.strip():
                    role_text = blk.content.label.strip()
                for key in ("email", "phone", "location", "address", "linkedin", "github", "website"):
                    val = blk.content.fields.get(key)
                    if val:
                        contacts.append(str(val))
                for item in blk.content.items:
                    if item:
                        contacts.append(item)

        if not has_explicit_hidden_header:
            if not name_text and fallback_candidate_name.strip():
                name_text = fallback_candidate_name.strip()
            if not role_text and fallback_role.strip():
                role_text = fallback_role.strip()

        photo_enabled = opts.photo_enabled or layout.photo_enabled
        use_doc_photo = bool(opts.photo_enabled)
        photo_pos = opts.photo_position if use_doc_photo else layout.photo_position
        photo_w = opts.photo_width_mm if use_doc_photo else layout.photo_width_mm
        photo_h = opts.photo_height_mm if use_doc_photo else layout.photo_height_mm
        photo_src = (
            (resolved_assets.get(opts.photo_asset_id, "") if opts.photo_asset_id else "")
            or opts.photo_data_url
            or (resolved_assets.get(layout.photo_asset_id, "") if layout.photo_asset_id else "")
            or layout.photo_data_url
            or header_image_src
        )
        photo_stream = _decode_docx_image_stream(photo_src) if (photo_enabled and photo_src) else None

        if photo_stream is not None:
            tbl = word.add_table(rows=1, cols=2)
            _remove_table_borders(tbl)
            text_cell = tbl.rows[0].cells[1] if photo_pos == "top-left" else tbl.rows[0].cells[0]
            img_cell = tbl.rows[0].cells[0] if photo_pos == "top-left" else tbl.rows[0].cells[1]
            if name_text:
                p_name = text_cell.paragraphs[0]
                r_name = p_name.add_run(name_text)
                r_name.bold = True
                r_name.font.size = Pt(round(base_pt * 1.85, 1))
                r_name.font.name = font_name
                r_name.font.color.rgb = text_rgb
            if role_text:
                p_role = text_cell.add_paragraph() if name_text else text_cell.paragraphs[0]
                r_role = p_role.add_run(role_text)
                r_role.font.size = Pt(round(base_pt * 1.1, 1))
                r_role.font.color.rgb = accent_rgb
            if contacts:
                p_c = text_cell.add_paragraph() if (name_text or role_text) else text_cell.paragraphs[0]
                r_c = p_c.add_run("  ·  ".join(contacts))
                r_c.font.size = Pt(max(base_pt - 1.0, 8.0))
                r_c.font.color.rgb = muted_rgb
            p_img = img_cell.paragraphs[0]
            p_img.alignment = (
                WD_ALIGN_PARAGRAPH.LEFT if photo_pos == "top-left" else WD_ALIGN_PARAGRAPH.RIGHT
            )
            p_img.add_run().add_picture(photo_stream, width=Mm(photo_w), height=Mm(photo_h))
        else:
            if name_text:
                p_name = word.add_paragraph()
                p_name.paragraph_format.space_after = Pt(2)
                r_name = p_name.add_run(name_text)
                r_name.bold = True
                r_name.font.size = Pt(round(base_pt * 1.85, 1))
                r_name.font.color.rgb = text_rgb
            if role_text:
                p_role = word.add_paragraph()
                p_role.paragraph_format.space_after = Pt(2)
                r_role = p_role.add_run(role_text)
                r_role.font.size = Pt(round(base_pt * 1.1, 1))
                r_role.font.color.rgb = accent_rgb
            if contacts:
                p_c = word.add_paragraph()
                p_c.paragraph_format.space_after = Pt(6)
                r_c = p_c.add_run("  ·  ".join(contacts))
                r_c.font.size = Pt(max(base_pt - 1.0, 8.0))
                r_c.font.color.rgb = muted_rgb

        # Body Sections
        for sec_idx, sec in enumerate(body_sections):
            visible_blocks = [b for b in sec.blocks if b.visible]
            if not visible_blocks:
                continue
            if sec.page_break.break_before and sec_idx > 0:
                word.add_page_break()

            h_p = word.add_paragraph()
            h_p.paragraph_format.space_before = Pt(10)
            h_p.paragraph_format.space_after = Pt(4)
            h_p.paragraph_format.keep_with_next = True
            _add_bottom_border(h_p, accent_hex)
            h_run = h_p.add_run(sec.title)
            h_run.bold = True
            h_run.font.size = Pt(round(base_pt * 1.25, 1))
            h_run.font.name = font_name
            h_run.font.color.rgb = accent_rgb

            for blk in visible_blocks:
                if blk.page_break.break_before:
                    word.add_page_break()
                self._write_block(
                    word=word,
                    block=blk,
                    language=doc.language,
                    font_name=font_name,
                    base_pt=base_pt,
                    text_rgb=text_rgb,
                    muted_rgb=muted_rgb,
                    resolved_assets=resolved_assets,
                )
                if blk.page_break.break_after:
                    word.add_page_break()

        # Optional Signature Footer
        sig_enabled = opts.signature_enabled or layout.signature_enabled
        if sig_enabled:
            use_doc_sig = bool(opts.signature_enabled)
            sig_place = opts.signature_place or layout.signature_place
            sig_date = opts.signature_date or layout.signature_date
            sig_name = opts.signature_name or layout.signature_name
            sig_align = opts.signature_alignment if use_doc_sig else layout.signature_alignment
            sig_w = opts.signature_width_mm if use_doc_sig else layout.signature_width_mm
            sig_h = opts.signature_height_mm if use_doc_sig else layout.signature_height_mm
            sig_src = (
                (resolved_assets.get(opts.signature_asset_id, "") if opts.signature_asset_id else "")
                or opts.signature_data_url
                or (
                    resolved_assets.get(layout.signature_asset_id, "")
                    if layout.signature_asset_id
                    else ""
                )
                or layout.signature_data_url
            )
            align_map = {
                "left": WD_ALIGN_PARAGRAPH.LEFT,
                "center": WD_ALIGN_PARAGRAPH.CENTER,
                "right": WD_ALIGN_PARAGRAPH.RIGHT,
            }
            place_date = ", ".join([p for p in (sig_place.strip(), sig_date.strip()) if p])
            if place_date:
                p_pd = word.add_paragraph()
                p_pd.paragraph_format.space_before = Pt(14)
                p_pd.alignment = align_map.get(sig_align, WD_ALIGN_PARAGRAPH.LEFT)
                r_pd = p_pd.add_run(place_date)
                r_pd.font.size = Pt(max(base_pt - 1.0, 8.5))
                r_pd.font.color.rgb = muted_rgb
            sig_stream = _decode_docx_image_stream(sig_src) if sig_src else None
            if sig_stream is not None:
                p_sig_img = word.add_paragraph()
                p_sig_img.paragraph_format.space_before = Pt(6 if not place_date else 2)
                p_sig_img.paragraph_format.space_after = Pt(2)
                p_sig_img.alignment = align_map.get(sig_align, WD_ALIGN_PARAGRAPH.RIGHT)
                p_sig_img.add_run().add_picture(sig_stream, width=Mm(sig_w), height=Mm(sig_h))
            if sig_name.strip():
                p_sn = word.add_paragraph()
                p_sn.alignment = align_map.get(sig_align, WD_ALIGN_PARAGRAPH.RIGHT)
                r_sn = p_sn.add_run(sig_name.strip())
                r_sn.font.size = Pt(max(base_pt - 0.5, 8.5))
                r_sn.font.color.rgb = muted_rgb

        buf = BytesIO()
        word.save(buf)
        return buf.getvalue()

    def _write_block(
        self,
        *,
        word: Document,
        block: ResumeElement,
        language: str,
        font_name: str,
        base_pt: float,
        text_rgb: RGBColor,
        muted_rgb: RGBColor,
        resolved_assets: dict[str, str],
    ) -> None:
        c = block.content
        f = c.fields
        btype = block.element_type

        if btype == "spacer":
            word.add_paragraph().paragraph_format.space_after = Pt(6)
            return

        if btype == "divider":
            p = word.add_paragraph()
            _add_bottom_border(p, "cbd5e1")
            return

        if btype == "image":
            img_src = ""
            if block.asset_ref and block.asset_ref.asset_id:
                img_src = resolved_assets.get(block.asset_ref.asset_id, "")
            if not img_src and f.get("data_url"):
                img_src = str(f["data_url"])
            stream = _decode_docx_image_stream(img_src)
            if stream is not None:
                p = word.add_paragraph()
                p.add_run().add_picture(stream, width=Mm(60))
                if c.label:
                    cap = word.add_paragraph()
                    rc = cap.add_run(c.label)
                    rc.font.size = Pt(max(base_pt - 1.5, 8.0))
                    rc.font.color.rgb = muted_rgb
            return

        if btype == "heading":
            p = word.add_paragraph()
            r = p.add_run(c.text or c.label or "")
            r.bold = True
            r.font.size = Pt(base_pt + 1.0)
            r.font.color.rgb = text_rgb
            return

        if btype == "paragraph":
            if c.label:
                lp = word.add_paragraph()
                lp.paragraph_format.space_after = Pt(1)
                lr = lp.add_run(c.label)
                lr.bold = True
            if c.text:
                tp = word.add_paragraph()
                tp.paragraph_format.space_after = Pt(4)
                tr = tp.add_run(c.text)
                tr.font.name = font_name
                tr.font.color.rgb = text_rgb
            return

        if btype == "bullet_list":
            if c.label:
                lp = word.add_paragraph()
                lp.paragraph_format.space_after = Pt(2)
                lp.add_run(c.label).bold = True
            for item in c.items:
                if item:
                    bp = word.add_paragraph(style="List Bullet")
                    bp.paragraph_format.space_after = Pt(1)
                    bp.add_run(item)
            return

        if btype == "experience_item":
            title = str(f.get("position") or c.label or "")
            employer = str(f.get("employer") or "")
            location = str(f.get("location") or "")
            date_str = _format_date_range(
                f.get("start_date"), f.get("end_date"), bool(f.get("is_current")), language
            )
            self._write_entry_header(word, title, " · ".join([p for p in (employer, location) if p]), date_str, base_pt, text_rgb, muted_rgb)
            if c.text:
                word.add_paragraph(c.text).paragraph_format.space_after = Pt(2)
            for item in c.items:
                if item:
                    bp = word.add_paragraph(style="List Bullet")
                    bp.paragraph_format.space_after = Pt(1)
                    bp.add_run(item)
            techs = f.get("technologies") or []
            if techs:
                tp = word.add_paragraph()
                tp.paragraph_format.space_after = Pt(4)
                tr = tp.add_run("Stack: " + ", ".join(str(t) for t in techs))
                tr.font.size = Pt(max(base_pt - 1.0, 8.0))
                tr.font.color.rgb = muted_rgb
            return

        if btype == "education_item":
            degree = str(f.get("degree") or c.label or "")
            field = str(f.get("field_of_study") or "")
            title = " — ".join([p for p in (degree, field) if p])
            inst = str(f.get("institution") or "")
            grade = str(f.get("grade") or "")
            sub = " · ".join([p for p in (inst, f"Grade: {grade}" if grade else "") if p])
            date_str = _format_date_range(
                f.get("start_date"), f.get("end_date"), bool(f.get("is_current")), language
            )
            self._write_entry_header(word, title, sub, date_str, base_pt, text_rgb, muted_rgb)
            if c.text:
                word.add_paragraph(c.text).paragraph_format.space_after = Pt(2)
            for item in c.items:
                if item:
                    bp = word.add_paragraph(style="List Bullet")
                    bp.paragraph_format.space_after = Pt(1)
                    bp.add_run(item)
            return

        if btype == "skill_group":
            p = word.add_paragraph()
            p.paragraph_format.space_after = Pt(3)
            if c.label:
                lr = p.add_run(f"{c.label}: ")
                lr.bold = True
            p.add_run(", ".join(c.items) if c.items else (c.text or ""))
            return

        if btype == "language_item":
            lang_name = str(f.get("language") or c.label or "")
            prof = str(f.get("proficiency_level") or c.text or "")
            p = word.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            p.add_run(lang_name).bold = True
            if prof:
                r = p.add_run(f" — {prof}")
                r.font.color.rgb = muted_rgb
            return

        if btype in {"project_item", "certification_item", "achievement_item"}:
            title = str(f.get("name") or f.get("title") or c.label or "")
            sub = str(f.get("role") or f.get("issuer") or "")
            date_str = str(f.get("date") or f.get("issue_date") or "")
            self._write_entry_header(word, title, sub, date_str, base_pt, text_rgb, muted_rgb)
            if c.text:
                word.add_paragraph(c.text).paragraph_format.space_after = Pt(2)
            for item in c.items:
                if item:
                    bp = word.add_paragraph(style="List Bullet")
                    bp.paragraph_format.space_after = Pt(1)
                    bp.add_run(item)
            return

        if btype == "key_value":
            p = word.add_paragraph()
            p.paragraph_format.space_after = Pt(2)
            if c.label:
                p.add_run(f"{c.label}: ").bold = True
            p.add_run(c.text or ", ".join(c.items))
            return

        fallback = c.text or c.label or ", ".join(c.items)
        if fallback:
            word.add_paragraph(fallback).paragraph_format.space_after = Pt(3)

    def _write_entry_header(
        self,
        word: Document,
        title: str,
        subtitle: str,
        date_str: str,
        base_pt: float,
        text_rgb: RGBColor,
        muted_rgb: RGBColor,
    ) -> None:
        p = word.add_paragraph()
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(1)
        p.paragraph_format.keep_with_next = True
        r_title = p.add_run(title)
        r_title.bold = True
        r_title.font.color.rgb = text_rgb
        if date_str:
            r_date = p.add_run(f"   ({date_str})")
            r_date.font.size = Pt(max(base_pt - 0.5, 8.0))
            r_date.font.color.rgb = muted_rgb
        if subtitle:
            ps = word.add_paragraph()
            ps.paragraph_format.space_after = Pt(2)
            ps.paragraph_format.keep_with_next = True
            rs = ps.add_run(subtitle)
            rs.font.size = Pt(max(base_pt - 0.5, 8.5))
            rs.font.color.rgb = muted_rgb
