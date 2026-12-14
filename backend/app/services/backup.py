from __future__ import annotations

from datetime import datetime, timezone
from io import BytesIO
import json
from pathlib import Path, PurePosixPath
import shutil
from typing import Any
import zipfile

from sqlalchemy import DateTime, delete, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import (
    AppSetting,
    ApplicationProjectRecord,
    AssetRecord,
    CareerAchievement,
    CareerAdditionalInfo,
    CareerCertification,
    CareerEducation,
    CareerEmployment,
    CareerLanguage,
    CareerPersonalInfo,
    CareerProfessionalSummary,
    CareerProject,
    CareerSoftSkill,
    CareerTechnicalSkill,
    CoverLetterRecord,
    DocumentRecord,
    ExportHistoryRecord,
    ResumeDocumentRecord,
    ResumeVersionRecord,
    TemplateConfigRecord,
)
from app.schemas.backup import BackupRestoreSummary


BACKUP_FORMAT_VERSION = "1.0.0"
MAX_BACKUP_ZIP_BYTES = 50 * 1024 * 1024  # 50 MB

BACKUP_MODELS: tuple[type[Any], ...] = (
    AppSetting,
    DocumentRecord,
    CareerPersonalInfo,
    CareerProfessionalSummary,
    CareerEmployment,
    CareerEducation,
    CareerTechnicalSkill,
    CareerSoftSkill,
    CareerProject,
    CareerCertification,
    CareerLanguage,
    CareerAchievement,
    CareerAdditionalInfo,
    ResumeDocumentRecord,
    ResumeVersionRecord,
    TemplateConfigRecord,
    AssetRecord,
    CoverLetterRecord,
    ApplicationProjectRecord,
    ExportHistoryRecord,
)


class BackupValidationError(ValueError):
    """Raised when an uploaded backup archive is corrupt, incomplete, or unsafe."""


def _serialize_row(model_cls: type[Any], row: Any) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for col in model_cls.__table__.columns:
        val = getattr(row, col.name)
        if isinstance(val, datetime):
            out[col.name] = val.isoformat()
        else:
            out[col.name] = val
    return out


def _deserialize_row(model_cls: type[Any], raw: dict[str, Any]) -> Any:
    kwargs: dict[str, Any] = {}
    for col in model_cls.__table__.columns:
        if col.name not in raw:
            continue
        val = raw[col.name]
        if isinstance(col.type, DateTime) and isinstance(val, str):
            parsed = datetime.fromisoformat(val)
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=timezone.utc)
            val = parsed
        kwargs[col.name] = val
    return model_cls(**kwargs)


def _validate_zip_member_name(name: str) -> PurePosixPath:
    if not name or "\x00" in name or "\\" in name or name.startswith("/"):
        raise BackupValidationError(f"Unsafe archive entry name: '{name}'.")
    pure = PurePosixPath(name)
    if pure.is_absolute() or ".." in pure.parts:
        raise BackupValidationError(f"Archive entry contains path traversal: '{name}'.")
    return pure


