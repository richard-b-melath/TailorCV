"""Build the standalone TailorCV backend sidecar binary for Tauri 2 using PyInstaller."""

from __future__ import annotations

import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys


REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
TAURI_BINARIES_DIR = REPO_ROOT / "src-tauri" / "binaries"


def detect_target_triple() -> str:
    try:
        out = subprocess.check_output(["rustc", "-vV"], text=True)
        for line in out.splitlines():
            if line.startswith("host:"):
                return line.split(":", 1)[1].strip()
    except Exception:
        pass

    system = platform.system().lower()
    machine = platform.machine().lower()
    if system == "windows":
        return "x86_64-pc-windows-gnu"
    if system == "darwin":
        return "aarch64-apple-darwin" if "arm" in machine or "aarch64" in machine else "x86_64-apple-darwin"
    return "aarch64-unknown-linux-gnu" if "aarch64" in machine else "x86_64-unknown-linux-gnu"


def main() -> int:
    target_triple = sys.argv[1] if len(sys.argv) > 1 else detect_target_triple()
    ext = ".exe" if "windows" in target_triple else ""
    sep = ";" if os.name == "nt" else ":"

    TAURI_BINARIES_DIR.mkdir(parents=True, exist_ok=True)
    dist_dir = BACKEND_DIR / "dist"
    build_dir = Path(__import__("tempfile").gettempdir()) / "tailorcv_pyinstaller_work"
    spec_dir = build_dir
    dist_dir.mkdir(parents=True, exist_ok=True)
    build_dir.mkdir(parents=True, exist_ok=True)

    binary_name = f"tailorcv-backend-{target_triple}"

    hidden_imports = [
        "uvicorn.logging",
        "uvicorn.loops",
        "uvicorn.loops.auto",
        "uvicorn.protocols",
        "uvicorn.protocols.http",
        "uvicorn.protocols.http.auto",
        "uvicorn.protocols.websockets",
        "uvicorn.protocols.websockets.auto",
        "uvicorn.lifespan",
        "uvicorn.lifespan.on",
        "sqlalchemy.dialects.sqlite",
        "sqlalchemy.sql.default_comparator",
        "alembic",
        "alembic.config",
        "alembic.runtime.migration",
        "alembic.script",
        "logging.config",
        "multipart",
        "python_multipart",
        "docx",
        "lxml",
        "lxml.etree",
        "playwright",
        "playwright.sync_api",
        "pydantic_settings",
        "platformdirs",
        "app.db.models",
        "mcp",
        "mcp.server.fastmcp",
        "mcp.client.stdio",
        "mcp_server",
        "mcp_server.server",
    ]

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--noconsole",
        "--name",
        binary_name,
        "--distpath",
        str(dist_dir),
        "--workpath",
        str(build_dir / "pyinstaller"),
        "--specpath",
        str(spec_dir),
        "--paths",
        str(BACKEND_DIR),
        "--add-data",
        f"{BACKEND_DIR / 'alembic.ini'}{sep}.",
        "--add-data",
        f"{BACKEND_DIR / 'alembic'}{sep}alembic",
        "--collect-submodules",
        "app",
        "--collect-submodules",
        "mcp_server",
        "--collect-submodules",
        "mcp.server",
        "--collect-submodules",
        "mcp.client",
        "--collect-submodules",
        "mcp.shared",
        "--collect-submodules",
        "mcp.types",
        "--exclude-module",
        "mcp.cli",
        "--collect-data",
        "docx",
        "--collect-submodules",
        "playwright",
    ]
    for mod in hidden_imports:
        cmd.extend(["--hidden-import", mod])

    cmd.append(str(BACKEND_DIR / "app" / "main.py"))

    print("Running:", " ".join(cmd))
    subprocess.check_call(cmd, cwd=str(BACKEND_DIR))

    built_exe = dist_dir / f"{binary_name}{ext}"
    if not built_exe.is_file():
        raise FileNotFoundError(f"Expected PyInstaller output at {built_exe}")

    dest_exe = TAURI_BINARIES_DIR / f"{binary_name}{ext}"
    shutil.copy2(built_exe, dest_exe)
    size_mb = dest_exe.stat().st_size / (1024 * 1024)
    print(f"Sidecar ready: {dest_exe} ({size_mb:.1f} MB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
