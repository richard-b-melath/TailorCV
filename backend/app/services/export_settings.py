from __future__ import annotations

import os
from pathlib import Path
import platform
import subprocess
from uuid import uuid4

from sqlalchemy.orm import Session

from app.core.events import publish_change_event
from app.core.paths import resolve_default_export_dir
from app.db.models import AppSetting
from app.schemas.settings import ExportLocationRead


EXPORT_DESTINATION_SETTING_KEY = "export_destination_dir"


class ExportLocationError(ValueError):
    """Raised when a configured export folder is invalid, missing, or unwritable."""


def _is_directory_writable(directory: Path) -> bool:
    if not directory.is_dir():
        return False
    probe = directory / f".tailorcv_write_probe_{uuid4().hex[:8]}"
    try:
        probe.write_bytes(b"ok")
        probe.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def open_directory_in_os(target: Path) -> None:
    """Open an existing folder in the user's native file manager."""
    resolved = target.resolve()
    if not resolved.is_dir():
        raise ExportLocationError(f"Directory does not exist: '{resolved}'.")
    system = platform.system().lower()
    if system == "windows":
        os.startfile(str(resolved))  # type: ignore[attr-defined]
    elif system == "darwin":
        subprocess.Popen(["open", str(resolved)])
    else:
        subprocess.Popen(["xdg-open", str(resolved)])


class ExportSettingsService:
    """Persist and validate the user's Download & Export destination directory."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def default_export_dir(self) -> Path:
        return resolve_default_export_dir()

    def _get_saved_custom_path(self) -> Path | None:
        row = self.db.get(AppSetting, EXPORT_DESTINATION_SETTING_KEY)
        if row is None or not row.value.strip():
            return None
        return Path(row.value.strip()).expanduser()

    def get_active_export_dir(self, *, ensure_exists: bool = False) -> Path:
        custom = self._get_saved_custom_path()
        target = custom if custom is not None else self.default_export_dir()
        try:
            resolved = target.resolve()
        except OSError as exc:
            raise ExportLocationError(f"Invalid export path '{target}': {exc}") from exc

        if ensure_exists:
            if resolved.exists() and not resolved.is_dir():
                raise ExportLocationError(
                    f"Export location '{resolved}' is a file, not a directory."
                )
            try:
                resolved.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ExportLocationError(
                    f"Cannot create export directory '{resolved}': {exc}"
                ) from exc
            if not _is_directory_writable(resolved):
                raise ExportLocationError(
                    f"Export directory '{resolved}' is not writable."
                )
        return resolved

    def read_export_location(self) -> ExportLocationRead:
        default_dir = self.default_export_dir()
        custom = self._get_saved_custom_path()
        is_default = custom is None
        active = custom if custom is not None else default_dir

        if is_default:
            try:
                active.mkdir(parents=True, exist_ok=True)
            except OSError:
                pass

        try:
            resolved = active.resolve()
        except OSError:
            resolved = active

        exists = resolved.is_dir()
        writable = _is_directory_writable(resolved) if exists else False
        return ExportLocationRead(
            export_dir=str(resolved),
            default_export_dir=str(default_dir),
            is_default=is_default,
            exists=exists,
            writable=writable,
        )

    def set_export_location(self, raw_path: str) -> ExportLocationRead:
        cleaned = raw_path.strip()
        if not cleaned or "\x00" in cleaned:
            raise ExportLocationError("Export directory path must not be empty.")

        candidate = Path(cleaned).expanduser()
        if candidate.exists() and not candidate.is_dir():
            raise ExportLocationError(
                f"Selected path '{candidate}' is a file, not a directory."
            )
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            resolved = candidate.resolve()
        except OSError as exc:
            raise ExportLocationError(
                f"Cannot access or create export directory '{candidate}': {exc}"
            ) from exc

        if not _is_directory_writable(resolved):
            raise ExportLocationError(
                f"Export directory '{resolved}' is not writable."
            )

        default_resolved = self.default_export_dir()
        if resolved == default_resolved:
            return self.reset_export_location()

        row = self.db.get(AppSetting, EXPORT_DESTINATION_SETTING_KEY)
        if row is None:
            row = AppSetting(key=EXPORT_DESTINATION_SETTING_KEY, value=str(resolved))
            self.db.add(row)
        else:
            row.value = str(resolved)
        self.db.commit()
        publish_change_event("settings", "updated", EXPORT_DESTINATION_SETTING_KEY)
        return self.read_export_location()

    def reset_export_location(self) -> ExportLocationRead:
        row = self.db.get(AppSetting, EXPORT_DESTINATION_SETTING_KEY)
        if row is not None:
            self.db.delete(row)
            self.db.commit()
            publish_change_event("settings", "reset", EXPORT_DESTINATION_SETTING_KEY)
        default_dir = self.default_export_dir()
        try:
            default_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ExportLocationError(
                f"Cannot initialize default export directory '{default_dir}': {exc}"
            ) from exc
        return self.read_export_location()

    def open_export_folder(self, requested_path: str | None = None) -> Path:
        active_root = self.get_active_export_dir(ensure_exists=True)
        if not requested_path or not requested_path.strip():
            target = active_root
        else:
            candidate = Path(requested_path.strip()).expanduser().resolve()
            if not candidate.is_relative_to(active_root):
                raise ExportLocationError(
                    "Requested folder is outside the configured export directory."
                )
            target = candidate

        open_directory_in_os(target)
        return target
