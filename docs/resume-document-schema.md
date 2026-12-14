# TailorCV Structured Resume Document Schema (`v1.4.0`)

TailorCV stores every resume as a **structured, versioned JSON document** rather than plain text or rendered HTML. Rendered PDF and DOCX outputs are downstream projections of this authoritative JSON model.

## Core Design Principles

1. **Authoritative Structured JSON**: Stored in SQLite (`resume_documents.document_json`) and validated via Pydantic (`app.schemas.resume_document.ResumeDocument`) with `extra="forbid"`.
2. **Stable Identifiers**: Every resume (`resume_id`), section (`section.id`), and content block (`element.id`) carries a persistent UUID. Updates preserve IDs; `duplicate_resume` issues fresh UUIDs while remapping `parent_section_id` consistently.
3. **Traceability to Career Vault**: Sections and elements carry an optional `source_ref` (`vault_section`, `vault_entry_id`, `synced_fields`, `last_synced_at`) so future tailoring and AI assistants never confuse verified Career Vault facts with resume-specific edits.
4. **Deterministic Ordering**: `sections` and `section.blocks` maintain canonical 0-based `order` indices synchronized with array position. `section_order` is exposed as a computed array of section IDs.
5. **Versioned Migrations**: Older payloads (`0.9.0`, `1.0.0`, `1.1.0`, `1.2.0`, `1.3.0`) are deterministically upgraded to `1.4.0` via `app.services.resume_migrations.migrate_resume_dict`.

---

## Document Root Structure

| Field | Type | Description |
| --- | --- | --- |
| `resume_id` | `string` (UUID) | Unique identifier of the resume document |
| `schema_version` | `string` | Schema version (`"1.4.0"`) |
| `document_version` | `integer >= 1` | Monotonically incremented revision counter |
| `template` | `string` | Selected template identifier (`"classic"`, `"modern"`, `"minimal"`, `"professional"`) |
| `language` | `string` | ISO locale code (e.g. `"de-DE"`, `"en-GB"`) |
| `metadata` | `DocumentMetadata` | `title`, `target_role`, `target_company`, `status`, `notes`, `tags`, `created_at`, `updated_at` |
| `page_config` | `PageConfiguration` | `dimensions` (`A4` / `Letter` / `Custom`), `margins` (mm), `page_breaks` |
| `template_options` | `ResumeTemplateOptions` | Photograph (`photo_asset_id`, `photo_crop`, alignment, radius), signature (`signature_asset_id`, alignment, position, spacing), and page-number options |
| `layout_config` | `DocumentLayoutConfig` | `global_settings` and 14 independent semantic `elements` spacing/typography rules |
| `sections` | `ResumeSection[]` | Ordered list of resume sections |
| `section_order` | `string[]` (computed) | Ordered list of `section.id` values |

---

## Section & Element Hierarchy

### `ResumeSection`
- `id`: Stable UUID
- `section_type`: `header | summary | experience | education | technical_skills | soft_skills | projects | certifications | languages | achievements | additional | custom`
- `title`: Display heading
- `order`: 0-based section index
- `visible`: Boolean visibility toggle
- `source_ref`: Optional `SourceProfileRef`
- `spacing`: `BoxSpacing` (`top_mm`, `right_mm`, `bottom_mm`, `left_mm`)
- `page_break`: `SectionPageBreak` (`break_before`, `break_after`, `keep_together`)
- `blocks`: Ordered `ResumeElement[]`

