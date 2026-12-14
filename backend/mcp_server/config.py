from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path

from platformdirs import user_data_dir

from app.core.paths import resolve_default_data_dir
from app.core.runtime_discovery import RUNTIME_FILENAME


TAURI_BUNDLE_IDENTIFIER = "com.tailorcv.desktop"


def resolve_candidate_data_dirs(explicit_data_dir: Path | str | None = None) -> list[Path]:
    """Return candidate TailorCV data directories in strict precedence order.

    Never creates directories or SQLite files:
    1. Explicit `--data-dir` / `TAILORCV_DATA_DIR` when provided.
    2. Installed desktop Tauri AppData (`com.tailorcv.desktop`).
    3. Standalone local backend AppData (`TailorCV`).
    """
    raw_explicit = (
        str(explicit_data_dir).strip()
        if explicit_data_dir is not None
        else os.environ.get("TAILORCV_DATA_DIR", "").strip()
    )
    if raw_explicit:
        return [Path(raw_explicit).expanduser().resolve()]

    candidates: list[Path] = []
    # Windows Tauri `app_data_dir()` maps to %APPDATA%\com.tailorcv.desktop (Roaming).
    desktop_dir = Path(
        user_data_dir(
            appname=TAURI_BUNDLE_IDENTIFIER,
            appauthor=False,
            roaming=(os.name == "nt"),
        )
    ).resolve()
    candidates.append(desktop_dir)

    standalone_dir = resolve_default_data_dir("TailorCV").resolve()
    if standalone_dir not in candidates:
        candidates.append(standalone_dir)
    return candidates


def has_existing_runtime_or_db(data_dir: Path) -> bool:
    """Check whether a candidate directory contains runtime discovery or an existing DB."""
    return (data_dir / RUNTIME_FILENAME).is_file() or (data_dir / "db" / "tailorcv.db").is_file()


@dataclass(frozen=True)
class McpServerConfig:
    """Runtime configuration for the TailorCV STDIO MCP server."""

    explicit_data_dir: Path | None = None
    request_timeout_seconds: float = 10.0
    max_page_limit: int = 100

    @classmethod
    def from_env(cls, *, explicit_data_dir: str | Path | None = None) -> "McpServerConfig":
        raw_dir = (
            Path(explicit_data_dir).expanduser().resolve()
            if explicit_data_dir is not None and str(explicit_data_dir).strip()
            else (
                Path(os.environ["TAILORCV_DATA_DIR"].strip()).expanduser().resolve()
                if os.environ.get("TAILORCV_DATA_DIR", "").strip()
                else None
            )
        )
        return cls(explicit_data_dir=raw_dir)

    def candidate_data_dirs(self) -> list[Path]:
        return resolve_candidate_data_dirs(self.explicit_data_dir)
