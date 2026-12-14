from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager, suppress
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import time
from typing import Any

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.core.runtime_discovery import read_valid_runtime_info


@asynccontextmanager
async def _backend_process(data_dir: Path):
    backend_dir = Path(__file__).resolve().parents[2]
    env_vars = dict(os.environ)
    env_vars["TAILORCV_DATA_DIR"] = str(data_dir)
    env_vars["TAILORCV_EXPORT_DIR"] = str(data_dir / "exports")
    env_vars["TAILORCV_ENV"] = "production"
    env_vars["TAILORCV_REQUIRE_AUTH"] = "true"
    env_vars.pop("TAILORCV_IPC_TOKEN", None)

    proc = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "app.main",
            "--host",
            "127.0.0.1",
            "--port",
            "0",
            "--data-dir",
            str(data_dir),
            "--env",
            "production",
        ],
        cwd=str(backend_dir),
        env=env_vars,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        discovered = None
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            discovered = await asyncio.to_thread(
                read_valid_runtime_info, data_dir, probe_health=True, cleanup_stale=False
            )
            if discovered is not None:
                break
            await asyncio.sleep(0.2)
        assert discovered is not None, "Backend failed to publish runtime.json"
        yield discovered
    finally:
        if os.name == "nt":
            subprocess.run(
                ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        else:
            proc.terminate()
        try:
            proc.wait(timeout=8)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=5)
        rt = data_dir / "runtime.json"
        if rt.exists():
            rt.unlink(missing_ok=True)


async def _call_json(
    session: ClientSession, name: str, arguments: dict[str, Any]
) -> dict[str, Any]:
    res = await session.call_tool(name, arguments)
    assert res.isError is not True, f"Tool {name} failed unexpectedly: {res.content}"
    text_blocks = [
        getattr(block, "text", "")
        for block in res.content
        if getattr(block, "type", None) == "text"
    ]
    assert text_blocks, f"Tool {name} returned no text payload"
    return json.loads(text_blocks[0])


async def _collect_sse_events(
    base_url: str, token: str, collected: list[dict[str, Any]], ready: asyncio.Event
) -> None:
    headers = {"X-TailorCV-Token": token}
    async with httpx.AsyncClient(base_url=base_url, headers=headers, timeout=None) as client:
        async with client.stream("GET", "/api/events") as response:
            assert response.status_code == 200
            async for line in response.aiter_lines():
                if line == ": connected":
                    ready.set()
                    continue
                if line.startswith("data: "):
                    collected.append(json.loads(line[len("data: ") :]))


