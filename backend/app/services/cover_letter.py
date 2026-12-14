from __future__ import annotations

from datetime import datetime, timezone
from html import escape
from io import BytesIO
from pathlib import Path

from docx import Document
from docx.shared import Mm, Pt, RGBColor
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.events import publish_change_event
from app.db.models import ApplicationProjectRecord, CoverLetterRecord, DocumentRecord
from app.schemas.cover_letter import (
    CoverLetterCreate,
    CoverLetterFormatting,
    CoverLetterRead,
    CoverLetterRenderedPreview,
    CoverLetterStatus,
    CoverLetterUpdate,
)
from app.schemas.exports import ExportHistoryItem
from app.schemas.templates import PageMargins
from app.services.assets import AssetLibraryService
from app.services.career_vault import CareerVaultService
from app.services.docx_export import _decode_docx_image_stream
from app.services.export_manager import ExportManagerService
from app.services.pdf_export import render_html_to_pdf_bytes


class CoverLetterNotFoundError(LookupError):
    """Raised when a cover letter ID does not exist."""


def _today_formatted(language: str) -> str:
    now = datetime.now(timezone.utc)
    if language.lower().startswith("de"):
        return now.strftime("%d.%m.%Y")
    return now.strftime("%Y-%m-%d")


def _default_greeting(language: str, recipient: str) -> str:
    clean_rec = recipient.strip()
    if language.lower().startswith("de"):
        return (
            f"Sehr geehrte(r) {clean_rec},"
            if clean_rec
            else "Sehr geehrte Damen und Herren,"
        )
    return f"Dear {clean_rec}," if clean_rec else "Dear Hiring Team,"


def _default_closing(language: str) -> str:
    return "Mit freundlichen Grüßen" if language.lower().startswith("de") else "Sincerely,"


