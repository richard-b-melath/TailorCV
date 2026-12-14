from __future__ import annotations

from datetime import datetime
import os
from pathlib import Path
import re
from urllib.parse import quote
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.models import ExportHistoryRecord
from app.schemas.exports import ExportDocType, ExportFormat, ExportHistoryItem
from app.services.export_settings import ExportLocationError, ExportSettingsService


def _safe_export_filename(title: str, ext: str, suffix: str = "") -> str:
    slug = re.sub(r"[^A-Za-z0-9._-]+", "_", title.strip()).strip("_.") or "document"
    slug = slug[:80]
    suffix_part = f"_{suffix}" if suffix else ""
    return f"{slug}{suffix_part}.{ext}"


def build_export_headers(item: ExportHistoryItem) -> dict[str, str]:
    """Return ASCII-safe download and location headers for exported files."""
    headers = {
        "Content-Disposition": f'attachment; filename="{item.filename}"',
        "X-TailorCV-Export-Id": item.id,
    }
    if item.saved_path:
        headers["X-TailorCV-Export-Path"] = quote(item.saved_path, safe="")
    if item.folder_path:
        headers["X-TailorCV-Export-Folder"] = quote(item.folder_path, safe="")
    return headers


class ExportNotFoundError(LookupError):
    """Raised when an export history item or exported file is missing."""


