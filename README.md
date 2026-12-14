# TailorCV

**One career profile. Every opportunity.**

TailorCV is an open-source, local-first desktop resume builder and application workspace designed for German and European hiring standards (*Lebenslauf* & *Anschreiben*), with an authenticated local Model Context Protocol (MCP) server for Claude Desktop.

![TailorCV Resume Builder](docs/screenshots/resume-builder.png)

## Key Capabilities

- **Career Vault (11 Verified Sections)**: Store Personal Information, Professional Summary, Employment History, Education, Technical Skills, Soft Skills, Projects, Certifications, Languages, Achievements, and Additional Information in SQLite independently of individual resumes.
- **Structured Resume Engine (`v1.4.0` JSON), Provenance & Document Reuse**:
  - Every resume (`resume_id`), section (`section.id`), and content block (`element.id`) carries a stable UUID, Career Vault `source_ref` provenance, monotonic `document_version` optimistic concurrency (`expected_document_version` -> HTTP `409 Conflict`), and deterministic schema migrations (`0.9.0` -> `1.4.0`).
  - Existing resumes and sections can be duplicated (`duplicate_resume`, `duplicate_resume_block`) into targeted application drafts while preserving Career Vault provenance and original drafts.
  - Bulk Career Vault population uses a two-step preview/apply flow backed by a SHA-256 `plan_hash` confirmation token so unconfirmed changes never overwrite verified records.
- **Application Projects**: Organize job-specific CVs, cover letters, notes, and export packages cleanly in dedicated folders (`<ExportDir>/<Project_Slug>/<YYYY-MM-DD_HH-mm-ss>/`).
- **Four ATS-Conscious Templates**: Switch cleanly between **Classic** (traditional German tabular *Lebenslauf*), **Modern**, **Minimal**, and **Professional** while preserving all content and layout customization.
- **Interactive Visual Editor & Live A4 Preview**: Split-screen editor with inline text clicking, section/bullet reordering, block duplication, Undo/Redo, debounced autosave, version history snapshots (`origin` tracking for UI/MCP/autosave), and restore.
- **Granular Layout & Spacing Engine**: Millimeter/point controls for page dimensions, margins, global typography, and 14 independent semantic elements (`full_name`, `section_headings`, `job_titles`, `bullet_points`, `photograph`, `signature`, etc.).
- **Asset Library, Optional Photographs & Transparent PNG Signatures**: Manage reusable profile photos, signatures, certificates (PDF/image), and documents locally with extension/magic-byte/size/path-traversal validation, non-destructive photo cropping, and reference protection before deletion.
- **Playwright PDF & `python-docx` Export + Configurable Export Location**: Pixel-consistent selectable-text A4 PDF export, editable Word `.docx` generation, configurable export destination in **Settings → Export & Downloads**, and collision-free timestamped export folders.
- **Cover Letter Studio**: Bilingual German (`de-DE`, DIN 5008 style) and English (`en-GB`) editor with live preview and PDF/DOCX export.
- **Local Backup & Restore**: Portable `.zip` archive export and atomic restoration (Zip Slip-validated) of the entire SQLite database and `assets/` directory.
- **Claude Desktop MCP Integration & Diagnostics (`Settings → MCP Status`)**: Built-in local STDIO MCP server (`backend/mcp_server`) with **full read/write/delete access** (`122` tools across `12` domains, `8` read-only resources, and `2` resource templates), authenticated via `runtime.json` and synced live to open UI tabs via Server-Sent Events (SSE).
- **Packaged Windows Desktop App (Tauri 2)**: Bundled React UI with strict Content Security Policy, Rust process lifecycle supervisor (health polling, crash auto-restart, race-free shutdown cleanup), and PyInstaller Python backend (`TailorCV_0.1.0_x64-setup.exe`).

![TailorCV Dashboard](docs/screenshots/dashboard.png)

<details>
<summary>More Screenshots (Career Vault, Templates, My Resumes)</summary>

![Career Vault](docs/screenshots/career-vault.png)
![Templates](docs/screenshots/templates.png)
![My Resumes](docs/screenshots/my-resumes.png)

</details>

---

## Architecture Overview

TailorCV separates presentation, domain persistence, MCP transport, and desktop supervision cleanly:

```text
frontend/              -> React 19 + Vite 6 + TypeScript 5.7 + Tailwind CSS v4
backend/app/           -> Python 3.11+ + FastAPI + Pydantic v2 + SQLAlchemy + Alembic + Playwright + python-docx
backend/mcp_server/    -> Official Python MCP SDK STDIO server (122 tools across 12 domains, 8 resources, 2 templates)
src-tauri/             -> Tauri 2 + Rust desktop runtime, strict CSP, native dialogs & sidecar supervisor
  tauri.conf.json      -> Development/source runtime config (uses backend/.venv without prebuilt sidecar)
  tauri.bundle.conf.json -> Production packaging overlay enabling bundled externalBin sidecar
scripts/               -> Build tooling (PyInstaller backend sidecar bundler)
docs/                  -> Schema specification (v1.4.0), architecture docs, sample JSON fixtures
```

