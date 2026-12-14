from __future__ import annotations

from pathlib import Path

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.events import get_request_origin, publish_change_event
from app.db.models import (
    ApplicationProjectRecord,
    DocumentRecord,
    ResumeDocumentRecord,
    ResumeVersionRecord,
)
from app.schemas.exports import (
    ExportHistoryItem,
    RestoreVersionResponse,
    ResumeVersionDetail,
    ResumeVersionSummary,
)
from app.schemas.resume_document import (
    CURRENT_SCHEMA_VERSION,
    AddContentBlockRequest,
    AddSectionRequest,
    BoxSpacing,
    CreateResumeRequest,
    DocumentLayoutConfig,
    DocumentMetadata,
    DuplicateResumeRequest,
    ElementContent,
    ElementPageBreak,
    ElementStyle,
    ElementStylePatch,
    PageConfiguration,
    ResumeDocument,
    ResumeElement,
    ResumeSection,
    ResumeSummaryItem,
    ResumeTemplateOptions,
    SectionPageBreak,
    SourceProfileRef,
    UpdateContentBlockRequest,
    UpdateResumeRequest,
    UpdateSectionRequest,
    new_id,
    utc_now,
)
from app.schemas.templates import RenderedResumePreview
from app.services.assets import AssetLibraryService
from app.services.career_vault import CareerVaultService
from app.services.docx_export import DocxResumeExporter
from app.services.export_manager import ExportManagerService
from app.services.pdf_export import render_html_to_pdf_bytes
from app.services.resume_migrations import migrate_resume_dict
from app.services.resume_renderer import ResumeHtmlRenderer
from app.services.templates import TemplateConfigService


class ResumeNotFoundError(LookupError):
    """Raised when a resume, section, or content block cannot be found."""


class ResumeValidationError(ValueError):
    """Raised when a document mutation fails semantic validation."""


class ResumeVersionConflictError(Exception):
    """Raised when an update's expected document_version is stale."""

    def __init__(
        self, resume_id: str, expected_version: int, current_version: int
    ) -> None:
        self.resume_id = resume_id
        self.expected_version = expected_version
        self.current_version = current_version
        super().__init__(
            f"Document version conflict for resume '{resume_id}': "
            f"expected v{expected_version}, current stored version is v{current_version}."
        )