class CoverLetterService:
    """Service managing bilingual (DE/EN) cover letters, previews, and PDF/DOCX exports."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def _to_read(self, rec: CoverLetterRecord) -> CoverLetterRead:
        fmt = CoverLetterFormatting.model_validate(getattr(rec, "formatting_json", None) or {})
        return CoverLetterRead(
            id=rec.id,
            title=rec.title,
            language=rec.language,
            company=rec.company,
            recipient=rec.recipient,
            position=rec.position,
            date=rec.date,
            subject=rec.subject,
            greeting=rec.greeting,
            introduction=rec.introduction,
            body=rec.body,
            closing=rec.closing,
            signature_name=rec.signature_name,
            signature_place=rec.signature_place,
            signature_asset_id=rec.signature_asset_id,
            linked_resume_id=rec.linked_resume_id,
            project_id=getattr(rec, "project_id", None),
            formatting=fmt,
            sender_name=rec.sender_name,
            sender_email=rec.sender_email,
            sender_phone=rec.sender_phone,
            sender_address=rec.sender_address,
            status=rec.status,  # type: ignore[arg-type]
            created_at=rec.created_at,
            updated_at=rec.updated_at,
        )

    def _sync_document_index(self, rec: CoverLetterRecord) -> None:
        idx = self.db.get(DocumentRecord, rec.id)
        if idx is None:
            idx = DocumentRecord(
                id=rec.id,
                title=rec.title,
                doc_type="cover_letter",
                locale=rec.language,
                status=rec.status,
                created_at=rec.created_at,
                updated_at=rec.updated_at,
            )
            self.db.add(idx)
        else:
            idx.title = rec.title
            idx.locale = rec.language
            idx.status = rec.status
            idx.updated_at = rec.updated_at

    def list_cover_letters(
        self, *, project_id: str | None = None, status: CoverLetterStatus | None = None
    ) -> list[CoverLetterRead]:
        stmt = select(CoverLetterRecord).order_by(CoverLetterRecord.updated_at.desc())
        if project_id is not None:
            stmt = stmt.where(CoverLetterRecord.project_id == project_id)
        if status is not None:
            stmt = stmt.where(CoverLetterRecord.status == status)
        rows = self.db.scalars(stmt).all()
        return [self._to_read(r) for r in rows]

    def get_cover_letter(self, cover_letter_id: str) -> CoverLetterRead:
        rec = self.db.get(CoverLetterRecord, cover_letter_id)
        if rec is None:
            raise CoverLetterNotFoundError(f"Cover letter '{cover_letter_id}' not found.")
        return self._to_read(rec)

    def create_cover_letter(self, payload: CoverLetterCreate) -> CoverLetterRead:
        sender_name = payload.sender_name
        sender_email = payload.sender_email
        sender_phone = payload.sender_phone
        sender_address = payload.sender_address
        sig_place = payload.signature_place
        sig_name = payload.signature_name

        if payload.prefill_from_vault:
            vault = CareerVaultService(self.db).get_full_profile()
            if vault.personal_info is not None:
                pi = vault.personal_info
                full_name = f"{pi.first_name} {pi.last_name}".strip()
                if not sender_name:
                    sender_name = full_name
                if not sig_name:
                    sig_name = full_name
                if not sender_email:
                    sender_email = pi.email or ""
                if not sender_phone:
                    sender_phone = pi.phone or ""
                if not sender_address:
                    addr_parts = [p for p in (pi.street_address, f"{pi.postal_code} {pi.city}".strip(), pi.country) if p]
                    sender_address = ", ".join(addr_parts)
                if not sig_place:
                    sig_place = pi.city or ""

        is_de = payload.language.lower().startswith("de")
        subject = payload.subject
        if not subject and payload.position:
            subject = (
                f"Bewerbung als {payload.position}"
                if is_de
                else f"Application for {payload.position}"
            )

        fmt = payload.formatting or CoverLetterFormatting()
        rec = CoverLetterRecord(
            title=payload.title,
            language=payload.language,
            company=payload.company,
            recipient=payload.recipient,
            position=payload.position,
            date=payload.date or _today_formatted(payload.language),
            subject=subject,
            greeting=payload.greeting or _default_greeting(payload.language, payload.recipient),
            introduction=payload.introduction,
            body=payload.body,
            closing=payload.closing or _default_closing(payload.language),
            signature_name=sig_name,
            signature_place=sig_place,
            signature_asset_id=payload.signature_asset_id,
            linked_resume_id=payload.linked_resume_id,
            project_id=payload.project_id,
            formatting_json=fmt.model_dump(mode="json"),
            sender_name=sender_name,
            sender_email=sender_email,
            sender_phone=sender_phone,
            sender_address=sender_address,
            status=payload.status,
        )
        self.db.add(rec)
        self.db.flush()
        self._sync_document_index(rec)
        self.db.commit()
        self.db.refresh(rec)
        publish_change_event("cover_letter", "created", rec.id)
        return self._to_read(rec)

    def update_cover_letter(
        self, cover_letter_id: str, payload: CoverLetterUpdate
    ) -> CoverLetterRead:
        rec = self.db.get(CoverLetterRecord, cover_letter_id)
        if rec is None:
            raise CoverLetterNotFoundError(f"Cover letter '{cover_letter_id}' not found.")

        updates = payload.model_dump(exclude_unset=True)
        formatting_patch = updates.pop("formatting", None)
        if formatting_patch is not None:
            rec.formatting_json = CoverLetterFormatting.model_validate(
                formatting_patch
            ).model_dump(mode="json")
        for field_name, val in updates.items():
            setattr(rec, field_name, val)

        self.db.flush()
        self._sync_document_index(rec)
        self.db.commit()
        self.db.refresh(rec)
        publish_change_event("cover_letter", "updated", rec.id)
        return self._to_read(rec)

    def delete_cover_letter(self, cover_letter_id: str) -> str:
        rec = self.db.get(CoverLetterRecord, cover_letter_id)
        if rec is None:
            raise CoverLetterNotFoundError(f"Cover letter '{cover_letter_id}' not found.")
        self.db.delete(rec)
        idx = self.db.get(DocumentRecord, cover_letter_id)
        if idx is not None:
            self.db.delete(idx)
        self.db.commit()
        publish_change_event("cover_letter", "deleted", cover_letter_id)
        return cover_letter_id

    def render_html(self, cover_letter_id: str) -> CoverLetterRenderedPreview:
        cl = self.get_cover_letter(cover_letter_id)
        sig_data_url = (
            AssetLibraryService(self.db).get_asset_data_url(cl.signature_asset_id) or ""
            if cl.signature_asset_id
            else ""
        )

        sender_lines = [
            p
            for p in (
                cl.sender_name,
                cl.sender_address,
                " · ".join([x for x in (cl.sender_email, cl.sender_phone) if x]),
            )
            if p
        ]
        sender_html = "<br />".join(escape(line) for line in sender_lines)

        recipient_lines = [p for p in (cl.company, cl.recipient) if p]
        recipient_html = "<br />".join(escape(line) for line in recipient_lines)

        place_date = ", ".join([p for p in (cl.signature_place, cl.date) if p])

        body_paragraphs = [
            p.strip() for p in cl.body.split("\n\n") if p.strip()
        ] if cl.body.strip() else []
        body_html = "".join(
            "<p>" + escape(p).replace("\n", "<br />") + "</p>" for p in body_paragraphs
        )
        intro_html = (
            "<p>" + escape(cl.introduction).replace("\n", "<br />") + "</p>"
            if cl.introduction.strip()
            else ""
        )

        sig_img_html = (
            f'<div class="cl-sig-img-wrap"><img src="{escape(sig_data_url)}" alt="{escape(cl.signature_name or "Signature")}" /></div>'
            if sig_data_url
            else ""
        )

        fmt = cl.formatting
        full_html = f"""<!doctype html>
