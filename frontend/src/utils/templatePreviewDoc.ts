import type {
  CareerVaultProfile,
  DocumentLayoutConfig,
  ElementStyle,
  IndependentElementSpacing,
  ResumeDocument,
  SemanticElementLayout,
  TemplateConfig,
} from "../api/types";

export function emptySemanticLayout(): SemanticElementLayout {
  return {
    before_mm: null,
    after_mm: null,
    padding_top_mm: null,
    padding_bottom_mm: null,
    font_size_pt: null,
    font_weight: null,
    line_height: null,
    letter_spacing_em: null,
    color: null,
    alignment: null,
    width_mm: null,
    height_mm: null,
  };
}

export function emptyIndependentSpacing(): IndependentElementSpacing {
  return {
    full_name: emptySemanticLayout(),
    contact_info: emptySemanticLayout(),
    profile_summary: emptySemanticLayout(),
    section_headings: emptySemanticLayout(),
    job_titles: emptySemanticLayout(),
    company_names: emptySemanticLayout(),
    employment_dates: emptySemanticLayout(),
    bullet_points: emptySemanticLayout(),
    education_entries: emptySemanticLayout(),
    skills: emptySemanticLayout(),
    projects: emptySemanticLayout(),
    languages: emptySemanticLayout(),
    photograph: emptySemanticLayout(),
    signature: emptySemanticLayout(),
  };
}

export function emptyDocumentLayoutConfig(): DocumentLayoutConfig {
  return {
    global_settings: {
      header_spacing_mm: null,
      footer_spacing_mm: null,
      content_width_mm: null,
      font_family: null,
      font_size_pt: null,
      heading_scale: null,
      line_height: null,
      paragraph_spacing_mm: null,
      section_spacing_mm: null,
      column_gap_mm: null,
      text_color: null,
      muted_color: null,
      accent_color: null,
    },
    elements: emptyIndependentSpacing(),
  };
}

export function defaultElementStyle(): ElementStyle {
  return {
    typography: {
      font_family: "Inter",
      font_size_pt: 10.5,
      font_weight: 400,
      font_style: "normal",
      line_height: 1.4,
      letter_spacing_em: 0,
      color: "#0f172a",
    },
    alignment: "left",
    margin: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
    padding: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
    width: { mode: "full", value: null, min_width_mm: null, max_width_mm: null },
    height: { mode: "auto", value_mm: null, min_height_mm: null, max_height_mm: null },
    border: {
      width_pt: 0,
      style: "none",
      color: null,
      top: true,
      right: true,
      bottom: true,
      left: true,
      radius_mm: 0,
    },
    before_spacing_mm: null,
    after_spacing_mm: null,
    background_color: null,
    border_color: null,
  };
}

/**
 * Build a structural ResumeDocument for template previewing.
 * Uses verified Career Vault records when present, or explicit structural placeholders
 * (never invented personal history) when Career Vault is empty.
 */