class ExportManagerService:
    """Persist, track, and serve exported PDF and DOCX files in timestamped folders."""

    def __init__(self, db: Session, exports_dir: Path | None = None) -> None:
        self.db = db
        if exports_dir is not None:
            resolved = Path(exports_dir).expanduser()
            if resolved.exists() and not resolved.is_dir():
                raise ExportLocationError(f"Export location '{resolved}' is a file, not a directory.")
            resolved.mkdir(parents=True, exist_ok=True)
            self.exports_dir = resolved.resolve()
        else:
            env_override = os.environ.get("TAILORCV_EXPORT_DIR", "").strip()
            has_custom_setting = (
                ExportSettingsService(self.db)._get_saved_custom_path() is not None
            )
            if env_override and not has_custom_setting:
                resolved = Path(env_override).expanduser()
                resolved.mkdir(parents=True, exist_ok=True)
                self.exports_dir = resolved.resolve()
            else:
                self.exports_dir = ExportSettingsService(self.db).get_active_export_dir(
                    ensure_exists=True
                )

    def create_export_session_dir(
        self, *, timestamp: datetime | None = None, project_folder: str | None = None
    ) -> Path:
        """Create a collision-free local timestamp folder YYYY-MM-DD_HH-mm-ss inside exports_dir (or project subfolder)."""
        parent_dir = self.exports_dir
        if project_folder is not None and project_folder.strip():
            safe_folder = re.sub(r"[^A-Za-z0-9._-]+", "_", project_folder.strip()).strip("_.")
            if not safe_folder or safe_folder in {".", ".."}:
                raise ExportLocationError("Invalid application project export folder name.")
            parent_dir = (self.exports_dir / safe_folder[:120]).resolve()
            if not parent_dir.is_relative_to(self.exports_dir):
                raise ExportLocationError("Project export folder escapes configured export directory.")
            try:
                parent_dir.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ExportLocationError(
                    f"Cannot create project export folder '{parent_dir}': {exc}"
                ) from exc

        base_stamp = (timestamp or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S")
        candidate = (parent_dir / base_stamp).resolve()
        if not candidate.is_relative_to(parent_dir):
            raise ExportLocationError("Timestamped folder escapes configured export directory.")

        try:
            candidate.mkdir(parents=True, exist_ok=False)
            return candidate
        except FileExistsError:
            pass
        except OSError as exc:
            raise ExportLocationError(
                f"Cannot create timestamped export folder '{candidate}': {exc}"
            ) from exc

        for idx in range(2, 100):
            suffixed = (parent_dir / f"{base_stamp}_{idx:02d}").resolve()
            try:
                suffixed.mkdir(parents=True, exist_ok=False)
                return suffixed
            except FileExistsError:
                continue
            except OSError as exc:
                raise ExportLocationError(
                    f"Cannot create timestamped export folder '{suffixed}': {exc}"
                ) from exc

        fallback = (parent_dir / f"{base_stamp}_{uuid4().hex[:6]}").resolve()
        try:
            fallback.mkdir(parents=True, exist_ok=False)
        except OSError as exc:
            raise ExportLocationError(
                f"Cannot create timestamped export folder '{fallback}': {exc}"
            ) from exc
        return fallback

    def _resolve_unique_target(self, folder: Path, filename: str) -> Path:
        target = (folder / filename).resolve()
        if not target.is_relative_to(folder):
            raise ExportLocationError("Export filename escapes target session folder.")
        if not target.exists():
            return target

        stem = target.stem
        ext = target.suffix
        for idx in range(2, 1000):
            alt = (folder / f"{stem}_{idx}{ext}").resolve()
            if not alt.exists():
                return alt
        return (folder / f"{stem}_{uuid4().hex[:6]}{ext}").resolve()

    def _resolve_stored_path(self, stored_path: str) -> Path:
        raw = Path(stored_path)
        if raw.is_absolute():
            return raw.resolve()
        for root in (self.exports_dir, get_settings().paths.exports_dir):
            candidate = (root / raw).resolve()
            if candidate.is_relative_to(root.resolve()) and candidate.is_file():
                return candidate
        return (self.exports_dir / raw).resolve()

    def _to_item(self, rec: ExportHistoryRecord) -> ExportHistoryItem:
        resolved = self._resolve_stored_path(rec.storage_path)
        return ExportHistoryItem(
            id=rec.id,
            document_id=rec.document_id,
            document_type=rec.document_type,  # type: ignore[arg-type]
            document_title=rec.document_title,
            format=rec.format,  # type: ignore[arg-type]
            template_id=rec.template_id,
            document_version=rec.document_version,
            filename=rec.filename,
            file_size=rec.file_size,
            download_url=f"/api/exports/{rec.id}/file",
            saved_path=str(resolved),
            folder_path=str(resolved.parent),
            project_id=rec.project_id,
            created_at=rec.created_at,
        )

    def record_and_save_export(
        self,
        *,
        document_id: str,
        document_type: ExportDocType,
        document_title: str,
        export_format: ExportFormat,
        template_id: str,
        document_version: int,
        content: bytes,
        session_dir: Path | None = None,
        project_id: str | None = None,
        project_folder: str | None = None,
        filename_override: str | None = None,
    ) -> ExportHistoryItem:
        export_id = str(uuid4())
        if filename_override:
            base_filename = _safe_export_filename(Path(filename_override).stem, export_format)
        else:
            suffix = f"v{document_version}" if document_type == "resume" else ""
            base_filename = _safe_export_filename(document_title, export_format, suffix)

        if session_dir is not None:
            resolved_session = session_dir.resolve()
            if not resolved_session.is_relative_to(self.exports_dir):
                raise ExportLocationError(
                    "Export session folder is outside the configured export directory."
                )
            resolved_session.mkdir(parents=True, exist_ok=True)
        else:
            resolved_session = self.create_export_session_dir(project_folder=project_folder)

        # Release any read transaction opened while reading AppSetting before disk I/O.
        self.db.rollback()
        target = self._resolve_unique_target(resolved_session, base_filename)
        try:
            target.write_bytes(content)
        except OSError as exc:
            raise ExportLocationError(
                f"Failed writing export file '{target}': {exc}"
            ) from exc

        rec = ExportHistoryRecord(
            id=export_id,
            document_id=document_id,
            document_type=document_type,
            document_title=document_title,
            format=export_format,
            template_id=template_id,
            document_version=document_version,
            filename=target.name,
            storage_path=str(target),
            file_size=len(content),
            project_id=project_id,
        )
        self.db.add(rec)
        self.db.commit()
        self.db.refresh(rec)
        return self._to_item(rec)

    def list_exports(
        self,
        *,
        document_id: str | None = None,
        document_type: ExportDocType | None = None,
        project_id: str | None = None,
    ) -> list[ExportHistoryItem]:
        stmt = select(ExportHistoryRecord).order_by(ExportHistoryRecord.created_at.desc())
        if document_id:
            stmt = stmt.where(ExportHistoryRecord.document_id == document_id)
        if document_type:
            stmt = stmt.where(ExportHistoryRecord.document_type == document_type)
        if project_id:
            stmt = stmt.where(ExportHistoryRecord.project_id == project_id)
        rows = self.db.scalars(stmt).all()
        return [self._to_item(row) for row in rows]

    def get_export_item(self, export_id: str) -> ExportHistoryItem:
        rec = self.db.get(ExportHistoryRecord, export_id)
        if rec is None:
            raise ExportNotFoundError(f"Export record '{export_id}' not found.")
        return self._to_item(rec)

    def get_export_file(self, export_id: str) -> tuple[ExportHistoryRecord, Path]:
        rec = self.db.get(ExportHistoryRecord, export_id)
        if rec is None:
            raise ExportNotFoundError(f"Export record '{export_id}' not found.")
        disk_path = self._resolve_stored_path(rec.storage_path)
        if not disk_path.is_file():
            raise ExportNotFoundError(f"Exported file for '{export_id}' is missing on disk.")
        return rec, disk_path