### `ResumeElement` (Content Block)
- `id`: Stable UUID
- `element_type`: `heading | paragraph | bullet_list | experience_item | education_item | skill_group | project_item | certification_item | language_item | achievement_item | key_value | image | divider | spacer`
- `parent_section_id`: Must equal the containing `section.id`
- `order`: 0-based position within `section.blocks`
- `visible`: Boolean visibility toggle
- `content`: `{ text, label, items[], fields{} }`
- `source_ref`: Optional Career Vault reference (`vault_section`, `vault_entry_id`, `synced_fields`, `last_synced_at`)
- `asset_ref`: Optional Asset Library reference (`asset_id`, `asset_type`, `alt_text`, `caption`)
- `style`:
  - `typography`: `font_family`, `font_size_pt`, `font_weight`, `font_style`, `line_height`, `letter_spacing_em`, `color` (hex)
  - `alignment`: `left | center | right | justify`
  - `margin`: `BoxSpacing` (mm)
  - `padding`: `BoxSpacing` (mm)
  - `width`: `{ mode: "auto" | "full" | "percent" | "mm", value, min_width_mm, max_width_mm }`
  - `height`: `{ mode: "auto" | "mm", value_mm, min_height_mm, max_height_mm }`
  - `border`: `{ width_pt, style: "none" | "solid" | "dashed", color, top, right, bottom, left, radius_mm }`
  - `before_spacing_mm`, `after_spacing_mm`: Optional explicit vertical spacing in mm
  - `background_color`, `border_color`: Optional hex colors
- `page_break`: `ElementPageBreak` (`break_before`, `break_after`, `keep_with_next`, `avoid_split`)

### `DocumentLayoutConfig` (`layout_config`)
- `global_settings`: `header_spacing_mm`, `footer_spacing_mm`, `content_width_mm`, `font_family`, `font_size_pt`, `heading_scale`, `line_height`, `paragraph_spacing_mm`, `section_spacing_mm`, `column_gap_mm`, `text_color`, `muted_color`, `accent_color` (all nullable; `null` inherits from the active template config).
- `elements` (`IndependentElementSpacing`): Independent `SemanticElementLayout` rules (`before_mm`, `after_mm`, `padding_top_mm`, `padding_bottom_mm`, `font_size_pt`, `font_weight`, `line_height`, `letter_spacing_em`, `color`, `alignment`, `width_mm`, `height_mm`) for:
  - `full_name`, `contact_info`, `profile_summary`, `section_headings`, `job_titles`, `company_names`, `employment_dates`, `bullet_points`, `education_entries`, `skills`, `projects`, `languages`, `photograph`, `signature`.

---

## Claude MCP Integration Guide

TailorCV's MCP server (`backend/mcp_server`) interacts strictly through the authenticated FastAPI API backed by `ResumeDocumentService`, `CareerVaultService`, and `ApplicationProjectService`:

1. **Inspecting the schema**: Call `get_resume_schema` (or `GET /api/resumes/schema`) to retrieve the authoritative Pydantic JSON Schema (`v1.4.0`).
2. **Reading a document**: Call `get_resume` (or `tailorcv://resumes/{resume_id}`) to receive a validated, migrated `ResumeDocument` with all `section.id` and `element.id` handles.
3. **Modifying elements deterministically**:
   - Target blocks by `(resume_id, section_id, element_id)` via granular `document_editor` / `layouts` tools while passing `expected_document_version` for optimistic concurrency.
   - Never mutate raw HTML or strip existing stable IDs and `source_ref` provenance.
   - Use `reorder_resume_sections` with the full array of section IDs to adjust layout order.
4. **Duplicating before tailoring**: Call `duplicate_resume` (or `duplicate_resume_block`) to branch a tailored application copy while keeping the source resume untouched.

---

## Sample Documents

- [sample-resume-de.json](examples/sample-resume-de.json) — German `de-DE` A4 Lebenslauf with `Bewerbungsfoto` `asset_ref` and Career Vault `source_ref` links.
- [sample-resume-en.json](examples/sample-resume-en.json) — English `en-GB` European CV (`v1.1.0`).
- [legacy-resume-v0.9.json](examples/legacy-resume-v0.9.json) — Legacy `0.9.0` JSON fixture used to test automatic schema migration (`0.9.0 -> 1.0.0 -> 1.1.0`).
