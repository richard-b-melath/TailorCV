from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import reset_db_state
from app.main import create_app


def test_backend_startup_health_and_empty_documents(tmp_path: Path, monkeypatch) -> None:
    data_dir = tmp_path / "tailorcv-data"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_db_state()

    try:
        app = create_app()
        with TestClient(app) as client:
            health_res = client.get("/api/health")
            assert health_res.status_code == 200
            health = health_res.json()
            assert health["status"] == "ok"
            assert health["app_name"] == "TailorCV"
            assert health["directories_ready"] is True
            assert health["database"]["connected"] is True
            assert health["database"]["revision"] == "0007_application_projects_and_mcp_full"
            assert health["database"]["revision"] == health["database"]["head_revision"]

            root_health_res = client.get("/health")
            assert root_health_res.status_code == 200
            assert root_health_res.json()["status"] == "ok"

            info_res = client.get("/api/system/info")
            assert info_res.status_code == 200
            info = info_res.json()
            assert info["tagline"] == "One career profile. Every opportunity."
            assert info["capabilities"]["mcp_enabled"] is True
            assert info["capabilities"]["document_rendering_enabled"] is True
            assert info["capabilities"]["offline_ready"] is True

            docs_res = client.get("/api/documents/recent")
            assert docs_res.status_code == 200
            assert docs_res.json() == {"items": [], "total": 0}

        for subdir in ("db", "vault", "assets", "resumes", "exports", "templates", "logs"):
            assert (data_dir / subdir).is_dir()
        assert (data_dir / "db" / "tailorcv.db").is_file()
    finally:
        reset_db_state()
        get_settings.cache_clear()
