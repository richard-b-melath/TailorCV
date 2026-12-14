from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import sqlite3
import struct
import subprocess
import sys
import time
from typing import Any
import zlib

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.core.runtime_discovery import read_valid_runtime_info, write_runtime_info_atomic


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    return (
        struct.pack(">I", len(data))
        + chunk
        + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
    )


def _make_png(width: int = 32, height: int = 32) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + b"\x1e\x3a\x5f" * width
    idat = zlib.compress(row * height)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


@asynccontextmanager
async def _backend_process(data_dir: Path, *, ipc_token: str | None = None):
    backend_dir = Path(__file__).resolve().parents[2]
    env_vars = dict(os.environ)
    env_vars["TAILORCV_DATA_DIR"] = str(data_dir)
    env_vars["TAILORCV_EXPORT_DIR"] = str(data_dir / "exports")
    env_vars["TAILORCV_ENV"] = "production"
    env_vars["TAILORCV_REQUIRE_AUTH"] = "true"
    if ipc_token is not None:
        env_vars["TAILORCV_IPC_TOKEN"] = ipc_token
    else:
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


def _seed_full_11_section_workspace(base_url: str, token: str) -> dict[str, Any]:
    headers = {"X-TailorCV-Token": token, "X-TailorCV-Client": "ui"}
    with httpx.Client(base_url=base_url, headers=headers, timeout=15.0) as http:
        # All 11 Career Vault sections
        assert (
            http.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Lukas",
                    "last_name": "Weber",
                    "professional_title": "Principal Systems Architect",
                    "email": "lukas.weber@example.de",
                    "phone": "+49 89 123456",
                    "street_address": "Leopoldstr. 12",
                    "postal_code": "80802",
                    "city": "Munich",
                    "country": "Germany",
                    "nationality": "German",
                    "linkedin_url": "https://linkedin.com/in/lukasweber",
                    "github_url": "https://github.com/lukasweber",
                },
            ).status_code
            == 200
        )
        assert (
            http.put(
                "/api/career-vault/professional-summary",
                json={
                    "headline": "Backend & Distributed Systems Leader",
                    "summary": "12 years architecting mission-critical platforms.",
                    "years_of_experience": 12,
                    "core_strengths": ["Python", "Rust", "SQLite"],
                },
            ).status_code
            == 200
        )
        assert (
            http.put(
                "/api/career-vault/additional-info",
                json={
                    "notice_period": "3 months",
                    "work_authorization": "EU Citizen",
                    "relocation_willingness": "Munich / Remote",
                    "driving_license": "Class B",
                    "volunteering": "Python Software Verband mentor",
                    "interests": ["Open Source", "Alpine Hiking"],
                    "notes": "Available for hybrid roles",
                },
            ).status_code
            == 200
        )

        # Ordered collections (2+ items each + explicit reorder test on employments)
        e1 = http.post(
            "/api/career-vault/employments",
            json={
                "employer": "First GmbH",
                "position": "Backend Engineer",
                "location": "Berlin",
                "employment_type": "full_time",
                "start_date": "2018-01",
                "end_date": "2021-06",
                "responsibilities": ["Built REST APIs"],
                "achievements": ["99.99% uptime"],
                "technologies": ["Python", "FastAPI"],
            },
        ).json()
        e2 = http.post(
            "/api/career-vault/employments",
            json={
                "employer": "Second AG",
                "position": "Principal Architect",
                "location": "Munich",
                "employment_type": "full_time",
                "start_date": "2021-07",
                "is_current": True,
                "responsibilities": ["Owned platform architecture"],
                "achievements": ["Cut cloud costs by 35%"],
                "technologies": ["Rust", "Python", "SQLite"],
            },
        ).json()
        assert (
            http.put(
                "/api/career-vault/employments/reorder",
                json={"ids": [e2["id"], e1["id"]]},
            ).status_code
            == 200
        )

        assert (
            http.post(
                "/api/career-vault/educations",
                json={
                    "institution": "RWTH Aachen",
                    "degree": "M.Sc.",
                    "field_of_study": "Computer Science",
                    "start_date": "2014-10",
                    "end_date": "2017-03",
                    "grade": "1.1",
                    "coursework": ["Databases", "Compilers"],
                },
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/technical-skills",
                json={
                    "name": "Python",
                    "category": "Languages",
                    "proficiency": "expert",
                    "years_experience": 10.0,
                },
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/soft-skills",
                json={
                    "name": "Technical Mentoring",
                    "description": "Guided 15+ engineers across cross-functional squads.",
                },
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/projects",
                json={
                    "name": "LocalVault Engine",
                    "description": "Zero-cloud local-first storage engine.",
                    "technologies": ["SQLite", "Rust"],
                    "role": "Creator",
                    "achievements": ["50k downloads"],
                    "url": "https://example.org/localvault",
                    "start_date": "2023-01",
                },
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/certifications",
                json={
                    "name": "AWS Solutions Architect",
                    "issuer": "Amazon Web Services",
                    "issue_date": "2022-05",
                    "credential_id": "AWS-SA-9988",
                },
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/languages",
                json={"language": "German", "proficiency_level": "Native"},
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/achievements",
                json={
                    "title": "PyCon DE Keynote Speaker",
                    "issuer": "PyCon DE",
                    "date": "2024-04",
                    "description": "Talk on local-first desktop architectures.",
                },
            ).status_code
            == 201
        )

        # Assets
        photo = http.post(
            "/api/assets",
            files={"file": ("lukas.png", _make_png(), "image/png")},
            data={"category": "profile_photo", "name": "Lukas Photo"},
        ).json()
        sig = http.post(
            "/api/assets",
            files={"file": ("sig.png", _make_png(64, 20), "image/png")},
            data={"category": "signature", "name": "Lukas Sig"},
        ).json()

        # Custom template config
        tpl_upd = http.put(
            "/api/templates/professional",
            json={
                "typography": {
                    "font_family": "Georgia, 'Times New Roman', serif",
                    "base_font_size_pt": 10.5,
                    "heading_scale": 1.4,
                    "line_height": 1.45,
                    "text_color": "#111827",
                    "muted_color": "#4b5563",
                    "accent_color": "#1e3a5f",
                }
            },
        )
        assert tpl_upd.status_code == 200

        # Seeded Resume #1 (standard)
        r1 = http.post(
            "/api/resumes",
            json={
                "title": "Principal Architect Lebenslauf",
                "template": "professional",
                "language": "de-DE",
                "target_role": "Principal Systems Architect",
                "seed_from_vault": True,
                "template_options": {
                    "photo_enabled": True,
                    "photo_asset_id": photo["id"],
                    "signature_enabled": True,
                    "signature_asset_id": sig["id"],
                },
            },
        ).json()

        # Large Resume #2 (with custom layout + 45 experience blocks to test large document handling)
        r2 = http.post(
            "/api/resumes",
            json={
                "title": "Large Multi-Page Portfolio CV",
                "template": "classic",
                "language": "en-GB",
                "seed_from_vault": True,
            },
        ).json()
        r2_id = r2["resume_id"]
        exp_sec = next(s for s in r2["sections"] if s["section_type"] == "experience")
        for idx in range(45):
            blk = http.post(
                f"/api/resumes/{r2_id}/sections/{exp_sec['id']}/blocks",
                json={
                    "element_type": "experience_item",
                    "content": {
                        "text": f"Delivered milestone #{idx}",
                        "items": [f"Sub-deliverable A.{idx}", f"Sub-deliverable B.{idx}"],
                        "fields": {
                            "employer": f"Client Corp {idx}",
                            "position": f"Consultant {idx}",
                            "start_date": "2020-01",
                            "end_date": "2020-12",
                            "technologies": ["Python", "SQLite"],
                        },
                    },
                },
            )
            assert blk.status_code == 201

        # Customize global & element layout on r2
        lay = http.put(
            f"/api/resumes/{r2_id}/layout-config",
            json={
                "global_settings": {
                    "header_spacing_mm": 6.5,
                    "section_spacing_mm": 7.0,
                    "font_size_pt": 10.2,
                },
                "elements": {
                    "full_name": {"font_size_pt": 20.0, "after_mm": 2.5},
                    "bullet_points": {"after_mm": 1.5, "line_height": 1.35},
                },
            },
        )
        assert lay.status_code == 200

        # Cover Letter
        cl = http.post(
            "/api/cover-letters",
            json={
                "title": "Anschreiben Principal Architect",
                "language": "de-DE",
                "company": "Bavaria Tech GmbH",
                "recipient": "Herr Dr. Hoffmann",
                "position": "Principal Systems Architect",
                "subject": "Bewerbung als Principal Systems Architect",
                "introduction": "Sehr geehrter Herr Dr. Hoffmann,",
                "body": "ich freue mich auf die Zusammenarbeit.",
                "signature_asset_id": sig["id"],
                "linked_resume_id": r1["resume_id"],
                "prefill_from_vault": True,
            },
        ).json()

        return {
            "resume_ids": [r1["resume_id"], r2_id],
            "large_resume_id": r2_id,
            "photo_id": photo["id"],
            "sig_id": sig["id"],
            "cover_letter_id": cl["id"],
        }