def test_stage6_individual_career_vault_write_tools_and_restart_persistence(
    tmp_path: Path,
) -> None:
    """Tests 1-10, 15, 18: all 31 new tools discovered, CRUD + reorder across 11 sections, DB restart persistence."""
    data_dir = tmp_path / "stage6-crud-data"
    backend_dir = Path(__file__).resolve().parents[2]
    saved_ids: dict[str, Any] = {}

    async def _run() -> None:
        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server", "--data-dir", str(data_dir)],
            cwd=str(backend_dir),
            env={**os.environ, "TAILORCV_DATA_DIR": str(data_dir)},
        )

        # Phase 1: Boot backend #1, create/update/reorder across all 11 sections via MCP STDIO
        async with _backend_process(data_dir) as _rt1:
            async with stdio_client(server_params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    await session.initialize()
                    tools_resp = await session.list_tools()
                    tool_names = {t.name for t in tools_resp.tools}

                    expected_new_tools = {
                        "create_personal_info",
                        "update_personal_info",
                        "create_professional_summary",
                        "update_professional_summary",
                        "create_employment",
                        "update_employment",
                        "reorder_employments",
                        "create_education",
                        "update_education",
                        "reorder_education",
                        "create_technical_skill",
                        "update_technical_skill",
                        "reorder_technical_skills",
                        "create_soft_skill",
                        "update_soft_skill",
                        "reorder_soft_skills",
                        "create_project",
                        "update_project",
                        "reorder_projects",
                        "create_certification",
                        "update_certification",
                        "reorder_certifications",
                        "create_language",
                        "update_language",
                        "reorder_languages",
                        "create_achievement",
                        "update_achievement",
                        "reorder_achievements",
                        "create_additional_info",
                        "update_additional_info",
                        "populate_career_vault",
                    }
                    assert len(expected_new_tools) == 31
                    assert expected_new_tools.issubset(tool_names)
                    # Full application MCP suite includes Career Vault + all other domains
                    assert len(tool_names) >= 90

                    # 1. Create + Update Personal Info (+ safeguard against duplicate create)
                    pi_c = await _call_json(
                        session,
                        "create_personal_info",
                        {
                            "first_name": "Elena",
                            "last_name": "Vance",
                            "professional_title": "Data Science Werkstudent",
                            "email": "elena.vance@example.org",
                            "city": "Hamburg",
                            "country": "Germany",
                            "linkedin_url": "https://linkedin.com/in/elenavance-synthetic",
                        },
                    )
                    assert pi_c["action"] == "created"
                    saved_ids["personal_info"] = pi_c["record"]["id"]

                    dup_pi = await session.call_tool(
                        "create_personal_info",
                        {
                            "first_name": "Someone",
                            "last_name": "Else",
                            "email": "other@example.org",
                        },
                    )
                    assert dup_pi.isError is True

                    pi_u = await _call_json(
                        session,
                        "update_personal_info",
                        {
                            "city": "Berlin",
                            "github_url": "https://github.com/elenavance-synthetic",
                        },
                    )
                    assert pi_u["action"] == "updated"
                    assert pi_u["record"]["id"] == saved_ids["personal_info"]
                    assert pi_u["record"]["first_name"] == "Elena"
                    assert pi_u["record"]["city"] == "Berlin"
                    assert set(pi_u["changed_fields"]) == {"city", "github_url"}

                    # 2. Professional Summary create + partial update
                    ps_c = await _call_json(
                        session,
                        "create_professional_summary",
                        {
                            "headline": "Applied ML & Data Engineering",
                            "summary": "Analytical MSc candidate building reproducible data pipelines.",
                            "years_of_experience": 2,
                            "core_strengths": ["Python", "SQL", "Statistics"],
                        },
                    )
                    saved_ids["professional_summary"] = ps_c["record"]["id"]
                    ps_u = await _call_json(
                        session,
                        "update_professional_summary",
                        {"headline": "Applied ML & Data Science"},
                    )
                    assert ps_u["record"]["years_of_experience"] == 2
                    assert ps_u["record"]["core_strengths"] == ["Python", "SQL", "Statistics"]

                    # 3. Employments create, update, reorder
                    emp1 = (
                        await _call_json(
                            session,
                            "create_employment",
                            {
                                "employer": "Nordic Analytics GmbH",
                                "position": "Working Student Data Analyst",
                                "location": "Hamburg",
                                "employment_type": "working_student",
                                "start_date": "2023-03",
                                "end_date": "2024-02",
                                "responsibilities": ["Built SQL KPI dashboards"],
                                "achievements": ["Reduced reporting latency by 40%"],
                                "technologies": ["Python", "PostgreSQL"],
                            },
                        )
                    )["record"]
                    emp2 = (
                        await _call_json(
                            session,
                            "create_employment",
                            {
                                "employer": "Kite Robotics AG",
                                "position": "Data Engineering Intern",
                                "location": "Berlin",
                                "employment_type": "internship",
                                "start_date": "2024-03",
                                "is_current": True,
                                "technologies": ["dbt", "DuckDB"],
                            },
                        )
                    )["record"]
                    emp1_u = await _call_json(
                        session,
                        "update_employment",
                        {
                            "entry_id": emp1["id"],
                            "position": "Senior Working Student Data Analyst",
                        },
                    )
                    assert emp1_u["record"]["responsibilities"] == ["Built SQL KPI dashboards"]
                    re_emp = await _call_json(
                        session, "reorder_employments", {"ids": [emp2["id"], emp1["id"]]}
                    )
                    assert re_emp["ordered_ids"] == [emp2["id"], emp1["id"]]
                    saved_ids["employments"] = [emp2["id"], emp1["id"]]

                    # 4. Educations create, update, reorder
                    edu1 = (
                        await _call_json(
                            session,
                            "create_education",
                            {
                                "institution": "TU Berlin",
                                "degree": "M.Sc.",
                                "field_of_study": "Data Science",
                                "start_date": "2024-10",
                                "is_current": True,
                                "coursework": ["Statistical Learning", "Distributed Systems"],
                            },
                        )
                    )["record"]
                    edu2 = (
                        await _call_json(
                            session,
                            "create_education",
                            {
                                "institution": "University of Hamburg",
                                "degree": "B.Sc.",
                                "field_of_study": "Computer Science",
                                "start_date": "2020-10",
                                "end_date": "2024-07",
                                "grade": "1.5",
                            },
                        )
                    )["record"]
                    edu1_u = await _call_json(
                        session,
                        "update_education",
                        {"entry_id": edu1["id"], "grade": "1.3"},
                    )
                    assert edu1_u["record"]["coursework"] == [
                        "Statistical Learning",
                        "Distributed Systems",
                    ]
                    re_edu = await _call_json(
                        session, "reorder_education", {"ids": [edu2["id"], edu1["id"]]}
                    )
                    assert re_edu["ordered_ids"] == [edu2["id"], edu1["id"]]
                    saved_ids["educations"] = [edu2["id"], edu1["id"]]

                    # 5. Technical & Soft Skills create, update, reorder
                    ts1 = (
                        await _call_json(
                            session,
                            "create_technical_skill",
                            {
                                "name": "Python",
                                "category": "Programming",
                                "proficiency": "advanced",
                                "years_experience": 4.0,
                            },
                        )
                    )["record"]
                    ts2 = (
                        await _call_json(
                            session,
                            "create_technical_skill",
                            {
                                "name": "SQL",
                                "category": "Data",
                                "proficiency": "intermediate",
                            },
                        )
                    )["record"]
                    ts2_u = await _call_json(
                        session,
                        "update_technical_skill",
                        {"entry_id": ts2["id"], "proficiency": "advanced"},
                    )
                    assert ts2_u["record"]["name"] == "SQL"
                    assert (
                        await _call_json(
                            session,
                            "reorder_technical_skills",
                            {"ids": [ts2["id"], ts1["id"]]},
                        )
                    )["ordered_ids"] == [ts2["id"], ts1["id"]]

                    ss1 = (
                        await _call_json(
                            session,
                            "create_soft_skill",
                            {"name": "Stakeholder Communication", "description": "Presenting insights"},
                        )
                    )["record"]
                    ss2 = (
                        await _call_json(
                            session,
                            "create_soft_skill",
                            {"name": "Cross-functional Collaboration"},
                        )
                    )["record"]
                    await _call_json(
                        session,
                        "update_soft_skill",
                        {"entry_id": ss2["id"], "description": "Product & Engineering syncs"},
                    )
                    assert (
                        await _call_json(
                            session,
                            "reorder_soft_skills",
                            {"ids": [ss2["id"], ss1["id"]]},
                        )
                    )["ordered_ids"] == [ss2["id"], ss1["id"]]

                    # 6. Projects
                    pr1 = (
                        await _call_json(
                            session,
                            "create_project",
                            {
                                "name": "Transit Delay Forecaster",
                                "description": "Gradient boosted arrival prediction engine.",
                                "technologies": ["Python", "LightGBM"],
                                "role": "Lead Author",
                                "achievements": ["MAE under 90s"],
                            },
                        )
                    )["record"]
                    pr2 = (
                        await _call_json(
                            session,
                            "create_project",
                            {
                                "name": "Open Energy ETL",
                                "description": "Automated grid telemetry ingestion.",
                                "technologies": ["Polars", "DuckDB"],
                            },
                        )
                    )["record"]
                    await _call_json(
                        session,
                        "update_project",
                        {"entry_id": pr1["id"], "url": "https://example.org/transit"},
                    )
                    await _call_json(
                        session, "reorder_projects", {"ids": [pr2["id"], pr1["id"]]}
                    )

                    # 7. Certifications
                    c1 = (
                        await _call_json(
                            session,
                            "create_certification",
                            {
                                "name": "dbt Analytics Engineering",
                                "issuer": "dbt Labs",
                                "issue_date": "2024-06",
                            },
                        )
                    )["record"]
                    c2 = (
                        await _call_json(
                            session,
                            "create_certification",
                            {"name": "Azure Data Scientist Associate", "issuer": "Microsoft"},
                        )
                    )["record"]
                    await _call_json(
                        session,
                        "update_certification",
                        {"entry_id": c2["id"], "credential_id": "AZ-DP100-SYNTH"},
                    )
                    await _call_json(
                        session, "reorder_certifications", {"ids": [c2["id"], c1["id"]]}
                    )

                    # 8. Languages
                    l1 = (
                        await _call_json(
                            session,
                            "create_language",
                            {"language": "English", "proficiency_level": "C2"},
                        )
                    )["record"]
                    l2 = (
                        await _call_json(
                            session,
                            "create_language",
                            {"language": "German", "proficiency_level": "B1"},
                        )
                    )["record"]
                    await _call_json(
                        session,
                        "update_language",
                        {"entry_id": l2["id"], "proficiency_level": "B2", "notes": "TestDaF"},
                    )
                    await _call_json(
                        session, "reorder_languages", {"ids": [l2["id"], l1["id"]]}
                    )

                    # 9. Achievements
                    a1 = (
                        await _call_json(
                            session,
                            "create_achievement",
                            {
                                "title": "Berlin Open Data Hackathon Winner",
                                "issuer": "CityLAB Berlin",
                                "date": "2024-11",
                            },
                        )
                    )["record"]
                    a2 = (
                        await _call_json(
                            session,
                            "create_achievement",
                            {"title": "Deutschlandstipendium Scholar", "issuer": "TU Berlin"},
                        )
                    )["record"]
                    await _call_json(
                        session,
                        "update_achievement",
                        {"entry_id": a2["id"], "description": "Merit scholarship"},
                    )
                    await _call_json(
                        session, "reorder_achievements", {"ids": [a2["id"], a1["id"]]}
                    )

                    # 10. Additional Info create + update
                    ai_c = await _call_json(
                        session,
                        "create_additional_info",
                        {
                            "notice_period": "Immediate (Werkstudent)",
                            "work_authorization": "German Student Residence Permit (140 days/year)",
                            "relocation_willingness": "Berlin / Hybrid",
                        },
                    )
                    saved_ids["additional_info"] = ai_c["record"]["id"]
                    ai_u = await _call_json(
                        session,
                        "update_additional_info",
                        {"interests": ["Rowing", "Bayesian Modeling"]},
                    )
                    assert ai_u["record"]["work_authorization"] == (
                        "German Student Residence Permit (140 days/year)"
                    )

        # Phase 2: Complete backend restart on SAME data_dir; verify full SQLite persistence & stable IDs
        async with _backend_process(data_dir) as _rt2:
            async with stdio_client(server_params) as (r2, w2):
                async with ClientSession(r2, w2) as session2:
                    await session2.initialize()
                    vault = await _call_json(session2, "get_career_vault", {})

                    assert vault["personal_info"]["id"] == saved_ids["personal_info"]
                    assert vault["personal_info"]["city"] == "Berlin"
                    assert vault["personal_info"]["first_name"] == "Elena"
                    assert (
                        vault["professional_summary"]["id"]
                        == saved_ids["professional_summary"]
                    )
                    assert vault["professional_summary"]["headline"] == "Applied ML & Data Science"
                    assert [e["id"] for e in vault["employment_history"]] == saved_ids["employments"]
                    assert [e["id"] for e in vault["education"]] == saved_ids["educations"]
                    assert len(vault["technical_skills"]) == 2
                    assert len(vault["soft_skills"]) == 2
                    assert len(vault["projects"]) == 2
                    assert len(vault["certifications"]) == 2
                    assert len(vault["languages"]) == 2
                    assert vault["languages"][0]["proficiency_level"] == "B2"
                    assert len(vault["achievements"]) == 2
                    assert vault["additional_info"]["id"] == saved_ids["additional_info"]
                    assert vault["additional_info"]["interests"] == [
                        "Rowing",
                        "Bayesian Modeling",
                    ]

    asyncio.run(_run())


def test_stage6_bulk_populate_preview_confirm_duplicates_rollback_and_sse(
    tmp_path: Path,
) -> None:
    """Tests 11-17: bulk preview, explicit confirmation guard, duplicates, rollback on error, stable IDs, SSE."""
    data_dir = tmp_path / "stage6-bulk-data"
    backend_dir = Path(__file__).resolve().parents[2]

    async def _run() -> None:
        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server", "--data-dir", str(data_dir)],
            cwd=str(backend_dir),
            env={**os.environ, "TAILORCV_DATA_DIR": str(data_dir)},
        )

        async with _backend_process(data_dir) as rt:
            sse_events: list[dict[str, Any]] = []
            sse_ready = asyncio.Event()
            sse_task = asyncio.create_task(
                _collect_sse_events(rt.base_url, rt.token, sse_events, sse_ready)
            )
            try:
                await asyncio.wait_for(sse_ready.wait(), timeout=5.0)
                async with stdio_client(server_params) as (read_stream, write_stream):
                    async with ClientSession(read_stream, write_stream) as session:
                        await session.initialize()

                        # Seed existing records to test preservation, duplicate detection & ID-based updates
                        seeded_pi = (
                            await _call_json(
                                session,
                                "create_personal_info",
                                {
                                    "first_name": "Jonas",
                                    "last_name": "Keller",
                                    "email": "jonas.keller@example.org",
                                    "city": "Munich",
                                },
                            )
                        )["record"]
                        seeded_emp = (
                            await _call_json(
                                session,
                                "create_employment",
                                {
                                    "employer": "Alpen Data GmbH",
                                    "position": "Working Student ML",
                                    "start_date": "2023-05",
                                    "end_date": "2024-08",
                                },
                            )
                        )["record"]
                        seeded_skill = (
                            await _call_json(
                                session,
                                "create_technical_skill",
                                {
                                    "name": "PyTorch",
                                    "category": "Machine Learning",
                                    "proficiency": "intermediate",
                                },
                            )
                        )["record"]

                        bulk_data = {
                            "personal_info": {
                                "first_name": "Overwrite",
                                "last_name": "Attempt",
                                "email": "overwrite@example.org",
                            },
                            "professional_summary": {
                                "summary": "Quant & ML graduate researcher specializing in forecasting.",
                            },
                            "employment_history": [
                                # Exact duplicate -> skipped
                                {
                                    "employer": "Alpen Data GmbH",
                                    "position": "Working Student ML",
                                    "start_date": "2023-05",
                                },
                                # Brand new entry -> created
                                {
                                    "employer": "Bavaria Cloud Lab",
                                    "position": "Data Engineering Intern",
                                    "start_date": "2024-09",
                                    "is_current": True,
                                },
                            ],
                            "education": [
                                {
                                    "institution": "LMU Munich",
                                    "degree": "M.Sc.",
                                    "field_of_study": "Statistics and Data Science",
                                    "start_date": "2023-10",
                                    "is_current": True,
                                }
                            ],
                            "technical_skills": [
                                # Update by stable ID
                                {
                                    "id": seeded_skill["id"],
                                    "name": "PyTorch",
                                    "category": "Machine Learning",
                                    "proficiency": "advanced",
                                    "years_experience": 3.0,
                                },
                                # New skill
                                {
                                    "name": "Polars",
                                    "category": "Data Engineering",
                                    "proficiency": "advanced",
                                },
                            ],
                            "soft_skills": [{"name": "Structured Problem Solving"}],
                            "projects": [
                                {
                                    "name": "Supply Chain Anomaly Detector",
                                    "description": "Time-series isolation forest service.",
                                    "technologies": ["Python", "scikit-learn"],
                                }
                            ],
                            "certifications": [
                                {"name": "Google Data Analytics", "issuer": "Coursera"}
                            ],
                            "languages": [
                                {"language": "German", "proficiency_level": "B2"}
                            ],
                            "achievements": [
                                {"title": "Dean's List 2024", "issuer": "LMU Munich"}
                            ],
                            "additional_info": {
                                "notice_period": "2 weeks",
                                "work_authorization": "EU Blue Card eligible",
                            },
                        }

                        # Step A: Preview
                        preview = await _call_json(
                            session,
                            "populate_career_vault",
                            {
                                "data": bulk_data,
                                "mode": "preview",
                                "update_existing_singletons": False,
                            },
                        )
                        assert preview["applied"] is False
                        assert preview["requires_user_confirmation"] is True
                        assert preview["valid"] is True
                        assert len(preview["preview_token"]) >= 12
                        assert len(preview["to_create"]) == 10
                        assert len(preview["to_update"]) == 1
                        assert preview["to_update"][0]["existing_id"] == seeded_skill["id"]
                        # personal_info + duplicate employment skipped safely
                        assert len(preview["duplicates_skipped"]) == 2
                        assert preview["missing_or_uncertain_fields"]

                        # Preview must NOT have mutated DB yet
                        mid_vault = await _call_json(session, "get_career_vault", {})
                        assert len(mid_vault["employment_history"]) == 1
                        assert mid_vault["education"] == []

                        # Confirmation guard: user_confirmed=False must reject
                        unconfirmed = await session.call_tool(
                            "populate_career_vault",
                            {
                                "data": bulk_data,
                                "mode": "apply",
                                "preview_token": preview["preview_token"],
                                "user_confirmed": False,
                            },
                        )
                        assert unconfirmed.isError is True

                        # Wrong preview_token must reject
                        bad_token = await session.call_tool(
                            "populate_career_vault",
                            {
                                "data": bulk_data,
                                "mode": "apply",
                                "preview_token": "invalid-preview-token",
                                "user_confirmed": True,
                            },
                        )
                        assert bad_token.isError is True

                        # Invalid payload rollback check (valid project + invalid language proficiency)
                        invalid_data = {
                            "projects": [
                                {
                                    "name": "Must Roll Back Project",
                                    "description": "Should never persist on validation failure.",
                                }
                            ],
                            "languages": [
                                {"language": "French", "proficiency_level": "FLUENT_INVALID"}
                            ],
                        }
                        invalid_preview = await _call_json(
                            session,
                            "populate_career_vault",
                            {"data": invalid_data, "mode": "preview"},
                        )
                        assert invalid_preview["valid"] is False
                        assert len(invalid_preview["validation_errors"]) == 1

                        invalid_apply = await session.call_tool(
                            "populate_career_vault",
                            {
                                "data": invalid_data,
                                "mode": "apply",
                                "preview_token": invalid_preview["preview_token"],
                                "user_confirmed": True,
                            },
                        )
                        assert invalid_apply.isError is True
                        after_rollback = await _call_json(session, "get_career_vault", {})
                        assert after_rollback["projects"] == []

                        # Step B: Confirmed Apply
                        applied = await _call_json(
                            session,
                            "populate_career_vault",
                            {
                                "data": bulk_data,
                                "mode": "apply",
                                "preview_token": preview["preview_token"],
                                "user_confirmed": True,
                                "update_existing_singletons": False,
                            },
                        )
                        assert applied["applied"] is True
                        assert applied["requires_user_confirmation"] is False

                        final_vault = await _call_json(session, "get_career_vault", {})
                        # Existing personal_info was NOT overwritten
                        assert final_vault["personal_info"]["id"] == seeded_pi["id"]
                        assert final_vault["personal_info"]["first_name"] == "Jonas"
                        # Existing employment preserved + 1 new added
                        assert len(final_vault["employment_history"]) == 2
                        assert final_vault["employment_history"][0]["id"] == seeded_emp["id"]
                        # Existing skill updated in-place keeping stable ID + 1 new skill added
                        skills_by_id = {
                            s["id"]: s for s in final_vault["technical_skills"]
                        }
                        assert seeded_skill["id"] in skills_by_id
                        assert skills_by_id[seeded_skill["id"]]["proficiency"] == "advanced"
                        assert skills_by_id[seeded_skill["id"]]["years_experience"] == 3.0
                        assert len(final_vault["technical_skills"]) == 2
                        assert len(final_vault["education"]) == 1
                        assert len(final_vault["projects"]) == 1
                        assert len(final_vault["certifications"]) == 1
                        assert len(final_vault["languages"]) == 1
                        assert len(final_vault["achievements"]) == 1
                        assert final_vault["additional_info"]["notice_period"] == "2 weeks"

                        # Re-running preview on identical bulk payload detects duplicates & avoids re-adding
                        second_preview = await _call_json(
                            session,
                            "populate_career_vault",
                            {"data": bulk_data, "mode": "preview"},
                        )
                        assert len(second_preview["to_create"]) == 0

                # Wait briefly for async SSE delivery
                deadline = time.monotonic() + 3.0
                while time.monotonic() < deadline and not any(
                    ev.get("action") == "bulk_populated" for ev in sse_events
                ):
                    await asyncio.sleep(0.05)

                assert any(
                    ev.get("topic") == "career_vault"
                    and ev.get("action") == "bulk_populated"
                    and ev.get("origin") == "mcp"
                    for ev in sse_events
                )
            finally:
                sse_task.cancel()
                with suppress(asyncio.CancelledError):
                    await sse_task

    asyncio.run(_run())