class ResumeDocumentService:
    """Reusable service for creating, inspecting, and mutating structured JSON resumes.

    All mutations operate on the validated `ResumeDocument` schema, preserve stable IDs,
    increment `document_version`, and persist JSON authoritatively in SQLite.
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    # ------------------------------------------------------------------
    # Internal persistence & index synchronization helpers
    # ------------------------------------------------------------------
    def _serialize_for_storage(self, doc: ResumeDocument) -> dict:
        payload = doc.model_dump(mode="json")
        # Computed field is derived dynamically on read/serialization
        payload.pop("section_order", None)
        return payload

    def _sync_document_index(self, doc: ResumeDocument) -> None:
        index_row = self.db.get(DocumentRecord, doc.resume_id)
        if index_row is None:
            index_row = DocumentRecord(
                id=doc.resume_id,
                title=doc.metadata.title,
                doc_type="resume",
                locale=doc.language,
                status=doc.metadata.status,
                created_at=doc.metadata.created_at,
                updated_at=doc.metadata.updated_at,
            )
            self.db.add(index_row)
        else:
            index_row.title = doc.metadata.title
            index_row.locale = doc.language
            index_row.status = doc.metadata.status
            index_row.updated_at = doc.metadata.updated_at

    def _record_version_snapshot(
        self,
        serialized: dict,
        *,
        resume_id: str,
        version_number: int,
        save_kind: str,
        version_label: str,
    ) -> None:
        label = version_label.strip() or f"v{version_number} ({save_kind})"
        self.db.add(
            ResumeVersionRecord(
                resume_id=resume_id,
                version_number=version_number,
                save_kind=save_kind,
                label=label[:200],
                origin=get_request_origin(),
                document_json=serialized,
            )
        )
        # Keep the latest 60 snapshots per resume cleanly
        existing_ids = list(
            self.db.scalars(
                select(ResumeVersionRecord.id)
                .where(ResumeVersionRecord.resume_id == resume_id)
                .order_by(
                    ResumeVersionRecord.version_number.desc(),
                    ResumeVersionRecord.created_at.desc(),
                )
                .offset(60)
            ).all()
        )
        if existing_ids:
            self.db.execute(
                delete(ResumeVersionRecord).where(ResumeVersionRecord.id.in_(existing_ids))
            )

    def _persist_document(
        self,
        doc: ResumeDocument,
        *,
        record: ResumeDocumentRecord | None = None,
        bump_version: bool = False,
        record_version: bool = True,
        save_kind: str = "edit",
        version_label: str = "",
    ) -> ResumeDocument:
        now = utc_now()
        doc.metadata.updated_at = now
        if bump_version:
            doc.document_version += 1

        # Re-validate invariants before persisting
        validated = ResumeDocument.model_validate(self._serialize_for_storage(doc))
        serialized = self._serialize_for_storage(validated)

        was_new = record is None
        if record is None:
            record = ResumeDocumentRecord(
                id=validated.resume_id,
                title=validated.metadata.title,
                template=validated.template,
                language=validated.language,
                status=validated.metadata.status,
                schema_version=validated.schema_version,
                document_version=validated.document_version,
                document_json=serialized,
                project_id=validated.project_id,
                created_at=validated.metadata.created_at,
                updated_at=validated.metadata.updated_at,
            )
            self.db.add(record)
        else:
            record.title = validated.metadata.title
            record.template = validated.template
            record.language = validated.language
            record.status = validated.metadata.status
            record.schema_version = validated.schema_version
            record.document_version = validated.document_version
            record.document_json = serialized
            record.project_id = validated.project_id
            record.updated_at = validated.metadata.updated_at

        if record_version:
            self._record_version_snapshot(
                serialized,
                resume_id=validated.resume_id,
                version_number=validated.document_version,
                save_kind=save_kind,
                version_label=version_label,
            )

        self._sync_document_index(validated)
        self.db.commit()
        if bump_version or was_new or record_version:
            action = "created" if was_new else (save_kind if save_kind in {"restore"} else "updated")
            publish_change_event(
                "resume",
                action,
                validated.resume_id,
                version=validated.document_version,
            )
        return validated

    def resolve_vault_identity(self) -> tuple[str, str, dict[str, str]]:
        """Return (full_name, professional_title, contact_fields) from Career Vault Personal Info."""
        vault = CareerVaultService(self.db).get_full_profile()
        pi = vault.personal_info
        if pi is None:
            return "", "", {}
        full_name = f"{pi.first_name} {pi.last_name}".strip()
        title = (pi.professional_title or "").strip()
        location = ", ".join([p for p in (pi.city, pi.country) if p])
        fields = {
            k: v
            for k, v in {
                "email": pi.email,
                "phone": pi.phone,
                "location": location,
                "linkedin": pi.linkedin_url,
                "github": pi.github_url,
                "website": pi.portfolio_url,
            }.items()
            if v
        }
        return full_name, title, fields

    def _repair_filename_as_candidate_name(
        self, doc: ResumeDocument
    ) -> tuple[ResumeDocument, bool]:
        """Safely repair existing affected drafts where internal resume title leaked into header text."""
        title_clean = doc.metadata.title.strip()
        if not title_clean:
            return doc, False
        vault_name, _, _ = self.resolve_vault_identity()
        repaired = False
        for section in doc.sections:
            if section.section_type != "header":
                continue
            for block in section.blocks:
                if block.element_type != "heading":
                    continue
                raw_text = (block.content.text or "").strip()
                if not raw_text:
                    continue
                is_leaked_title = (
                    raw_text == title_clean
                    or ("_" in title_clean and raw_text == title_clean.replace("_", " ").strip())
                )
                # Preserve genuine candidate names and manually edited names.
                if is_leaked_title and raw_text != vault_name:
                    block.content.text = vault_name
                    repaired = True
        return doc, repaired

    def _load_record_and_doc(self, resume_id: str) -> tuple[ResumeDocumentRecord, ResumeDocument]:
        record = self.db.get(ResumeDocumentRecord, resume_id)
        if record is None:
            raise ResumeNotFoundError(f"Resume '{resume_id}' not found.")

        migrated_doc, applied_steps, _ = migrate_resume_dict(record.document_json)
        repaired_doc, repaired = self._repair_filename_as_candidate_name(migrated_doc)
        project_synced = False
        if record.project_id != repaired_doc.project_id:
            repaired_doc = repaired_doc.model_copy(update={"project_id": record.project_id})
            project_synced = True
        if applied_steps or repaired or project_synced:
            repaired_doc = self._persist_document(
                repaired_doc,
                record=record,
                bump_version=False,
                record_version=False,
            )
        return record, repaired_doc

    @staticmethod
    def _check_expected_version(
        doc: ResumeDocument, expected_document_version: int | None
    ) -> None:
        if (
            expected_document_version is not None
            and doc.document_version != expected_document_version
        ):
            raise ResumeVersionConflictError(
                resume_id=doc.resume_id,
                expected_version=expected_document_version,
                current_version=doc.document_version,
            )

    def detach_project_silent(self, resume_id: str) -> None:
        record = self.db.get(ResumeDocumentRecord, resume_id)
        if record is None:
            return
        record.project_id = None
        if isinstance(record.document_json, dict) and record.document_json.get("project_id") is not None:
            updated_json = dict(record.document_json)
            updated_json["project_id"] = None
            record.document_json = updated_json

    @staticmethod
    def _find_section(doc: ResumeDocument, section_id: str) -> tuple[int, ResumeSection]:
        for idx, section in enumerate(doc.sections):
            if section.id == section_id:
                return idx, section
        raise ResumeNotFoundError(f"Section '{section_id}' not found in resume '{doc.resume_id}'.")

    @staticmethod
    def _find_block(section: ResumeSection, element_id: str) -> tuple[int, ResumeElement]:
        for idx, block in enumerate(section.blocks):
            if block.id == element_id:
                return idx, block
        raise ResumeNotFoundError(
            f"Content block '{element_id}' not found in section '{section.id}'."
        )

    # ------------------------------------------------------------------
    # Public Document Operations
    # ------------------------------------------------------------------
    def create_resume(self, request: CreateResumeRequest) -> ResumeDocument:
        now = utc_now()
        sections = (
            self._build_sections_from_vault(language=request.language, synced_at=now)
            if request.seed_from_vault
            else []
        )
        doc = ResumeDocument(
            resume_id=new_id(),
            schema_version=CURRENT_SCHEMA_VERSION,
            document_version=1,
            template=request.template,
            language=request.language,
            metadata=DocumentMetadata(
                title=request.title,
                target_role=request.target_role,
                target_company=request.target_company,
                status="draft",
                notes=request.notes,
                tags=request.tags,
                created_at=now,
                updated_at=now,
            ),
            page_config=request.page_config or PageConfiguration(),
            template_options=request.template_options or ResumeTemplateOptions(),
            project_id=request.project_id,
            sections=sections,
        )
        return self._persist_document(
            doc,
            record=None,
            bump_version=False,
            save_kind="create",
            version_label="Initial draft",
        )

    def _build_sections_from_vault(
        self, *, language: str, synced_at
    ) -> list[ResumeSection]:
        """Populate structured resume sections strictly from verified Career Vault data."""
        vault = CareerVaultService(self.db).get_full_profile()
        is_de = language.lower().startswith("de")
        sections: list[ResumeSection] = []

        if vault.personal_info is not None:
            pi = vault.personal_info
            sec_id = new_id()
            location = ", ".join([p for p in (pi.city, pi.country) if p])
            fields = {
                k: v
                for k, v in {
                    "email": pi.email,
                    "phone": pi.phone,
                    "location": location,
                    "linkedin": pi.linkedin_url,
                    "github": pi.github_url,
                    "website": pi.portfolio_url,
                }.items()
                if v
            }
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="header",
                    title="Kopfdaten" if is_de else "Header",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="personal-info",
                        vault_entry_id=pi.id,
                        last_synced_at=synced_at,
                    ),
                    blocks=[
                        ResumeElement(
                            id=new_id(),
                            element_type="heading",
                            parent_section_id=sec_id,
                            order=0,
                            content=ElementContent(
                                text=f"{pi.first_name} {pi.last_name}".strip(),
                                label=pi.professional_title or None,
                                fields=fields,
                            ),
                            source_ref=SourceProfileRef(
                                vault_section="personal-info",
                                vault_entry_id=pi.id,
                                synced_fields=["first_name", "last_name", "professional_title", "email"],
                                last_synced_at=synced_at,
                            ),
                        )
                    ],
                )
            )

        if vault.professional_summary is not None:
            ps = vault.professional_summary
            sec_id = new_id()
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="summary",
                    title="Kurzprofil" if is_de else "Professional Summary",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="professional-summary",
                        vault_entry_id=ps.id,
                        last_synced_at=synced_at,
                    ),
                    blocks=[
                        ResumeElement(
                            id=new_id(),
                            element_type="paragraph",
                            parent_section_id=sec_id,
                            order=0,
                            content=ElementContent(
                                text=ps.summary,
                                label=ps.headline or None,
                            ),
                            source_ref=SourceProfileRef(
                                vault_section="professional-summary",
                                vault_entry_id=ps.id,
                                synced_fields=["summary", "headline"],
                                last_synced_at=synced_at,
                            ),
                        )
                    ],
                )
            )

        if vault.employment_history:
            sec_id = new_id()
            blocks = []
            for idx, emp in enumerate(vault.employment_history):
                blocks.append(
                    ResumeElement(
                        id=new_id(),
                        element_type="experience_item",
                        parent_section_id=sec_id,
                        order=idx,
                        content=ElementContent(
                            label=emp.position,
                            items=[*emp.responsibilities, *emp.achievements],
                            fields={
                                "employer": emp.employer,
                                "position": emp.position,
                                "location": emp.location,
                                "start_date": emp.start_date,
                                "end_date": emp.end_date,
                                "is_current": emp.is_current,
                                "technologies": emp.technologies,
                            },
                        ),
                        source_ref=SourceProfileRef(
                            vault_section="employments",
                            vault_entry_id=emp.id,
                            last_synced_at=synced_at,
                        ),
                    )
                )
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="experience",
                    title="Berufserfahrung" if is_de else "Experience",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="employments", last_synced_at=synced_at
                    ),
                    blocks=blocks,
                )
            )

        if vault.education:
            sec_id = new_id()
            blocks = [
                ResumeElement(
                    id=new_id(),
                    element_type="education_item",
                    parent_section_id=sec_id,
                    order=idx,
                    content=ElementContent(
                        label=edu.degree,
                        items=edu.coursework,
                        fields={
                            "institution": edu.institution,
                            "degree": edu.degree,
                            "field_of_study": edu.field_of_study,
                            "start_date": edu.start_date,
                            "end_date": edu.end_date,
                            "is_current": edu.is_current,
                            "grade": edu.grade,
                            "coursework": edu.coursework,
                        },
                    ),
                    source_ref=SourceProfileRef(
                        vault_section="educations",
                        vault_entry_id=edu.id,
                        last_synced_at=synced_at,
                    ),
                )
                for idx, edu in enumerate(vault.education)
            ]
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="education",
                    title="Ausbildung & Studium" if is_de else "Education",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="educations", last_synced_at=synced_at
                    ),
                    blocks=blocks,
                )
            )

        if vault.technical_skills:
            sec_id = new_id()
            grouped: dict[str, list[str]] = {}
            for skill in vault.technical_skills:
                grouped.setdefault(skill.category, []).append(skill.name)
            blocks = [
                ResumeElement(
                    id=new_id(),
                    element_type="skill_group",
                    parent_section_id=sec_id,
                    order=idx,
                    content=ElementContent(
                        label=category,
                        items=names,
                        fields={"category": category},
                    ),
                    source_ref=SourceProfileRef(
                        vault_section="technical-skills", last_synced_at=synced_at
                    ),
                )
                for idx, (category, names) in enumerate(grouped.items())
            ]
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="technical_skills",
                    title="Technische Kenntnisse" if is_de else "Technical Skills",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="technical-skills", last_synced_at=synced_at
                    ),
                    blocks=blocks,
                )
            )

        if vault.projects:
            sec_id = new_id()
            blocks = [
                ResumeElement(
                    id=new_id(),
                    element_type="project_item",
                    parent_section_id=sec_id,
                    order=idx,
                    content=ElementContent(
                        label=proj.name,
                        text=proj.description,
                        items=proj.achievements,
                        fields={
                            "name": proj.name,
                            "role": proj.role,
                            "url": proj.url,
                            "start_date": proj.start_date,
                            "end_date": proj.end_date,
                            "technologies": proj.technologies,
                        },
                    ),
                    source_ref=SourceProfileRef(
                        vault_section="projects",
                        vault_entry_id=proj.id,
                        last_synced_at=synced_at,
                    ),
                )
                for idx, proj in enumerate(vault.projects)
            ]
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="projects",
                    title="Projekte" if is_de else "Projects",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="projects", last_synced_at=synced_at
                    ),
                    blocks=blocks,
                )
            )

        if vault.certifications:
            sec_id = new_id()
            blocks = [
                ResumeElement(
                    id=new_id(),
                    element_type="certification_item",
                    parent_section_id=sec_id,
                    order=idx,
                    content=ElementContent(
                        label=cert.name,
                        fields={
                            "name": cert.name,
                            "issuer": cert.issuer,
                            "issue_date": cert.issue_date,
                            "credential_id": cert.credential_id,
                        },
                    ),
                    source_ref=SourceProfileRef(
                        vault_section="certifications",
                        vault_entry_id=cert.id,
                        last_synced_at=synced_at,
                    ),
                )
                for idx, cert in enumerate(vault.certifications)
            ]
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="certifications",
                    title="Zertifikate" if is_de else "Certifications",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="certifications", last_synced_at=synced_at
                    ),
                    blocks=blocks,
                )
            )

        if vault.languages:
            sec_id = new_id()
            blocks = [
                ResumeElement(
                    id=new_id(),
                    element_type="language_item",
                    parent_section_id=sec_id,
                    order=idx,
                    content=ElementContent(
                        label=lang.language,
                        text=lang.proficiency_level,
                        fields={
                            "language": lang.language,
                            "proficiency_level": lang.proficiency_level,
                            "notes": lang.notes,
                        },
                    ),
                    source_ref=SourceProfileRef(
                        vault_section="languages",
                        vault_entry_id=lang.id,
                        last_synced_at=synced_at,
                    ),
                )
                for idx, lang in enumerate(vault.languages)
            ]
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="languages",
                    title="Sprachkenntnisse" if is_de else "Languages",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="languages", last_synced_at=synced_at
                    ),
                    blocks=blocks,
                )
            )

        if vault.achievements:
            sec_id = new_id()
            blocks = [
                ResumeElement(
                    id=new_id(),
                    element_type="achievement_item",
                    parent_section_id=sec_id,
                    order=idx,
                    content=ElementContent(
                        label=ach.title,
                        text=ach.description,
                        fields={
                            "title": ach.title,
                            "issuer": ach.issuer,
                            "date": ach.date,
                            "description": ach.description,
                        },
                    ),
                    source_ref=SourceProfileRef(
                        vault_section="achievements",
                        vault_entry_id=ach.id,
                        last_synced_at=synced_at,
                    ),
                )
                for idx, ach in enumerate(vault.achievements)
            ]
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="achievements",
                    title="Auszeichnungen" if is_de else "Achievements",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="achievements", last_synced_at=synced_at
                    ),
                    blocks=blocks,
                )
            )

        if vault.soft_skills:
            sec_id = new_id()
            sections.append(
                ResumeSection(
                    id=sec_id,
                    section_type="soft_skills",
                    title="Kompetenzen" if is_de else "Soft Skills",
                    order=len(sections),
                    source_ref=SourceProfileRef(
                        vault_section="soft-skills", last_synced_at=synced_at
                    ),
                    blocks=[
                        ResumeElement(
                            id=new_id(),
                            element_type="skill_group",
                            parent_section_id=sec_id,
                            order=0,
                            content=ElementContent(
                                label="Stärken" if is_de else "Strengths",
                                items=[s.name for s in vault.soft_skills],
                            ),
                            source_ref=SourceProfileRef(
                                vault_section="soft-skills", last_synced_at=synced_at
                            ),
                        )
                    ],
                )
            )

        if vault.additional_info is not None:
            ai = vault.additional_info
            sec_id = new_id()
            kv_pairs = [
                ("Kündigungsfrist" if is_de else "Notice Period", ai.notice_period),
                ("Arbeitserlaubnis" if is_de else "Work Authorization", ai.work_authorization),
                ("Umzugsbereitschaft" if is_de else "Relocation", ai.relocation_willingness),
                ("Führerschein" if is_de else "Driving License", ai.driving_license),
                ("Ehrenamt" if is_de else "Volunteering", ai.volunteering),
                ("Interessen" if is_de else "Interests", ", ".join(ai.interests)),
                ("Hinweise" if is_de else "Notes", ai.notes),
            ]
            blocks = [
                ResumeElement(
                    id=new_id(),
                    element_type="key_value",
                    parent_section_id=sec_id,
                    order=idx,
                    content=ElementContent(label=lbl, text=val),
                    source_ref=SourceProfileRef(
                        vault_section="additional-info",
                        vault_entry_id=ai.id,
                        last_synced_at=synced_at,
                    ),
                )
                for idx, (lbl, val) in enumerate(
                    [(l, v) for l, v in kv_pairs if v.strip()]
                )
            ]
            if blocks:
                sections.append(
                    ResumeSection(
                        id=sec_id,
                        section_type="additional",
                        title="Weitere Angaben" if is_de else "Additional Information",
                        order=len(sections),
                        source_ref=SourceProfileRef(
                            vault_section="additional-info",
                            vault_entry_id=ai.id,
                            last_synced_at=synced_at,
                        ),
                        blocks=blocks,
                    )
                )

        return sections

    def get_resume(self, resume_id: str) -> ResumeDocument:
        _, doc = self._load_record_and_doc(resume_id)
        return doc

    def list_resumes(
        self, *, project_id: str | None = None, status: str | None = None
    ) -> list[ResumeSummaryItem]:
        stmt = select(ResumeDocumentRecord).order_by(ResumeDocumentRecord.updated_at.desc())
        if project_id is not None:
            stmt = stmt.where(ResumeDocumentRecord.project_id == project_id)
        if status is not None:
            stmt = stmt.where(ResumeDocumentRecord.status == status)
        rows = self.db.scalars(stmt).all()
        summaries: list[ResumeSummaryItem] = []
        for row in rows:
            sections = row.document_json.get("sections", []) if isinstance(row.document_json, dict) else []
            summaries.append(
                ResumeSummaryItem(
                    resume_id=row.id,
                    title=row.title,
                    template=row.template,
                    language=row.language,
                    status=row.status,  # type: ignore[arg-type]
                    schema_version=row.schema_version,
                    document_version=row.document_version,
                    section_count=len(sections),
                    project_id=row.project_id,
                    created_at=row.created_at,
                    updated_at=row.updated_at,
                )
            )
        return summaries

    def update_resume(
        self,
        resume_id: str,
        request: UpdateResumeRequest,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        fields_set = request.model_fields_set
        if request.title is not None:
            doc.metadata.title = request.title
        if request.template is not None:
            doc.template = request.template
        if request.language is not None:
            doc.language = request.language
        if request.target_role is not None:
            doc.metadata.target_role = request.target_role
        if request.target_company is not None:
            doc.metadata.target_company = request.target_company
        if request.status is not None:
            doc.metadata.status = request.status
        if request.notes is not None:
            doc.metadata.notes = request.notes
        if request.tags is not None:
            doc.metadata.tags = request.tags
        if "project_id" in fields_set:
            doc.project_id = request.project_id
        return self._persist_document(doc, record=record, bump_version=True)

    def archive_resume(
        self,
        resume_id: str,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        return self.update_resume(
            resume_id,
            UpdateResumeRequest(status="archived"),
            expected_document_version=expected_document_version,
        )

    def delete_resume(self, resume_id: str) -> str:
        record = self.db.get(ResumeDocumentRecord, resume_id)
        if record is None:
            raise ResumeNotFoundError(f"Resume '{resume_id}' not found.")
        self.db.execute(
            delete(ResumeVersionRecord).where(ResumeVersionRecord.resume_id == resume_id)
        )
        self.db.delete(record)
        index_row = self.db.get(DocumentRecord, resume_id)
        if index_row is not None:
            self.db.delete(index_row)
        self.db.commit()
        publish_change_event("resume", "deleted", resume_id, version=None)
        return resume_id

    def duplicate_resume(
        self, resume_id: str, request: DuplicateResumeRequest | None = None
    ) -> ResumeDocument:
        _, original = self._load_record_and_doc(resume_id)
        now = utc_now()
        new_title = (
            request.title
            if request and request.title
            else f"{original.metadata.title} (Copy)"
        )

        copied_sections: list[ResumeSection] = []
        for sec_idx, sec in enumerate(original.sections):
            new_sec_id = new_id()
            copied_blocks: list[ResumeElement] = []
            for blk_idx, blk in enumerate(sec.blocks):
                copied_blocks.append(
                    blk.model_copy(
                        deep=True,
                        update={
                            "id": new_id(),
                            "parent_section_id": new_sec_id,
                            "order": blk_idx,
                        },
                    )
                )
            copied_sections.append(
                sec.model_copy(
                    deep=True,
                    update={
                        "id": new_sec_id,
                        "order": sec_idx,
                        "blocks": copied_blocks,
                    },
                )
            )

        duplicated = ResumeDocument(
            resume_id=new_id(),
            schema_version=CURRENT_SCHEMA_VERSION,
            document_version=1,
            template=original.template,
            language=original.language,
            metadata=DocumentMetadata(
                title=new_title,
                target_role=original.metadata.target_role,
                target_company=original.metadata.target_company,
                status="draft",
                notes=original.metadata.notes,
                tags=list(original.metadata.tags),
                created_at=now,
                updated_at=now,
            ),
            page_config=original.page_config.model_copy(deep=True),
            template_options=original.template_options.model_copy(deep=True),
            layout_config=original.layout_config.model_copy(deep=True),
            project_id=(
                request.project_id
                if request and "project_id" in request.model_fields_set
                else original.project_id
            ),
            sections=copied_sections,
        )
        return self._persist_document(
            duplicated,
            record=None,
            bump_version=False,
            save_kind="create",
            version_label="Duplicated resume",
        )

    def update_page_configuration(
        self,
        resume_id: str,
        page_config: PageConfiguration,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        doc.page_config = page_config
        return self._persist_document(doc, record=record, bump_version=True)

    def update_template_options(
        self,
        resume_id: str,
        template_options: ResumeTemplateOptions,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        doc.template_options = template_options
        return self._persist_document(doc, record=record, bump_version=True)

    def update_layout_config(
        self,
        resume_id: str,
        layout_config: DocumentLayoutConfig,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        doc.layout_config = layout_config
        return self._persist_document(doc, record=record, bump_version=True)

    def render_preview(
        self, resume_id: str, *, template_override: str | None = None
    ) -> RenderedResumePreview:
        _, doc = self._load_record_and_doc(resume_id)
        if template_override:
            doc = doc.model_copy(update={"template": template_override})
        tpl_service = TemplateConfigService(self.db)
        tpl_cfg = tpl_service.get_template_config(doc.template)
        renderer = ResumeHtmlRenderer()
        asset_ids = renderer.collect_asset_ids(doc, tpl_cfg)
        asset_data_urls = AssetLibraryService(self.db).build_image_data_url_map(asset_ids)
        vault_name, vault_role, _ = self.resolve_vault_identity()
        return renderer.render(
            doc,
            tpl_cfg,
            asset_data_urls=asset_data_urls,
            fallback_candidate_name=vault_name,
            fallback_role=vault_role,
        )

    def list_versions(self, resume_id: str) -> list[ResumeVersionSummary]:
        self._load_record_and_doc(resume_id)
        rows = self.db.scalars(
            select(ResumeVersionRecord)
            .where(ResumeVersionRecord.resume_id == resume_id)
            .order_by(
                ResumeVersionRecord.version_number.desc(),
                ResumeVersionRecord.created_at.desc(),
            )
        ).all()
        return [
            ResumeVersionSummary(
                id=row.id,
                resume_id=row.resume_id,
                version_number=row.version_number,
                save_kind=row.save_kind,
                label=row.label,
                origin=getattr(row, "origin", "api") or "api",
                created_at=row.created_at,
            )
            for row in rows
        ]

    def get_version_detail(self, resume_id: str, version_id: str) -> ResumeVersionDetail:
        self._load_record_and_doc(resume_id)
        row = self.db.get(ResumeVersionRecord, version_id)
        if row is None or row.resume_id != resume_id:
            raise ResumeNotFoundError(
                f"Version '{version_id}' not found for resume '{resume_id}'."
            )
        return ResumeVersionDetail(
            id=row.id,
            resume_id=row.resume_id,
            version_number=row.version_number,
            save_kind=row.save_kind,
            label=row.label,
            origin=getattr(row, "origin", "api") or "api",
            created_at=row.created_at,
            document_json=row.document_json,
        )

    def create_version_snapshot(
        self, resume_id: str, *, label: str = ""
    ) -> ResumeVersionSummary:
        _, doc = self._load_record_and_doc(resume_id)
        serialized = self._serialize_for_storage(doc)
        clean_label = label.strip() or f"Manual snapshot v{doc.document_version}"
        row = ResumeVersionRecord(
            resume_id=doc.resume_id,
            version_number=doc.document_version,
            save_kind="snapshot",
            label=clean_label[:200],
            origin=get_request_origin(),
            document_json=serialized,
        )
        self.db.add(row)
        self.db.commit()
        self.db.refresh(row)
        publish_change_event("resume", "snapshot", doc.resume_id, version=doc.document_version)
        return ResumeVersionSummary(
            id=row.id,
            resume_id=row.resume_id,
            version_number=row.version_number,
            save_kind=row.save_kind,
            label=row.label,
            origin=row.origin,
            created_at=row.created_at,
        )

    def restore_version(
        self,
        resume_id: str,
        version_id: str,
        *,
        expected_document_version: int | None = None,
    ) -> RestoreVersionResponse:
        record, existing = self._load_record_and_doc(resume_id)
        self._check_expected_version(existing, expected_document_version)
        version_row = self.db.get(ResumeVersionRecord, version_id)
        if version_row is None or version_row.resume_id != resume_id:
            raise ResumeNotFoundError(
                f"Version '{version_id}' not found for resume '{resume_id}'."
            )

        migrated, _, _ = migrate_resume_dict(version_row.document_json)
        restored_doc = migrated.model_copy(
            deep=True,
            update={
                "resume_id": resume_id,
                "schema_version": CURRENT_SCHEMA_VERSION,
                "document_version": existing.document_version,
                "project_id": existing.project_id,
                "metadata": migrated.metadata.model_copy(
                    update={"created_at": existing.metadata.created_at}
                ),
            },
        )
        persisted = self._persist_document(
            restored_doc,
            record=record,
            bump_version=True,
            save_kind="restore",
            version_label=f"Restored from v{version_row.version_number}",
        )
        return RestoreVersionResponse(
            restored_from_version=version_row.version_number,
            document=persisted,
        )

    def list_exports(self, resume_id: str) -> list[ExportHistoryItem]:
        self._load_record_and_doc(resume_id)
        return ExportManagerService(self.db).list_exports(
            document_id=resume_id, document_type="resume"
        )

    def _resolve_project_export_context(
        self,
        *,
        explicit_project_id: str | None,
        doc_project_id: str | None,
        explicit_folder: str | None,
        ext: str,
        filename_override: str | None,
    ) -> tuple[str | None, str | None, str | None]:
        resolved_project_id = explicit_project_id or doc_project_id
        resolved_folder = explicit_folder
        resolved_filename = filename_override
        if resolved_project_id and not resolved_folder:
            project_rec = self.db.get(ApplicationProjectRecord, resolved_project_id)
            if project_rec is not None:
                resolved_folder = project_rec.folder_slug
                if resolved_filename is None:
                    resolved_filename = f"CV.{ext}"
            elif explicit_project_id is not None:
                raise ResumeNotFoundError(
                    f"Application project '{explicit_project_id}' not found."
                )
        elif resolved_folder and resolved_filename is None:
            resolved_filename = f"CV.{ext}"
        return resolved_project_id, resolved_folder, resolved_filename

    def export_pdf(
        self,
        resume_id: str,
        *,
        template_override: str | None = None,
        project_id: str | None = None,
        project_folder: str | None = None,
        session_dir: Path | None = None,
        filename_override: str | None = None,
    ) -> tuple[bytes, ExportHistoryItem]:
        _, doc = self._load_record_and_doc(resume_id)
        if template_override:
            doc = doc.model_copy(update={"template": template_override})
        res_proj_id, res_folder, res_filename = self._resolve_project_export_context(
            explicit_project_id=project_id,
            doc_project_id=doc.project_id,
            explicit_folder=project_folder,
            ext="pdf",
            filename_override=filename_override,
        )
        rendered = self.render_preview(resume_id, template_override=template_override)
        # Release any SQLite read transaction before launching Playwright Chromium.
        self.db.rollback()
        pdf_bytes = render_html_to_pdf_bytes(
            full_html=rendered.full_html,
            width_mm=rendered.width_mm,
            height_mm=rendered.height_mm,
            margins=rendered.margins,
            footer_spacing_mm=rendered.footer_spacing_mm,
            show_page_numbers=rendered.show_page_numbers,
        )
        item = ExportManagerService(self.db).record_and_save_export(
            document_id=doc.resume_id,
            document_type="resume",
            document_title=doc.metadata.title,
            export_format="pdf",
            template_id=doc.template,
            document_version=doc.document_version,
            content=pdf_bytes,
            session_dir=session_dir,
            project_id=res_proj_id,
            project_folder=res_folder,
            filename_override=res_filename,
        )
        return pdf_bytes, item

    def export_docx(
        self,
        resume_id: str,
        *,
        template_override: str | None = None,
        project_id: str | None = None,
        project_folder: str | None = None,
        session_dir: Path | None = None,
        filename_override: str | None = None,
    ) -> tuple[bytes, ExportHistoryItem]:
        _, doc = self._load_record_and_doc(resume_id)
        if template_override:
            doc = doc.model_copy(update={"template": template_override})
        res_proj_id, res_folder, res_filename = self._resolve_project_export_context(
            explicit_project_id=project_id,
            doc_project_id=doc.project_id,
            explicit_folder=project_folder,
            ext="docx",
            filename_override=filename_override,
        )
        tpl_cfg = TemplateConfigService(self.db).get_template_config(doc.template)
        renderer = ResumeHtmlRenderer()
        asset_ids = renderer.collect_asset_ids(doc, tpl_cfg)
        asset_data_urls = AssetLibraryService(self.db).build_image_data_url_map(asset_ids)
        vault_name, vault_role, _ = self.resolve_vault_identity()
        # Release DB read transaction before generating DOCX bytes in memory.
        self.db.rollback()
        docx_bytes = DocxResumeExporter().export(
            doc,
            tpl_cfg,
            asset_data_urls=asset_data_urls,
            fallback_candidate_name=vault_name,
            fallback_role=vault_role,
        )
        item = ExportManagerService(self.db).record_and_save_export(
            document_id=doc.resume_id,
            document_type="resume",
            document_title=doc.metadata.title,
            export_format="docx",
            template_id=doc.template,
            document_version=doc.document_version,
            content=docx_bytes,
            session_dir=session_dir,
            project_id=res_proj_id,
            project_folder=res_folder,
            filename_override=res_filename,
        )
        return docx_bytes, item

    # ------------------------------------------------------------------
    # Section Operations
    # ------------------------------------------------------------------
    def add_section(
        self,
        resume_id: str,
        request: AddSectionRequest,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        section = ResumeSection(
            id=new_id(),
            section_type=request.section_type,
            title=request.title,
            order=len(doc.sections),
            visible=request.visible,
            source_ref=request.source_ref,
            spacing=request.spacing or BoxSpacing(),
            page_break=request.page_break or SectionPageBreak(),
            blocks=[],
        )
        if request.position is None or request.position >= len(doc.sections):
            doc.sections.append(section)
        else:
            doc.sections.insert(request.position, section)

        return self._persist_document(doc, record=record, bump_version=True)

    def update_section(
        self,
        resume_id: str,
        section_id: str,
        request: UpdateSectionRequest,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        _, section = self._find_section(doc, section_id)
        if request.title is not None:
            section.title = request.title
        if request.visible is not None:
            section.visible = request.visible
        if request.spacing is not None:
            section.spacing = request.spacing
        if request.page_break is not None:
            section.page_break = request.page_break
        return self._persist_document(doc, record=record, bump_version=True)

    def delete_section(
        self,
        resume_id: str,
        section_id: str,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        idx, _ = self._find_section(doc, section_id)
        doc.sections.pop(idx)
        return self._persist_document(doc, record=record, bump_version=True)

    def reorder_sections(
        self,
        resume_id: str,
        section_ids: list[str],
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        by_id = {sec.id: sec for sec in doc.sections}
        if len(section_ids) != len(set(section_ids)) or set(section_ids) != set(by_id.keys()):
            raise ResumeValidationError(
                "section_ids must contain each existing section ID exactly once."
            )
        doc.sections = [by_id[sec_id] for sec_id in section_ids]
        return self._persist_document(doc, record=record, bump_version=True)

    # ------------------------------------------------------------------
    # Content Block (Element) Operations
    # ------------------------------------------------------------------
    def add_content_block(
        self,
        resume_id: str,
        section_id: str,
        request: AddContentBlockRequest,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        _, section = self._find_section(doc, section_id)
        element = ResumeElement(
            id=new_id(),
            element_type=request.element_type,
            parent_section_id=section.id,
            order=len(section.blocks),
            visible=request.visible,
            content=request.content,
            source_ref=request.source_ref,
            asset_ref=request.asset_ref,
            style=request.style or ElementStyle(),
            page_break=request.page_break or ElementPageBreak(),
        )
        if request.position is None or request.position >= len(section.blocks):
            section.blocks.append(element)
        else:
            section.blocks.insert(request.position, element)

        return self._persist_document(doc, record=record, bump_version=True)

    def update_content_block(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        request: UpdateContentBlockRequest,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        _, section = self._find_section(doc, section_id)
        idx, block = self._find_block(section, element_id)

        fields_set = request.model_fields_set
        if "element_type" in fields_set and request.element_type is not None:
            block.element_type = request.element_type
        if "content" in fields_set and request.content is not None:
            block.content = request.content
        if "visible" in fields_set and request.visible is not None:
            block.visible = request.visible
        if "source_ref" in fields_set:
            block.source_ref = request.source_ref
        if "asset_ref" in fields_set:
            block.asset_ref = request.asset_ref
        if "page_break" in fields_set and request.page_break is not None:
            block.page_break = request.page_break
        if "position" in fields_set and request.position is not None:
            moved = section.blocks.pop(idx)
            target_idx = min(request.position, len(section.blocks))
            section.blocks.insert(target_idx, moved)

        return self._persist_document(doc, record=record, bump_version=True)

    def reorder_content_blocks(
        self,
        resume_id: str,
        section_id: str,
        element_ids: list[str],
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        _, section = self._find_section(doc, section_id)
        by_id = {blk.id: blk for blk in section.blocks}
        if len(element_ids) != len(set(element_ids)) or set(element_ids) != set(by_id.keys()):
            raise ResumeValidationError(
                "element_ids must contain each existing block ID in the section exactly once."
            )
        section.blocks = [by_id[eid] for eid in element_ids]
        return self._persist_document(doc, record=record, bump_version=True)

    def duplicate_content_block(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        _, section = self._find_section(doc, section_id)
        idx, block = self._find_block(section, element_id)
        cloned = block.model_copy(
            deep=True,
            update={
                "id": new_id(),
                "parent_section_id": section.id,
            },
        )
        section.blocks.insert(idx + 1, cloned)
        return self._persist_document(doc, record=record, bump_version=True)

    def delete_content_block(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        _, section = self._find_section(doc, section_id)
        idx, _ = self._find_block(section, element_id)
        section.blocks.pop(idx)
        return self._persist_document(doc, record=record, bump_version=True)

    def update_element_styling(
        self,
        resume_id: str,
        section_id: str,
        element_id: str,
        patch: ElementStylePatch,
        *,
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        record, doc = self._load_record_and_doc(resume_id)
        self._check_expected_version(doc, expected_document_version)
        _, section = self._find_section(doc, section_id)
        _, block = self._find_block(section, element_id)

        fields_set = patch.model_fields_set
        if "typography" in fields_set and patch.typography is not None:
            typo_updates = patch.typography.model_dump(exclude_unset=True, exclude_none=True)
            block.style.typography = block.style.typography.model_copy(update=typo_updates)
        if "alignment" in fields_set and patch.alignment is not None:
            block.style.alignment = patch.alignment
        if "margin" in fields_set and patch.margin is not None:
            block.style.margin = patch.margin
        if "padding" in fields_set and patch.padding is not None:
            block.style.padding = patch.padding
        if "width" in fields_set and patch.width is not None:
            block.style.width = patch.width
        if "height" in fields_set and patch.height is not None:
            block.style.height = patch.height
        if "border" in fields_set and patch.border is not None:
            block.style.border = patch.border
        if "before_spacing_mm" in fields_set:
            block.style.before_spacing_mm = patch.before_spacing_mm
        if "after_spacing_mm" in fields_set:
            block.style.after_spacing_mm = patch.after_spacing_mm
        if "background_color" in fields_set:
            block.style.background_color = patch.background_color
        if "border_color" in fields_set:
            block.style.border_color = patch.border_color

        return self._persist_document(doc, record=record, bump_version=True)

    def replace_document(
        self,
        resume_id: str,
        incoming: ResumeDocument,
        *,
        save_mode: str = "manual",
        expected_document_version: int | None = None,
    ) -> ResumeDocument:
        """Atomically validate and persist a structured ResumeDocument snapshot (for Undo/Redo & autosave)."""
        record, existing = self._load_record_and_doc(resume_id)
        if incoming.resume_id != resume_id:
            raise ResumeValidationError(
                f"Document resume_id '{incoming.resume_id}' does not match '{resume_id}'."
            )
        if (
            expected_document_version is not None
            and existing.document_version != expected_document_version
        ):
            raise ResumeVersionConflictError(
                resume_id=resume_id,
                expected_version=expected_document_version,
                current_version=existing.document_version,
            )
        normalized = incoming.model_copy(
            deep=True,
            update={
                "schema_version": CURRENT_SCHEMA_VERSION,
                "document_version": existing.document_version,
                "metadata": incoming.metadata.model_copy(
                    update={"created_at": existing.metadata.created_at}
                ),
            },
        )
        kind = "autosave" if save_mode == "autosave" else "manual"
        label = (
            f"Autosaved draft v{existing.document_version + 1}"
            if kind == "autosave"
            else f"Saved draft v{existing.document_version + 1}"
        )
        return self._persist_document(
            normalized,
            record=record,
            bump_version=True,
            save_kind=kind,
            version_label=label,
        )