class LocalBackupService:
    """Create and restore full portable backups of SQLite database state and local asset files."""

    def __init__(self, db: Session, assets_dir: Path | None = None) -> None:
        self.db = db
        resolved_assets = assets_dir or get_settings().paths.assets_dir
        resolved_assets.mkdir(parents=True, exist_ok=True)
        self.assets_dir = resolved_assets.resolve()

    def export_backup_zip(self) -> tuple[bytes, str]:
        tables_payload: dict[str, list[dict[str, Any]]] = {}
        counts: dict[str, int] = {}

        for model_cls in BACKUP_MODELS:
            rows = list(self.db.scalars(select(model_cls)).all())
            serialized = [_serialize_row(model_cls, row) for row in rows]
            tables_payload[model_cls.__tablename__] = serialized
            counts[model_cls.__tablename__] = len(serialized)

        manifest = {
            "format_version": BACKUP_FORMAT_VERSION,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "app_name": "TailorCV",
            "table_counts": counts,
        }

        buf = BytesIO()
        with zipfile.ZipFile(buf, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("manifest.json", json.dumps(manifest, indent=2))
            zf.writestr("database.json", json.dumps({"tables": tables_payload}, indent=2))

            if self.assets_dir.is_dir():
                for file_path in sorted(self.assets_dir.rglob("*")):
                    if file_path.is_file():
                        rel = file_path.relative_to(self.assets_dir).as_posix()
                        zf.write(file_path, arcname=f"assets/{rel}")

        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        filename = f"tailorcv-backup-{stamp}.zip"
        return buf.getvalue(), filename

    def restore_backup_zip(self, content: bytes) -> BackupRestoreSummary:
        if not content:
            raise BackupValidationError("Uploaded backup archive is empty.")
        if len(content) > MAX_BACKUP_ZIP_BYTES:
            raise BackupValidationError("Backup archive exceeds 50 MB size limit.")

        try:
            zf = zipfile.ZipFile(BytesIO(content), mode="r")
        except zipfile.BadZipFile as exc:
            raise BackupValidationError("Invalid ZIP backup archive.") from exc

        with zf:
            member_names = zf.namelist()
            for name in member_names:
                _validate_zip_member_name(name)

            if "manifest.json" not in member_names or "database.json" not in member_names:
                raise BackupValidationError(
                    "Backup archive must contain 'manifest.json' and 'database.json'."
                )

            try:
                manifest = json.loads(zf.read("manifest.json").decode("utf-8"))
                db_bundle = json.loads(zf.read("database.json").decode("utf-8"))
            except Exception as exc:
                raise BackupValidationError("Could not parse backup metadata JSON.") from exc

            fmt_ver = str(manifest.get("format_version") or "")
            if fmt_ver != BACKUP_FORMAT_VERSION:
                raise BackupValidationError(
                    f"Unsupported backup format_version '{fmt_ver}'."
                )

            tables = db_bundle.get("tables")
            if not isinstance(tables, dict):
                raise BackupValidationError("Backup 'database.json' is missing 'tables'.")

            # Stage and validate all asset payloads before touching existing disk files or DB
            staged_assets: list[tuple[Path, bytes]] = []
            for name in member_names:
                if not name.startswith("assets/") or name.endswith("/"):
                    continue
                pure = _validate_zip_member_name(name)
                rel_asset = Path(*pure.parts[1:])
                dest_path = (self.assets_dir / rel_asset).resolve()
                if not dest_path.is_relative_to(self.assets_dir):
                    raise BackupValidationError(
                        f"Asset path '{name}' escapes managed Asset Library directory."
                    )
                staged_assets.append((dest_path, zf.read(name)))

            # Validate deserializable rows cleanly before mutating tables
            staged_rows: list[tuple[type[Any], list[Any]]] = []
            restored_counts: dict[str, int] = {}
            for model_cls in BACKUP_MODELS:
                table_name = model_cls.__tablename__
                raw_rows = tables.get(table_name, [])
                if not isinstance(raw_rows, list):
                    raise BackupValidationError(f"Invalid table payload for '{table_name}'.")
                instances = [_deserialize_row(model_cls, r) for r in raw_rows]
                staged_rows.append((model_cls, instances))
                restored_counts[table_name] = len(instances)

        # Atomic DB replace
        try:
            for model_cls in reversed(BACKUP_MODELS):
                self.db.execute(delete(model_cls))
            for _, instances in staged_rows:
                if instances:
                    self.db.add_all(instances)
            self.db.commit()
        except Exception as exc:
            self.db.rollback()
            raise BackupValidationError(f"Database restoration failed: {exc}") from exc

        # Replace managed asset files cleanly on disk
        if self.assets_dir.is_dir():
            for child in list(self.assets_dir.iterdir()):
                if child.is_dir():
                    shutil.rmtree(child)
                else:
                    child.unlink(missing_ok=True)
        for dest_path, asset_bytes in staged_assets:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            dest_path.write_bytes(asset_bytes)

        return BackupRestoreSummary(
            restored=True,
            format_version=fmt_ver,
            restored_counts=restored_counts,
            restored_asset_files=len(staged_assets),
        )
