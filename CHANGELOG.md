# Changelog

All notable changes to TailorCV are documented in this file.

## [0.1.0] — 2026-12-13 (Stages 1–10)

### Added
- **Stage 1 — Project Foundation**: React + TypeScript + Tailwind frontend, Python + FastAPI backend, SQLite + Alembic database setup, Tauri 2 + Rust desktop runtime, OS data directory provisioning, and workspace navigation.
- **Stage 2 — Career Vault**: Full 11-section verified career profile management (`personal_info`, `professional_summary`, `employments`, `educations`, `technical_skills`, `soft_skills`, `projects`, `certifications`, `languages`, `achievements`, `additional_info`) with validation and reordering.
- **Stage 3 — Structured Resume Document Engine**: Versioned `ResumeDocument` JSON schema with stable UUIDs, Career Vault `source_ref` provenance, deterministic `order` indices, and schema migrations.
- **Stage 4 — Templates & Live A4 Preview**: Four ATS-conscious German/European templates (`classic`, `modern`, `minimal`, `professional`), real-time HTML/CSS A4 preview with zoom, multi-page boundary pagination, and saved template configurations.
- **Stage 5 — Interactive Visual Editor**: Split-screen editor with preview click-to-select & inline text editing, contextual styling panel, section/bullet reordering, block duplication, Undo/Redo stack, and autosave.
- **Stage 6 — Layout & Spacing Engine**: Millimeter/point global settings, independent controls across 14 semantic elements, overflow/pagination guards, and reset actions (`schema_version` `1.3.0`).
- **Stage 7 — Asset Library, Photographs & Signatures**: Reusable local Asset Library across 5 categories with magic-byte/size/traversal validation, reference tracking & delete conflict warnings, optional non-destructive photo cropping/radius/alignment (no placeholder photos), and transparent PNG signature support (`schema_version` `1.4.0`).
- **Stage 8 — Document Export & Management**: Playwright A4 PDF export, `python-docx` Word export, multi-resume create/rename/duplicate/delete, manual & autosaved version history with restore, export history log, bilingual DE/EN Cover Letter Studio, and complete ZIP workspace backup & restore.
- **Stage 9 — Desktop Packaging & Offline Reliability**: PyInstaller backend sidecar packaging, Rust process supervisor (startup warmup, `/health` polling, crash auto-restart, clean process-tree shutdown), Windows Edge/Chrome Playwright fallback, and NSIS Windows installer (`TailorCV_0.1.0_x64-setup.exe`).
- **Stage 10 — Integration Audit & Release Preparation**: Multi-template PDF/DOCX layout verification, installed desktop app verification, live UI screenshots, MIT license, security policy, contributing guide, architecture docs, and schema `v1.4.0` docs update.
