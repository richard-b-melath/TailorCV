from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import reset_db_state
from app.main import create_app

SAMPLE_PNG_DATA_URL = (
    "data:image/png;base64,"
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
)


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-templates-test"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def test_template_customization_persistence_and_reset(tmp_path: Path, monkeypatch) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            tpl_res = client.get("/api/templates")
            assert tpl_res.status_code == 200
            templates = tpl_res.json()
            assert [t["template_id"] for t in templates] == [
                "classic",
                "modern",
                "minimal",
                "professional",
            ]

            modern = next(t for t in templates if t["template_id"] == "modern")
            assert modern["is_customized"] is False

            save_res = client.put(
                "/api/templates/modern",
                json={
                    "default_margins": {
                        "top_mm": 14.0,
                        "right_mm": 16.0,
                        "bottom_mm": 14.0,
                        "left_mm": 16.0,
                    },
                    "typography": {
                        "font_family": "Georgia, serif",
                        "base_font_size_pt": 10.5,
                        "heading_scale": 1.45,
                        "line_height": 1.45,
                        "text_color": "#0f172a",
                        "muted_color": "#475569",
                        "accent_color": "#1d4ed8",
                    },
                    "spacing": {
                        "section_gap_mm": 7.0,
                        "block_gap_mm": 3.5,
                        "header_gap_mm": 7.0,
                    },
                    "layout": {
                        "photo_enabled": True,
                        "photo_position": "top-left",
                        "photo_width_mm": 32.0,
                        "photo_height_mm": 42.0,
                        "photo_data_url": SAMPLE_PNG_DATA_URL,
                        "signature_enabled": True,
                        "signature_place": "Berlin",
                        "signature_date": "2026-12-13",
                        "signature_name": "Clara Weber",
                        "signature_data_url": "",
                        "show_page_numbers": True,
                    },
                },
            )
            assert save_res.status_code == 200
            assert save_res.json()["is_customized"] is True
            assert save_res.json()["typography"]["accent_color"] == "#1d4ed8"

        # Simulate restart and verify saved customization persisted
        reset_db_state()
        get_settings.cache_clear()
        with TestClient(create_app()) as restarted:
            fetched = restarted.get("/api/templates/modern").json()
            assert fetched["is_customized"] is True
            assert fetched["default_margins"]["top_mm"] == 14.0
            assert fetched["layout"]["photo_enabled"] is True
            assert fetched["layout"]["signature_place"] == "Berlin"

            reset_res = restarted.post("/api/templates/modern/reset")
            assert reset_res.status_code == 200
            assert reset_res.json()["is_customized"] is False
            assert reset_res.json()["layout"]["photo_enabled"] is False
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_all_four_templates_rendering_switching_optional_elements_and_multipage(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            # Populate Career Vault so seed_from_vault uses real user data
            assert (
                client.put(
                    "/api/career-vault/personal-info",
                    json={
                        "first_name": "Clara",
                        "last_name": "Weber",
                        "professional_title": "Staff Backend Engineer",
                        "email": "clara.weber@example.de",
                        "phone": "+49 170 5551234",
                        "city": "München",
                        "country": "Germany",
                    },
                ).status_code
                == 200
            )
            assert (
                client.put(
                    "/api/career-vault/professional-summary",
                    json={
                        "headline": "Distributed Systems & Python",
                        "summary": "Experienced systems architect specializing in reliable DACH fintech APIs.",
                    },
                ).status_code
                == 200
            )
            for idx in range(12):
                assert (
                    client.post(
                        "/api/career-vault/employments",
                        json={
                            "employer": f"Engineering GmbH {idx + 1}",
                            "position": f"Senior Software Engineer #{idx + 1}",
                            "location": "München",
                            "employment_type": "full_time",
                            "start_date": f"{2013 + (idx % 10):04d}-01",
                            "end_date": f"{2014 + (idx % 10):04d}-12",
                            "is_current": False,
                            "responsibilities": [
                                f"Designed resilient microservice pipeline #{idx + 1} for SEPA settlements.",
                                f"Mentored engineering squad #{idx + 1} across code review and reliability goals.",
                            ],
                            "achievements": [
                                f"Reduced p99 latency by {15 + idx}% across core ledger endpoints."
                            ],
                            "technologies": ["Python", "FastAPI", "PostgreSQL"],
                        },
                    ).status_code
                    == 201
                )
            assert (
                client.post(
                    "/api/career-vault/languages",
                    json={"language": "Deutsch", "proficiency_level": "Native"},
                ).status_code
                == 201
            )

            # Create short single-page resume manually
            short_res = client.post(
                "/api/resumes",
                json={
                    "title": "Short Lebenslauf",
                    "template": "classic",
                    "language": "de-DE",
                },
            )
            assert short_res.status_code == 201
            short_id = short_res.json()["resume_id"]
            short_sec = client.post(
                f"/api/resumes/{short_id}/sections",
                json={"section_type": "summary", "title": "Kurzprofil"},
            ).json()
            short_sec_id = short_sec["sections"][0]["id"]
            client.post(
                f"/api/resumes/{short_id}/sections/{short_sec_id}/blocks",
                json={
                    "element_type": "paragraph",
                    "content": {"text": "Kompakte 1-Seiten-Bewerbung."},
                },
            )

            # Create long multi-page resume seeded from Career Vault
            long_res = client.post(
                "/api/resumes",
                json={
                    "title": "Long Engineering CV",
                    "template": "classic",
                    "language": "de-DE",
                    "seed_from_vault": True,
                    "template_options": {
                        "photo_enabled": True,
                        "photo_position": "top-right",
                        "photo_data_url": SAMPLE_PNG_DATA_URL,
                        "signature_enabled": True,
                        "signature_place": "München",
                        "signature_date": "2026-12-13",
                        "signature_name": "Clara Weber",
                        "signature_data_url": SAMPLE_PNG_DATA_URL,
                        "show_page_numbers": True,
                        "base_font_size_pt": 10.5,
                        "section_gap_mm": 6.0,
                        "block_gap_mm": 3.5,
                    },
                },
            )
            assert long_res.status_code == 201
            long_doc = long_res.json()
            long_id = long_doc["resume_id"]
            initial_section_ids = long_doc["section_order"]
            assert len(initial_section_ids) >= 4

            # Test all 4 templates on both short and long resumes + unified HTML render
            for tpl_id in ("classic", "modern", "minimal", "professional"):
                sw = client.patch(
                    f"/api/resumes/{long_id}",
                    json={"template": tpl_id},
                )
                assert sw.status_code == 200
                switched = sw.json()
                # Template switching preserves all sections and content
                assert switched["section_order"] == initial_section_ids
                assert switched["sections"][0]["blocks"][0]["content"]["text"] == "Clara Weber"

                prev_long = client.get(f"/api/resumes/{long_id}/preview")
                assert prev_long.status_code == 200
                body = prev_long.json()
                assert body["template_id"] == tpl_id
                assert body["width_mm"] == 210.0
                assert body["height_mm"] == 297.0
                assert f"tcv-template-{tpl_id}" in body["full_html"]
                assert "tcv-photo-box" in body["full_html"]
                assert "tcv-signature" in body["full_html"]
                assert "München, 2026-12-13" in body["full_html"]
                assert len(body["units"]) > 15

                render_html = client.get(f"/api/resumes/{long_id}/render")
                assert render_html.status_code == 200
                assert render_html.text == body["full_html"]

                prev_short = client.get(f"/api/resumes/{short_id}/preview?template={tpl_id}")
                assert prev_short.status_code == 200
                assert "Kompakte 1-Seiten-Bewerbung." in prev_short.json()["full_html"]

            # Test section visibility toggle hides section from rendered output
            lang_sec = next(
                s for s in long_doc["sections"] if s["section_type"] == "languages"
            )
            vis_res = client.patch(
                f"/api/resumes/{long_id}/sections/{lang_sec['id']}",
                json={"visible": False},
            )
            assert vis_res.status_code == 200
            hidden_preview = client.get(f"/api/resumes/{long_id}/preview").json()
            assert "Sprachkenntnisse" not in hidden_preview["full_html"]

            # Verify Career Vault was never mutated by template switching/rendering
            vault_after = client.get("/api/career-vault").json()
            assert vault_after["personal_info"]["first_name"] == "Clara"
            assert len(vault_after["employment_history"]) == 12
    finally:
        reset_db_state()
        get_settings.cache_clear()
