export interface DatabaseStatus {
  connected: boolean;
  engine: string;
  file: string;
  revision: string | null;
  head_revision: string | null;
}

export interface HealthResponse {
  status: string;
  app_name: string;
  version: string;
  environment: string;
  directories_ready: boolean;
  database: DatabaseStatus;
  timestamp: string;
}

export interface SystemCapabilities {
  mcp_enabled: boolean;
  document_rendering_enabled: boolean;
  offline_ready: boolean;
}

export interface SystemInfoResponse {
  app_name: string;
  version: string;
  tagline: string;
  environment: string;
  os_name: string;
  python_version: string;
  data_directories: Record<string, string>;
  database: DatabaseStatus;
  capabilities: SystemCapabilities;
}

export interface DocumentSummary {
  id: string;
  title: string;
  doc_type: string;
  locale: string;
  status: string;
  created_at: string;
  updated_at: string;
}

export interface RecentDocumentsResponse {
  items: DocumentSummary[];
  total: number;
}

export interface DesktopRuntimeInfo {
  is_tauri: boolean;
  os: string;
  arch: string;
  app_data_dir: string | null;
  api_base_url: string;
  backend_status: string;
  backend_pid: number | null;
  restart_count: number;
  last_error: string | null;
  ipc_token?: string | null;
}

export interface ChangeEventPayload {
  seq: number;
  topic:
    | "career_vault"
    | "application_project"
    | "resume"
    | "cover_letter"
    | "template"
    | "asset"
    | "settings";
  action: string;
  record_id: string;
  version: number | null;
  origin: "ui" | "mcp" | "api";
  timestamp: string;
}

export interface DocumentConflictErrorData {
  detail?: string;
  resume_id?: string;
  expected_version?: number;
  current_version?: number;
}

// ------------------------------------------------------------------
// Career Vault Types
// ------------------------------------------------------------------

export type EmploymentType =
  | "full_time"
  | "part_time"
  | "contract"
  | "freelance"
  | "internship"
  | "working_student"
  | "apprenticeship"
  | "other";

export type SkillProficiency = "beginner" | "intermediate" | "advanced" | "expert";
export type LanguageProficiency = "A1" | "A2" | "B1" | "B2" | "C1" | "C2" | "Native";

export interface PersonalInfoPayload {
  first_name: string;
  last_name: string;
  professional_title: string;
  email: string;
  phone: string;
  street_address: string;
  postal_code: string;
  city: string;
  country: string;
  date_of_birth: string;
  nationality: string;
  linkedin_url: string;
  github_url: string;
  portfolio_url: string;
}

export interface PersonalInfo extends PersonalInfoPayload {
  id: string;
  created_at: string;
  updated_at: string;
}

export interface ProfessionalSummaryPayload {
  headline: string;
  summary: string;
  years_of_experience: number | null;
  core_strengths: string[];
}

export interface ProfessionalSummary extends ProfessionalSummaryPayload {
  id: string;
  created_at: string;
  updated_at: string;
}

export interface EmploymentPayload {
  employer: string;
  position: string;
  location: string;
  employment_type: EmploymentType;
  start_date: string;
  end_date: string | null;
  is_current: boolean;
  responsibilities: string[];
  achievements: string[];
  technologies: string[];
}

export interface EmploymentEntry extends EmploymentPayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface EducationPayload {
  institution: string;
  degree: string;
  field_of_study: string;
  start_date: string;
  end_date: string | null;
  is_current: boolean;
  grade: string;
  coursework: string[];
}

export interface EducationEntry extends EducationPayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface TechnicalSkillPayload {
  name: string;
  category: string;
  proficiency: SkillProficiency;
  years_experience: number | null;
}

export interface TechnicalSkillEntry extends TechnicalSkillPayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface SoftSkillPayload {
  name: string;
  description: string;
}

