from __future__ import annotations

from html import escape
from typing import Any

from app.schemas.resume_document import (
    IndependentElementSpacing,
    ResumeDocument,
    ResumeElement,
    ResumeSection,
    SemanticElementLayout,
)
from app.schemas.templates import (
    RenderedPreviewUnit,
    RenderedResumePreview,
    TemplateConfig,
    TemplateId,
    resolve_template_id,
)

SEMANTIC_KEYS: tuple[str, ...] = (
    "full_name",
    "contact_info",
    "profile_summary",
    "section_headings",
    "job_titles",
    "company_names",
    "employment_dates",
    "bullet_points",
    "education_entries",
    "skills",
    "projects",
    "languages",
    "photograph",
    "signature",
)


def _format_date_range(
    start: str | None,
    end: str | None,
    is_current: bool,
    language: str,
) -> str:
    present_label = "heute" if language.lower().startswith("de") else "Present"
    start_s = (start or "").strip()
    if is_current:
        return f"{start_s} – {present_label}" if start_s else present_label
    end_s = (end or "").strip()
    if start_s and end_s:
        return f"{start_s} – {end_s}"
    return start_s or end_s


def _is_default_style_value(actual: Any, default: Any) -> bool:
    return actual == default


def _merge_semantic_rule(
    doc_rule: SemanticElementLayout,
    tpl_rule: SemanticElementLayout,
) -> SemanticElementLayout:
    merged = tpl_rule.model_dump()
    for key, val in doc_rule.model_dump().items():
        if val is not None:
            merged[key] = val
    return SemanticElementLayout.model_validate(merged)


def _semantic_css_rules(
    selector: str,
    rule: SemanticElementLayout,
    *,
    extra_declarations: list[str] | None = None,
) -> str:
    decls: list[str] = list(extra_declarations or [])
    if rule.before_mm is not None:
        decls.append(f"margin-top: {rule.before_mm}mm;")
    if rule.after_mm is not None:
        decls.append(f"margin-bottom: {rule.after_mm}mm;")
    if rule.padding_top_mm is not None:
        decls.append(f"padding-top: {rule.padding_top_mm}mm;")
    if rule.padding_bottom_mm is not None:
        decls.append(f"padding-bottom: {rule.padding_bottom_mm}mm;")
    if rule.font_size_pt is not None:
        decls.append(f"font-size: {rule.font_size_pt}pt;")
    if rule.font_weight is not None:
        decls.append(f"font-weight: {rule.font_weight};")
    if rule.line_height is not None:
        decls.append(f"line-height: {rule.line_height};")
    if rule.letter_spacing_em is not None:
        decls.append(f"letter-spacing: {rule.letter_spacing_em}em;")
    if rule.color is not None:
        decls.append(f"color: {rule.color};")
    if rule.alignment is not None:
        decls.append(f"text-align: {rule.alignment};")
    if rule.width_mm is not None:
        decls.append(f"width: {rule.width_mm}mm;")
    if rule.height_mm is not None:
        decls.append(f"height: {rule.height_mm}mm;")
    if not decls:
        return ""
    joined = "\n  ".join(decls)
    return f"{selector} {{\n  {joined}\n}}"


