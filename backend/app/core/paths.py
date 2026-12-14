from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from platformdirs import user_data_dir, user_documents_dir


@dataclass(frozen=True)
class AppPaths:
    """Resolved cross-platform local application data directories."""

    root: Path
    db_dir: Path
    db_file: Path
    vault_dir: Path
    assets_dir: Path
    resumes_dir: Path
    exports_dir: Path
    templates_dir: Path
    logs_dir: Path
    runtime_file: Path

    @classmethod
    def from_root(cls, root: Path) -> "AppPaths":
        resolved_root = root.expanduser().resolve()
        db_dir = resolved_root / "db"
        return cls(
            root=resolved_root,
            db_dir=db_dir,
            db_file=db_dir / "tailorcv.db",
            vault_dir=resolved_root / "vault",
            assets_dir=resolved_root / "assets",
            resumes_dir=resolved_root / "resumes",
            exports_dir=resolved_root / "exports",
            templates_dir=resolved_root / "templates",
            logs_dir=resolved_root / "logs",
            runtime_file=resolved_root / "runtime.json",
        )

    def ensure_all(self) -> None:
        """Create all local application directories if they do not exist."""
        for directory in (
            self.root,
            self.db_dir,
            self.vault_dir,
            self.assets_dir,
            self.resumes_dir,
            self.exports_dir,
            self.templates_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)

    def to_dict(self) -> dict[str, str]:
        return {
            "root": str(self.root),
            "db_dir": str(self.db_dir),
            "db_file": str(self.db_file),
            "vault_dir": str(self.vault_dir),
            "assets_dir": str(self.assets_dir),
            "resumes_dir": str(self.resumes_dir),
            "exports_dir": str(self.exports_dir),
            "templates_dir": str(self.templates_dir),
            "logs_dir": str(self.logs_dir),
        }


def resolve_default_data_dir(app_name: str = "TailorCV") -> Path:
    """Resolve the OS-standard local user data directory."""
    return Path(user_data_dir(appname=app_name, appauthor=False))


def resolve_default_export_dir(app_name: str = "TailorCV") -> Path:
    """Resolve the default user-facing export location (Documents/TailorCV/Exports)."""
    docs_raw = ""
    try:
        docs_raw = user_documents_dir() or ""
    except Exception:
        docs_raw = ""
    docs_dir = Path(docs_raw).expanduser() if docs_raw else (Path.home() / "Documents")
    return (docs_dir / app_name / "Exports").resolve()
