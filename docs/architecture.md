# TailorCV Architecture

## System Layers

TailorCV follows a three-layer local-first architecture:

1. **Frontend (`frontend/`)** — React 19, Vite, TypeScript, Tailwind CSS.
   - Communicates exclusively over localhost HTTP (`127.0.0.1`) with the FastAPI backend via `frontend/src/api/*`.
   - Dynamically discovers the active backend port and supervisor state in desktop builds via Tauri IPC (`get_runtime_info` / `restart_backend` in `frontend/src/api/desktop.ts`).
   - Runs independently in browser development mode (`pnpm dev:frontend`) against a standalone backend process.

2. **Local Backend Service (`backend/`)** — Python, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Playwright, `python-docx`.
   - Provisions cross-platform data folders via `AppPaths` (`db`, `vault`, `assets`, `resumes`, `exports`, `templates`, `logs`).
   - Automatically applies Alembic migrations (`0001_initial_schema` through `0006_stage8_management_exports`) on startup before serving requests.
   - Stores career data (`career_*`), structured resume JSON (`resume_documents`), immutable snapshots (`resume_versions`), saved template layouts (`template_configs`), uploaded asset metadata (`assets`), bilingual cover letters (`cover_letters`), and export logs (`export_history`) in SQLite (WAL mode with foreign keys enabled).

3. **Desktop Runtime & Sidecar Supervisor (`src-tauri/`)** — Tauri 2 + Rust.
   - Picks an available loopback port (preferring `8000`, falling back to an OS-assigned free port) and points `TAILORCV_DATA_DIR` at the OS native user app data directory (`app.path().app_data_dir()`).
   - Launches the bundled PyInstaller sidecar (`tailorcv-backend`) without a terminal window (`CREATE_NO_WINDOW` on Windows), or falls back to `backend/.venv` in `tauri dev`.
   - Monitors `/health` and `try_wait()` continuously on a background supervisor thread, automatically restarting crashed/unresponsive backend instances and terminating the entire child process tree cleanly upon application exit.

## Unified Rendering & Export Pipeline

Both the live A4 preview (`A4Preview.tsx`) and exported documents consume the same authoritative `ResumeDocument` JSON and `TemplateConfig`:

1. `ResumeHtmlRenderer` (`backend/app/services/resume_renderer.py`) resolves semantic rules, global spacing, and Asset Library images (embedded offline as `data:` URIs).
2. The live A4 preview measures paginated `.tcv-unit` blocks and renders crisp page sheets in the browser/WebView2.
3. **PDF Export** (`backend/app/services/pdf_export.py`) feeds the identical standalone HTML+CSS into headless Chromium/Edge via Playwright (`print` media, exact mm dimensions/margins, selectable vector text).
4. **DOCX Export** (`backend/app/services/docx_export.py`) translates the structured `ResumeDocument` sections, bullets, tables, fonts, page geometry, and PNG/JPEG assets via `python-docx`.

## Future Claude Desktop MCP Readiness

MCP is **not** implemented yet (`capabilities.mcp_enabled = false`). However, the architecture supports clean future integration:
- `GET /api/resumes/schema` exposes the authoritative Pydantic JSON Schema (`v1.4.0`).
- `CareerVaultService` and `ResumeDocumentService` encapsulate every read/create/update/reorder/style/version operation with stable element UUIDs and `source_ref` provenance tracking.
