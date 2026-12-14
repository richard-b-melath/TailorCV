from __future__ import annotations

from pydantic import BaseModel, ConfigDict


class BackupRestoreSummary(BaseModel):
    model_config = ConfigDict(extra="forbid")

    restored: bool
    format_version: str
    restored_counts: dict[str, int]
    restored_asset_files: int
