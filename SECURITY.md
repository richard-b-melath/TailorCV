# Security Policy

## Local-First Privacy & Storage Boundary

TailorCV runs locally on your machine with no cloud synchronization, user telemetry, or external upload endpoints:

- **Local Storage Locations**: User Career Vault data, Application Projects, structured resumes, version snapshots, cover letters, template customizations, and Asset Library metadata reside in SQLite (`db/tailorcv.db`), while uploaded files and logs live alongside it inside the OS application data directory (`--data-dir` / `TAILORCV_DATA_DIR`, e.g., `%APPDATA%\com.tailorcv.desktop` in Windows desktop mode or `%LOCALAPPDATA%\TailorCV` in standalone backend mode). Exported PDFs/DOCXs go to `Documents/TailorCV/Exports` (or your configured export folder).
- **At-Rest Protection**: SQLite and local files are stored unencrypted on disk; their confidentiality relies on operating-system user-account permissions and any OS full-disk encryption (BitLocker, FileVault, LUKS) enabled by the user.

## MCP Permissions & External AI Provider Risk

- **Full Read/Write/Delete Surface (Not Read-Only)**: TailorCV's STDIO MCP server (`backend/mcp_server`) exposes **`122` tools across `12` domains** (`26` read, `28` create, `45` update, `23` delete/detach), plus `8` read-only resources and `2` resource templates covering Career Vault, resumes, structured document editing, layout/typography, templates, application projects, Asset Library files, cover letters, version snapshots, document exports (PDF/DOCX and opening the export folder), and export-location settings.
- **Explicit Confirmation Guards**:
  - `populate_career_vault` requires `mode="preview"` (issuing a SHA-256 `preview_token`) followed by `mode="apply"` with `preview_token` and `user_confirmed=True`.
  - All `18` destructive `delete_*` tools abort unless `confirm_delete=True` (`delete_asset` also enforces `409 Conflict` reference checks unless `force=True`).
  - `restore_resume_version` aborts unless `confirm_restore=True`.
  - No raw SQL, arbitrary shell execution, or unrestricted local filesystem tools exist.
- **External AI Client Warning**: Connecting an external AI client (such as Claude Desktop) grants that client access to all `122` MCP operations exposed by TailorCV. Workspace data retrieved by MCP tools or resources during your session is transmitted through that client to its AI provider (e.g., Anthropic) and processed according to that provider's policies.

## Loopback Binding, `runtime.json` & IPC Authentication

- **Loopback-Only Binding**: `Settings` enforces loopback hosts (`127.0.0.1`, `::1`, `localhost`) and rejects wildcard bindings (`0.0.0.0`).
- **Per-Session `X-TailorCV-Token`**: Each session generates a fresh 256-bit random token verified via constant-time `hmac.compare_digest`. Production and non-dev/test environments always enforce authentication regardless of `TAILORCV_REQUIRE_AUTH`. Weak manual tokens (`< 32` chars, whitespace, or low entropy) are rejected and replaced automatically.
- **Restricted Runtime Discovery (`runtime.json`)**: Active port, PID, `base_url`, `data_dir`, and session token are written atomically to `<data_dir>/runtime.json` with current-user-only permissions (`icacls` current-user SID ACL without inheritance on Windows; `0o600` on POSIX), verified by PID liveness on read, and deleted on graceful exit.
- **Minimal `/health` Endpoint**: `/health` reports only `{"status": "ok"|"degraded", "service": "tailorcv"}` with zero paths, PII, or tokens.
- **Scoped CORS & Desktop CSP**: FastAPI restricts methods/headers explicitly and scopes production CORS origins to `tauri://localhost` and `http(s)://tauri.localhost`. Tauri enforces a Content Security Policy blocking external network fetches and inline scripts (`script-src 'self'`).

## Built-In Input, File & Diagnostic Protections

- **Asset Library Validation** (`backend/app/services/assets.py`): Enforces extension allowlists (`.png`, `.jpg`, `.jpeg`, `.webp`, plus `.pdf` for certificates/other documents), binary magic-byte checks, a 10 MB upload cap, filename sanitization, path-traversal checks (`is_relative_to(assets_dir)`), and `409 Conflict` reference protection on delete.
- **Backup Archive Restoration** (`backend/app/services/backup.py`): Enforces a 50 MB ZIP archive cap and rejects Zip Slip traversal or absolute paths.
- **Diagnostic & Log Redaction** (`backend/app/services/mcp_diagnostics.py`, `backend/mcp_server/logging_setup.py`): Strips `X-TailorCV-Token`, Bearer/hex tokens, email addresses, home directory paths (`%USERPROFILE%` / `~`), and OS usernames from MCP logs, diagnostic UI outputs, and copied diagnostic reports. Isolated diagnostic write checks run strictly inside disposable temporary databases (`tempfile.TemporaryDirectory`).

## Reporting a Vulnerability

If you discover a security vulnerability (such as path traversal, unsafe archive extraction, CSP bypass, token leakage, or packaging privilege issues), please open a private security advisory on GitHub or contact the maintainers directly rather than posting exploit details in a public issue.
