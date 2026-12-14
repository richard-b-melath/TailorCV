# TailorCV Architecture

## System Layers

TailorCV follows a four-part local-first architecture:

1. **Frontend (`frontend/`)** — React 19, Vite 6, TypeScript, Tailwind CSS v4.
   - Communicates exclusively over loopback HTTP (`127.0.0.1`) with the FastAPI backend via `frontend/src/api/*` using `X-TailorCV-Token` and `X-TailorCV-Client: ui` headers.
   - Subscribes to authenticated Server-Sent Events (`/api/events`) to refresh clean views automatically after MCP modifications while warning instead of overwriting unsaved editor changes.
   - Renders live A4 pagination inside same-origin `<iframe srcDoc>` sheets with parent-frame DOM event delegation (zero inline `<script>` tags), compliant with Tauri's strict `script-src 'self'` CSP.

2. **Local Backend Service (`backend/app/`)** — Python 3.11+, FastAPI, Pydantic v2, SQLAlchemy 2, Alembic, Playwright, `python-docx`.
   - Provisions cross-platform data folders via `AppPaths` (`db`, `vault`, `assets`, `resumes`, `exports`, `templates`, `logs`, `runtime.json`) inside `--data-dir` / `TAILORCV_DATA_DIR`.
   - Enforces loopback-only host binding (`127.0.0.1`, `::1`, `localhost`), constant-time `X-TailorCV-Token` authentication (`production` cannot disable auth), and scoped CORS headers/origins.
   - Automatically applies Alembic migrations (`0001_initial_schema` through `0007_application_projects_and_mcp_full`) on startup before serving requests.
   - Configures SQLite with WAL mode, `PRAGMA foreign_keys=ON`, `PRAGMA busy_timeout=15000`, and a 15-second connection timeout.
   - Stores career data (`career_*`), application projects (`application_projects`), structured resume JSON (`resume_documents`), immutable snapshots (`resume_versions` with `origin`), saved template layouts (`template_configs`), uploaded asset metadata (`assets`), bilingual cover letters (`cover_letters`), export logs (`export_history`), and app settings (`app_settings`).

3. **Local MCP Server (`backend/mcp_server/`)** — Official Python MCP SDK (`FastMCP`) over STDIO.
   - Discovers active TailorCV instances dynamically via `<data_dir>/runtime.json`, verifying PID liveness and `/health` without creating fallback databases.
   - Authenticates every request with `X-TailorCV-Token` and `X-TailorCV-Client: mcp`, passing `expected_document_version` optimistic concurrency checks to prevent silent overwrites (`HTTP 409`).
   - Exposes `122` tools across `12` domains (`26` read, `28` create, `45` update, `23` delete/detach), plus `8` resources and `2` resource templates.
   - Writes logs strictly to `STDERR` and `<data_dir>/logs/mcp.log` (never `STDOUT`), redacting hex tokens.

4. **Desktop Runtime & Sidecar Supervisor (`src-tauri/`)** — Tauri 2 + Rust.
   - Picks an available loopback port (preferring `8000`, falling back to an OS-assigned free port), generates a fresh 256-bit CSPRNG IPC token per session, and passes `--data-dir` pointing at `app.path().app_data_dir()`.
   - Uses `tauri.conf.json` (without `externalBin`) for source development (`pnpm dev:desktop`, `cargo check`, `cargo test`), automatically launching `backend/.venv`, while merging `tauri.bundle.conf.json` (`externalBin: ["binaries/tailorcv-backend"]`) for production packaging (`pnpm run build:desktop`), launching the PyInstaller sidecar with `CREATE_NO_WINDOW`.
   - Coordinates `BackendManager` state (`restarting`, `pending_spawns`, `Condvar` shutdown signaling) so crash recovery, user-triggered restarts (`restart_backend`), and graceful exit cleanup (`RunEvent::ExitRequested` / `RunEvent::Exit`) terminate every child process tree and delete `runtime.json` cleanly without races.

---

## Unified Rendering, Provenance & Export Pipeline

1. **Authoritative Structured JSON (`v1.4.0`)**: Every resume is stored and edited as validated JSON (`ResumeDocument`), where every section and block has a stable UUID, optional `source_ref` provenance pointing back to verified Career Vault entries, and monotonic `document_version`.
2. **Live Preview & Pagination**: `ResumeHtmlRenderer` (`backend/app/services/resume_renderer.py`) resolves template rules, independent element spacing, HTML escaping (`html.escape`), and Asset Library images (embedded offline as `data:` URIs). `A4Preview.tsx` measures `.tcv-unit` blocks into paginated A4 sheets.
3. **PDF & DOCX Exports**:
   - **PDF Export** (`backend/app/services/pdf_export.py`) renders the identical HTML+CSS in headless Chromium/Edge via Playwright (`print` media, exact mm margins, selectable text).
   - **DOCX Export** (`backend/app/services/docx_export.py`) converts structured sections, bullets, typography, and PNG/JPEG assets via `python-docx`.
   - **Timestamped Export Sessions**: `ExportManagerService` writes files into `<ExportDir>/<YYYY-MM-DD_HH-mm-ss>/` (or `<ExportDir>/<Project_Slug>/<YYYY-MM-DD_HH-mm-ss>/` for Application Projects) with collision protection.

---

## MCP Diagnostics & Runtime Verification

`McpDiagnosticsService` (`backend/app/services/mcp_diagnostics.py`) powers **Settings → MCP Status** with live checks across:
- `runtime.json` discovery & PID validation, backend health, IPC authentication enforcement, SQLite pragmas & Alembic head (`0007`), and all backend API route groups (`104` paths).
- Read access verification and **isolated disposable SQLite write verification** inside `tempfile.TemporaryDirectory` (never mutating user data).
- Live STDIO handshake testing (`initialize`, `list_tools`, `list_resources`, `list_resource_templates`, `tailorcv_status`).
- Read-only detection of Claude Desktop configuration (including Windows MSIX paths) while reporting Claude Desktop's live session as `NOT OBSERVABLE` when no session signal API exists.
- Redaction of IPC tokens, bearer headers, email addresses, home directory paths (`%USERPROFILE%` / `~`), and OS usernames from diagnostic outputs, log excerpts, and copied reports.