<html lang="{escape(cl.language)}">
<head>
  <meta charset="UTF-8" />
  <title>{escape(cl.title)}</title>
  <style>
    @page {{
      size: 210mm 297mm;
      margin: {fmt.margin_top_mm}mm {fmt.margin_right_mm}mm {fmt.margin_bottom_mm}mm {fmt.margin_left_mm}mm;
    }}
    * {{ box-sizing: border-box; }}
    html, body {{
      margin: 0;
      padding: 0;
      background: #ffffff;
      color: {fmt.text_color};
      font-family: {fmt.font_family};
      font-size: {fmt.font_size_pt}pt;
      line-height: {fmt.line_height};
      print-color-adjust: exact;
      -webkit-print-color-adjust: exact;
    }}
    .cl-sender {{
      text-align: right;
      font-size: 9pt;
      color: #475569;
      border-bottom: 0.75pt solid {fmt.accent_color};
      padding-bottom: 4mm;
      margin-bottom: 10mm;
    }}
    .cl-sender strong {{
      display: block;
      font-size: 12pt;
      color: #0f172a;
      margin-bottom: 1mm;
    }}
    .cl-recipient-row {{
      display: flex;
      justify-content: space-between;
      align-items: flex-start;
      margin-bottom: 10mm;
      gap: 10mm;
    }}
    .cl-recipient {{
      font-size: 10pt;
      color: #1e293b;
    }}
    .cl-date {{
      font-size: 9.5pt;
      color: #475569;
      white-space: nowrap;
    }}
    .cl-subject {{
      font-size: 11.5pt;
      font-weight: 700;
      color: {fmt.accent_color};
      margin: 0 0 6mm 0;
    }}
    .cl-greeting {{
      margin: 0 0 4mm 0;
    }}
    .cl-content p {{
      margin: 0 0 4mm 0;
      text-align: {fmt.alignment};
    }}
    .cl-closing {{
      margin-top: 7mm;
      break-inside: avoid;
    }}
    .cl-sig-img-wrap {{
      margin: 3mm 0 1mm 0;
    }}
    .cl-sig-img-wrap img {{
      max-height: 14mm;
      max-width: 50mm;
      object-fit: contain;
      background: transparent;
      display: block;
    }}
    .cl-sig-name {{
      font-weight: 600;
      margin-top: 2mm;
    }}
  </style>
