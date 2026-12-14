from __future__ import annotations

from datetime import datetime
from io import BytesIO
from pathlib import Path
import re
from urllib.parse import unquote

from docx import Document as WordDocument
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.core.paths import resolve_default_export_dir
from app.db.session import get_session_factory, reset_db_state
from app.main import create_app
from app.services.export_manager import ExportManagerService


def _setup_isolated_env(
    tmp_path: Path, monkeypatch, *, with_docs_dir: bool = True
) -> tuple[Path, Path]:
    data_dir = tmp_path / "tailorcv-data"
    docs_dir = tmp_path / "Documents"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    monkeypatch.delenv("TAILORCV_EXPORT_DIR", raising=False)
    if with_docs_dir:
        monkeypatch.setattr("app.core.paths.user_documents_dir", lambda: str(docs_dir))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir, docs_dir


def _seed_resume_and_cover_letter(client: TestClient) -> tuple[str, str]:
    vault_res = client.put(
        "/api/career-vault/personal-info",
        json={
            "first_name": "Elena",
            "last_name": "Weber",
            "professional_title": "Senior Software Engineer",
            "email": "elena@example.de",
            "phone": "+49 30 123456",
            "city": "Berlin",
            "country": "Germany",
        },
    )
    assert vault_res.status_code == 200

    resume_res = client.post(
        "/api/resumes",
        json={
            "title": "Software Engineer Lebenslauf",
            "template": "classic",
            "language": "de-DE",
            "seed_from_vault": True,
        },
    )
    assert resume_res.status_code == 201
    resume_id = resume_res.json()["resume_id"]

    cl_res = client.post(
        "/api/cover-letters",
        json={
            "title": "Anschreiben Cloud GmbH",
            "language": "de-DE",
            "company": "Cloud GmbH",
            "position": "Backend Engineer",
            "introduction": "Sehr geehrte Damen und Herren, ...",
            "body": "Mit mehrjaehriger Erfahrung in Python und FastAPI...",
            "prefill_from_vault": True,
        },
    )
    assert cl_res.status_code == 201
    cl_id = cl_res.json()["id"]
    return resume_id, cl_id


def test_default_export_location_resolution_and_reset(tmp_path: Path, monkeypatch) -> None:
    real_default = resolve_default_export_dir()
    assert real_default.parts[-2:] == ("TailorCV", "Exports")

    _, docs_dir = _setup_isolated_env(tmp_path, monkeypatch)
    expected_default = (docs_dir / "TailorCV" / "Exports").resolve()
    try:
        with TestClient(create_app()) as client:
            res = client.get("/api/settings/export-location")
            assert res.status_code == 200
            data = res.json()
            assert data["is_default"] is True
            assert data["writable"] is True
            assert data["exists"] is True
            assert Path(data["export_dir"]) == expected_default
            assert Path(data["default_export_dir"]) == expected_default
            assert expected_default.is_dir()

            custom_dir = tmp_path / "CustomExports"
            upd = client.put(
                "/api/settings/export-location",
                json={"export_dir": str(custom_dir)},
            )
            assert upd.status_code == 200
            upd_data = upd.json()
            assert upd_data["is_default"] is False
            assert Path(upd_data["export_dir"]) == custom_dir.resolve()
            assert custom_dir.is_dir()

            rst = client.post("/api/settings/export-location/reset")
            assert rst.status_code == 200
            rst_data = rst.json()
            assert rst_data["is_default"] is True
            assert Path(rst_data["export_dir"]) == expected_default
    finally:
        get_settings.cache_clear()
        reset_db_state()