def _snapshot_db_state(db_path: Path) -> dict[str, Any]:
    """Capture row counts and latest updated timestamps across all DB tables."""
    conn = sqlite3.connect(str(db_path))
    try:
        tables = [
            "career_personal_info",
            "career_professional_summary",
            "career_employments",
            "career_educations",
            "career_technical_skills",
            "career_soft_skills",
            "career_projects",
            "career_certifications",
            "career_languages",
            "career_achievements",
            "career_additional_info",
            "resume_documents",
            "resume_versions",
            "cover_letters",
            "assets",
            "export_history",
            "template_configs",
        ]
        counts = {t: conn.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0] for t in tables}
        versions = conn.execute(
            "SELECT id, document_version FROM resume_documents ORDER BY id"
        ).fetchall()
        return {"counts": counts, "resume_versions": versions}
    finally:
        conn.close()


def test_stage4_full_stdio_integration_accuracy_security_and_reliability(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "stage4-integration-data"
    backend_dir = Path(__file__).resolve().parents[2]

    async def _run() -> None:
        # 1. Closed backend check: fresh session must error cleanly and never create a DB
        closed_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server", "--data-dir", str(data_dir)],
            cwd=str(backend_dir),
            env={**os.environ, "TAILORCV_DATA_DIR": str(data_dir)},
        )
        async with stdio_client(closed_params) as (r_closed, w_closed):
            async with ClientSession(r_closed, w_closed) as s_closed:
                await s_closed.initialize()
                closed_res = await s_closed.call_tool("tailorcv_status", {})
                assert closed_res.isError is True
        assert not (data_dir / "db" / "tailorcv.db").exists()

        # 2. Launch live backend, seed full 11-section Vault + large CV + assets + cover letter
        async with _backend_process(data_dir) as runtime1:
            seeded = await asyncio.to_thread(
                _seed_full_11_section_workspace, runtime1.base_url, runtime1.token
            )
            db_file = data_dir / "db" / "tailorcv.db"
            before_snapshot = _snapshot_db_state(db_file)

            # Direct backend baseline responses for exact field-by-field parity checks
            auth_headers = {"X-TailorCV-Token": runtime1.token}
            with httpx.Client(base_url=runtime1.base_url, headers=auth_headers, timeout=10.0) as http:
                direct_vault = http.get("/api/career-vault").json()
                direct_resumes = {
                    rid: http.get(f"/api/resumes/{rid}").json()
                    for rid in seeded["resume_ids"]
                }
                direct_templates = {
                    t["template_id"]: t for t in http.get("/api/templates").json()
                }
                direct_cover_letter = http.get(
                    f"/api/cover-letters/{seeded['cover_letter_id']}"
                ).json()

            # Check invalid/stale runtime.json token rejection against live backend
            fake_dir = tmp_path / "invalid-token-runtime"
            fake_dir.mkdir(parents=True, exist_ok=True)
            write_runtime_info_atomic(
                fake_dir / "runtime.json",
                pid=runtime1.pid,
                host="127.0.0.1",
                port=runtime1.port,
                data_dir=fake_dir,
                token="0" * 64,
                env="production",
            )
            assert read_valid_runtime_info(fake_dir, probe_health=True) is None
            assert not (fake_dir / "runtime.json").exists()

            # Connect live STDIO MCP ClientSession (tests protocol, stdout framing, all 9 tools, all 7 resources)
            live_params = StdioServerParameters(
                command=sys.executable,
                args=["-u", "-m", "mcp_server", "--data-dir", str(data_dir)],
                cwd=str(backend_dir),
                env={
                    **os.environ,
                    "TAILORCV_DATA_DIR": str(data_dir),
                    "PYTHONUNBUFFERED": "1",
                },
            )
            async with stdio_client(live_params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    init_res = await session.initialize()
                    assert init_res.serverInfo.name == "TailorCV"

                    # Tool & resource discovery + security surface audit
                    tools = (await session.list_tools()).tools
                    tool_names = {t.name for t in tools}
                    expected_read_only = {
                        "tailorcv_status",
                        "get_career_vault",
                        "get_career_section",
                        "list_resumes",
                        "get_resume",
                        "list_templates",
                        "list_assets",
                        "list_cover_letters",
                        "get_cover_letter",
                    }
                    assert expected_read_only.issubset(tool_names)
                    assert not any(
                        banned in tool_names
                        for banned in ("execute_sql", "run_sql", "run_command", "read_file", "write_file")
                    )
                    tools_by_name = {t.name: t for t in tools}
                    for ro_name in expected_read_only:
                        assert tools_by_name[ro_name].annotations is not None
                        assert tools_by_name[ro_name].annotations.readOnlyHint is True
                        assert tools_by_name[ro_name].annotations.destructiveHint is False
                    for tool in tools:
                        assert tool.annotations is not None
                        if tool.name.startswith("delete_"):
                            assert tool.annotations.destructiveHint is True

                    resources = (await session.list_resources()).resources
                    assert len(resources) == 8
                    tpls = (await session.list_resource_templates()).resourceTemplates
                    assert {t.uriTemplate for t in tpls} == {
                        "tailorcv://resumes/{resume_id}",
                        "tailorcv://projects/{project_id}",
                    }

                    # Test every tool (1..9) + consecutive calls + validation errors
                    # 1. tailorcv_status
                    st_res = await session.call_tool("tailorcv_status", {})
                    assert not st_res.isError
                    st = json.loads(st_res.content[0].text)
                    assert st["connected"] is True
                    assert st["schema_version"] == "1.4.0"
                    assert runtime1.token not in st_res.content[0].text
                    assert str(db_file) not in st_res.content[0].text

                    # 2. get_career_vault exact parity with backend
                    vault_res = await session.call_tool("get_career_vault", {})
                    assert not vault_res.isError
                    mcp_vault = json.loads(vault_res.content[0].text)
                    assert mcp_vault == direct_vault
                    # Verify reordered employments ordering ([Second AG, First GmbH])
                    assert [e["employer"] for e in mcp_vault["employment_history"]] == [
                        "Second AG",
                        "First GmbH",
                    ]

                    # 3. get_career_section across ALL 11 sections
                    section_checks = {
                        "personal-info": ("singleton", "personal_info"),
                        "professional-summary": ("singleton", "professional_summary"),
                        "additional-info": ("singleton", "additional_info"),
                        "employments": ("collection", "employment_history"),
                        "educations": ("collection", "education"),
                        "technical-skills": ("collection", "technical_skills"),
                        "soft-skills": ("collection", "soft_skills"),
                        "projects": ("collection", "projects"),
                        "certifications": ("collection", "certifications"),
                        "languages": ("collection", "languages"),
                        "achievements": ("collection", "achievements"),
                    }
                    for slug, (kind, vault_key) in section_checks.items():
                        sec_res = await session.call_tool("get_career_section", {"section": slug})
                        assert not sec_res.isError
                        sec_json = json.loads(sec_res.content[0].text)
                        assert sec_json["kind"] == kind
                        if kind == "singleton":
                            assert sec_json["data"] == direct_vault[vault_key]
                        else:
                            assert sec_json["items"] == direct_vault[vault_key]

                    bad_sec = await session.call_tool("get_career_section", {"section": "sql_dump"})
                    assert bad_sec.isError is True

                    # 4. list_resumes pagination & consecutive calls
                    lr1 = await session.call_tool("list_resumes", {"limit": 1, "offset": 0})
                    lr2 = await session.call_tool("list_resumes", {"limit": 1, "offset": 1})
                    assert not lr1.isError and not lr2.isError
                    p1 = json.loads(lr1.content[0].text)
                    p2 = json.loads(lr2.content[0].text)
                    assert p1["total"] == 2 and p1["has_more"] is True and p2["has_more"] is False
                    bad_page = await session.call_tool("list_resumes", {"limit": 999, "offset": 0})
                    assert bad_page.isError is True

                    # 5. get_resume exact parity for BOTH standard & large 45-block resumes
                    for rid in seeded["resume_ids"]:
                        gr = await session.call_tool("get_resume", {"resume_id": rid})
                        assert not gr.isError
                        mcp_doc = json.loads(gr.content[0].text)
                        direct_doc = direct_resumes[rid]
                        # Verify zero flattened/omitted fields
                        for k, v in direct_doc.items():
                            assert mcp_doc[k] == v
                        assert mcp_doc["template_config"] == direct_templates[direct_doc["template"]]

                    large_doc = json.loads(
                        (
                            await session.call_tool(
                                "get_resume", {"resume_id": seeded["large_resume_id"]}
                            )
                        ).content[0].text
                    )
                    assert large_doc["layout_config"]["global_settings"]["header_spacing_mm"] == 6.5
                    assert large_doc["layout_config"]["elements"]["full_name"]["font_size_pt"] == 20.0
                    exp_sec_large = next(
                        s for s in large_doc["sections"] if s["section_type"] == "experience"
                    )
                    assert len(exp_sec_large["blocks"]) >= 45

                    # 6. list_templates
                    lt_res = await session.call_tool("list_templates", {})
                    assert not lt_res.isError
                    lt_json = json.loads(lt_res.content[0].text)
                    assert {t["template_id"] for t in lt_json["items"]} == set(direct_templates.keys())
                    assert lt_json["items"][3]["typography"]["base_font_size_pt"] == 10.5

                    # 7. list_assets
                    la_res = await session.call_tool("list_assets", {})
                    assert not la_res.isError
                    la_text = la_res.content[0].text
                    assert "storage_path" not in la_text
                    assert str(data_dir) not in la_text
                    la_json = json.loads(la_text)
                    assert la_json["total"] == 2

                    # 8 & 9. list_cover_letters & get_cover_letter
                    lcl_res = await session.call_tool("list_cover_letters", {})
                    assert not lcl_res.isError
                    gcl_res = await session.call_tool(
                        "get_cover_letter",
                        {"cover_letter_id": seeded["cover_letter_id"]},
                    )
                    assert not gcl_res.isError
                    assert json.loads(gcl_res.content[0].text) == direct_cover_letter

                    # Resource reads
                    for uri in (
                        "tailorcv://system/status",
                        "tailorcv://career-vault",
                        "tailorcv://resumes",
                        f"tailorcv://resumes/{seeded['resume_ids'][0]}",
                        "tailorcv://templates",
                        "tailorcv://assets",
                        "tailorcv://cover-letters",
                    ):
                        r_res = await session.read_resource(uri)
                        assert len(r_res.contents) == 1
                        assert json.loads(r_res.contents[0].text)

                    # Multiple consecutive calls
                    for _ in range(10):
                        ping = await session.call_tool("tailorcv_status", {})
                        assert not ping.isError

                    # Verify DB state completely unchanged after all read-only operations
                    after_snapshot = _snapshot_db_state(db_file)
                    assert after_snapshot == before_snapshot

            # 3. Now keep MCP STDIO session alive WHILE backend restarts on new port & new token!
            async with stdio_client(live_params) as (rs2, ws2):
                async with ClientSession(rs2, ws2) as live_session:
                    await live_session.initialize()
                    s1 = json.loads(
                        (await live_session.call_tool("tailorcv_status", {})).content[0].text
                    )
                    assert s1["runtime_port"] == runtime1.port

                    # Stop runtime1 inside live MCP session -> error cleanly, then launch runtime2!
                    # (Simulate backend crash/restart while MCP STDIO process stays open)
                    break_port = runtime1.port
                    # Exiting outer async-with shuts down runtime1 cleanly; we test reconnect right below!
                    _ = break_port

        # Reconnect test keeping ONE live ClientSession open across backend restart:
        # Start backend A, open STDIO MCP session, verify call, shut backend A down cleanly,
        # start backend B on same data_dir (new dynamic port & new token), call tool on SAME MCP session!
        restart_dir = tmp_path / "live-session-reconnect"
        async with stdio_client(
            StdioServerParameters(
                command=sys.executable,
                args=["-u", "-m", "mcp_server", "--data-dir", str(restart_dir)],
                cwd=str(backend_dir),
                env={
                    **os.environ,
                    "TAILORCV_DATA_DIR": str(restart_dir),
                    "PYTHONUNBUFFERED": "1",
                },
            )
        ) as (rs_rec, ws_rec):
            async with ClientSession(rs_rec, ws_rec) as rec_session:
                await rec_session.initialize()

                # Backend A up
                async with _backend_process(restart_dir) as rt_a:
                    res_a = await rec_session.call_tool("tailorcv_status", {})
                    assert not res_a.isError
                    port_a = json.loads(res_a.content[0].text)["runtime_port"]
                    assert port_a == rt_a.port

                # Backend A closed -> clear error on SAME MCP session
                res_down = await rec_session.call_tool("tailorcv_status", {})
                assert res_down.isError is True

                # Backend B up on same data_dir with new port & rotated token -> SAME MCP session recovers!
                async with _backend_process(restart_dir) as rt_b:
                    res_b = await rec_session.call_tool("tailorcv_status", {})
                    assert not res_b.isError
                    status_b = json.loads(res_b.content[0].text)
                    assert status_b["connected"] is True
                    assert status_b["runtime_port"] == rt_b.port

                    # Confirm mcp.log never logged the IPC token
                    mcp_log = restart_dir / "logs" / "mcp.log"
                    if mcp_log.is_file():
                        log_text = mcp_log.read_text(encoding="utf-8")
                        assert rt_b.token not in log_text

    asyncio.run(_run())