export function buildTemplatePreviewDocument(
  templateConfig: TemplateConfig,
  vault: CareerVaultProfile | null
): ResumeDocument {
  const now = new Date().toISOString();
  const hasPersonal = Boolean(vault?.personal_info);
  const fullName = vault?.personal_info
    ? `${vault.personal_info.first_name} ${vault.personal_info.last_name}`.trim()
    : "[Full Name]";
  const role = vault?.personal_info?.professional_title || "[Target Role / Position]";
  const email = vault?.personal_info?.email || "[email@example.de]";
  const city = vault?.personal_info?.city || "[City, Country]";

  const summaryText =
    vault?.professional_summary?.summary ||
    "[Professional summary paragraph — populate Career Vault to preview your own verified text.]";

  const expBlocks =
    vault && vault.employment_history.length > 0
      ? vault.employment_history.slice(0, 3).map((emp, idx) => ({
          id: `tpl-prev-emp-${idx}`,
          element_type: "experience_item",
          parent_section_id: "tpl-prev-sec-exp",
          order: idx,
          visible: true,
          content: {
            text: null,
            label: emp.position,
            items: [...emp.responsibilities, ...emp.achievements].slice(0, 3),
            fields: {
              employer: emp.employer,
              position: emp.position,
              location: emp.location,
              start_date: emp.start_date,
              end_date: emp.end_date,
              is_current: emp.is_current,
              technologies: emp.technologies,
            },
          },
          source_ref: null,
          asset_ref: null,
          style: defaultElementStyle(),
          page_break: {
            break_before: false,
            break_after: false,
            keep_with_next: false,
            avoid_split: true,
          },
        }))
      : [
          {
            id: "tpl-prev-emp-0",
            element_type: "experience_item",
            parent_section_id: "tpl-prev-sec-exp",
            order: 0,
            visible: true,
            content: {
              text: "[Role responsibilities and verified impact appear here.]",
              label: "[Position Title]",
              items: ["[Achievement or key responsibility #1]", "[Achievement #2]"],
              fields: {
                employer: "[Employer Name]",
                position: "[Position Title]",
                location: "[Location]",
                start_date: "YYYY-MM",
                end_date: null,
                is_current: true,
                technologies: ["[Tech A]", "[Tech B]"],
              },
            },
            source_ref: null,
            asset_ref: null,
            style: defaultElementStyle(),
            page_break: {
              break_before: false,
              break_after: false,
              keep_with_next: false,
              avoid_split: true,
            },
          },
        ];

  const eduBlocks =
    vault && vault.education.length > 0
      ? vault.education.slice(0, 2).map((edu, idx) => ({
          id: `tpl-prev-edu-${idx}`,
          element_type: "education_item",
          parent_section_id: "tpl-prev-sec-edu",
          order: idx,
          visible: true,
          content: {
            text: null,
            label: edu.degree,
            items: edu.coursework,
            fields: {
              institution: edu.institution,
              degree: edu.degree,
              field_of_study: edu.field_of_study,
              start_date: edu.start_date,
              end_date: edu.end_date,
              is_current: edu.is_current,
              grade: edu.grade,
            },
          },
          source_ref: null,
          asset_ref: null,
          style: defaultElementStyle(),
          page_break: {
            break_before: false,
            break_after: false,
            keep_with_next: false,
            avoid_split: true,
          },
        }))
      : [
          {
            id: "tpl-prev-edu-0",
            element_type: "education_item",
            parent_section_id: "tpl-prev-sec-edu",
            order: 0,
            visible: true,
            content: {
              text: null,
              label: "[Degree]",
              items: [],
              fields: {
                institution: "[University / Institution]",
                degree: "[Degree]",
                field_of_study: "[Field of Study]",
                start_date: "YYYY-MM",
                end_date: "YYYY-MM",
                is_current: false,
                grade: "",
              },
            },
            source_ref: null,
            asset_ref: null,
            style: defaultElementStyle(),
            page_break: {
              break_before: false,
              break_after: false,
              keep_with_next: false,
              avoid_split: true,
            },
          },
        ];

  const langBlocks =
    vault && vault.languages.length > 0
      ? vault.languages.map((lang, idx) => ({
          id: `tpl-prev-lang-${idx}`,
          element_type: "language_item",
          parent_section_id: "tpl-prev-sec-lang",
          order: idx,
          visible: true,
          content: {
            text: lang.proficiency_level,
            label: lang.language,
            items: [],
            fields: {
              language: lang.language,
              proficiency_level: lang.proficiency_level,
              notes: lang.notes,
            },
          },
          source_ref: null,
          asset_ref: null,
          style: defaultElementStyle(),
          page_break: {
            break_before: false,
            break_after: false,
            keep_with_next: false,
            avoid_split: true,
          },
        }))
      : [
          {
            id: "tpl-prev-lang-0",
            element_type: "language_item",
            parent_section_id: "tpl-prev-sec-lang",
            order: 0,
            visible: true,
            content: {
              text: "C1",
              label: "[Language]",
              items: [],
              fields: { language: "[Language]", proficiency_level: "C1" },
            },
            source_ref: null,
            asset_ref: null,
            style: defaultElementStyle(),
            page_break: {
              break_before: false,
              break_after: false,
              keep_with_next: false,
              avoid_split: true,
            },
          },
        ];

  return {
    resume_id: `preview-${templateConfig.template_id}`,
    schema_version: "1.2.0",
    document_version: 1,
    template: templateConfig.template_id,
    language: "de-DE",
    metadata: {
      title: hasPersonal ? fullName : "Template Preview",
      target_role: role,
      target_company: "",
      status: "draft",
      notes: "",
      tags: [],
      created_at: now,
      updated_at: now,
    },
    page_config: {
      dimensions: {
        format: "A4",
        width_mm: 210,
        height_mm: 297,
        orientation: "portrait",
      },
      margins: templateConfig.default_margins,
      page_breaks: {
        allow_orphan_headings: false,
        avoid_split_blocks: true,
        max_pages: null,
      },
    },
    template_options: {
      ...templateConfig.layout,
      font_family: null,
      base_font_size_pt: null,
      line_height: null,
      section_gap_mm: null,
      block_gap_mm: null,
      accent_color: null,
      text_color: null,
    },
    layout_config: {
      ...emptyDocumentLayoutConfig(),
      elements: templateConfig.element_spacing,
    },
    sections: [
      {
        id: "tpl-prev-sec-header",
        section_type: "header",
        title: "Kopfdaten",
        order: 0,
        visible: true,
        source_ref: null,
        spacing: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
        page_break: { break_before: false, break_after: false, keep_together: true },
        blocks: [
          {
            id: "tpl-prev-blk-header",
            element_type: "heading",
            parent_section_id: "tpl-prev-sec-header",
            order: 0,
            visible: true,
            content: {
              text: fullName,
              label: role,
              items: [],
              fields: {
                email,
                phone: vault?.personal_info?.phone || "[Phone]",
                location: city,
              },
            },
            source_ref: null,
            asset_ref: null,
            style: defaultElementStyle(),
            page_break: {
              break_before: false,
              break_after: false,
              keep_with_next: false,
              avoid_split: true,
            },
          },
        ],
      },
      {
        id: "tpl-prev-sec-summary",
        section_type: "summary",
        title: "Kurzprofil",
        order: 1,
        visible: true,
        source_ref: null,
        spacing: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
        page_break: { break_before: false, break_after: false, keep_together: true },
        blocks: [
          {
            id: "tpl-prev-blk-summary",
            element_type: "paragraph",
            parent_section_id: "tpl-prev-sec-summary",
            order: 0,
            visible: true,
            content: { text: summaryText, label: null, items: [], fields: {} },
            source_ref: null,
            asset_ref: null,
            style: defaultElementStyle(),
            page_break: {
              break_before: false,
              break_after: false,
              keep_with_next: false,
              avoid_split: true,
            },
          },
        ],
      },
      {
        id: "tpl-prev-sec-exp",
        section_type: "experience",
        title: "Berufserfahrung",
        order: 2,
        visible: true,
        source_ref: null,
        spacing: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
        page_break: { break_before: false, break_after: false, keep_together: false },
        blocks: expBlocks,
      },
      {
        id: "tpl-prev-sec-edu",
        section_type: "education",
        title: "Ausbildung & Studium",
        order: 3,
        visible: true,
        source_ref: null,
        spacing: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
        page_break: { break_before: false, break_after: false, keep_together: false },
        blocks: eduBlocks,
      },
      {
        id: "tpl-prev-sec-lang",
        section_type: "languages",
        title: "Sprachkenntnisse",
        order: 4,
        visible: true,
        source_ref: null,
        spacing: { top_mm: 0, right_mm: 0, bottom_mm: 0, left_mm: 0 },
        page_break: { break_before: false, break_after: false, keep_together: true },
        blocks: langBlocks,
      },
    ],
    section_order: [
      "tpl-prev-sec-header",
      "tpl-prev-sec-summary",
      "tpl-prev-sec-exp",
      "tpl-prev-sec-edu",
      "tpl-prev-sec-lang",
    ],
  };
}
