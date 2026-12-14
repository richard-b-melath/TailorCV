# Contributing to TailorCV

Thank you for contributing to TailorCV!

## Core Architectural Principles

1. **Local-First Privacy**: Never send user Career Vault entries, resumes, cover letters, or uploaded assets to external networks. All persistence, rendering, and exports run locally.
2. **Authoritative Structured JSON**: Resume content and layout live exclusively in versioned JSON (`ResumeDocument`), never raw HTML strings. All editor mutations and MCP tools operate on stable UUIDs with optimistic concurrency (`expected_document_version`).
3. **Never Fabricate Career Facts**: Never generate placeholder employers, degrees, dates, or placeholder photographs when a user leaves fields blank.
4. **Separation of Concerns**:
   - `frontend/` handles React presentation, live A4 pagination, and editor state (no database logic).
   - `backend/app/` owns validation, business logic, SQLite/Alembic persistence, diagnostics, and PDF/DOCX export.
   - `backend/mcp_server/` exposes authenticated STDIO MCP tools/resources reusing the local FastAPI API.
   - `src-tauri/` owns native windowing, strict WebView CSP, OS dialogs, and backend sidecar lifecycle management.

## Development Workflow

1. Fork and clone the repository.
2. Copy `.env.example` to `.env` if custom ports or `TAILORCV_DATA_DIR` paths are needed.
3. Follow the setup instructions in [README.md](README.md).
4. Before submitting a pull request, ensure all checks pass cleanly (build `frontend/dist` before Rust checks; no prebuilt sidecar binary is needed for source checks or `pnpm dev:desktop`):

   ```powershell
   backend\.venv\Scripts\python.exe -m pytest backend\tests backend\mcp_server\tests -v
   pnpm --dir frontend typecheck
   pnpm --dir frontend build
   cargo test --manifest-path src-tauri\Cargo.toml
   cargo check --manifest-path src-tauri\Cargo.toml
   ```

5. Add database schema changes via numbered Alembic migrations under `backend/alembic/versions/` and document resume schema changes in [docs/resume-document-schema.md](docs/resume-document-schema.md).
6. Never commit `.env`, `.db` files, `runtime.json`, log files, `backend/dist/`, `src-tauri/target/`, sidecar binaries under `src-tauri/binaries/`, or personal resumes/photos.