</head>
<body>
  <div class="cl-sender">
    {"<strong>" + escape(cl.sender_name) + "</strong>" if cl.sender_name else ""}
    {sender_html if sender_html else ""}
  </div>
  <div class="cl-recipient-row">
    <div class="cl-recipient">{recipient_html}</div>
    <div class="cl-date">{escape(place_date)}</div>
  </div>
  {f'<h1 class="cl-subject">{escape(cl.subject)}</h1>' if cl.subject else ""}
  {f'<p class="cl-greeting">{escape(cl.greeting)}</p>' if cl.greeting else ""}
  <div class="cl-content">
    {intro_html}
    {body_html}
  </div>
  <div class="cl-closing">
    {f'<p>{escape(cl.closing)}</p>' if cl.closing else ""}
    {sig_img_html}
    {f'<div class="cl-sig-name">{escape(cl.signature_name)}</div>' if cl.signature_name else ""}
  </div>
</body>
</html>"""
        return CoverLetterRenderedPreview(
            id=cl.id,
            language=cl.language,
            full_html=full_html,
        )

    def _resolve_project_export_context(
        self,
        *,
        explicit_project_id: str | None,
        cl_project_id: str | None,
        explicit_folder: str | None,
        ext: str,
        filename_override: str | None,
    ) -> tuple[str | None, str | None, str | None]:
        resolved_project_id = explicit_project_id or cl_project_id
        resolved_folder = explicit_folder
        resolved_filename = filename_override
        if resolved_project_id and not resolved_folder:
            project_rec = self.db.get(ApplicationProjectRecord, resolved_project_id)
            if project_rec is not None:
                resolved_folder = project_rec.folder_slug
                if resolved_filename is None:
                    resolved_filename = f"Cover_Letter.{ext}"
            elif explicit_project_id is not None:
                raise CoverLetterNotFoundError(
                    f"Application project '{explicit_project_id}' not found."
                )
        elif resolved_folder and resolved_filename is None:
            resolved_filename = f"Cover_Letter.{ext}"
        return resolved_project_id, resolved_folder, resolved_filename

    def export_pdf(
        self,
        cover_letter_id: str,
        *,
        project_id: str | None = None,
        project_folder: str | None = None,
        session_dir: Path | None = None,
        filename_override: str | None = None,
    ) -> tuple[bytes, ExportHistoryItem]:
        cl = self.get_cover_letter(cover_letter_id)
        res_proj_id, res_folder, res_filename = self._resolve_project_export_context(
            explicit_project_id=project_id,
            cl_project_id=cl.project_id,
            explicit_folder=project_folder,
            ext="pdf",
            filename_override=filename_override,
        )
        rendered = self.render_html(cover_letter_id)
        # Release any SQLite read transaction before launching Playwright Chromium.
        self.db.rollback()
        fmt = cl.formatting
        margins = PageMargins(
            top_mm=fmt.margin_top_mm,
            right_mm=fmt.margin_right_mm,
            bottom_mm=fmt.margin_bottom_mm,
            left_mm=fmt.margin_left_mm,
        )
        pdf_bytes = render_html_to_pdf_bytes(
            full_html=rendered.full_html,
            width_mm=210.0,
            height_mm=297.0,
            margins=margins,
            footer_spacing_mm=0.0,
            show_page_numbers=False,
        )
        item = ExportManagerService(self.db).record_and_save_export(
            document_id=cl.id,
            document_type="cover_letter",
            document_title=cl.title,
            export_format="pdf",
            template_id="din5008",
            document_version=1,
            content=pdf_bytes,
            session_dir=session_dir,
            project_id=res_proj_id,
            project_folder=res_folder,
            filename_override=res_filename,
        )
        return pdf_bytes, item

    def export_docx(
        self,
        cover_letter_id: str,
        *,
        project_id: str | None = None,
        project_folder: str | None = None,
        session_dir: Path | None = None,
        filename_override: str | None = None,
    ) -> tuple[bytes, ExportHistoryItem]:
        cl = self.get_cover_letter(cover_letter_id)
        res_proj_id, res_folder, res_filename = self._resolve_project_export_context(
            explicit_project_id=project_id,
            cl_project_id=cl.project_id,
            explicit_folder=project_folder,
            ext="docx",
            filename_override=filename_override,
        )
        fmt = cl.formatting
        word = Document()
        sec = word.sections[0]
        sec.page_width = Mm(210)
        sec.page_height = Mm(297)
        sec.top_margin = Mm(fmt.margin_top_mm)
        sec.bottom_margin = Mm(fmt.margin_bottom_mm)
        sec.left_margin = Mm(fmt.margin_left_mm)
        sec.right_margin = Mm(fmt.margin_right_mm)

        normal = word.styles["Normal"]
        normal.font.name = fmt.font_family.split(",")[0].strip(" '\"") or "Calibri"
        normal.font.size = Pt(fmt.font_size_pt)
        text_hex = fmt.text_color.lstrip("#")
        if len(text_hex) == 6:
            normal.font.color.rgb = RGBColor.from_string(text_hex.upper())
        else:
            normal.font.color.rgb = RGBColor(17, 24, 39)

        if cl.sender_name or cl.sender_address or cl.sender_email or cl.sender_phone:
            sp = word.add_paragraph()
            sp.paragraph_format.space_after = Pt(12)
            if cl.sender_name:
                rn = sp.add_run(cl.sender_name + "\n")
                rn.bold = True
            meta = " · ".join(
                [x for x in (cl.sender_address, cl.sender_email, cl.sender_phone) if x]
            )
            if meta:
                rm = sp.add_run(meta)
                rm.font.size = Pt(9)
                rm.font.color.rgb = RGBColor(71, 85, 105)

        if cl.company or cl.recipient:
            rp = word.add_paragraph()
            rp.paragraph_format.space_after = Pt(6)
            rp.add_run("\n".join([x for x in (cl.company, cl.recipient) if x]))

        place_date = ", ".join([p for p in (cl.signature_place, cl.date) if p])
        if place_date:
            dp = word.add_paragraph(place_date)
            dp.paragraph_format.space_after = Pt(10)

        if cl.subject:
            subp = word.add_paragraph()
            subp.paragraph_format.space_after = Pt(10)
            rs = subp.add_run(cl.subject)
            rs.bold = True
            rs.font.size = Pt(11.5)
            rs.font.color.rgb = RGBColor(30, 58, 95)

        if cl.greeting:
            gp = word.add_paragraph(cl.greeting)
            gp.paragraph_format.space_after = Pt(8)

        if cl.introduction.strip():
            ip = word.add_paragraph(cl.introduction.strip())
            ip.paragraph_format.space_after = Pt(8)

        for para in cl.body.split("\n\n"):
            if para.strip():
                bp = word.add_paragraph(para.strip())
                bp.paragraph_format.space_after = Pt(8)

        if cl.closing:
            cp = word.add_paragraph(cl.closing)
            cp.paragraph_format.space_before = Pt(10)
            cp.paragraph_format.space_after = Pt(6)

        if cl.signature_asset_id:
            sig_url = AssetLibraryService(self.db).get_asset_data_url(cl.signature_asset_id)
            sig_stream = _decode_docx_image_stream(sig_url or "")
            if sig_stream is not None:
                word.add_paragraph().add_run().add_picture(sig_stream, width=Mm(45), height=Mm(14))

        # Release SQLite read transaction before saving DOCX stream.
        self.db.rollback()

        if cl.signature_name:
            np = word.add_paragraph()
            np.add_run(cl.signature_name).bold = True

        buf = BytesIO()
        word.save(buf)
        docx_bytes = buf.getvalue()

        item = ExportManagerService(self.db).record_and_save_export(
            document_id=cl.id,
            document_type="cover_letter",
            document_title=cl.title,
            export_format="docx",
            template_id="din5008",
            document_version=1,
            content=docx_bytes,
            session_dir=session_dir,
            project_id=res_proj_id,
            project_folder=res_folder,
            filename_override=res_filename,
        )
        return docx_bytes, item
