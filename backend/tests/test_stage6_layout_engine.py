from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import reset_db_state
from app.main import create_app
from app.schemas.resume_document import CURRENT_SCHEMA_VERSION


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-stage6-test"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def test_independent_spacing_template_switching_page_breaks_and_preview_parity(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            # Create resume with diverse sections
            created = client.post(
                "/api/resumes",
                json={
                    "title": "Stage 6 Layout Verification",
                    "template": "classic",
                    "language": "de-DE",
                },
            ).json()
            resume_id = created["resume_id"]

            # Add header, summary, experience, education, skills, projects, languages
            h_sec = client.post(
                f"/api/resumes/{resume_id}/sections",
                json={"section_type": "header", "title": "Kopfdaten"},
            ).json()["sections"][0]["id"]
            client.post(
                f"/api/resumes/{resume_id}/sections/{h_sec}/blocks",
                json={
                    "element_type": "heading",
                    "content": {
                        "text": "Clara Weber",
                        "label": "Principal Engineer",
                        "fields": {"email": "clara@example.de", "location": "München"},
                    },
                },
            )

            sum_sec = client.post(
                f"/api/resumes/{resume_id}/sections",
                json={"section_type": "summary", "title": "Kurzprofil"},
            ).json()["sections"][1]["id"]
            client.post(
                f"/api/resumes/{resume_id}/sections/{sum_sec}/blocks",
                json={
                    "element_type": "paragraph",
                    "content": {"text": "Verteilte Systeme und robuste APIs."},
                },
            )

            exp_sec = client.post(
                f"/api/resumes/{resume_id}/sections",
                json={
                    "section_type": "experience",
                    "title": "Berufserfahrung",
                    "page_break": {"break_before": True, "keep_together": True},
                },
            ).json()["sections"][2]["id"]
            exp_blk = client.post(
                f"/api/resumes/{resume_id}/sections/{exp_sec}/blocks",
                json={
                    "element_type": "experience_item",
                    "content": {
                        "items": ["Architektur-Review durchgeführt"],
                        "fields": {
                            "employer": "AlpenTech AG",
                            "position": "Lead Engineer",
                            "start_date": "2022-01",
                            "is_current": True,
                        },
                    },
                },
            ).json()["sections"][2]["blocks"][0]["id"]

            # 1. Update element-level controls (height, border, before/after spacing)
            el_style_res = client.patch(
                f"/api/resumes/{resume_id}/sections/{exp_sec}/blocks/{exp_blk}/style",
                json={
                    "height": {"mode": "mm", "value_mm": 32.0},
                    "border": {
                        "width_pt": 1.0,
                        "style": "solid",
                        "color": "#1e3a5f",
                        "bottom": True,
                        "top": False,
                        "left": False,
                        "right": False,
                        "radius_mm": 1.5,
                    },
                    "before_spacing_mm": 4.5,
                    "after_spacing_mm": 7.0,
                    "typography": {"letter_spacing_em": 0.04},
                },
            )
            assert el_style_res.status_code == 200

            # 2. Configure global layout + all 14 independent semantic elements
            layout_payload = {
                "global_settings": {
                    "header_spacing_mm": 9.5,
                    "footer_spacing_mm": 11.0,
                    "content_width_mm": 158.0,
                    "font_family": "Georgia, serif",
                    "font_size_pt": 10.5,
                    "heading_scale": 1.4,
                    "line_height": 1.48,
                    "paragraph_spacing_mm": 2.75,
                    "section_spacing_mm": 7.5,
                    "column_gap_mm": 8.0,
                },
                "elements": {
                    "full_name": {"font_size_pt": 20.0, "after_mm": 2.5},
                    "contact_info": {"before_mm": 3.0, "font_size_pt": 9.0},
                    "profile_summary": {"before_mm": 1.5, "after_mm": 4.0},
                    "section_headings": {"before_mm": 8.5, "after_mm": 3.0},
                    "job_titles": {"font_size_pt": 11.5, "after_mm": 1.0},
                    "company_names": {"color": "#334155", "after_mm": 1.5},
                    "employment_dates": {"width_mm": 42.0, "font_size_pt": 8.5},
                    "bullet_points": {"before_mm": 2.0, "line_height": 1.5},
                    "education_entries": {"after_mm": 4.5},
                    "skills": {"after_mm": 2.5},
                    "projects": {"after_mm": 4.0},
                    "languages": {"after_mm": 2.0},
                    "photograph": {"width_mm": 36.0, "height_mm": 46.0},
                    "signature": {"before_mm": 12.0, "font_size_pt": 9.0},
                },
            }
            layout_res = client.put(
                f"/api/resumes/{resume_id}/layout-config",
                json=layout_payload,
            )
            assert layout_res.status_code == 200

            # Enable photo & signature to verify their CSS variables and layout rules
            client.put(
                f"/api/resumes/{resume_id}/template-options",
                json={"photo_enabled": True, "signature_enabled": True, "signature_place": "München"},
            )

            # 3. Verify preview CSS/HTML reflects exact independent rules & no text shrinking
            preview = client.get(f"/api/resumes/{resume_id}/preview").json()
            render_html = client.get(f"/api/resumes/{resume_id}/render").text
            assert preview["full_html"] == render_html
            assert preview["content_width_mm"] == 158.0
            assert preview["footer_spacing_mm"] == 11.0
            assert "--tcv-header-gap: 9.5mm;" in preview["css"]
            assert "--tcv-footer-gap: 11.0mm;" in preview["css"]
            assert "--tcv-col-gap: 8.0mm;" in preview["css"]
            assert "--tcv-date-col-w: 42.0mm;" in preview["css"]
            assert "--tcv-photo-w: 36.0mm;" in preview["css"]
            assert "--tcv-photo-h: 46.0mm;" in preview["css"]
            assert "max-width: 158.0mm;" in preview["css"]
            assert "overflow-wrap: anywhere;" in preview["css"]
            assert ".tcv-job-title {" in preview["css"]
            assert "font-size: 11.5pt;" in preview["css"]
            assert ".tcv-bullets {" in preview["css"]
            assert "margin-top: 2.0mm;" in preview["css"]
            assert "height:32.0mm" in preview["full_html"]
            assert "border-bottom:1.0pt solid #1e3a5f" in preview["full_html"]
            assert "tcv-break-before" in preview["full_html"]

            # 4. Template switching preserves layout_config & page_config & content
            for tpl_id in ("modern", "minimal", "professional", "classic"):
                sw = client.patch(f"/api/resumes/{resume_id}", json={"template": tpl_id})
                assert sw.status_code == 200
                sw_doc = sw.json()
                assert sw_doc["layout_config"]["global_settings"]["column_gap_mm"] == 8.0
                assert sw_doc["layout_config"]["elements"]["job_titles"]["after_mm"] == 1.0
                sw_prev = client.get(f"/api/resumes/{resume_id}/preview").json()
                sw_render = client.get(f"/api/resumes/{resume_id}/render").text
                assert sw_prev["full_html"] == sw_render
                assert f"tcv-template-{tpl_id}" in sw_prev["full_html"]
                assert "--tcv-col-gap: 8.0mm;" in sw_prev["css"]

            # 5. Migrate legacy v1.2.0 payload cleanly to v1.3.0
            mig = client.post(
                "/api/resumes/migrate",
                json={
                    "resume_id": "v12-doc",
                    "schema_version": "1.2.0",
                    "document_version": 1,
                    "template": "modern",
                    "language": "de-DE",
                    "metadata": {"title": "Legacy 1.2"},
                    "template_options": {
                        "base_font_size_pt": 11.0,
                        "section_gap_mm": 8.0,
                    },
                    "sections": [],
                },
            )
            assert mig.status_code == 200
            mig_data = mig.json()
            assert mig_data["to_version"] == CURRENT_SCHEMA_VERSION
            assert mig_data["applied_steps"] == ["1.2.0 -> 1.3.0", "1.3.0 -> 1.4.0"]
            assert (
                mig_data["document"]["layout_config"]["global_settings"]["font_size_pt"]
                == 11.0
            )
            assert (
                mig_data["document"]["layout_config"]["global_settings"]["section_spacing_mm"]
                == 8.0
            )

            # 6. Save custom template layout & verify persistence across restart
            tpl_save = client.put(
                "/api/templates/professional",
                json={
                    "spacing": {
                        "section_gap_mm": 7.5,
                        "block_gap_mm": 3.5,
                        "header_gap_mm": 8.0,
                        "footer_spacing_mm": 9.0,
                        "paragraph_spacing_mm": 2.5,
                        "column_gap_mm": 7.0,
                        "content_width_mm": 165.0,
                    },
                    "element_spacing": {
                        "bullet_points": {"before_mm": 2.5, "line_height": 1.55},
                    },
                },
            )
            assert tpl_save.status_code == 200

        reset_db_state()
        get_settings.cache_clear()
        with TestClient(create_app()) as restarted:
            tpl_after = restarted.get("/api/templates/professional").json()
            assert tpl_after["spacing"]["column_gap_mm"] == 7.0
            assert tpl_after["spacing"]["content_width_mm"] == 165.0
            assert tpl_after["element_spacing"]["bullet_points"]["before_mm"] == 2.5
    finally:
        reset_db_state()
        get_settings.cache_clear()