Read [docs/architecture.md](docs/architecture.md), [docs/resume-document-schema.md](docs/resume-document-schema.md), and [SECURITY.md](SECURITY.md) for implementation details.

---

## Privacy, Local Data Storage & MCP Permissions

- **Everything stays on your machine by default**: Career Vault profiles, resumes, cover letters, version snapshots, application projects, export history, and assets are stored locally inside your OS application data directory (`--data-dir` / `TAILORCV_DATA_DIR`, e.g., `%APPDATA%\com.tailorcv.desktop` on Windows desktop). Exported PDF/DOCX files are written locally to `Documents/TailorCV/Exports` (or your chosen folder in **Settings**).
- **No cloud sync, telemetry, or encryption at rest**: TailorCV has **no** cloud backend, account login, analytics, or external upload endpoints. SQLite (`db/tailorcv.db`) and uploaded files are stored unencrypted on your local filesystem and rely on OS account permissions (and your OS full-disk encryption such as BitLocker or FileVault).
- **Local IPC authentication & `runtime.json`**: FastAPI binds strictly to loopback (`127.0.0.1`, `::1`, or `localhost`). On startup it generates a fresh 256-bit random session token (`X-TailorCV-Token`) and writes active discovery metadata (`pid`, `port`, `base_url`, `data_dir`, `token`) atomically to `<data_dir>/runtime.json` with current-user-only permissions (`icacls` current-user SID ACL on Windows; `0o600` on POSIX), removing it on graceful exit.
- **What MCP can access (`122` tools — NOT read-only)**:
  - Breakdown by operation type: **`26` read operations**, **`28` create operations**, **`45` update operations**, and **`23` delete/detach operations** across Career Vault (`43` tools), Structured Document Editor (`14`), Application Projects (`13`), Asset Library (`12`), Exports (`7`), Resumes (`7`), Cover Letters (`6`), Templates (`6`), Layout & Typography (`5`), Version History (`4`), Settings (`4`), and System (`1`), plus `8` read-only resources and `2` resource templates.
  - Exposed workspace areas: Career Vault, resumes, application projects, uploaded assets, cover letters, templates, version history, document exports (including opening the export folder in the OS file manager), and export-location settings. Raw SQL, arbitrary shell execution, and unrestricted local filesystem access are **never** exposed.
  - Confirmation safeguards:
    - `populate_career_vault` requires two steps (`mode="preview"` returning a SHA-256 `preview_token`, then `mode="apply"` with that `preview_token` and `user_confirmed=True`).
    - All `18` destructive delete tools (`delete_*` across Career Vault, resumes, sections, blocks, application projects, assets, cover letters, and custom templates) abort unless `confirm_delete=True` (and `delete_asset` also preserves reference protection unless `force=True`).
    - `restore_resume_version` aborts unless `confirm_restore=True`.
- **External AI Provider Warning**: Connecting an external AI client such as Claude Desktop through MCP grants that client access to **all `122` read, create, update, and delete/detach operations** exposed by the TailorCV MCP server. Any Career Vault entries, resumes, cover letters, application notes, or asset metadata retrieved during your session will be transmitted through that AI client to the external AI provider (for example, Anthropic) and processed under its privacy terms.

---

## Supported Tooling Versions (Development & Source Builds)

| Component | Supported Requirement | Tested Version |
| :--- | :--- | :--- |
| **Python** | `>=3.11` | `3.13` |
| **Node.js & pnpm** | Node `20+`, `pnpm` (`pnpm-lock.yaml`) | Node `20+` / `pnpm` |
| **Rust & Tauri CLI** | Stable `rustc` / `cargo`, `@tauri-apps/cli ^2.5.0` | Tauri `2` (`Cargo.lock`) |
| **Desktop OS** | Windows 10/11 (`x64`, NSIS + WebView2 verified); macOS/Linux compatible in source mode *(installers untested)* | Windows 11 (`x64`) |

---

## Installation & Running

### Option A: Windows Desktop Installer

1. Build (or download from GitHub Releases): `src-tauri/target/release/bundle/nsis/TailorCV_0.1.0_x64-setup.exe`.
2. Run the installer (`currentUser` mode; no admin elevation or terminal required).
3. TailorCV starts its bundled backend sidecar automatically and stores data inside `%APPDATA%\com.tailorcv.desktop` and exports in `Documents\TailorCV\Exports`.

### Option B: Run From Source (Web, MCP, or Desktop Dev Mode)