class ResumeHtmlRenderer:
    """Unified HTML/CSS renderer shared by Live A4 Preview and future Playwright PDF export."""

    def collect_asset_ids(
        self, doc: ResumeDocument, template_config: TemplateConfig
    ) -> set[str]:
        """Return all Asset Library IDs referenced by the document or template layout."""
        ids: set[str] = set()
        opts = doc.template_options
        layout = template_config.layout
        for candidate in (
            opts.photo_asset_id,
            opts.signature_asset_id,
            layout.photo_asset_id,
            layout.signature_asset_id,
        ):
            if candidate:
                ids.add(candidate)
        for section in doc.sections:
            for block in section.blocks:
                if block.asset_ref and block.asset_ref.asset_id:
                    ids.add(block.asset_ref.asset_id)
        return ids

    def render(
        self,
        doc: ResumeDocument,
        template_config: TemplateConfig,
        *,
        asset_data_urls: dict[str, str] | None = None,
        fallback_candidate_name: str = "",
        fallback_role: str = "",
    ) -> RenderedResumePreview:
        resolved_assets = asset_data_urls or {}
        if getattr(template_config, "is_custom", False):
            template_id = resolve_template_id(template_config.base_template_id)
        else:
            template_id = resolve_template_id(template_config.template_id or doc.template)
        opts = doc.template_options
        layout = template_config.layout
        g = doc.layout_config.global_settings

        # Global typography & spacing tokens resolved cleanly from doc -> template_options -> template_config
        font_family = (
            g.font_family
            or opts.font_family
            or template_config.typography.font_family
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
        heading_scale = (
            g.heading_scale
            if g.heading_scale is not None
            else template_config.typography.heading_scale
        )
        line_height = (
            g.line_height
            if g.line_height is not None
            else (
                opts.line_height
                if opts.line_height is not None
                else template_config.typography.line_height
            )
        )
        text_color = (
            g.text_color
            or opts.text_color
            or template_config.typography.text_color
        )
        muted_color = g.muted_color or template_config.typography.muted_color
        accent_color = (
            g.accent_color
            or opts.accent_color
            or template_config.typography.accent_color
        )

        if template_id == "minimal":
            accent_color = "#000000"
            if text_color != "#000000":
                text_color = "#111111"

        section_gap_mm = (
            g.section_spacing_mm
            if g.section_spacing_mm is not None
            else (
                opts.section_gap_mm
                if opts.section_gap_mm is not None
                else template_config.spacing.section_gap_mm
            )
        )
        block_gap_mm = (
            g.paragraph_spacing_mm
            if g.paragraph_spacing_mm is not None
            else (
                opts.block_gap_mm
                if opts.block_gap_mm is not None
                else template_config.spacing.block_gap_mm
            )
        )
        header_gap_mm = (
            g.header_spacing_mm
            if g.header_spacing_mm is not None
            else template_config.spacing.header_gap_mm
        )
        footer_spacing_mm = (
            g.footer_spacing_mm
            if g.footer_spacing_mm is not None
            else template_config.spacing.footer_spacing_mm
        )
        column_gap_mm = (
            g.column_gap_mm
            if g.column_gap_mm is not None
            else template_config.spacing.column_gap_mm
        )

        margins = doc.page_config.margins
        dims = doc.page_config.dimensions
        page_breaks = doc.page_config.page_breaks

        max_printable_w = max(40.0, dims.width_mm - margins.left_mm - margins.right_mm)
        raw_content_w = (
            g.content_width_mm
            if g.content_width_mm is not None
            else template_config.spacing.content_width_mm
        )
        effective_content_w = (
            min(raw_content_w, max_printable_w) if raw_content_w is not None else None
        )

        # Merge independent semantic element rules
        merged_elements = {
            key: _merge_semantic_rule(
                getattr(doc.layout_config.elements, key),
                getattr(template_config.element_spacing, key),
            )
            for key in SEMANTIC_KEYS
        }

        photo_enabled = opts.photo_enabled or layout.photo_enabled
        use_doc_photo = bool(opts.photo_enabled)
        photo_position = opts.photo_position if use_doc_photo else layout.photo_position
        photo_alignment = opts.photo_alignment if use_doc_photo else layout.photo_alignment
        photo_border_radius_mm = (
            opts.photo_border_radius_mm if use_doc_photo else layout.photo_border_radius_mm
        )
        photo_crop = opts.photo_crop if use_doc_photo else layout.photo_crop
        photo_rule = merged_elements["photograph"]
        photo_width_mm = (
            photo_rule.width_mm
            if photo_rule.width_mm is not None
            else (opts.photo_width_mm if use_doc_photo else layout.photo_width_mm)
        )
        photo_height_mm = (
            photo_rule.height_mm
            if photo_rule.height_mm is not None
            else (opts.photo_height_mm if use_doc_photo else layout.photo_height_mm)
        )
        photo_data_url = (
            (resolved_assets.get(opts.photo_asset_id, "") if opts.photo_asset_id else "")
            or opts.photo_data_url
            or (resolved_assets.get(layout.photo_asset_id, "") if layout.photo_asset_id else "")
            or layout.photo_data_url
        )

        signature_enabled = opts.signature_enabled or layout.signature_enabled
        use_doc_sig = bool(opts.signature_enabled)
        signature_place = opts.signature_place or layout.signature_place
        signature_date = opts.signature_date or layout.signature_date
        signature_name = opts.signature_name or layout.signature_name
        signature_width_mm = (
            opts.signature_width_mm if use_doc_sig else layout.signature_width_mm
        )
        signature_height_mm = (
            opts.signature_height_mm if use_doc_sig else layout.signature_height_mm
        )
        signature_alignment = (
            opts.signature_alignment if use_doc_sig else layout.signature_alignment
        )
        signature_position = (
            opts.signature_position if use_doc_sig else layout.signature_position
        )
        sig_rule = merged_elements["signature"]
        signature_spacing_before_mm = (
            sig_rule.before_mm
            if sig_rule.before_mm is not None
            else (
                opts.signature_spacing_before_mm
                if use_doc_sig
                else layout.signature_spacing_before_mm
            )
        )
        signature_spacing_after_mm = (
            sig_rule.after_mm
            if sig_rule.after_mm is not None
            else (
                opts.signature_spacing_after_mm
                if use_doc_sig
                else layout.signature_spacing_after_mm
            )
        )
        signature_data_url = (
            (resolved_assets.get(opts.signature_asset_id, "") if opts.signature_asset_id else "")
            or opts.signature_data_url
            or (
                resolved_assets.get(layout.signature_asset_id, "")
                if layout.signature_asset_id
                else ""
            )
            or layout.signature_data_url
        )

        show_page_numbers = opts.show_page_numbers and layout.show_page_numbers

        css = self._build_css(
            template_id=template_id,
            width_mm=dims.width_mm,
            height_mm=dims.height_mm,
            content_width_mm=effective_content_w,
            margins=margins,
            font_family=font_family,
            base_pt=base_pt,
            heading_scale=heading_scale,
            line_height=line_height,
            text_color=text_color,
            muted_color=muted_color,
            accent_color=accent_color,
            section_gap_mm=section_gap_mm,
            block_gap_mm=block_gap_mm,
            header_gap_mm=header_gap_mm,
            footer_spacing_mm=footer_spacing_mm,
            column_gap_mm=column_gap_mm,
            photo_width_mm=photo_width_mm,
            photo_height_mm=photo_height_mm,
            photo_border_radius_mm=photo_border_radius_mm,
            signature_width_mm=signature_width_mm,
            signature_height_mm=signature_height_mm,
            signature_spacing_before_mm=signature_spacing_before_mm,
            signature_spacing_after_mm=signature_spacing_after_mm,
            semantic_rules=merged_elements,
        )

        visible_sections = [s for s in doc.sections if s.visible]
        header_section = next(
            (s for s in visible_sections if s.section_type == "header"),
            None,
        )
        body_sections = [s for s in visible_sections if s.section_type != "header"]

        has_explicit_hidden_header = any(
            s.section_type == "header" and not s.visible for s in doc.sections
        )
        header_html = self._render_header_html(
            doc=doc,
            header_section=header_section,
            has_explicit_hidden_header=has_explicit_hidden_header,
            template_id=template_id,
            photo_enabled=photo_enabled,
            photo_position=photo_position,
            photo_alignment=photo_alignment,
            photo_crop_zoom=photo_crop.zoom,
            photo_crop_x_pct=photo_crop.offset_x_pct,
            photo_crop_y_pct=photo_crop.offset_y_pct,
            photo_data_url=photo_data_url,
            resolved_assets=resolved_assets,
            fallback_candidate_name=fallback_candidate_name,
            fallback_role=fallback_role,
        )

        units: list[RenderedPreviewUnit] = []
        for sec_idx, section in enumerate(body_sections):
            visible_blocks = [b for b in section.blocks if b.visible]
            if not visible_blocks:
                continue

            sec_spacing_style = self._section_spacing_inline(section)
            units.append(
                RenderedPreviewUnit(
                    unit_id=f"{section.id}-header",
                    section_id=section.id,
                    section_type=section.section_type,
                    kind="section_header",
                    break_before=section.page_break.break_before and sec_idx > 0,
                    break_after=False,
                    keep_with_next=not page_breaks.allow_orphan_headings,
                    keep_together=True,
                    html=(
                        f'<div class="tcv-section-header" data-tcv-section-id="{escape(section.id)}" style="{sec_spacing_style}">'
                        f'<h2 class="tcv-section-title" data-tcv-edit-section="{escape(section.id)}">{escape(section.title)}</h2>'
                        f"</div>"
                    ),
                )
            )

            for blk_idx, block in enumerate(visible_blocks):
                is_last_block = blk_idx == len(visible_blocks) - 1
                block_html = (
                    f'<div class="tcv-element-wrap" data-tcv-element-id="{escape(block.id)}" '
                    f'data-tcv-section-id="{escape(section.id)}">'
                    + self._render_block_html(
                        block=block,
                        section_type=section.section_type,
                        template_id=template_id,
                        language=doc.language,
                        resolved_assets=resolved_assets,
                    )
                    + "</div>"
                )
                units.append(
                    RenderedPreviewUnit(
                        unit_id=block.id,
                        section_id=section.id,
                        section_type=section.section_type,
                        kind="block",
                        break_before=block.page_break.break_before,
                        break_after=block.page_break.break_after
                        or (is_last_block and section.page_break.break_after),
                        keep_with_next=block.page_break.keep_with_next,
                        keep_together=block.page_break.avoid_split
                        or section.page_break.keep_together
                        or page_breaks.avoid_split_blocks,
                        html=block_html,
                    )
                )

        if signature_enabled:
            sig_html = self._render_signature_html(
                place=signature_place,
                date_str=signature_date,
                signer_name=signature_name,
                data_url=signature_data_url,
                alignment=signature_alignment,
                position=signature_position,
            )
            units.append(
                RenderedPreviewUnit(
                    unit_id="tcv-signature-footer",
                    section_id="signature",
                    section_type="signature",
                    kind="signature",
                    break_before=False,
                    break_after=False,
                    keep_with_next=False,
                    keep_together=True,
                    html=sig_html,
                )
            )

        body_parts = [header_html]
        for unit in units:
            classes = ["tcv-unit"]
            if unit.break_before:
                classes.append("tcv-break-before")
            if unit.break_after:
                classes.append("tcv-break-after")
            if unit.keep_together:
                classes.append("tcv-keep-together")
            body_parts.append(f'<div class="{" ".join(classes)}">{unit.html}</div>')

        full_html = (
            "<!doctype html>\n"
            f'<html lang="{escape(doc.language)}">\n'
            "<head>\n"
            '  <meta charset="UTF-8" />\n'
            f"  <title>{escape(doc.metadata.title)}</title>\n"
            f"  <style>\n{css}\n  </style>\n"
            "</head>\n"
            f'<body class="tcv-doc tcv-template-{template_id}">\n'
            '  <div class="tcv-page-flow">\n'
            + "\n".join(body_parts)
            + "\n  </div>\n</body>\n</html>"
        )

        return RenderedResumePreview(
            resume_id=doc.resume_id,
            template_id=template_id,
            language=doc.language,
            width_mm=dims.width_mm,
            height_mm=dims.height_mm,
            content_width_mm=effective_content_w,
            footer_spacing_mm=footer_spacing_mm,
            margins=margins,
            show_page_numbers=show_page_numbers,
            allow_orphan_headings=page_breaks.allow_orphan_headings,
            avoid_split_blocks=page_breaks.avoid_split_blocks,
            css=css,
            header_html=header_html,
            units=units,
            full_html=full_html,
        )

    def _build_css(
        self,
        *,
        template_id: TemplateId,
        width_mm: float,
        height_mm: float,
        content_width_mm: float | None,
        margins: Any,
        font_family: str,
        base_pt: float,
        heading_scale: float,
        line_height: float,
        text_color: str,
        muted_color: str,
        accent_color: str,
        section_gap_mm: float,
        block_gap_mm: float,
        header_gap_mm: float,
        footer_spacing_mm: float,
        column_gap_mm: float,
        photo_width_mm: float,
        photo_height_mm: float,
        photo_border_radius_mm: float,
        signature_width_mm: float,
        signature_height_mm: float,
        signature_spacing_before_mm: float,
        signature_spacing_after_mm: float,
        semantic_rules: dict[str, SemanticElementLayout],
    ) -> str:
        name_pt = round(base_pt * heading_scale * 1.45, 2)
        section_pt = round(base_pt * heading_scale * 0.92, 2)
        small_pt = round(max(base_pt * 0.88, 7.5), 2)
        date_col_w = (
            semantic_rules["employment_dates"].width_mm
            if semantic_rules["employment_dates"].width_mm is not None
            else 36.0
        )

        content_width_rule = (
            f"max-width: {content_width_mm}mm; margin-left: auto; margin-right: auto;"
            if content_width_mm is not None
            else "width: 100%;"
        )

        semantic_blocks_css = "\n".join(
            filter(
                None,
                [
                    _semantic_css_rules(".tcv-name", semantic_rules["full_name"]),
                    _semantic_css_rules(".tcv-contact-line", semantic_rules["contact_info"]),
                    _semantic_css_rules(".tcv-summary-block", semantic_rules["profile_summary"]),
                    _semantic_css_rules(".tcv-section-header", semantic_rules["section_headings"]),
                    _semantic_css_rules(".tcv-job-title", semantic_rules["job_titles"]),
                    _semantic_css_rules(".tcv-company-name", semantic_rules["company_names"]),
                    _semantic_css_rules(".tcv-emp-dates", semantic_rules["employment_dates"]),
                    _semantic_css_rules(".tcv-bullets", semantic_rules["bullet_points"]),
                    _semantic_css_rules(".tcv-edu-entry", semantic_rules["education_entries"]),
                    _semantic_css_rules(".tcv-skill-entry", semantic_rules["skills"]),
                    _semantic_css_rules(".tcv-project-entry", semantic_rules["projects"]),
                    _semantic_css_rules(".tcv-language-entry", semantic_rules["languages"]),
                    _semantic_css_rules(".tcv-photo-box", semantic_rules["photograph"]),
                    _semantic_css_rules(".tcv-signature", semantic_rules["signature"]),
                ],
            )
        )

        return f"""
:root {{
  --tcv-font: {font_family};
  --tcv-base-pt: {base_pt}pt;
  --tcv-name-pt: {name_pt}pt;
  --tcv-section-pt: {section_pt}pt;
  --tcv-small-pt: {small_pt}pt;
  --tcv-line-height: {line_height};
  --tcv-text: {text_color};
  --tcv-muted: {muted_color};
  --tcv-accent: {accent_color};
  --tcv-section-gap: {section_gap_mm}mm;
  --tcv-block-gap: {block_gap_mm}mm;
  --tcv-para-gap: {block_gap_mm}mm;
  --tcv-header-gap: {header_gap_mm}mm;
  --tcv-footer-gap: {footer_spacing_mm}mm;
  --tcv-col-gap: {column_gap_mm}mm;
  --tcv-date-col-w: {date_col_w}mm;
  --tcv-photo-w: {photo_width_mm}mm;
  --tcv-photo-h: {photo_height_mm}mm;
  --tcv-photo-radius: {photo_border_radius_mm}mm;
  --tcv-sig-w: {signature_width_mm}mm;
  --tcv-sig-h: {signature_height_mm}mm;
  --tcv-sig-before: {signature_spacing_before_mm}mm;
  --tcv-sig-after: {signature_spacing_after_mm}mm;
}}

@page {{
  size: {width_mm}mm {height_mm}mm;
  margin: {margins.top_mm}mm {margins.right_mm}mm {margins.bottom_mm + footer_spacing_mm}mm {margins.left_mm}mm;
}}

* {{
  box-sizing: border-box;
}}

html, body {{
  margin: 0;
  padding: 0;
  background: #ffffff;
  color: var(--tcv-text);
  font-family: var(--tcv-font);
  print-color-adjust: exact;
  -webkit-print-color-adjust: exact;
  font-size: var(--tcv-base-pt);
  line-height: var(--tcv-line-height);
  -webkit-font-smoothing: antialiased;
}}

.tcv-doc {{
  color: var(--tcv-text);
  font-family: var(--tcv-font);
  font-size: var(--tcv-base-pt);
  line-height: var(--tcv-line-height);
  overflow-wrap: anywhere;
  word-break: break-word;
}}

.tcv-page-flow,
.tcv-content-wrap {{
  {content_width_rule}
}}

.tcv-break-before {{
  break-before: page;
  page-break-before: always;
}}

.tcv-break-after {{
  break-after: page;
  page-break-after: always;
}}

.tcv-keep-together {{
  break-inside: avoid;
  page-break-inside: avoid;
}}

/* Header */
.tcv-header {{
  display: flex;
  justify-content: space-between;
  align-items: flex-start;
  gap: var(--tcv-col-gap);
  margin-bottom: var(--tcv-header-gap);
  padding-bottom: calc(var(--tcv-para-gap) * 1.1);
  border-bottom: 0.5pt solid #cbd5e1;
}}

.tcv-header--photo-left {{
  flex-direction: row-reverse;
}}

.tcv-header-main {{
  flex: 1;
  min-width: 0;
}}

.tcv-name {{
  margin: 0;
  font-size: var(--tcv-name-pt);
  font-weight: 700;
  line-height: 1.15;
  color: var(--tcv-text);
  letter-spacing: -0.01em;
}}

.tcv-role {{
  margin: calc(var(--tcv-para-gap) * 0.35) 0 0 0;
  font-size: calc(var(--tcv-base-pt) * 1.1);
  font-weight: 500;
  color: var(--tcv-accent);
}}

.tcv-contact-line {{
  margin-top: calc(var(--tcv-para-gap) * 0.7);
  display: flex;
  flex-wrap: wrap;
  gap: calc(var(--tcv-para-gap) * 0.35) calc(var(--tcv-col-gap) * 0.7);
  font-size: var(--tcv-small-pt);
  color: var(--tcv-muted);
}}

.tcv-photo-box {{
  width: var(--tcv-photo-w);
  height: var(--tcv-photo-h);
  flex-shrink: 0;
  border: 0.4pt solid #cbd5e1;
  border-radius: var(--tcv-photo-radius);
  overflow: hidden;
  display: flex;
  align-items: center;
  justify-content: center;
  background: transparent;
}}

.tcv-photo-box--align-start {{
  align-self: flex-start;
}}

.tcv-photo-box--align-center {{
  align-self: center;
}}

.tcv-photo-box--align-end {{
  align-self: flex-end;
}}

.tcv-photo-box img {{
  width: 100%;
  height: 100%;
  object-fit: cover;
  object-position: 50% 50%;
  display: block;
}}

.tcv-image-block {{
  margin: var(--tcv-para-gap) 0;
}}

.tcv-image-block img {{
  max-width: 100%;
  height: auto;
  display: block;
}}

/* Section Headers */
.tcv-section-header {{
  margin-top: var(--tcv-section-gap);
  margin-bottom: calc(var(--tcv-para-gap) * 0.75);
  break-after: avoid;
  page-break-after: avoid;
}}

.tcv-section-title {{
  margin: 0;
  font-size: var(--tcv-section-pt);
  font-weight: 700;
  color: var(--tcv-accent);
  padding-bottom: calc(var(--tcv-para-gap) * 0.3);
  border-bottom: 0.75pt solid var(--tcv-accent);
}}

/* Blocks */
.tcv-block {{
  margin-bottom: var(--tcv-block-gap);
  min-width: 0;
}}

.tcv-block-title {{
  margin: 0;
  font-weight: 600;
  color: var(--tcv-text);
}}

.tcv-block-subtitle {{
  margin: calc(var(--tcv-para-gap) * 0.18) 0 0 0;
  font-size: var(--tcv-small-pt);
  color: var(--tcv-muted);
}}

.tcv-block-text {{
  margin: calc(var(--tcv-para-gap) * 0.4) 0 0 0;
}}

.tcv-bullets {{
  margin: calc(var(--tcv-para-gap) * 0.45) 0 0 0;
  padding-left: 4.2mm;
}}

.tcv-bullets li {{
  margin-bottom: calc(var(--tcv-para-gap) * 0.25);
}}

.tcv-tags {{
  margin-top: calc(var(--tcv-para-gap) * 0.45);
  font-size: var(--tcv-small-pt);
  color: var(--tcv-muted);
}}

.tcv-row-between {{
  display: flex;
  justify-content: space-between;
  align-items: baseline;
  gap: var(--tcv-col-gap);
}}

.tcv-row-between > * {{
  min-width: 0;
}}

.tcv-date-col {{
  font-size: var(--tcv-small-pt);
  color: var(--tcv-muted);
  white-space: nowrap;
  flex-shrink: 0;
}}

.tcv-divider {{
  border: 0;
  border-top: 0.5pt solid #cbd5e1;
  margin: var(--tcv-para-gap) 0;
}}

/* Signature Footer */
.tcv-signature {{
  margin-top: var(--tcv-sig-before);
  margin-bottom: var(--tcv-sig-after);
  padding-top: calc(var(--tcv-para-gap) * 1.2);
  display: flex;
  justify-content: space-between;
  align-items: flex-end;
  gap: var(--tcv-col-gap);
}}

.tcv-signature--bottom-left {{
  flex-direction: row-reverse;
}}

.tcv-signature--inline {{
  flex-direction: column;
  align-items: flex-start;
}}

.tcv-signature--inline.tcv-signature--align-center {{
  align-items: center;
}}

.tcv-signature--inline.tcv-signature--align-right {{
  align-items: flex-end;
}}

.tcv-signature-place {{
  font-size: var(--tcv-small-pt);
  color: var(--tcv-muted);
}}

.tcv-signature-sign {{
  min-width: var(--tcv-sig-w);
  text-align: center;
}}

.tcv-signature-sign--align-left {{
  text-align: left;
}}

.tcv-signature-sign--align-center {{
  text-align: center;
}}

.tcv-signature-sign--align-right {{
  text-align: right;
}}

.tcv-signature-img {{
  max-height: var(--tcv-sig-h);
  max-width: var(--tcv-sig-w);
  width: auto;
  height: auto;
  object-fit: contain;
  display: block;
  background: transparent;
  border: 0;
  box-shadow: none;
  margin: 0 auto 1mm auto;
}}

.tcv-signature-sign--align-left .tcv-signature-img {{
  margin: 0 auto 1mm 0;
}}

.tcv-signature-sign--align-right .tcv-signature-img {{
  margin: 0 0 1mm auto;
}}

.tcv-signature-line {{
  border-top: 0.6pt solid var(--tcv-text);
  padding-top: 1mm;
  font-size: var(--tcv-small-pt);
  color: var(--tcv-muted);
  min-height: 2mm;
}}

/* Template-specific refinements (all spacing driven by CSS variables above) */
.tcv-template-classic .tcv-tabular-row {{
  display: grid;
  grid-template-columns: var(--tcv-date-col-w) minmax(0, 1fr);
  column-gap: var(--tcv-col-gap);
  align-items: start;
}}

.tcv-template-classic .tcv-tabular-row > div {{
  min-width: 0;
}}

.tcv-template-classic .tcv-tabular-left {{
  font-size: var(--tcv-small-pt);
  color: var(--tcv-muted);
  padding-top: 0.3mm;
}}

.tcv-template-classic .tcv-section-title {{
  text-transform: uppercase;
  letter-spacing: 0.05em;
  font-size: calc(var(--tcv-base-pt) * 1.02);
  border-bottom: 0.75pt solid #94a3b8;
}}

.tcv-template-modern .tcv-header {{
  border-bottom: none;
  border-left: 2.5pt solid var(--tcv-accent);
  padding-left: calc(var(--tcv-col-gap) * 0.9);
  padding-bottom: calc(var(--tcv-para-gap) * 0.4);
}}

.tcv-template-modern .tcv-section-title {{
  text-transform: uppercase;
  letter-spacing: 0.08em;
  font-size: calc(var(--tcv-base-pt) * 0.95);
  border-bottom: 0.5pt solid #e2e8f0;
}}

.tcv-template-minimal .tcv-header {{
  border-bottom: 0.75pt solid #000000;
  padding-bottom: calc(var(--tcv-para-gap) * 0.9);
}}

.tcv-template-minimal .tcv-section-title {{
  text-transform: uppercase;
  letter-spacing: 0.06em;
  font-size: var(--tcv-base-pt);
  color: #000000;
  border-bottom: 0.5pt solid #000000;
}}

.tcv-template-minimal .tcv-photo-box {{
  border-color: #000000;
}}

.tcv-template-professional .tcv-header {{
  border-top: 2pt solid var(--tcv-accent);
  border-bottom: 0.75pt solid #cbd5e1;
  padding-top: var(--tcv-para-gap);
  padding-bottom: var(--tcv-para-gap);
}}

.tcv-template-professional .tcv-section-title {{
  border-bottom: 1.25pt solid var(--tcv-accent);
  font-size: var(--tcv-section-pt);
}}

/* Independent semantic element overrides */
{semantic_blocks_css}
""".strip()

    def _render_header_html(
        self,
        *,
        doc: ResumeDocument,
        header_section: ResumeSection | None,
        has_explicit_hidden_header: bool,
        template_id: TemplateId,
        photo_enabled: bool,
        photo_position: str,
        photo_alignment: str,
        photo_crop_zoom: float,
        photo_crop_x_pct: float,
        photo_crop_y_pct: float,
        photo_data_url: str,
        resolved_assets: dict[str, str],
        fallback_candidate_name: str,
        fallback_role: str,
    ) -> str:
        # Candidate name and role must come strictly from header content or Career Vault,
        # never from internal document metadata/filenames (doc.metadata.title).
        name = ""
        role = ""
        contact_parts: list[str] = []
        image_src = photo_data_url
        image_alt = "Portrait"
        header_block_id = ""

        if header_section is not None:
            for block in header_section.blocks:
                if not block.visible:
                    continue
                if block.element_type == "image":
                    if block.asset_ref and block.asset_ref.alt_text:
                        image_alt = block.asset_ref.alt_text
                    if not image_src and block.asset_ref and block.asset_ref.asset_id:
                        image_src = resolved_assets.get(block.asset_ref.asset_id, "")
                    if not image_src and block.content.fields.get("data_url"):
                        image_src = str(block.content.fields["data_url"])
                    continue

                if not header_block_id:
                    header_block_id = block.id
                if block.content.text and block.content.text.strip():
                    name = block.content.text.strip()
                if block.content.label and block.content.label.strip():
                    role = block.content.label.strip()
                for key in (
                    "email",
                    "phone",
                    "location",
                    "address",
                    "linkedin",
                    "github",
                    "website",
                    "nationality",
                    "birth_date",
                ):
                    val = block.content.fields.get(key)
                    if val:
                        contact_parts.append(str(val))
                for item in block.content.items:
                    if item:
                        contact_parts.append(item)

        if not has_explicit_hidden_header:
            if not name and fallback_candidate_name.strip():
                name = fallback_candidate_name.strip()
            if not role and fallback_role.strip():
                role = fallback_role.strip()

        photo_html = ""
        if photo_enabled and image_src:
            img_style = (
                f"transform: translate({photo_crop_x_pct}%, {photo_crop_y_pct}%) scale({photo_crop_zoom}); "
                "transform-origin: center center;"
            )
            inner = f'<img src="{escape(image_src)}" alt="{escape(image_alt)}" style="{img_style}" />'
            align_cls = f"tcv-photo-box--align-{photo_alignment}"
            photo_html = f'<div class="tcv-photo-box {align_cls}">{inner}</div>'

        contacts_html = ""
        if contact_parts:
            spans = "".join(f"<span>{escape(part)}</span>" for part in contact_parts)
            contacts_html = f'<div class="tcv-contact-line">{spans}</div>'

        header_wrap_attrs = (
            f' data-tcv-element-id="{escape(header_block_id)}" data-tcv-section-id="{escape(header_section.id)}"'
            if header_section is not None and header_block_id
            else ""
        )
        name_edit_attr = ' data-tcv-edit-field="text"' if header_block_id else ""
        role_edit_attr = ' data-tcv-edit-field="label"' if header_block_id else ""
        name_html = f'<h1 class="tcv-name"{name_edit_attr}>{escape(name)}</h1>' if name else ""
        role_html = f'<p class="tcv-role"{role_edit_attr}>{escape(role)}</p>' if role else ""
        if not name_html and not role_html and not contacts_html and not photo_html:
            return ""
        header_cls = (
            "tcv-header tcv-header--photo-left"
            if photo_html and photo_position == "top-left"
            else "tcv-header"
        )

        return (
            f'<header class="{header_cls}" data-template="{template_id}"{header_wrap_attrs}>'
            f'<div class="tcv-header-main">'
            f"{name_html}"
            f"{role_html}"
            f"{contacts_html}"
            f"</div>"
            f"{photo_html}"
            f"</header>"
        )

    def _section_spacing_inline(self, section: ResumeSection) -> str:
        parts: list[str] = []
        sp = section.spacing
        if sp.top_mm > 0:
            parts.append(f"margin-top:{sp.top_mm}mm")
        if sp.bottom_mm > 0:
            parts.append(f"margin-bottom:{sp.bottom_mm}mm")
        if sp.left_mm > 0:
            parts.append(f"padding-left:{sp.left_mm}mm")
        if sp.right_mm > 0:
            parts.append(f"padding-right:{sp.right_mm}mm")
        return ";".join(parts)

    def _element_inline_style(self, block: ResumeElement) -> str:
        st = block.style
        typo = st.typography
        parts: list[str] = []

        if not _is_default_style_value(typo.font_family, "Inter"):
            parts.append(f"font-family:{typo.font_family}")
        if not _is_default_style_value(typo.font_size_pt, 10.5):
            parts.append(f"font-size:{typo.font_size_pt}pt")
        if not _is_default_style_value(typo.font_weight, 400):
            parts.append(f"font-weight:{typo.font_weight}")
        if typo.font_style != "normal":
            parts.append(f"font-style:{typo.font_style}")
        if not _is_default_style_value(typo.line_height, 1.4):
            parts.append(f"line-height:{typo.line_height}")
        if typo.letter_spacing_em != 0.0:
            parts.append(f"letter-spacing:{typo.letter_spacing_em}em")
        if not _is_default_style_value(typo.color, "#0f172a"):
            parts.append(f"color:{typo.color}")

        if st.alignment != "left":
            parts.append(f"text-align:{st.alignment}")

        top_m = st.before_spacing_mm if st.before_spacing_mm is not None else st.margin.top_mm
        bottom_m = st.after_spacing_mm if st.after_spacing_mm is not None else st.margin.bottom_mm

        for side, val in (
            ("top", top_m),
            ("right", st.margin.right_mm),
            ("bottom", bottom_m),
            ("left", st.margin.left_mm),
        ):
            if val > 0:
                parts.append(f"margin-{side}:{val}mm")

        for side, val in (
            ("top", st.padding.top_mm),
            ("right", st.padding.right_mm),
            ("bottom", st.padding.bottom_mm),
            ("left", st.padding.left_mm),
        ):
            if val > 0:
                parts.append(f"padding-{side}:{val}mm")

        if st.width.mode == "percent" and st.width.value is not None:
            parts.append(f"width:{st.width.value}%")
        elif st.width.mode == "mm" and st.width.value is not None:
            parts.append(f"width:{st.width.value}mm")
        elif st.width.mode == "auto":
            parts.append("width:auto")

        if st.width.min_width_mm is not None:
            parts.append(f"min-width:{st.width.min_width_mm}mm")
        if st.width.max_width_mm is not None:
            parts.append(f"max-width:{st.width.max_width_mm}mm")

        if st.height.mode == "mm" and st.height.value_mm is not None:
            parts.append(f"height:{st.height.value_mm}mm")
        if st.height.min_height_mm is not None:
            parts.append(f"min-height:{st.height.min_height_mm}mm")
        if st.height.max_height_mm is not None:
            parts.append(f"max-height:{st.height.max_height_mm}mm")

        if st.background_color:
            parts.append(f"background-color:{st.background_color}")

        b = st.border
        if b.style != "none" and b.width_pt > 0:
            b_color = b.color or st.border_color or "var(--tcv-accent)"
            for side, enabled in (
                ("top", b.top),
                ("right", b.right),
                ("bottom", b.bottom),
                ("left", b.left),
            ):
                if enabled:
                    parts.append(f"border-{side}:{b.width_pt}pt {b.style} {b_color}")
            if b.radius_mm > 0:
                parts.append(f"border-radius:{b.radius_mm}mm")
        elif st.border_color:
            parts.append(f"border:0.5pt solid {st.border_color}")

        return ";".join(parts)

    def _render_block_html(
        self,
        *,
        block: ResumeElement,
        section_type: str,
        template_id: TemplateId,
        language: str,
        resolved_assets: dict[str, str],
    ) -> str:
        inline = self._element_inline_style(block)
        style_attr = f' style="{escape(inline)}"' if inline else ""
        c = block.content
        f = c.fields

        if block.element_type == "image":
            img_src = ""
            if block.asset_ref and block.asset_ref.asset_id:
                img_src = resolved_assets.get(block.asset_ref.asset_id, "")
            if not img_src and f.get("data_url"):
                img_src = str(f["data_url"])
            if not img_src:
                return ""
            alt = (
                block.asset_ref.alt_text
                if block.asset_ref and block.asset_ref.alt_text
                else (c.label or c.text or "Image")
            )
            caption_html = (
                f'<figcaption class="tcv-block-meta">{escape(c.label)}</figcaption>'
                if c.label
                else ""
            )
            return (
                f'<figure class="tcv-block tcv-image-block"{style_attr}>'
                f'<img src="{escape(img_src)}" alt="{escape(alt)}" />'
                f"{caption_html}"
                "</figure>"
            )

        if block.element_type == "divider":
            return f'<hr class="tcv-divider"{style_attr} />'

        if block.element_type == "spacer":
            height = float(f.get("height_mm", 4.0))
            return f'<div style="height:{height}mm;{escape(inline)}"></div>'

        if block.element_type == "heading":
            return f'<h3 class="tcv-block tcv-block-title" data-tcv-edit-field="text"{style_attr}>{escape(c.text or c.label or "")}</h3>'

        if block.element_type == "paragraph":
            summary_cls = " tcv-summary-block" if section_type == "summary" else ""
            label_html = (
                f'<p class="tcv-block-title" data-tcv-edit-field="label">{escape(c.label)}</p>'
                if c.label
                else ""
            )
            text_html = (
                f'<p class="tcv-block-text" data-tcv-edit-field="text">{escape(c.text or "")}</p>'
                if c.text is not None
                else ""
            )
            return f'<div class="tcv-block{summary_cls}"{style_attr}>{label_html}{text_html}</div>'

        if block.element_type == "bullet_list":
            label_html = (
                f'<p class="tcv-block-title" data-tcv-edit-field="label">{escape(c.label)}</p>'
                if c.label
                else ""
            )
            lis = "".join(
                f'<li data-tcv-bullet-index="{i}">{escape(item)}</li>'
                for i, item in enumerate(c.items)
                if item
            )
            return f'<div class="tcv-block"{style_attr}>{label_html}<ul class="tcv-bullets">{lis}</ul></div>'

        if block.element_type == "experience_item":
            position = str(f.get("position") or c.label or "")
            employer = str(f.get("employer") or "")
            location = str(f.get("location") or "")
            date_str = _format_date_range(
                f.get("start_date"),
                f.get("end_date"),
                bool(f.get("is_current")),
                language,
            )
            sub_parts = [p for p in (employer, location) if p]
            sub_line = " · ".join(sub_parts)
            bullets = "".join(
                f'<li data-tcv-bullet-index="{i}">{escape(item)}</li>'
                for i, item in enumerate(c.items)
                if item
            )
            bullets_html = f'<ul class="tcv-bullets">{bullets}</ul>' if bullets else ""
            text_html = (
                f'<p class="tcv-block-text" data-tcv-edit-field="text">{escape(c.text)}</p>'
                if c.text
                else ""
            )
            techs = f.get("technologies") or []
            tech_html = (
                f'<p class="tcv-tags">Tech: {escape(", ".join(str(t) for t in techs))}</p>'
                if techs
                else ""
            )
            return self._render_dated_entry(
                template_id=template_id,
                style_attr=style_attr,
                date_str=date_str,
                title=position,
                title_field="fields.position",
                subtitle=sub_line,
                body_html=f"{text_html}{bullets_html}{tech_html}",
                entry_class="",
                title_class="tcv-job-title",
                subtitle_class="tcv-company-name",
                date_class="tcv-emp-dates",
            )

        if block.element_type == "education_item":
            degree = str(f.get("degree") or c.label or "")
            field = str(f.get("field_of_study") or "")
            institution = str(f.get("institution") or "")
            grade = str(f.get("grade") or "")
            date_str = _format_date_range(
                f.get("start_date"),
                f.get("end_date"),
                bool(f.get("is_current")),
                language,
            )
            title_line = f"{degree} — {field}" if (degree and field) else (degree or field)
            sub_parts = [p for p in (institution, f"Note/Grade: {grade}" if grade else "") if p]
            coursework = f.get("coursework") or c.items
            cw_html = (
                f'<p class="tcv-tags">{escape(", ".join(str(x) for x in coursework))}</p>'
                if coursework
                else ""
            )
            text_html = f'<p class="tcv-block-text">{escape(c.text)}</p>' if c.text else ""
            return self._render_dated_entry(
                template_id=template_id,
                style_attr=style_attr,
                date_str=date_str,
                title=title_line,
                subtitle=" · ".join(sub_parts),
                body_html=f"{text_html}{cw_html}",
                entry_class="tcv-edu-entry",
            )

        if block.element_type == "project_item":
            name = str(f.get("name") or c.label or "")
            role = str(f.get("role") or "")
            url = str(f.get("url") or "")
            date_str = _format_date_range(
                f.get("start_date"),
                f.get("end_date"),
                False,
                language,
            )
            sub_line = " · ".join([p for p in (role, url) if p])
            bullets = "".join(
                f'<li data-tcv-bullet-index="{i}">{escape(item)}</li>'
                for i, item in enumerate(c.items)
                if item
            )
            bullets_html = f'<ul class="tcv-bullets">{bullets}</ul>' if bullets else ""
            text_html = (
                f'<p class="tcv-block-text" data-tcv-edit-field="text">{escape(c.text)}</p>'
                if c.text
                else ""
            )
            techs = f.get("technologies") or []
            tech_html = (
                f'<p class="tcv-tags">{escape(", ".join(str(t) for t in techs))}</p>'
                if techs
                else ""
            )
            return self._render_dated_entry(
                template_id=template_id,
                style_attr=style_attr,
                date_str=date_str,
                title=name,
                title_field="fields.name",
                subtitle=sub_line,
                body_html=f"{text_html}{bullets_html}{tech_html}",
                entry_class="tcv-project-entry",
            )

        if block.element_type == "certification_item":
            name = str(f.get("name") or c.label or "")
            issuer = str(f.get("issuer") or "")
            cred_id = str(f.get("credential_id") or "")
            date_str = str(f.get("issue_date") or "")
            sub = " · ".join([p for p in (issuer, f"ID: {cred_id}" if cred_id else "") if p])
            return self._render_dated_entry(
                template_id=template_id,
                style_attr=style_attr,
                date_str=date_str,
                title=name,
                title_field="fields.name",
                subtitle=sub,
                body_html="",
            )

        if block.element_type == "language_item":
            lang_name = str(f.get("language") or c.label or "")
            level = str(f.get("proficiency_level") or c.text or "")
            notes = str(f.get("notes") or "")
            if template_id == "classic":
                detail = f"{level} ({notes})" if notes else level
                return (
                    f'<div class="tcv-block tcv-language-entry tcv-tabular-row"{style_attr}>'
                    f'<div class="tcv-tabular-left" data-tcv-edit-field="fields.language">{escape(lang_name)}</div>'
                    f'<div><span class="tcv-block-title">{escape(detail)}</span></div>'
                    f"</div>"
                )
            return (
                f'<div class="tcv-block tcv-language-entry tcv-row-between"{style_attr}>'
                f'<span class="tcv-block-title" data-tcv-edit-field="fields.language">{escape(lang_name)}</span>'
                f'<span class="tcv-date-col">{escape(level)}{f" · {escape(notes)}" if notes else ""}</span>'
                f"</div>"
            )

        if block.element_type == "skill_group":
            category = c.label or str(f.get("category") or "Skills")
            skills = ", ".join(c.items) if c.items else (c.text or "")
            if template_id == "classic":
                return (
                    f'<div class="tcv-block tcv-skill-entry tcv-tabular-row"{style_attr}>'
                    f'<div class="tcv-tabular-left" data-tcv-edit-field="label">{escape(category)}</div>'
                    f"<div>{escape(skills)}</div>"
                    f"</div>"
                )
            return (
                f'<div class="tcv-block tcv-skill-entry"{style_attr}>'
                f'<span class="tcv-block-title" data-tcv-edit-field="label">{escape(category)}: </span>'
                f"<span>{escape(skills)}</span>"
                f"</div>"
            )

        if block.element_type == "achievement_item":
            title = str(f.get("title") or c.label or "")
            issuer = str(f.get("issuer") or "")
            date_str = str(f.get("date") or "")
            desc = c.text or str(f.get("description") or "")
            return self._render_dated_entry(
                template_id=template_id,
                style_attr=style_attr,
                date_str=date_str,
                title=title,
                title_field="fields.title",
                subtitle=issuer,
                body_html=(
                    f'<p class="tcv-block-text" data-tcv-edit-field="text">{escape(desc)}</p>'
                    if desc
                    else ""
                ),
            )

        if block.element_type == "key_value":
            label = c.label or ""
            val = c.text or ", ".join(c.items)
            if template_id == "classic":
                return (
                    f'<div class="tcv-block tcv-tabular-row"{style_attr}>'
                    f'<div class="tcv-tabular-left" data-tcv-edit-field="label">{escape(label)}</div>'
                    f'<div data-tcv-edit-field="text">{escape(val)}</div>'
                    f"</div>"
                )
            return (
                f'<div class="tcv-block"{style_attr}>'
                f'<span class="tcv-block-title" data-tcv-edit-field="label">{escape(label)}: </span>'
                f'<span data-tcv-edit-field="text">{escape(val)}</span>'
                f"</div>"
            )

        return f'<div class="tcv-block"{style_attr}>{escape(c.text or c.label or "")}</div>'

    def _render_dated_entry(
        self,
        *,
        template_id: TemplateId,
        style_attr: str,
        date_str: str,
        title: str,
        subtitle: str,
        body_html: str,
        title_field: str = "",
        entry_class: str = "",
        title_class: str = "",
        subtitle_class: str = "",
        date_class: str = "",
    ) -> str:
        title_attr = f' data-tcv-edit-field="{escape(title_field)}"' if title_field else ""
        entry_cls = f" {entry_class}" if entry_class else ""
        t_cls = f" {title_class}" if title_class else ""
        s_cls = f" {subtitle_class}" if subtitle_class else ""
        d_cls = f" {date_class}" if date_class else ""

        sub_html = (
            f'<p class="tcv-block-subtitle{s_cls}">{escape(subtitle)}</p>'
            if subtitle
            else ""
        )
        if template_id == "classic":
            return (
                f'<div class="tcv-block{entry_cls} tcv-tabular-row"{style_attr}>'
                f'<div class="tcv-tabular-left{d_cls}">{escape(date_str)}</div>'
                f"<div>"
                f'<p class="tcv-block-title{t_cls}"{title_attr}>{escape(title)}</p>'
                f"{sub_html}"
                f"{body_html}"
                f"</div>"
                f"</div>"
            )

        date_html = (
            f'<span class="tcv-date-col{d_cls}">{escape(date_str)}</span>'
            if date_str
            else ""
        )
        return (
            f'<div class="tcv-block{entry_cls}"{style_attr}>'
            f'<div class="tcv-row-between">'
            f'<p class="tcv-block-title{t_cls}"{title_attr}>{escape(title)}</p>'
            f"{date_html}"
            f"</div>"
            f"{sub_html}"
            f"{body_html}"
            f"</div>"
        )

    def _render_signature_html(
        self,
        *,
        place: str,
        date_str: str,
        signer_name: str,
        data_url: str,
        alignment: str,
        position: str,
    ) -> str:
        place_date = ", ".join([p for p in (place.strip(), date_str.strip()) if p])
        place_html = (
            f'<div class="tcv-signature-place">{escape(place_date)}</div>'
            if place_date
            else ""
        )
        sig_label = signer_name.strip()
        alt_text = sig_label or "Signature"
        img_html = (
            f'<img class="tcv-signature-img" src="{escape(data_url)}" alt="{escape(alt_text)}" />'
            if data_url
            else '<div style="height:8mm;"></div>'
        )
        line_html = (
            f'<div class="tcv-signature-line">{escape(sig_label)}</div>'
            if sig_label
            else '<div class="tcv-signature-line"></div>'
        )
        wrapper_cls = (
            f"tcv-signature tcv-signature--{position} tcv-signature--align-{alignment}"
        )
        sign_cls = f"tcv-signature-sign tcv-signature-sign--align-{alignment}"
        return (
            f'<div class="{wrapper_cls}">'
            f"{place_html}"
            f'<div class="{sign_cls}">'
            f"{img_html}"
            f"{line_html}"
            "</div>"
            "</div>"
        )
