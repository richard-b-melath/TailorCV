from __future__ import annotations

import json
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from pydantic import ValidationError

from app.core.config import REPO_ROOT, get_settings
from app.db.models import DocumentRecord, ResumeDocumentRecord
from app.db.session import get_session_factory, reset_db_state
from app.main import create_app
from app.schemas.resume_document import CURRENT_SCHEMA_VERSION, ResumeDocument
from app.services.resume_document import ResumeDocumentService


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-resume-test"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def test_sample_json_documents_and_legacy_migration(tmp_path: Path, monkeypatch) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        examples_dir = REPO_ROOT / "docs" / "examples"
        de_sample = ResumeDocument.model_validate_json(
            (examples_dir / "sample-resume-de.json").read_text(encoding="utf-8")
        )
        en_sample = ResumeDocument.model_validate_json(
            (examples_dir / "sample-resume-en.json").read_text(encoding="utf-8")
        )
        assert de_sample.language == "de-DE"
        assert de_sample.sections[0].blocks[1].asset_ref is not None
        assert en_sample.language == "en-GB"

        with TestClient(create_app()) as client:
            schema_res = client.get("/api/resumes/schema")
            assert schema_res.status_code == 200
            assert schema_res.json()["schema_version"] == CURRENT_SCHEMA_VERSION

            legacy_raw = json.loads(
                (examples_dir / "legacy-resume-v0.9.json").read_text(encoding="utf-8")
            )
            mig_res = client.post("/api/resumes/migrate", json=legacy_raw)
            assert mig_res.status_code == 200
            mig_body = mig_res.json()
            assert mig_body["from_version"] == "0.9.0"
            assert mig_body["to_version"] == CURRENT_SCHEMA_VERSION
            assert mig_body["applied_steps"] == [
                "0.9.0 -> 1.0.0",
                "1.0.0 -> 1.1.0",
                "1.1.0 -> 1.2.0",
                "1.2.0 -> 1.3.0",
                "1.3.0 -> 1.4.0",
            ]
            assert mig_body["document"]["sections"][0]["blocks"][0]["id"] == "legacy-blk-1"
            assert (
                mig_body["document"]["sections"][0]["blocks"][0]["parent_section_id"]
                == "legacy-sec-1"
            )

            # Unsupported future version must fail cleanly
            bad_mig = client.post(
                "/api/resumes/migrate",
                json={"schema_version": "99.0.0", "sections": []},
            )
            assert bad_mig.status_code == 422
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_resume_schema_validation_rejects_invalid_structures() -> None:
    # Invalid parent_section_id mismatch
    with pytest.raises(ValidationError):
        ResumeDocument.model_validate(
            {
                "metadata": {"title": "Broken Resume"},
                "sections": [
                    {
                        "id": "sec-1",
                        "section_type": "summary",
                        "title": "Summary",
                        "blocks": [
                            {
                                "id": "blk-1",
                                "element_type": "paragraph",
                                "parent_section_id": "sec-other",
                            }
                        ],
                    }
                ],
            }
        )

    # Margins wider than page width
    with pytest.raises(ValidationError):
        ResumeDocument.model_validate(
            {
                "metadata": {"title": "Impossible Margins"},
                "page_config": {
                    "dimensions": {"format": "A4"},
                    "margins": {"left_mm": 120.0, "right_mm": 120.0},
                },
            }
        )