def test_custom_export_location_persists_across_restart(tmp_path: Path, monkeypatch) -> None:
    _setup_isolated_env(tmp_path, monkeypatch)
    custom_dir = tmp_path / "Persistent Exports Folder"
    try:
        with TestClient(create_app()) as client:
            resume_id, _ = _seed_resume_and_cover_letter(client)
            upd = client.put(
                "/api/settings/export-location",
                json={"export_dir": str(custom_dir)},
            )
            assert upd.status_code == 200
            assert Path(upd.json()["export_dir"]) == custom_dir.resolve()

        # Simulate application restart by clearing cached settings & DB engine
        get_settings.cache_clear()
        reset_db_state()

        with TestClient(create_app()) as client2:
            after = client2.get("/api/settings/export-location")
            assert after.status_code == 200
            after_data = after.json()
            assert after_data["is_default"] is False
            assert Path(after_data["export_dir"]) == custom_dir.resolve()

            # Verify existing resume data remained completely intact
            resumes = client2.get("/api/resumes")
            assert resumes.status_code == 200
            assert any(r["resume_id"] == resume_id for r in resumes.json())
    finally:
        get_settings.cache_clear()
        reset_db_state()


def test_exports_create_timestamped_folders_without_overwrite_and_support_spaces_unicode(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_isolated_env(tmp_path, monkeypatch)
    special_root = (
        tmp_path / "Bewerbungen 2026" / "München & Zürich (Senior)"
    ).resolve()

    try:
        with TestClient(create_app()) as client:
            resume_id, cl_id = _seed_resume_and_cover_letter(client)

            set_res = client.put(
                "/api/settings/export-location",
                json={"export_dir": str(special_root)},
            )
            assert set_res.status_code == 200

            # 1. Resume PDF export
            pdf_resp = client.post(f"/api/resumes/{resume_id}/export/pdf")
            assert pdf_resp.status_code == 200
            assert pdf_resp.content.startswith(b"%PDF-")

            saved_pdf = Path(unquote(pdf_resp.headers["X-TailorCV-Export-Path"]))
            folder_pdf = Path(unquote(pdf_resp.headers["X-TailorCV-Export-Folder"]))
            assert saved_pdf.is_file()
            assert folder_pdf.is_dir()
            assert saved_pdf.parent == folder_pdf
            assert folder_pdf.parent == special_root
            assert re.fullmatch(r"\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}(?:_\d{2})?", folder_pdf.name)

            # 2. Resume DOCX export
            docx_resp = client.post(f"/api/resumes/{resume_id}/export/docx")
            assert docx_resp.status_code == 200
            doc = WordDocument(BytesIO(docx_resp.content))
            assert "Elena Weber" in "\n".join(p.text for p in doc.paragraphs)
            saved_docx = Path(unquote(docx_resp.headers["X-TailorCV-Export-Path"]))
            assert saved_docx.is_file()
            assert saved_docx.parent.parent == special_root

            # 3. Cover Letter PDF & DOCX exports
            cl_pdf = client.post(f"/api/cover-letters/{cl_id}/export/pdf")
            assert cl_pdf.status_code == 200
            assert cl_pdf.content.startswith(b"%PDF-")
            saved_cl_pdf = Path(unquote(cl_pdf.headers["X-TailorCV-Export-Path"]))
            assert saved_cl_pdf.is_file()
            assert saved_cl_pdf.parent.parent == special_root

            cl_docx = client.post(f"/api/cover-letters/{cl_id}/export/docx")
            assert cl_docx.status_code == 200
            saved_cl_docx = Path(unquote(cl_docx.headers["X-TailorCV-Export-Path"]))
            assert saved_cl_docx.is_file()
            assert saved_cl_docx.parent.parent == special_root

            # 4. Rapid / same-second collision handling must never overwrite files
            fixed_time = datetime(2026, 12, 13, 11, 8, 31)
            session_factory = get_session_factory()
            with session_factory() as db:
                mgr = ExportManagerService(db)
                dir1 = mgr.create_export_session_dir(timestamp=fixed_time)
                dir2 = mgr.create_export_session_dir(timestamp=fixed_time)
                assert dir1.name == "2026-12-13_11-08-31"
                assert dir2.name == "2026-12-13_11-08-31_02"
                assert dir1 != dir2

                item1 = mgr.record_and_save_export(
                    document_id=resume_id,
                    document_type="resume",
                    document_title="Collision Check",
                    export_format="pdf",
                    template_id="classic",
                    document_version=1,
                    content=b"%PDF-first",
                    session_dir=dir1,
                )
                item2 = mgr.record_and_save_export(
                    document_id=resume_id,
                    document_type="resume",
                    document_title="Collision Check",
                    export_format="pdf",
                    template_id="classic",
                    document_version=1,
                    content=b"%PDF-second",
                    session_dir=dir1,
                )
                assert item1.filename == "Collision_Check_v1.pdf"
                assert item2.filename == "Collision_Check_v1_2.pdf"
                assert Path(item1.saved_path).read_bytes() == b"%PDF-first"
                assert Path(item2.saved_path).read_bytes() == b"%PDF-second"

            # 5. Export history preserves saved_path & folder_path and serves download
            hist = client.get(f"/api/resumes/{resume_id}/exports")
            assert hist.status_code == 200
            entries = hist.json()
            assert len(entries) >= 2
            assert all(e["saved_path"] and e["folder_path"] for e in entries)

            dl = client.get(entries[0]["download_url"])
            assert dl.status_code == 200
            assert len(dl.content) > 0
    finally:
        get_settings.cache_clear()
        reset_db_state()


def test_invalid_or_inaccessible_export_locations_fail_cleanly(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_isolated_env(tmp_path, monkeypatch)
    blocking_file = tmp_path / "not-a-folder.txt"
    blocking_file.write_text("file content", encoding="utf-8")

    try:
        with TestClient(create_app()) as client:
            resume_id, cl_id = _seed_resume_and_cover_letter(client)

            # Empty path rejected
            bad_empty = client.put(
                "/api/settings/export-location", json={"export_dir": "   "}
            )
            assert bad_empty.status_code in (400, 422)

            # Existing file path rejected
            bad_file = client.put(
                "/api/settings/export-location", json={"export_dir": str(blocking_file)}
            )
            assert bad_file.status_code == 400

            # Valid custom directory accepted, then simulate permission/inaccessibility during export
            unwritable_dir = tmp_path / "ReadOnlyTarget"
            ok = client.put(
                "/api/settings/export-location",
                json={"export_dir": str(unwritable_dir)},
            )
            assert ok.status_code == 200

            monkeypatch.setattr(
                "app.services.export_settings._is_directory_writable",
                lambda _dir: False,
            )

            fail_pdf = client.post(f"/api/resumes/{resume_id}/export/pdf")
            assert fail_pdf.status_code == 400
            assert "not writable" in fail_pdf.json()["detail"].lower()

            fail_cl = client.post(f"/api/cover-letters/{cl_id}/export/docx")
            assert fail_cl.status_code == 400
    finally:
        get_settings.cache_clear()
        reset_db_state()


def test_open_folder_endpoint_validates_and_invokes_os_launcher(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_isolated_env(tmp_path, monkeypatch)
    opened_paths: list[Path] = []
    monkeypatch.setattr(
        "app.services.export_settings.open_directory_in_os",
        lambda target: opened_paths.append(target),
    )

    try:
        with TestClient(create_app()) as client:
            resume_id, _ = _seed_resume_and_cover_letter(client)
            pdf_resp = client.post(f"/api/resumes/{resume_id}/export/pdf")
            assert pdf_resp.status_code == 200
            folder_pdf = Path(unquote(pdf_resp.headers["X-TailorCV-Export-Folder"]))

            # Open active root
            res_root = client.post("/api/settings/export-location/open", json={})
            assert res_root.status_code == 200
            assert res_root.json()["opened"] is True

            # Open specific timestamped folder inside root
            res_sub = client.post(
                "/api/settings/export-location/open",
                json={"path": str(folder_pdf)},
            )
            assert res_sub.status_code == 200
            assert Path(res_sub.json()["path"]) == folder_pdf.resolve()
            assert opened_paths[-1] == folder_pdf.resolve()

            # Reject path outside active export root
            outside = tmp_path / "OutsideSecret"
            outside.mkdir()
            res_bad = client.post(
                "/api/settings/export-location/open",
                json={"path": str(outside)},
            )
            assert res_bad.status_code == 400
    finally:
        get_settings.cache_clear()
        reset_db_state()
