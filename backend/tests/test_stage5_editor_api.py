from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import reset_db_state
from app.main import create_app


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-stage5-test"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def test_editor_duplicate_block_atomic_replace_and_preview_element_ids(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            created = client.post(
                "/api/resumes",
                json={
                    "title": "Visual Editor Resume",
                    "template": "modern",
                    "language": "de-DE",
                },
            ).json()
            resume_id = created["resume_id"]

            with_sec = client.post(
                f"/api/resumes/{resume_id}/sections",
                json={"section_type": "experience", "title": "Berufserfahrung"},
            ).json()
            sec_id = with_sec["sections"][0]["id"]

            with_blk = client.post(
                f"/api/resumes/{resume_id}/sections/{sec_id}/blocks",
                json={
                    "element_type": "experience_item",
                    "content": {
                        "text": "Platform architecture",
                        "items": ["Bullet 1", "Bullet 2"],
                        "fields": {
                            "employer": "AlpenTech AG",
                            "position": "Staff Engineer",
                            "start_date": "2023-01",
                            "is_current": True,
                        },
                    },
                },
            ).json()
            blk_id = with_blk["sections"][0]["blocks"][0]["id"]

            # 1. Duplicate content block preserves content and assigns new stable ID
            dup_blk = client.post(
                f"/api/resumes/{resume_id}/sections/{sec_id}/blocks/{blk_id}/duplicate"
            )
            assert dup_blk.status_code == 201
            blocks = dup_blk.json()["sections"][0]["blocks"]
            assert len(blocks) == 2
            assert blocks[0]["id"] == blk_id
            assert blocks[1]["id"] != blk_id
            assert blocks[1]["content"]["fields"]["employer"] == "AlpenTech AG"

            # 2. Preview contains interactive data-tcv-* hooks matching stable IDs
            preview = client.get(f"/api/resumes/{resume_id}/preview").json()
            assert f'data-tcv-section-id="{sec_id}"' in preview["full_html"]
            assert f'data-tcv-element-id="{blk_id}"' in preview["full_html"]
            assert 'data-tcv-bullet-index="0"' in preview["full_html"]
            assert 'data-tcv-edit-field="fields.position"' in preview["full_html"]

            # 3. Atomic document replacement (for Undo/Redo & autosave) updates & persists
            doc_to_save = dup_blk.json()
            doc_to_save["sections"][0]["title"] = "Projekte & Erfahrung"
            doc_to_save["sections"][0]["blocks"][0]["content"]["items"] = [
                "Bullet 2",
                "Bullet 1",
            ]
            doc_to_save["sections"][0]["blocks"][0]["style"]["alignment"] = "justify"
            doc_to_save["sections"][0]["blocks"][0]["style"]["typography"][
                "font_size_pt"
            ] = 11.5

            replaced = client.put(
                f"/api/resumes/{resume_id}/document",
                json=doc_to_save,
            )
            assert replaced.status_code == 200
            saved = replaced.json()
            assert saved["document_version"] == doc_to_save["document_version"] + 1
            assert saved["sections"][0]["title"] == "Projekte & Erfahrung"
            assert saved["sections"][0]["blocks"][0]["content"]["items"] == [
                "Bullet 2",
                "Bullet 1",
            ]
            assert (
                saved["sections"][0]["blocks"][0]["style"]["alignment"] == "justify"
            )

            # Reject mismatched resume_id on atomic replace
            bad_doc = dict(saved)
            bad_doc["resume_id"] = "other-id"
            assert (
                client.put(
                    f"/api/resumes/{resume_id}/document",
                    json=bad_doc,
                ).status_code
                == 422
            )

        # Verify restart persistence of atomic save
        reset_db_state()
        get_settings.cache_clear()
        with TestClient(create_app()) as restarted:
            fetched = restarted.get(f"/api/resumes/{resume_id}").json()
            assert fetched["sections"][0]["title"] == "Projekte & Erfahrung"
            assert len(fetched["sections"][0]["blocks"]) == 2
            assert (
                fetched["sections"][0]["blocks"][0]["style"]["typography"][
                    "font_size_pt"
                ]
                == 11.5
            )
    finally:
        reset_db_state()
        get_settings.cache_clear()