def test_resume_crud_sections_blocks_styling_duplicate_and_restart_persistence(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            # 1. Create resume
            create_res = client.post(
                "/api/resumes",
                json={
                    "title": "Backend Engineer — Berlin",
                    "template": "classic-dach",
                    "language": "de-DE",
                    "target_role": "Backend Engineer",
                    "target_company": "SpreeTech GmbH",
                    "tags": ["backend", "python", "backend"],
                },
            )
            assert create_res.status_code == 201
            doc = create_res.json()
            resume_id = doc["resume_id"]
            assert doc["document_version"] == 1
            assert doc["schema_version"] == CURRENT_SCHEMA_VERSION
            assert doc["metadata"]["tags"] == ["backend", "python"]
            assert doc["page_config"]["dimensions"]["format"] == "A4"
            assert doc["page_config"]["dimensions"]["width_mm"] == 210.0

            # Verify recent documents index was updated
            recent = client.get("/api/documents/recent").json()
            assert recent["total"] == 1
            assert recent["items"][0]["id"] == resume_id

            # 2. Update resume metadata
            upd_res = client.patch(
                f"/api/resumes/{resume_id}",
                json={"status": "ready", "notes": "Tailored for GoBD fintech role."},
            )
            assert upd_res.status_code == 200
            assert upd_res.json()["document_version"] == 2
            assert upd_res.json()["metadata"]["status"] == "ready"

            # 3. Add two sections & reorder them
            sec1_res = client.post(
                f"/api/resumes/{resume_id}/sections",
                json={
                    "section_type": "summary",
                    "title": "Profil",
                    "source_ref": {"vault_section": "professional-summary"},
                },
            )
            assert sec1_res.status_code == 201
            sec1_id = sec1_res.json()["sections"][0]["id"]

            sec2_res = client.post(
                f"/api/resumes/{resume_id}/sections",
                json={
                    "section_type": "experience",
                    "title": "Berufserfahrung",
                    "source_ref": {"vault_section": "employments"},
                },
            )
            assert sec2_res.status_code == 201
            sec2_id = sec2_res.json()["sections"][1]["id"]

            reordered = client.put(
                f"/api/resumes/{resume_id}/sections/reorder",
                json={"section_ids": [sec2_id, sec1_id]},
            )
            assert reordered.status_code == 200
            assert reordered.json()["section_order"] == [sec2_id, sec1_id]
            assert reordered.json()["sections"][0]["order"] == 0
            assert reordered.json()["sections"][1]["order"] == 1

            # Invalid reorder rejected
            assert (
                client.put(
                    f"/api/resumes/{resume_id}/sections/reorder",
                    json={"section_ids": [sec2_id]},
                ).status_code
                == 422
            )

            # 4. Add two content blocks, update content & reposition, update styling
            blk1_res = client.post(
                f"/api/resumes/{resume_id}/sections/{sec2_id}/blocks",
                json={
                    "element_type": "experience_item",
                    "content": {
                        "label": "AlpenTech AG",
                        "text": "Senior Backend Engineer",
                        "items": ["Led FastAPI migration"],
                    },
                    "source_ref": {
                        "vault_section": "employments",
                        "vault_entry_id": "emp-1",
                        "synced_fields": ["employer", "position"],
                    },
                },
            )
            assert blk1_res.status_code == 201
            blk1_id = blk1_res.json()["sections"][0]["blocks"][0]["id"]

            blk2_res = client.post(
                f"/api/resumes/{resume_id}/sections/{sec2_id}/blocks",
                json={
                    "element_type": "image",
                    "content": {"label": "Portrait"},
                    "asset_ref": {
                        "asset_id": "asset-portrait-1",
                        "asset_type": "photo",
                        "alt_text": "Portrait",
                    },
                },
            )
            assert blk2_res.status_code == 201
            blk2_id = blk2_res.json()["sections"][0]["blocks"][1]["id"]

            upd_blk = client.patch(
                f"/api/resumes/{resume_id}/sections/{sec2_id}/blocks/{blk2_id}",
                json={
                    "position": 0,
                    "visible": False,
                },
            )
            assert upd_blk.status_code == 200
            blocks_now = upd_blk.json()["sections"][0]["blocks"]
            assert [b["id"] for b in blocks_now] == [blk2_id, blk1_id]
            assert blocks_now[0]["visible"] is False

            # Update element styling (partial typography + alignment + width)
            style_res = client.patch(
                f"/api/resumes/{resume_id}/sections/{sec2_id}/blocks/{blk1_id}/style",
                json={
                    "typography": {"font_size_pt": 11.5, "font_weight": 600, "color": "#1e3a8a"},
                    "alignment": "justify",
                    "width": {"mode": "percent", "value": 85.0},
                },
            )
            assert style_res.status_code == 200
            styled_blk = style_res.json()["sections"][0]["blocks"][1]
            assert styled_blk["id"] == blk1_id
            assert styled_blk["style"]["typography"]["font_size_pt"] == 11.5
            assert styled_blk["style"]["typography"]["font_family"] == "Inter"
            assert styled_blk["style"]["typography"]["color"] == "#1e3a8a"
            assert styled_blk["style"]["alignment"] == "justify"
            assert styled_blk["style"]["width"]["mode"] == "percent"
            assert styled_blk["style"]["width"]["value"] == 85.0

            # 5. Update page configuration
            page_res = client.put(
                f"/api/resumes/{resume_id}/page-config",
                json={
                    "dimensions": {"format": "Letter", "orientation": "portrait"},
                    "margins": {
                        "top_mm": 15.0,
                        "right_mm": 15.0,
                        "bottom_mm": 15.0,
                        "left_mm": 15.0,
                    },
                    "page_breaks": {
                        "allow_orphan_headings": False,
                        "avoid_split_blocks": True,
                        "max_pages": 1,
                    },
                },
            )
            assert page_res.status_code == 200
            assert page_res.json()["page_config"]["dimensions"]["width_mm"] == 215.9
            assert page_res.json()["page_config"]["page_breaks"]["max_pages"] == 1

            # 6. Duplicate resume and verify fresh stable IDs & independence
            dup_res = client.post(
                f"/api/resumes/{resume_id}/duplicate",
                json={"title": "Backend Engineer — Munich Copy"},
            )
            assert dup_res.status_code == 201
            dup = dup_res.json()
            assert dup["resume_id"] != resume_id
            assert dup["document_version"] == 1
            assert dup["metadata"]["status"] == "draft"
            assert dup["sections"][0]["id"] != sec2_id
            assert dup["sections"][0]["blocks"][0]["id"] != blk2_id
            assert (
                dup["sections"][0]["blocks"][0]["parent_section_id"]
                == dup["sections"][0]["id"]
            )
            assert dup["sections"][0]["blocks"][1]["source_ref"]["vault_entry_id"] == "emp-1"

            # Delete block and section on duplicate only
            dup_id = dup["resume_id"]
            dup_sec1_id = dup["sections"][1]["id"]
            dup_blk2_id = dup["sections"][0]["blocks"][0]["id"]
            assert (
                client.delete(
                    f"/api/resumes/{dup_id}/sections/{dup['sections'][0]['id']}/blocks/{dup_blk2_id}"
                ).status_code
                == 200
            )
            assert (
                client.delete(f"/api/resumes/{dup_id}/sections/{dup_sec1_id}").status_code
                == 200
            )

            # Insert a legacy 0.9.0 row directly in SQLite to verify automatic read-time migration
            db = get_session_factory()()
            try:
                legacy_payload = json.loads(
                    (REPO_ROOT / "docs" / "examples" / "legacy-resume-v0.9.json").read_text(
                        encoding="utf-8"
                    )
                )
                legacy_id = legacy_payload["resume_id"]
                db.add(
                    ResumeDocumentRecord(
                        id=legacy_id,
                        title="Legacy Lebenslauf v0.9",
                        template="classic-dach",
                        language="de-DE",
                        status="draft",
                        schema_version="0.9.0",
                        document_version=2,
                        document_json=legacy_payload,
                    )
                )
                db.add(
                    DocumentRecord(
                        id=legacy_id,
                        title="Legacy Lebenslauf v0.9",
                        doc_type="resume",
                        locale="de-DE",
                        status="draft",
                    )
                )
                db.commit()
            finally:
                db.close()

        # 7. Simulate full application restart
        reset_db_state()
        get_settings.cache_clear()

        with TestClient(create_app()) as restarted:
            list_res = restarted.get("/api/resumes")
            assert list_res.status_code == 200
            assert len(list_res.json()) == 3

            orig_after = restarted.get(f"/api/resumes/{resume_id}").json()
            assert orig_after["section_order"] == [sec2_id, sec1_id]
            assert orig_after["sections"][0]["blocks"][1]["id"] == blk1_id
            assert (
                orig_after["sections"][0]["blocks"][1]["style"]["typography"]["color"]
                == "#1e3a8a"
            )

            # Legacy row auto-migrated on read and persisted at current schema_version
            migrated_after = restarted.get(f"/api/resumes/{legacy_id}").json()
            assert migrated_after["schema_version"] == CURRENT_SCHEMA_VERSION
            assert (
                migrated_after["sections"][0]["blocks"][0]["parent_section_id"]
                == "legacy-sec-1"
            )

            # Reusable service directly reads identical validated model
            db = get_session_factory()()
            try:
                svc_doc = ResumeDocumentService(db).get_resume(resume_id)
                assert svc_doc.resume_id == resume_id
                assert len(svc_doc.sections) == 2
                # Round-trip JSON serialization
                round_trip = ResumeDocument.model_validate_json(svc_doc.model_dump_json())
                assert round_trip.section_order == [sec2_id, sec1_id]
            finally:
                db.close()

            # Delete duplicated resume cleanly
            assert restarted.delete(f"/api/resumes/{dup_id}").status_code == 200
            assert restarted.get(f"/api/resumes/{dup_id}").status_code == 404
    finally:
        reset_db_state()
        get_settings.cache_clear()