export interface SoftSkillEntry extends SoftSkillPayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface ProjectPayload {
  name: string;
  description: string;
  technologies: string[];
  role: string;
  achievements: string[];
  url: string;
  start_date: string | null;
  end_date: string | null;
}

export interface ProjectEntry extends ProjectPayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface CertificationPayload {
  name: string;
  issuer: string;
  issue_date: string | null;
  expiry_date: string | null;
  credential_id: string;
  credential_url: string;
}

export interface CertificationEntry extends CertificationPayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface LanguagePayload {
  language: string;
  proficiency_level: LanguageProficiency;
  notes: string;
}

export interface LanguageEntry extends LanguagePayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface AchievementPayload {
  title: string;
  issuer: string;
  date: string | null;
  description: string;
}

export interface AchievementEntry extends AchievementPayload {
  id: string;
  display_order: number;
  created_at: string;
  updated_at: string;
}

export interface AdditionalInfoPayload {
  notice_period: string;
  work_authorization: string;
  relocation_willingness: string;
  driving_license: string;
  volunteering: string;
  interests: string[];
  notes: string;
}

export interface AdditionalInfo extends AdditionalInfoPayload {
  id: string;
  created_at: string;
  updated_at: string;
}

export interface DeleteResponse {
  deleted: boolean;
  id: string;
}

export interface CareerVaultSummary {
  personal_info_present: boolean;
  professional_summary_present: boolean;
  additional_info_present: boolean;
  counts: Record<string, number>;
  populated_sections: number;
  total_sections: number;
}

export interface CareerVaultProfile {
  personal_info: PersonalInfo | null;
  professional_summary: ProfessionalSummary | null;
  employment_history: EmploymentEntry[];
  education: EducationEntry[];
  technical_skills: TechnicalSkillEntry[];
  soft_skills: SoftSkillEntry[];
  projects: ProjectEntry[];
  certifications: CertificationEntry[];
  languages: LanguageEntry[];
  achievements: AchievementEntry[];
  additional_info: AdditionalInfo | null;
  summary: CareerVaultSummary;
}

// ------------------------------------------------------------------
// Templates, Resume Document & Live Preview Types (Stage 3 & Stage 4)
// ------------------------------------------------------------------

export type BuiltinTemplateId = "classic" | "modern" | "minimal" | "professional";
export type TemplateId = string;

export interface PageMargins {
  top_mm: number;
  right_mm: number;
  bottom_mm: number;
  left_mm: number;
}

export interface PageDimensions {
  format: "A4" | "Letter" | "Custom";
  width_mm: number;
  height_mm: number;
  orientation: "portrait" | "landscape";
}

export interface DocumentPageBreakSettings {
  allow_orphan_headings: boolean;
  avoid_split_blocks: boolean;
  max_pages: number | null;
}

export interface PageConfiguration {
  dimensions: PageDimensions;
  margins: PageMargins;
  page_breaks: DocumentPageBreakSettings;
}

export interface TemplateTypographyConfig {
  font_family: string;
  base_font_size_pt: number;
  heading_scale: number;
  line_height: number;
  text_color: string;
  muted_color: string;
  accent_color: string;
}

export interface TemplateSpacingConfig {
  section_gap_mm: number;
  block_gap_mm: number;
  header_gap_mm: number;
  footer_spacing_mm: number;
  paragraph_spacing_mm: number;
  column_gap_mm: number;
  content_width_mm: number | null;
}

export interface SemanticElementLayout {
  before_mm: number | null;
  after_mm: number | null;
  padding_top_mm: number | null;
  padding_bottom_mm: number | null;
  font_size_pt: number | null;
  font_weight: number | null;
  line_height: number | null;
  letter_spacing_em: number | null;
  color: string | null;
  alignment: TextAlignment | null;
  width_mm: number | null;
  height_mm: number | null;
}

export type SemanticElementKey =
  | "full_name"
  | "contact_info"
  | "profile_summary"
  | "section_headings"
  | "job_titles"
  | "company_names"
  | "employment_dates"
  | "bullet_points"
  | "education_entries"
  | "skills"
  | "projects"
  | "languages"
  | "photograph"
  | "signature";

