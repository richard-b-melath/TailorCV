from __future__ import annotations

from datetime import datetime
from pydantic import BaseModel


class MinimalHealthResponse(BaseModel):
    status: str
    service: str = "tailorcv"


class DatabaseStatus(BaseModel):
    connected: bool
    engine: str
    file: str
    revision: str | None
    head_revision: str | None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    directories_ready: bool
    database: DatabaseStatus
    timestamp: datetime


class SystemCapabilities(BaseModel):
    mcp_enabled: bool
    document_rendering_enabled: bool
    offline_ready: bool


class SystemInfoResponse(BaseModel):
    app_name: str
    version: str
    tagline: str
    environment: str
    os_name: str
    python_version: str
    data_directories: dict[str, str]
    database: DatabaseStatus
    capabilities: SystemCapabilities
