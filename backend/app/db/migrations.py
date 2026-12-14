from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from app.core.config import BACKEND_DIR, get_settings
from app.db.session import get_engine


def _build_alembic_config() -> Config:
    settings = get_settings()
    alembic_ini = BACKEND_DIR / "alembic.ini"
    alembic_dir = BACKEND_DIR / "alembic"
    cfg = Config(str(alembic_ini))
    cfg.set_main_option("script_location", str(alembic_dir))
    cfg.set_main_option("sqlalchemy.url", settings.database_url)
    return cfg


def run_migrations() -> str:
    """Ensure directories exist, apply pending Alembic migrations, and return head revision."""
    settings = get_settings()
    settings.paths.ensure_all()
    cfg = _build_alembic_config()
    command.upgrade(cfg, "head")
    return get_current_revision() or "unknown"


def get_current_revision() -> str | None:
    """Read the current Alembic revision from the SQLite database."""
    engine = get_engine()
    with engine.connect() as conn:
        context = MigrationContext.configure(conn)
        return context.get_current_revision()


def get_head_revision() -> str | None:
    cfg = _build_alembic_config()
    script = ScriptDirectory.from_config(cfg)
    return script.get_current_head()