export type IndependentElementSpacing = Record<
  SemanticElementKey,
  SemanticElementLayout
>;

export interface GlobalLayoutSettings {
  header_spacing_mm: number | null;
  footer_spacing_mm: number | null;
  content_width_mm: number | null;
  font_family: string | null;
  font_size_pt: number | null;
  heading_scale: number | null;
  line_height: number | null;
  paragraph_spacing_mm: number | null;
  section_spacing_mm: number | null;
  column_gap_mm: number | null;
  text_color: string | null;
  muted_color: string | null;
  accent_color: string | null;
}

export interface DocumentLayoutConfig {
  global_settings: GlobalLayoutSettings;
  elements: IndependentElementSpacing;
}

export interface PhotoCropConfig {
  zoom: number;
  offset_x_pct: number;
  offset_y_pct: number;
}

export interface TemplateLayoutOptions {
  photo_enabled: boolean;
  photo_asset_id: string | null;
  photo_position: "top-right" | "top-left";
  photo_alignment: "start" | "center" | "end";
  photo_width_mm: number;
  photo_height_mm: number;
  photo_border_radius_mm: number;
  photo_crop: PhotoCropConfig;
  photo_data_url: string;
  signature_enabled: boolean;
  signature_asset_id: string | null;
  signature_place: string;
  signature_date: string;
  signature_name: string;
  signature_data_url: string;
  signature_width_mm: number;
  signature_height_mm: number;
  signature_alignment: "left" | "center" | "right";
  signature_position: "bottom-right" | "bottom-left" | "inline";
  signature_spacing_before_mm: number;
  signature_spacing_after_mm: number;
  show_page_numbers: boolean;
}

export interface TemplateConfig {
  template_id: TemplateId;
  base_template_id?: BuiltinTemplateId;
  name: string;
  description: string;
  ats_notes: string;
  is_custom?: boolean;
  is_customized: boolean;
  default_margins: PageMargins;
  typography: TemplateTypographyConfig;
  spacing: TemplateSpacingConfig;
  layout: TemplateLayoutOptions;
  element_spacing: IndependentElementSpacing;
  updated_at: string | null;
}

export interface TemplateCustomizationUpdate {
  name?: string;
  description?: string;
  default_margins?: PageMargins;
  typography?: TemplateTypographyConfig;
  spacing?: TemplateSpacingConfig;
  layout?: TemplateLayoutOptions;
  element_spacing?: IndependentElementSpacing;
}

export interface TemplateDuplicatePayload {
  name: string;
  template_id?: string | null;
  description?: string | null;
}

export interface ResumeTemplateOptions extends TemplateLayoutOptions {
  font_family: string | null;
  base_font_size_pt: number | null;
  line_height: number | null;
  section_gap_mm: number | null;
  block_gap_mm: number | null;
  accent_color: string | null;
  text_color: string | null;
}

export interface BoxSpacing {
  top_mm: number;
  right_mm: number;
  bottom_mm: number;
  left_mm: number;
}

export type TextAlignment = "left" | "center" | "right" | "justify";

export interface TypographyStyle {
  font_family: string;
  font_size_pt: number;
  font_weight: number;
  font_style: "normal" | "italic";
  line_height: number;
  letter_spacing_em: number;
  color: string;
}

export interface WidthConstraint {
  mode: "auto" | "full" | "percent" | "mm";
  value: number | null;
  min_width_mm: number | null;
  max_width_mm: number | null;
}

export interface HeightConstraint {
  mode: "auto" | "mm";
  value_mm: number | null;
  min_height_mm: number | null;
  max_height_mm: number | null;
}

export interface ElementBorder {
  width_pt: number;
  style: "none" | "solid" | "dashed";
  color: string | null;
  top: boolean;
  right: boolean;
  bottom: boolean;
  left: boolean;
  radius_mm: number;
}

