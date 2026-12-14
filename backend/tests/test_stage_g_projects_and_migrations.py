from __future__ import annotations

from pathlib import Path
from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from app.core.config import BACKEND_DIR
from app.core.security import build_session_auth_state
from app.main import create_app
from app.schemas.career_vault import PersonalInfoPayload
from app.services.career_vault import CareerVaultService
from fastapi.testclient import TestClient


def test_alembic_0007_upgrade_preserves_existing_0006_data_and_backup_roundtrip(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = tmp_path / "upgrade-check"
    db_dir = data_dir / "db"
    db_dir.mkdir(parents=True, exist_ok=True)
    db_file = db_dir / "tailorcv.db"

    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    monkeypatch.setenv("TAILORCV_ENV", "production")
    monkeypatch.setenv("TAILORCV_REQUIRE_AUTH", "true")

    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    cfg.set_main_option("sqlalchemy.url", f"sqlite:///{db_file.as_posix()}")

    # Start at Stage 8 (0006) schema and seed records directly before upgrading to 0007
    command.upgrade(cfg, "0006_stage8_management_exports")
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    with engine.begin() as conn:
        conn.exec_driver_sql(
            """
            INSERT INTO resume_documents
            (id, title, template, language, status, schema_version, document_version, document_json, created_at, updated_at)
            VALUES (
              'res-legacy-1', 'Existing CV', 'modern', 'de-DE', 'draft', '1.4.0', 2,
              '{"resume_id":"res-legacy-1","schema_version":"1.4.0","document_version":2,"template":"modern","language":"de-DE","metadata":{"title":"Existing CV","target_role":"","target_company":"","status":"draft","notes":"","tags":[]},"sections":[]}',
              '2026-12-01T10:00:00Z', '2026-12-01T10:00:00Z'
            )
            """
        )
    engine.dispose()

    # Now upgrade to head (0007)
    command.upgrade(cfg, "head")

    inspector = inspect(create_engine(f"sqlite:///{db_file.as_posix()}"))
    assert "application_projects" in inspector.get_table_names()
    resume_cols = {c["name"] for c in inspector.get_columns("resume_documents")}
    assert "project_id" in resume_cols
    version_cols = {c["name"] for c in inspector.get_columns("resume_versions")}
    assert "origin" in version_cols
    tpl_cols = {c["name"] for c in inspector.get_columns("template_configs")}
    assert {"base_template_id", "is_custom", "name", "description"}.issubset(tpl_cols)
    cl_cols = {c["name"] for c in inspector.get_columns("cover_letters")}
    assert {"project_id", "formatting_json"}.issubset(cl_cols)

    # Verify legacy row is readable via FastAPI + backup/restore includes Application Projects
    from app.core.config import get_settings

    get_settings.cache_clear()
    app = create_app()
    auth_state = build_session_auth_state(get_settings())
    app.state.auth_state = auth_state
    headers = {"X-TailorCV-Token": auth_state.token, "X-TailorCV-Client": "mcp"}

    with TestClient(app) as client:
        res_get = client.get("/api/resumes/res-legacy-1", headers=headers)
        assert res_get.status_code == 200
        assert res_get.json()["metadata"]["title"] == "Existing CV"
        assert res_get.json()["project_id"] is None

        # Create Application Project, associate existing resume, export backup, wipe & restore
        proj = client.post(
            "/api/projects",
            headers=headers,
            json={"name": "Siemens AI Intern", "company": "Siemens"},
        ).json()
        client.post(
            f"/api/projects/{proj['id']}/resumes",
            headers=headers,
            json={"document_id": "res-legacy-1"},
        )
        bkp = client.get("/api/backup/export", headers=headers)
        assert bkp.status_code == 200

        # Restore backup cleanly
        restore_resp = client.post(
            "/api/backup/restore",
            headers=headers,
            files={"file": ("backup.zip", bkp.content, "application/zip")},
        )
        assert restore_resp.status_code == 200
        assert restore_resp.json()["restored_counts"]["application_projects"] == 1
