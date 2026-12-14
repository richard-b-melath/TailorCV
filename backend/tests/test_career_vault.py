from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import get_session_factory, reset_db_state
from app.main import create_app
from app.services.career_vault import CareerVaultService


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-vault-test"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def test_career_vault_empty_initial_state(tmp_path: Path, monkeypatch) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        with TestClient(create_app()) as client:
            profile_res = client.get("/api/career-vault")
            assert profile_res.status_code == 200
            profile = profile_res.json()
            assert profile["personal_info"] is None
            assert profile["professional_summary"] is None
            assert profile["additional_info"] is None
            assert profile["employment_history"] == []
            assert profile["education"] == []
            assert profile["technical_skills"] == []
            assert profile["soft_skills"] == []
            assert profile["projects"] == []
            assert profile["certifications"] == []
            assert profile["languages"] == []
            assert profile["achievements"] == []
            assert profile["summary"]["populated_sections"] == 0
            assert profile["summary"]["total_sections"] == 11
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_career_vault_crud_reorder_validation_and_restart_persistence(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        # Phase 1: Create, Read, Update, Delete, Reorder, and Validation checks
        with TestClient(create_app()) as client:
            # --- Validation failures ---
            bad_personal = client.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "   ",
                    "last_name": "Müller",
                    "email": "not-an-email",
                    "linkedin_url": "ftp://invalid.example",
                },
            )
            assert bad_personal.status_code == 422

            bad_employment = client.post(
                "/api/career-vault/employments",
                json={
                    "employer": "Acme GmbH",
                    "position": "Engineer",
                    "start_date": "2024-06",
                    "end_date": "2023-01",
                    "is_current": False,
                },
            )
            assert bad_employment.status_code == 422

            bad_additional = client.put(
                "/api/career-vault/additional-info",
                json={"notes": "   ", "interests": []},
            )
            assert bad_additional.status_code == 422

            # --- 1. Personal Info (Create -> Update -> Delete -> Re-create) ---
            pi_res = client.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Clara",
                    "last_name": "Weber",
                    "professional_title": "Senior Backend Engineer",
                    "email": "clara.weber@example.de",
                    "city": "Berlin",
                    "country": "Germany",
                    "linkedin_url": "https://linkedin.com/in/clara-weber",
                },
            )
            assert pi_res.status_code == 200
            pi_id = pi_res.json()["id"]

            pi_upd = client.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Clara",
                    "last_name": "Weber",
                    "professional_title": "Staff Software Engineer",
                    "email": "clara.weber@example.de",
                    "city": "Munich",
                    "country": "Germany",
                },
            )
            assert pi_upd.status_code == 200
            assert pi_upd.json()["id"] == pi_id
            assert pi_upd.json()["city"] == "Munich"

            # --- 2. Professional Summary ---
            sum_res = client.post(
                "/api/career-vault/professional-summary",
                json={
                    "headline": "Distributed systems & Python",
                    "summary": "8 years designing reliable services for DACH fintech teams.",
                    "years_of_experience": 8,
                    "core_strengths": ["FastAPI", "PostgreSQL", "FastAPI"],
                },
            )
            assert sum_res.status_code == 201
            assert sum_res.json()["core_strengths"] == ["FastAPI", "PostgreSQL"]

            # --- 3. Employment History (Create 2 -> Update -> Reorder) ---
            emp1 = client.post(
                "/api/career-vault/employments",
                json={
                    "employer": "NordCloud GmbH",
                    "position": "Software Engineer",
                    "location": "Hamburg",
                    "employment_type": "full_time",
                    "start_date": "2020-01",
                    "end_date": "2022-08",
                    "is_current": False,
                    "responsibilities": ["Built billing APIs"],
                    "achievements": ["Cut p99 latency by 35%"],
                    "technologies": ["Python", "FastAPI"],
                },
            )
            assert emp1.status_code == 201
            emp1_id = emp1.json()["id"]

            emp2 = client.post(
                "/api/career-vault/employments",
                json={
                    "employer": "AlpenTech AG",
                    "position": "Senior Engineer",
                    "location": "Munich",
                    "employment_type": "full_time",
                    "start_date": "2022-09",
                    "is_current": True,
                    "responsibilities": ["Lead core platform"],
                    "achievements": ["Migrated monolith to modular services"],
                    "technologies": ["Python", "SQLite", "Rust"],
                },
            )
            assert emp2.status_code == 201
            emp2_id = emp2.json()["id"]

            reorder_res = client.put(
                "/api/career-vault/employments/reorder",
                json={"ids": [emp2_id, emp1_id]},
            )
            assert reorder_res.status_code == 200
            assert [row["id"] for row in reorder_res.json()] == [emp2_id, emp1_id]

            # Invalid reorder should fail
            bad_reorder = client.put(
                "/api/career-vault/employments/reorder",
                json={"ids": [emp2_id]},
            )
            assert bad_reorder.status_code == 422

            # --- 4. Education ---
            edu_res = client.post(
                "/api/career-vault/educations",
                json={
                    "institution": "TU München",
                    "degree": "M.Sc.",
                    "field_of_study": "Computer Science",
                    "start_date": "2015-10",
                    "end_date": "2018-03",
                    "grade": "1.3",
                    "coursework": ["Distributed Systems", "Databases"],
                },
            )
            assert edu_res.status_code == 201

            # --- 5. Technical Skills ---
            ts_res = client.post(
                "/api/career-vault/technical-skills",
                json={
                    "name": "Python",
                    "category": "Languages",
                    "proficiency": "expert",
                    "years_experience": 8,
                },
            )
            assert ts_res.status_code == 201

            # --- 6. Soft Skills ---
            ss_res = client.post(
                "/api/career-vault/soft-skills",
                json={
                    "name": "Technical Mentoring",
                    "description": "Guided 4 junior engineers through architecture reviews.",
                },
            )
            assert ss_res.status_code == 201

            # --- 7. Projects ---
            proj_res = client.post(
                "/api/career-vault/projects",
                json={
                    "name": "OpenInvoice EU",
                    "description": "XRechnung validator CLI and library.",
                    "technologies": ["Python", "Pydantic"],
                    "role": "Maintainer",
                    "achievements": ["Adopted by 120+ SMEs"],
                    "url": "https://github.com/example/openinvoice",
                },
            )
            assert proj_res.status_code == 201

            # --- 8. Certifications ---
            cert_res = client.post(
                "/api/career-vault/certifications",
                json={
                    "name": "AWS Solutions Architect",
                    "issuer": "AWS",
                    "issue_date": "2023-05",
                    "credential_id": "AWS-123",
                },
            )
            assert cert_res.status_code == 201

            # --- 9. Languages ---
            lang_res = client.post(
                "/api/career-vault/languages",
                json={
                    "language": "German",
                    "proficiency_level": "C1",
                    "notes": "TestDaF 4x5",
                },
            )
            assert lang_res.status_code == 201

            # --- 10. Achievements (Create + Delete check) ---
            ach1 = client.post(
                "/api/career-vault/achievements",
                json={"title": "Speaker at PyCon DE", "date": "2024-04"},
            )
            assert ach1.status_code == 201
            ach_temp = client.post(
                "/api/career-vault/achievements",
                json={"title": "Temporary Item"},
            )
            assert ach_temp.status_code == 201
            del_ach = client.delete(f"/api/career-vault/achievements/{ach_temp.json()['id']}")
            assert del_ach.status_code == 200
            assert del_ach.json()["deleted"] is True

            # --- 11. Additional Info ---
            add_res = client.put(
                "/api/career-vault/additional-info",
                json={
                    "notice_period": "3 months to quarter end",
                    "work_authorization": "EU Citizen",
                    "driving_license": "Class B",
                    "interests": ["Alpine hiking", "Open-source tooling"],
                },
            )
            assert add_res.status_code == 200

            # Test singleton deletion and re-creation
            del_add = client.delete("/api/career-vault/additional-info")
            assert del_add.status_code == 200
            assert client.get("/api/career-vault/additional-info").json() is None
            assert (
                client.put(
                    "/api/career-vault/additional-info",
                    json={"work_authorization": "EU Citizen"},
                ).status_code
                == 200
            )

        # Phase 2: Simulate full application restart (reset cached engine & settings, recreate app)
        reset_db_state()
        get_settings.cache_clear()

        with TestClient(create_app()) as restarted_client:
            profile_res = restarted_client.get("/api/career-vault")
            assert profile_res.status_code == 200
            profile = profile_res.json()
            assert profile["personal_info"]["id"] == pi_id
            assert profile["personal_info"]["city"] == "Munich"
            assert [row["id"] for row in profile["employment_history"]] == [emp2_id, emp1_id]
            assert len(profile["achievements"]) == 1
            assert profile["summary"]["populated_sections"] == 11
            assert profile["summary"]["total_sections"] == 11

            # Verify reusable backend service reads identically from SQLAlchemy session
            db = get_session_factory()()
            try:
                service_profile = CareerVaultService(db).get_full_profile()
                assert service_profile.personal_info is not None
                assert service_profile.personal_info.id == pi_id
                assert service_profile.summary.populated_sections == 11
            finally:
                db.close()
    finally:
        reset_db_state()
        get_settings.cache_clear()
