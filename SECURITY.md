# Security Policy

## Local-First Data Model

TailorCV operates offline by default:

- User profile data, structured resumes, version snapshots, cover letters, and template customizations reside in a local SQLite database inside the operating system's user application data directory (e.g., `%APPDATA%\com.tailorcv.desktop` on Windows in packaged desktop mode, or `%LOCALAPPDATA%\TailorCV` in standalone backend mode).
- FastAPI binds strictly to `127.0.0.1` (loopback only).
- Exported PDFs/DOCXs embed local Asset Library images directly in memory/files without external network fetches.

## Built-In File & Archive Protections

- **Asset Library Validation** (`backend/app/services/assets.py`):
  - Enforces strict file extension allowlists (`.png`, `.jpg`, `.jpeg`, `.webp`, plus `.pdf` only for certificates/other documents).
  - Verifies binary magic bytes against the declared extension and content type.
  - Enforces a 10 MB upload cap, sanitizes filenames, rejects path traversal (`..`, `/`, `\`, null bytes), and checks `is_relative_to(assets_dir)` on every disk read/write/delete.
  - Blocks deletion of referenced assets (`409 Conflict`) unless explicitly forced.
- **Backup Archive Restoration** (`backend/app/services/backup.py`):
  - Enforces a 50 MB archive cap and validates every ZIP member path against Zip Slip traversal and absolute paths before staging database rows or asset files.

## Reporting a Vulnerability

If you discover a security vulnerability (such as path traversal, unsafe archive extraction, XSS/injection in HTML rendering, or packaging privilege issues), please open a private security advisory on GitHub or contact the maintainers directly rather than posting exploit details in a public issue.
