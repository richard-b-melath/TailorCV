from __future__ import annotations

from copy import deepcopy
from io import BytesIO
from pathlib import Path

from docx import Document as WordDocument
from fastapi.testclient import TestClient
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import get_settings
from app.db.models import ResumeDocumentRecord
from app.db.session import get_session_factory, reset_db_state
from app.main import create_app


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-bugfix01-test"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    monkeypatch.setenv("TAILORCV_EXPORT_DIR", str(data_dir / "exports"))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def test_empty_vault_underscore_title_never_leaks_into_preview_pdf_or_docx(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            created = client.post(
                "/api/resumes",
                json={
                    "title": "Jordan_Alex_Sample",
                    "template": "classic",
                    "language": "de-DE",
                    "seed_from_vault": True,
                },
            )
            assert created.status_code == 201
            rid = created.json()["resume_id"]

            # Add summary body so PDF/DOCX have real document content
            sum_sec = client.post(
                f"/api/resumes/{rid}/sections",
                json={"section_type": "summary", "title": "Summary"},
            ).json()["sections"][0]["id"]
            client.post(
                f"/api/resumes/{rid}/sections/{sum_sec}/blocks",
                json={
                    "element_type": "paragraph",
                    "content": {"text": "Distributed backend engineering portfolio."},
                },
            )

            # Switch across all four templates — filename/title must never render as candidate name
            for tpl in ("classic", "modern", "minimal", "professional"):
                sw = client.patch(f"/api/resumes/{rid}", json={"template": tpl})
                assert sw.status_code == 200
                prev = client.get(f"/api/resumes/{rid}/preview").json()
                assert "tcv-name" not in prev["header_html"]
                assert "Jordan_Alex_Sample" not in prev["header_html"]
                assert "Jordan Alex Sample" not in prev["header_html"]

                ad_hoc = client.post(
                    "/api/resumes/render-preview",
                    json={"document": sw.json()},
                ).json()
                assert "Jordan_Alex_Sample" not in ad_hoc["header_html"]

            pdf_res = client.post(f"/api/resumes/{rid}/export/pdf")
            assert pdf_res.status_code == 200
            assert pdf_res.content.startswith(b"%PDF-")

            docx_res = client.post(f"/api/resumes/{rid}/export/docx")
            assert docx_res.status_code == 200
            word = WordDocument(BytesIO(docx_res.content))
            docx_text = "\n".join(p.text for p in word.paragraphs)
            assert "Jordan_Alex_Sample" not in docx_text
            assert "Jordan Alex Sample" not in docx_text
            assert "Distributed backend engineering portfolio." in docx_text
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_populated_vault_rename_manual_edit_and_legacy_draft_repair(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            # 1. Populated Career Vault Personal Information
            client.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Jordan",
                    "last_name": "Alex Sample",
                    "professional_title": "Systems Engineer",
                    "email": "jordan.sample@example.org",
                    "city": "Munich",
                    "country": "Germany",
                },
            )

            # 2. Resume created with underscored title uses Career Vault Full Name (both seeded and unseeded)
            seeded = client.post(
                "/api/resumes",
                json={
                    "title": "Jordan_Alex_Sample_AlpenTech",
                    "template": "modern",
                    "language": "en-GB",
                    "seed_from_vault": True,
                },
            ).json()
            rid = seeded["resume_id"]
            assert seeded["sections"][0]["blocks"][0]["content"]["text"] == "Jordan Alex Sample"

            # Unseeded resume with no header section still resolves Career Vault name, never metadata.title
            unseeded = client.post(
                "/api/resumes",
                json={
                    "title": "Internal_Draft_With_Underscores",
                    "template": "classic",
                    "language": "de-DE",
                    "seed_from_vault": False,
                },
            ).json()
            unseeded_prev = client.get(f"/api/resumes/{unseeded['resume_id']}/preview").json()
            assert "Jordan Alex Sample" in unseeded_prev["header_html"]
            assert "Internal_Draft_With_Underscores" not in unseeded_prev["header_html"]

            # 3. Renaming internal resume title leaves displayed candidate name untouched across all 4 templates
            renamed = client.patch(
                f"/api/resumes/{rid}",
                json={"title": "Renamed_Target_Company_2026"},
            ).json()
            assert renamed["metadata"]["title"] == "Renamed_Target_Company_2026"

            for tpl in ("classic", "modern", "minimal", "professional"):
                client.patch(f"/api/resumes/{rid}", json={"template": tpl})
                prev = client.get(f"/api/resumes/{rid}/preview").json()
                assert "Jordan Alex Sample" in prev["header_html"]
                assert "Renamed_Target_Company_2026" not in prev["header_html"]

            # 4. Export PDF & DOCX preserve Career Vault name and exclude internal title
            pdf_res = client.post(f"/api/resumes/{rid}/export/pdf")
            assert pdf_res.status_code == 200
            assert pdf_res.content.startswith(b"%PDF-")

            docx_res = client.post(f"/api/resumes/{rid}/export/docx")
            assert docx_res.status_code == 200
            word = WordDocument(BytesIO(docx_res.content))
            docx_text = "\n".join(p.text for p in word.paragraphs)
            assert "Jordan Alex Sample" in docx_text
            assert "Renamed_Target_Company_2026" not in docx_text

            # 5. Manually edited candidate name is never overwritten by Career Vault or renames
            doc_manual = client.get(f"/api/resumes/{rid}").json()
            doc_manual["sections"][0]["blocks"][0]["content"]["text"] = "Dr. Jordan A. Sample"
            client.put(f"/api/resumes/{rid}/document", json=doc_manual)
            client.patch(
                f"/api/resumes/{rid}",
                json={"title": "Yet_Another_Filename_Slug", "template": "minimal"},
            )
            manual_prev = client.get(f"/api/resumes/{rid}/preview").json()
            assert "Dr. Jordan A. Sample" in manual_prev["header_html"]
            assert "Yet_Another_Filename_Slug" not in manual_prev["header_html"]

            # 6. Existing affected draft in SQLite whose header block leaked doc.metadata.title is repaired cleanly
            SessionLocal = get_session_factory()
            with SessionLocal() as db:
                rec = db.get(ResumeDocumentRecord, rid)
                assert rec is not None
                payload = deepcopy(rec.document_json)
                payload["metadata"]["title"] = "Leaked_Draft_Filename"
                payload["sections"][0]["blocks"][0]["content"]["text"] = "Leaked_Draft_Filename"
                rec.document_json = payload
                rec.title = "Leaked_Draft_Filename"
                flag_modified(rec, "document_json")
                db.commit()

            repaired = client.get(f"/api/resumes/{rid}").json()
            assert repaired["sections"][0]["blocks"][0]["content"]["text"] == "Jordan Alex Sample"
            assert repaired["metadata"]["title"] == "Leaked_Draft_Filename"
    finally:
        reset_db_state()
        get_settings.cache_clear()