export interface ElementStyle {
  typography: TypographyStyle;
  alignment: TextAlignment;
  margin: BoxSpacing;
  padding: BoxSpacing;
  width: WidthConstraint;
  height: HeightConstraint;
  border: ElementBorder;
  before_spacing_mm: number | null;
  after_spacing_mm: number | null;
  background_color: string | null;
  border_color: string | null;
}

export interface ResumeElement {
  id: string;
  element_type: string;
  parent_section_id: string;
  order: number;
  visible: boolean;
  content: {
    text: string | null;
    label: string | null;
    items: string[];
    fields: Record<string, unknown>;
  };
  source_ref: {
    vault_section: string;
    vault_entry_id: string | null;
    synced_fields: string[];
    last_synced_at: string | null;
  } | null;
  asset_ref: {
    asset_id: string;
    asset_type: string;
    alt_text: string;
    caption: string;
  } | null;
  style: ElementStyle;
  page_break: {
    break_before: boolean;
    break_after: boolean;
    keep_with_next: boolean;
    avoid_split: boolean;
  };
}

export interface ResumeSection {
  id: string;
  section_type: string;
  title: string;
  order: number;
  visible: boolean;
  source_ref: Record<string, unknown> | null;
  spacing: BoxSpacing;
  page_break: {
    break_before: boolean;
    break_after: boolean;
    keep_together: boolean;
  };
  blocks: ResumeElement[];
}

export interface ResumeDocument {
  resume_id: string;
  schema_version: string;
  document_version: number;
  template: string;
  language: string;
  metadata: {
    title: string;
    target_role: string;
    target_company: string;
    status: "draft" | "ready" | "archived";
    notes: string;
    tags: string[];
    created_at: string;
    updated_at: string;
  };
  page_config: PageConfiguration;
  template_options: ResumeTemplateOptions;
  layout_config: DocumentLayoutConfig;
  project_id?: string | null;
  sections: ResumeSection[];
  section_order: string[];
}