Source development runs cleanly from a fresh clone **without** building a PyInstaller sidecar executable.

1. **Optional Environment Configuration**:

   ```powershell
   Copy-Item .env.example .env
   ```

   See [`.env.example`](.env.example) for placeholder variables. Leave `TAILORCV_DATA_DIR` and `TAILORCV_IPC_TOKEN` empty unless overriding defaults.

2. **Install & Run Backend Service**:

   - **Windows**:
     ```powershell
     cd backend
     python -m venv .venv
     .\.venv\Scripts\python.exe -m pip install -r requirements.txt
     .\.venv\Scripts\python.exe -m playwright install chromium
     .\.venv\Scripts\python.exe -m app.main
     ```
   - **macOS / Linux**:
     ```bash
     cd backend
     python3 -m venv .venv
     ./.venv/bin/python -m pip install -r requirements.txt
     ./.venv/bin/python -m playwright install chromium
     ./.venv/bin/python -m app.main
     ```

3. **Run Standalone Web Frontend** (in another terminal):

   ```powershell
   pnpm --dir frontend install --frozen-lockfile
   pnpm dev:frontend
   ```

   Open `http://127.0.0.1:5173`. When running Vite standalone outside Tauri with `TAILORCV_REQUIRE_AUTH=true`, either pass `VITE_IPC_TOKEN` matching `TAILORCV_IPC_TOKEN` or set `TAILORCV_REQUIRE_AUTH=false` in `development` mode only.

4. **Run Tauri Desktop Shell in Dev Mode** (no prebuilt sidecar required):

   ```powershell
   pnpm install --frozen-lockfile
   pnpm --dir frontend install --frozen-lockfile
   pnpm dev:desktop
   ```

   Tauri dev automatically starts the Vite frontend dev server and launches the Python backend from `backend/.venv`.

5. **Optional: Connect Claude Desktop via MCP**:

   In Claude Desktop's `claude_desktop_config.json`, configure the TailorCV server without storing any IPC token (`mcp_server` discovers active `runtime.json` dynamically):

   - **Windows** (`%APPDATA%\Claude\claude_desktop_config.json` or MSIX `Claude-Data` folder):
     ```json
     {
       "mcpServers": {
         "tailorcv": {
           "command": "C:\\ABSOLUTE\\PATH\\TO\\TailorCV\\backend\\.venv\\Scripts\\python.exe",
           "args": ["-u", "-m", "mcp_server"],
           "cwd": "C:\\ABSOLUTE\\PATH\\TO\\TailorCV\\backend"
         }
       }
     }
     ```
   - **macOS** (`~/Library/Application Support/Claude/claude_desktop_config.json`) / **Linux** (`~/.config/Claude/claude_desktop_config.json`):
     ```json
     {
       "mcpServers": {
         "tailorcv": {
           "command": "/absolute/path/to/TailorCV/backend/.venv/bin/python",
           "args": ["-u", "-m", "mcp_server"],
           "cwd": "/absolute/path/to/TailorCV/backend"
         }
       }
     }
     ```

   *(Pass `"--data-dir", "/path/to/data_dir"` in `args` only if you override TailorCV's default data directory.)* Use **Settings → MCP Status** inside TailorCV to verify runtime discovery, inspect registered domains/tools, run isolated write diagnostics, or execute a live STDIO handshake check.

### Option C: Build Production Windows Desktop Installer From Source

Production packaging merges [`src-tauri/tauri.bundle.conf.json`](src-tauri/tauri.bundle.conf.json) and requires the compiled PyInstaller sidecar:

```powershell
# 1. Install PyInstaller in backend venv if not present
backend\.venv\Scripts\python.exe -m pip install pyinstaller

# 2. Bundle the Python backend sidecar binary into src-tauri/binaries/
backend\.venv\Scripts\python.exe scripts\build_backend_sidecar.py

# 3. Build frontend + Rust runtime + NSIS setup executable (uses tauri.bundle.conf.json)
pnpm run build:desktop
```

Output installer path:
`src-tauri/target/release/bundle/nsis/TailorCV_0.1.0_x64-setup.exe`

---

## Verification & Tests

- **Full Backend & MCP Test Suite**:
  ```powershell
  backend\.venv\Scripts\python.exe -m pytest backend\tests backend\mcp_server\tests -v
  ```
- **Frontend Typecheck & Production Build**:
  ```powershell
  pnpm --dir frontend typecheck
  pnpm --dir frontend build
  ```
- **Rust Compilation & Supervisor Tests** (builds `frontend/dist` first for Tauri context; no sidecar binary required):
  ```powershell
  pnpm --dir frontend build
  cargo test --manifest-path src-tauri\Cargo.toml
  cargo check --manifest-path src-tauri\Cargo.toml
  ```

---

## License

Released under the [MIT License](LICENSE).
