# Contributing to TailorCV

Thank you for contributing to TailorCV!

## Core Architectural Principles

1. **Local-First Privacy**: Never send user Career Vault entries, resumes, cover letters, or uploaded assets to external networks. All persistence, rendering, and exports run locally.
2. **Authoritative Structured JSON**: Resume content and layout live exclusively in versioned JSON (`ResumeDocument`), never raw HTML strings. All editor mutations and AI integrations must operate on stable UUIDs.
3. **Never Fabricate Career Facts**: Never generate placeholder employers, degrees, dates, or placeholder photographs when a user leaves fields blank.
4. **Separation of Concerns**:
   - `frontend/` handles React presentation and editor state only (no database logic).
   - `backend/` owns validation, business logic, SQLite/Alembic persistence, and PDF/DOCX export.
   - `src-tauri/` owns native windowing, OS paths, and backend sidecar lifecycle management.

## Development Workflow

1. Fork and clone the repository.
2. Copy `.env.example` to `.env` if custom ports or `TAILORCV_DATA_DIR` paths are needed.
3. Follow the setup instructions in [README.md](README.md).
4. Before submitting a pull request, ensure all checks pass cleanly:

   ```powershell
   backend\.venv\Scripts\python.exe -m pytest backend\tests -v
   pnpm --dir frontend build
   cargo check --manifest-path src-tauri\Cargo.toml
   ```

5. Add database schema changes via numbered Alembic migrations under `backend/alembic/versions/` and document resume schema changes in [docs/resume-document-schema.md](docs/resume-document-schema.md).
6. Never commit `.env`, `.db` files, log files, `backend/dist/`, `src-tauri/target/`, or personal resumes/photos.