export interface ResumeSummaryItem {
  resume_id: string;
  title: string;
  template: string;
  language: string;
  status: "draft" | "ready" | "archived";
  schema_version: string;
  document_version: number;
  section_count: number;
  project_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface RenderedPreviewUnit {
  unit_id: string;
  section_id: string;
  section_type: string;
  kind: "section_header" | "block" | "signature";
  break_before: boolean;
  break_after: boolean;
  keep_with_next: boolean;
  keep_together: boolean;
  html: string;
}

export interface RenderedResumePreview {
  resume_id: string;
  template_id: TemplateId;
  language: string;
  width_mm: number;
  height_mm: number;
  content_width_mm: number | null;
  footer_spacing_mm: number;
  margins: PageMargins;
  show_page_numbers: boolean;
  allow_orphan_headings: boolean;
  avoid_split_blocks: boolean;
  css: string;
  header_html: string;
  units: RenderedPreviewUnit[];
  full_html: string;
}

export type AssetCategory =
  | "profile_photo"
  | "signature"
  | "certificate"
  | "other_document"
  | "additional_image";

export interface AssetReferenceInfo {
  source_type: "resume" | "template_config" | "cover_letter";
  source_id: string;
  title: string;
  usage: string;
}

export interface AssetRead {
  id: string;
  name: string;
  original_filename: string;
  category: AssetCategory;
  mime_type: string;
  file_size: number;
  description: string;
  width_px: number | null;
  height_px: number | null;
  file_url: string;
  is_image: boolean;
  reference_count: number;
  references: AssetReferenceInfo[];
  created_at: string;
  updated_at: string;
}

export interface AssetListResponse {
  items: AssetRead[];
  total: number;
}

export interface AssetUpdateRequest {
  name?: string;
  category?: AssetCategory;
  description?: string;
}

export interface AssetReferencesResponse {
  asset_id: string;
  in_use: boolean;
  reference_count: number;
  references: AssetReferenceInfo[];
}

export interface AssetDeleteConflict {
  detail: string;
  asset_id: string;
  references: AssetReferenceInfo[];
}

export type ExportFormat = "pdf" | "docx";

export interface ExportHistoryItem {
  id: string;
  document_id: string;
  document_type: "resume" | "cover_letter";
  document_title: string;
  format: ExportFormat;
  template_id: string;
  document_version: number;
  filename: string;
  file_size: number;
  download_url: string;
  saved_path?: string;
  folder_path?: string;
  project_id?: string | null;
  created_at: string;
}

export interface DownloadExportResult {
  filename: string;
  size: number;
  exportId: string | null;
  savedPath: string | null;
  folderPath: string | null;
}

export interface ExportLocationRead {
  export_dir: string;
  default_export_dir: string;
  is_default: boolean;
  exists: boolean;
  writable: boolean;
}

export interface OpenExportFolderResponse {
  opened: boolean;
  path: string;
}

export interface ResumeVersionSummary {
  id: string;
  resume_id: string;
  version_number: number;
  save_kind: string;
  label: string;
  origin?: string;
  created_at: string;
}

export interface RestoreVersionResponse {
  restored_from_version: number;
  document: ResumeDocument;
}

export interface CoverLetterFormatting {
  font_family: string;
  font_size_pt: number;
  line_height: number;
  accent_color: string;
  text_color: string;
  margin_top_mm: number;
  margin_right_mm: number;
  margin_bottom_mm: number;
  margin_left_mm: number;
  alignment: "left" | "justify";
}

export interface CoverLetterRead {
  id: string;
  title: string;
  language: string;
  company: string;
  recipient: string;
  position: string;
  date: string;
  subject: string;
  greeting: string;
  introduction: string;
  body: string;
  closing: string;
  signature_name: string;
  signature_place: string;
  signature_asset_id: string | null;
  linked_resume_id: string | null;
  project_id?: string | null;
  formatting?: CoverLetterFormatting;
  sender_name: string;
  sender_email: string;
  sender_phone: string;
  sender_address: string;
  status: "draft" | "ready";
  created_at: string;
  updated_at: string;
}

export interface CoverLetterRenderedPreview {
  id: string;
  language: string;
  full_html: string;
}

export type ApplicationProjectStatus = "active" | "archived";

export interface ApplicationProjectCreate {
  name: string;
  folder_slug?: string | null;
  company?: string;
  role_title?: string;
  job_url?: string;
  job_description?: string;
  notes?: string;
  tags?: string[];
  status?: ApplicationProjectStatus;
}

export type ApplicationProjectUpdate = Partial<ApplicationProjectCreate>;

export interface ApplicationProjectRead {
  id: string;
  name: string;
  folder_slug: string;
  company: string;
  role_title: string;
  job_url: string;
  job_description: string;
  notes: string;
  tags: string[];
  status: ApplicationProjectStatus;
  resume_count: number;
  cover_letter_count: number;
  export_count: number;
  created_at: string;
  updated_at: string;
}

export interface ApplicationProjectDocumentsResponse {
  project: ApplicationProjectRead;
  resumes: ResumeSummaryItem[];
  cover_letters: CoverLetterRead[];
}

export interface ApplicationProjectExportPackageResponse {
  project_id: string;
  project_name: string;
  folder_slug: string;
  session_folder: string;
  exports: ExportHistoryItem[];
}

// ------------------------------------------------------------------
// MCP Status & Diagnostics Types
// ------------------------------------------------------------------

export type DiagnosticCheckStatus = "PASS" | "FAIL" | "WARNING" | "NOT OBSERVABLE";

export interface McpErrorExplanation {
  what_failed: string;
  component: string;
  error_code: string;
  sanitized_message: string;
  likely_cause_hypothesis: string;
  suggested_action: string;
}

export interface McpDomainToolsSummary {
  domain: string;
  label: string;
  tool_count: number;
  tools: string[];
  read_tools: number;
  write_tools: number;
  destructive_tools: number;
  backend_routes_ok: boolean;
}

export interface McpCapabilityMatrix {
  read_access: boolean;
  write_access: boolean;
  career_vault_crud: boolean;
  application_projects_crud: boolean;
  resume_crud: boolean;
  structured_document_editing: boolean;
  layout_editing: boolean;
  template_editing: boolean;
  asset_management: boolean;
  cover_letter_management: boolean;
  version_snapshots_and_restore: boolean;
  pdf_docx_exports: boolean;
  export_settings: boolean;
}

export interface ClaudeDesktopDetection {
  config_detected: boolean;
  config_path: string | null;
  tailorcv_configured: boolean;
  command: string | null;
  args: string[];
  cwd: string | null;
  command_exists: boolean;
  cwd_exists: boolean;
  other_servers_count: number;
  claude_process_running: boolean;
  claude_log_detected: boolean;
  claude_log_path: string | null;
  last_claude_log_activity: string | null;
  connection_status: "not_observable";
  connection_status_label: string;
  connection_note: string;
  issues: McpErrorExplanation[];
}

export interface McpStatusOverview {
  checked_at: string;
  mcp_process_status: "running" | "not_running" | "not_observable";
  mcp_process_pids: number[];
  mcp_server_available: boolean;
  mcp_server_name: string;
  mcp_server_version: string;
  mcp_enabled: boolean;
  read_only: boolean;
  registered_tool_count: number;
  tools_by_domain: McpDomainToolsSummary[];
  capabilities: McpCapabilityMatrix;
  claude_desktop: ClaudeDesktopDetection;
  backend_health: string;
  backend_url: string;
  active_port: number | null;
  runtime_pid: number | null;
  runtime_file_found: boolean;
  runtime_file_valid: boolean;
  runtime_file_path: string;
  ipc_auth_enforced: boolean;
  ipc_token_configured: boolean;
  database_connected: boolean;
  database_revision: string | null;
  database_head_revision: string | null;
  database_up_to_date: boolean;
  schema_version: string;
  last_successful_connection_check: string | null;
  last_error: McpErrorExplanation | null;
}

export interface DiagnosticCheckResult {
  id: string;
  name: string;
  status: DiagnosticCheckStatus;
  duration_ms: number;
  summary: string;
  details: Record<string, unknown>;
  error_explanation: McpErrorExplanation | null;
}

export interface McpDiagnosticsReport {
  checked_at: string;
  overall_status: DiagnosticCheckStatus;
  pass_count: number;
  fail_count: number;
  warning_count: number;
  not_observable_count: number;
  checks: DiagnosticCheckResult[];
  overview: McpStatusOverview;
}

export interface McpHandshakeTestResult {
  tested_at: string;
  success: boolean;
  transport: string;
  command_display: string;
  cwd: string | null;
  duration_ms: number;
  server_name: string | null;
  server_version: string | null;
  tool_count: number;
  resource_count: number;
  resource_template_count: number;
  read_only: boolean | null;
  tools_by_domain: McpDomainToolsSummary[];
  tailorcv_status_response: Record<string, unknown> | null;
  error_explanation: McpErrorExplanation | null;
}

export interface McpLogExcerpt {
  id: "mcp" | "backend" | "claude_mcp";
  title: string;
  path: string | null;
  exists: boolean;
  error_count: number;
  warning_count: number;
  recent_lines: string[];
  error_lines: string[];
}

export interface McpLogsResponse {
  logs_dir: string;
  logs: McpLogExcerpt[];
}

export interface OpenMcpLogResponse {
  opened: boolean;
  path: string;
}

export interface BackupRestoreSummary {
  restored: boolean;
  format_version: string;
  restored_counts: Record<string, number>;
  restored_asset_files: number;
}
