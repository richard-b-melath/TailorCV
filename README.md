# TailorCV

**One career profile. Every opportunity.**

TailorCV is an offline-first, open-source desktop resume builder and application workspace designed for German and European hiring standards (*Lebenslauf* & *Anschreiben*).

![TailorCV Resume Builder](docs/screenshots/resume-builder.png)

## Key Capabilities

- **Career Vault (11 Verified Sections)**: Store Personal Information, Professional Summary, Employment History, Education, Technical Skills, Soft Skills, Projects, Certifications, Languages, Achievements, and Additional Information in SQLite independently of individual resumes.
- **Structured Resume Engine (`v1.4.0` JSON)**: Every resume, section, and content block carries a stable UUID, Career Vault `source_ref` provenance, independent formatting/typography, and deterministic schema migrations (`0.9.0` → `1.4.0`).
- **Four ATS-Conscious Templates**: Switch cleanly between **Classic** (traditional German tabular *Lebenslauf*), **Modern**, **Minimal**, and **Professional** while preserving all content and layout customization.
- **Interactive Visual Editor & Live A4 Preview**: Split-screen editor with inline text clicking, section/bullet reordering, block duplication, Undo/Redo, debounced autosave, version history snapshots, and restore.
- **Granular Layout & Spacing Engine**: Millimeter/point controls for page dimensions, margins, global typography, and 14 independent semantic elements (`full_name`, `section_headings`, `job_titles`, `bullet_points`, `photograph`, `signature`, etc.).
- **Asset Library, Optional Photographs & Transparent PNG Signatures**: Manage reusable profile photos, signatures, certificates (PDF/image), and documents locally with magic-byte/size/path-traversal validation, non-destructive photo cropping, and deletion reference warnings.
- **Playwright PDF & `python-docx` Export**: Pixel-consistent selectable-text A4 PDF export (single-page and multi-page) and editable Word `.docx` generation with export history logs.
- **Cover Letter Studio**: Bilingual German (`de-DE`, DIN 5008 style) and English (`en-GB`) editor with live preview and PDF/DOCX export.
- **Local Backup & Restore**: Portable `.zip` archive export and atomic restoration of the entire SQLite database and `assets/` directory.
- **Packaged Windows Desktop App (Tauri 2)**: Bundled React UI, Rust process lifecycle supervisor (startup, `/health` polling, crash auto-restart, graceful shutdown), and PyInstaller Python backend (`TailorCV_0.1.0_x64-setup.exe`).

![TailorCV Dashboard](docs/screenshots/dashboard.png)

<details>
<summary>More Screenshots (Career Vault, Templates, My Resumes)</summary>

![Career Vault](docs/screenshots/career-vault.png)
![Templates](docs/screenshots/templates.png)
![My Resumes](docs/screenshots/my-resumes.png)

</details>

---

## Architecture Overview

TailorCV separates presentation, domain persistence, and desktop supervision cleanly:

```text
frontend/   -> React 19 + Vite + TypeScript + Tailwind CSS
backend/    -> Python 3.11+ + FastAPI + Pydantic v2 + SQLAlchemy + Alembic + Playwright + python-docx
src-tauri/  -> Tauri 2 + Rust desktop runtime & sidecar supervisor
scripts/    -> Build tooling (PyInstaller backend sidecar bundler)
docs/       -> Schema specification (v1.4.0), architecture docs, sample JSON fixtures
```

Read the full breakdown in [docs/architecture.md](docs/architecture.md) and [docs/resume-document-schema.md](docs/resume-document-schema.md).

---

## Prerequisites (Development & Source Builds)

- **Node.js** 20+ and **pnpm**
- **Python** 3.11+ (tested on Python 3.13)
- **Rust** (`rustup`, `cargo`) and Tauri 2 OS prerequisites:
  - **Windows**: WebView2 Runtime (built into Windows 11 / modern Windows 10) and MinGW/MSVC Rust toolchain
  - **macOS** *(untested builds)*: Xcode Command Line Tools
  - **Linux** *(untested builds)*: WebKitGTK & system Tauri dependencies

---

## Installation & Running

### Option A: Windows Desktop Installer

1. Build (or download from GitHub Releases): `src-tauri/target/release/bundle/nsis/TailorCV_0.1.0_x64-setup.exe`.
2. Run the installer (`currentUser` mode; no admin elevation or terminal required).
3. TailorCV automatically manages its bundled backend sidecar and initializes local data inside OS AppData (`%APPDATA%\com.tailorcv.desktop`).

### Option B: Run From Source (Web or Desktop Dev Mode)

1. **Optional Environment Override**:

   ```powershell
   Copy-Item .env.example .env
   ```

2. **Install & Run Backend Service**:

   ```powershell
   cd backend
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -m playwright install chromium
   .\.venv\Scripts\python.exe -m app.main
   ```

3. **Run Standalone Web Frontend** (in another terminal):

   ```powershell
   pnpm --dir frontend install
   pnpm dev:frontend
   ```

   Open `http://127.0.0.1:5173`.

4. **Run Tauri Desktop Shell in Dev Mode**:

   ```powershell
   pnpm install
   pnpm dev:desktop
   ```

### Option C: Build Windows Desktop Installer From Source

```powershell
# 1. Install PyInstaller in backend venv if not present
backend\.venv\Scripts\python.exe -m pip install pyinstaller

# 2. Bundle the Python backend sidecar binary
backend\.venv\Scripts\python.exe scripts\build_backend_sidecar.py

# 3. Build frontend + Rust runtime + NSIS setup executable
pnpm tauri build --bundles nsis
```

Output installer path:
`src-tauri/target/release/bundle/nsis/TailorCV_0.1.0_x64-setup.exe`

---

## Verification & Tests

- **Backend & Export Test Suite**:
  ```powershell
  backend\.venv\Scripts\python.exe -m pytest backend\tests -v
  ```
- **Frontend Typecheck & Production Build**:
  ```powershell
  pnpm --dir frontend build
  ```
- **Rust / Tauri Compilation Check**:
  ```powershell
  cargo check --manifest-path src-tauri\Cargo.toml
  ```

---

## Roadmap & Scope Notes

- **Claude Desktop MCP integration** is planned for the next phase and is intentionally **not** enabled yet (`capabilities.mcp_enabled = false`). The structured JSON schema and backend services are already designed to support it cleanly.
- Cross-platform macOS and Linux installers are architecturally supported, but only Windows (`x64`) installers have been built and verified to date.

## License

Released under the [MIT License](LICENSE).
