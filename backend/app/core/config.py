from __future__ import annotations

from functools import lru_cache
import ipaddress
from pathlib import Path
import sys
from typing import Annotated

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from app.core.paths import AppPaths, resolve_default_data_dir

IS_FROZEN = bool(getattr(sys, "frozen", False))
if IS_FROZEN and hasattr(sys, "_MEIPASS"):
    BACKEND_DIR = Path(sys._MEIPASS).resolve()
    REPO_ROOT = BACKEND_DIR
else:
    BACKEND_DIR = Path(__file__).resolve().parents[2]
    REPO_ROOT = BACKEND_DIR.parent

DEFAULT_CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "tauri://localhost",
    "http://tauri.localhost",
    "https://tauri.localhost",
]


class Settings(BaseSettings):
    """Application settings loaded from environment variables or .env files."""

    model_config = SettingsConfigDict(
        env_prefix="TAILORCV_",
        env_file=(str(REPO_ROOT / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "TailorCV"
    app_version: str = "0.1.0"
    tagline: str = "One career profile. Every opportunity."
    env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    log_level: str = "info"
    data_dir: Path | None = None
    ipc_token: str | None = None
    require_auth: bool = True
    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: list(DEFAULT_CORS_ORIGINS)
    )

    @field_validator("data_dir", "ipc_token", mode="before")
    @classmethod
    def _empty_str_to_none(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    @field_validator("host", mode="before")
    @classmethod
    def _validate_loopback_host(cls, value: object) -> str:
        raw = str(value or "127.0.0.1").strip() or "127.0.0.1"
        if raw.lower() in {"localhost", "::1"}:
            return raw
        try:
            ip = ipaddress.ip_address(raw)
            if ip.is_loopback:
                return raw
        except ValueError:
            pass
        raise ValueError(
            "TailorCV backend must bind to a loopback host (127.0.0.1, ::1, or localhost)."
        )

    @property
    def effective_require_auth(self) -> bool:
        """Enforce local IPC authentication in production and any non-dev/test mode."""
        if self.env.strip().lower() not in {"development", "dev", "test"}:
            return True
        return bool(self.require_auth)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _parse_cors_origins(cls, value: object) -> list[str]:
        if value is None:
            return list(DEFAULT_CORS_ORIGINS)
        if isinstance(value, str):
            origins = [item.strip() for item in value.split(",") if item.strip()]
            return origins or list(DEFAULT_CORS_ORIGINS)
        if isinstance(value, list):
            return [str(item).strip() for item in value if str(item).strip()]
        return list(DEFAULT_CORS_ORIGINS)

    @property
    def paths(self) -> AppPaths:
        root = self.data_dir if self.data_dir is not None else resolve_default_data_dir(self.app_name)
        return AppPaths.from_root(root)

    @property
    def database_url(self) -> str:
        db_path = self.paths.db_file.as_posix()
        return f"sqlite:///{db_path}"


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """Return cached settings instance."""
    return Settings()
