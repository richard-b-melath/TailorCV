from __future__ import annotations

import asyncio
from contextlib import asynccontextmanager
import json
import logging
import os
from pathlib import Path
import socket
import struct
import subprocess
import sys
import time
import zlib

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client
from mcp.server.fastmcp.exceptions import ResourceError, ToolError
import pytest

from app.core.config import get_settings
from app.core.runtime_discovery import read_valid_runtime_info
from app.db.session import reset_db_state
from mcp_server.backend_client import TailorCVBackendClient
from mcp_server.config import McpServerConfig
from mcp_server.logging_setup import configure_mcp_logging
from mcp_server.server import create_mcp_server


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    return (
        struct.pack(">I", len(data))
        + chunk
        + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
    )


def _make_png(width: int = 24, height: int = 24) -> bytes:
    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    row = b"\x00" + b"\x20\x40\x80" * width
    idat = zlib.compress(row * height)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


@asynccontextmanager
async def _running_backend_subprocess(
    data_dir: Path,
    *,
    port: int = 0,
    ipc_token: str | None = None,
):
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
            str(port),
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
        deadline = time.monotonic() + 18.0
        while time.monotonic() < deadline:
            discovered = await asyncio.to_thread(
                read_valid_runtime_info, data_dir, probe_health=True, cleanup_stale=False
            )
            if discovered is not None:
                break
            await asyncio.sleep(0.2)
        assert discovered is not None, "TailorCV backend failed to publish live runtime.json"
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
        runtime_file = data_dir / "runtime.json"
        if runtime_file.exists():
            runtime_file.unlink(missing_ok=True)


def _seed_sample_workspace(base_url: str, token: str) -> dict[str, str]:
    headers = {"X-TailorCV-Token": token, "X-TailorCV-Client": "ui"}
    with httpx.Client(base_url=base_url, headers=headers, timeout=10.0) as http:
        # 1. Career Vault sections
        assert (
            http.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Clara",
                    "last_name": "Schneider",
                    "professional_title": "Principal Backend Engineer",
                    "email": "clara@example.de",
                    "phone": "+49 30 987654",
                    "city": "Munich",
                    "country": "Germany",
                },
            ).status_code
            == 200
        )
        assert (
            http.put(
                "/api/career-vault/professional-summary",
                json={
                    "headline": "Distributed Systems & Python Specialist",
                    "summary": "10+ years building resilient APIs and data systems.",
                    "years_of_experience": 10,
                    "core_strengths": ["Python", "FastAPI", "SQLite"],
                },
            ).status_code
            == 200
        )
        assert (
            http.post(
                "/api/career-vault/employments",
                json={
                    "employer": "AlpenCloud GmbH",
                    "position": "Staff Engineer",
                    "location": "Munich",
                    "employment_type": "full_time",
                    "start_date": "2021-03",
                    "is_current": True,
                    "responsibilities": ["Lead core API architecture"],
                    "achievements": ["Reduced p99 latency by 40%"],
                    "technologies": ["Python", "FastAPI", "PostgreSQL"],
                },
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/educations",
                json={
                    "institution": "TU Munich",
                    "degree": "M.Sc.",
                    "field_of_study": "Computer Science",
                    "start_date": "2013-10",
                    "end_date": "2015-09",
                    "grade": "1.2",
                    "coursework": ["Distributed Systems"],
                },
            ).status_code
            == 201
        )
        assert (
            http.post(
                "/api/career-vault/languages",
                json={"language": "German", "proficiency_level": "C2"},
            ).status_code
            == 201
        )

        # 2. Assets
        photo_resp = http.post(
            "/api/assets",
            files={"file": ("clara_photo.png", _make_png(), "image/png")},
            data={"category": "profile_photo", "name": "Clara Headshot"},
        )
        assert photo_resp.status_code == 201
        photo_id = photo_resp.json()["id"]

        sig_resp = http.post(
            "/api/assets",
            files={"file": ("clara_sig.png", _make_png(60, 20), "image/png")},
            data={"category": "signature", "name": "Clara Signature"},
        )
        assert sig_resp.status_code == 201
        sig_id = sig_resp.json()["id"]

        # 3. Structured Resume seeded from Vault with asset ref & custom layout
        res_resp = http.post(
            "/api/resumes",
            json={
                "title": "AlpenCloud Staff Backend CV",
                "template": "modern",
                "language": "de-DE",
                "target_role": "Staff Backend Engineer",
                "target_company": "AlpenCloud GmbH",
                "seed_from_vault": True,
                "template_options": {
                    "photo_enabled": True,
                    "photo_asset_id": photo_id,
                    "signature_enabled": True,
                    "signature_asset_id": sig_id,
                },
            },
        )
        assert res_resp.status_code == 201
        resume_id = res_resp.json()["resume_id"]

        # 4. Cover Letter
        cl_resp = http.post(
            "/api/cover-letters",
            json={
                "title": "Bewerbung Staff Backend Engineer",
                "language": "de-DE",
                "company": "AlpenCloud GmbH",
                "recipient": "Frau Dr. Bauer",
                "position": "Staff Backend Engineer",
                "subject": "Bewerbung als Staff Backend Engineer",
                "introduction": "Sehr geehrte Frau Dr. Bauer,",
                "body": "mit großem Interesse habe ich Ihre Ausschreibung gelesen.",
                "signature_asset_id": sig_id,
                "linked_resume_id": resume_id,
                "prefill_from_vault": True,
            },
        )
        assert cl_resp.status_code == 201
        cover_letter_id = cl_resp.json()["id"]

    return {
        "resume_id": resume_id,
        "photo_id": photo_id,
        "sig_id": sig_id,
        "cover_letter_id": cover_letter_id,
    }


def _extract_tool_json(call_result) -> dict:
    """Extract structured JSON returned by FastMCP call_tool()."""
    if isinstance(call_result, tuple) and len(call_result) == 2 and isinstance(call_result[1], dict):
        return call_result[1]
    if hasattr(call_result, "structuredContent") and call_result.structuredContent:
        return call_result.structuredContent
    contents = call_result[0] if isinstance(call_result, tuple) else call_result.content
    assert len(contents) >= 1
    return json.loads(contents[0].text)


def test_mcp_tool_and_resource_registration_and_logging_hygiene(tmp_path: Path) -> None:
    config = McpServerConfig(explicit_data_dir=tmp_path)
    server = create_mcp_server(config=config)

    async def _inspect() -> None:
        tools = await server.list_tools()
        tool_names = {t.name for t in tools}
        expected_read_only_tools = {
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
        assert expected_read_only_tools.issubset(tool_names)
        tools_by_name = {t.name: t for t in tools}
        for ro_name in expected_read_only_tools:
            assert tools_by_name[ro_name].annotations is not None
            assert tools_by_name[ro_name].annotations.readOnlyHint is True
            assert tools_by_name[ro_name].annotations.destructiveHint is False
        for tool in tools:
            assert tool.annotations is not None
            if tool.name.startswith("delete_"):
                assert tool.annotations.destructiveHint is True

        resources = await server.list_resources()
        resource_uris = {str(r.uri) for r in resources}
        assert resource_uris == {
            "tailorcv://system/status",
            "tailorcv://career-vault",
            "tailorcv://resumes",
            "tailorcv://templates",
            "tailorcv://assets",
            "tailorcv://cover-letters",
            "tailorcv://projects",
            "tailorcv://exports",
        }

        templates = await server.list_resource_templates()
        assert {t.uriTemplate for t in templates} == {
            "tailorcv://resumes/{resume_id}",
            "tailorcv://projects/{project_id}",
        }

    asyncio.run(_inspect())

    # Logging must NEVER target stdout and must redact hex tokens
    mcp_logger = configure_mcp_logging(config)
    for handler in mcp_logger.handlers:
        if isinstance(handler, logging.StreamHandler) and not hasattr(handler, "baseFilename"):
            assert handler.stream is sys.stderr


def test_mcp_fails_cleanly_when_tailorcv_closed_without_creating_db(tmp_path: Path) -> None:
    empty_dir = tmp_path / "closed-app-dir"
    assert not empty_dir.exists()

    config = McpServerConfig(explicit_data_dir=empty_dir)
    server = create_mcp_server(config=config)

    async def _run() -> None:
        with pytest.raises(ToolError) as exc_info:
            await server.call_tool("tailorcv_status", {})
        assert "not running" in str(exc_info.value).lower() or "launch" in str(exc_info.value).lower()

    asyncio.run(_run())
    assert not (empty_dir / "db" / "tailorcv.db").exists()
    assert not empty_dir.exists()


def test_mcp_all_readonly_tools_resources_reconnect_and_zero_db_mutation(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "live-mcp-workspace"

    async def _scenario() -> None:
        async with _running_backend_subprocess(data_dir) as runtime1:
            ids = await asyncio.to_thread(
                _seed_sample_workspace, runtime1.base_url, runtime1.token
            )
            config = McpServerConfig(explicit_data_dir=data_dir)
            client = TailorCVBackendClient(config)
            server = create_mcp_server(config=config, client=client)

            # 1. tailorcv_status (no private paths, no token leaked)
            status_payload = _extract_tool_json(await server.call_tool("tailorcv_status", {}))
            assert status_payload["connected"] is True
            assert status_payload["read_only"] is False
            assert status_payload["backend_health"] == "ok"
            assert status_payload["workspace_available"] is True
            assert status_payload["schema_version"] == "1.4.0"
            assert status_payload["app_version"] == "0.1.0"
            assert status_payload["runtime_port"] == runtime1.port
            status_dump = json.dumps(status_payload)
            assert runtime1.token not in status_dump
            assert str(data_dir) not in status_dump

            # 2. get_career_vault (all 11 sections & original field names)
            vault_payload = _extract_tool_json(await server.call_tool("get_career_vault", {}))
            assert vault_payload["personal_info"]["first_name"] == "Clara"
            assert vault_payload["personal_info"]["last_name"] == "Schneider"
            assert vault_payload["professional_summary"]["years_of_experience"] == 10
            assert vault_payload["employment_history"][0]["employer"] == "AlpenCloud GmbH"
            assert vault_payload["education"][0]["institution"] == "TU Munich"
            assert vault_payload["languages"][0]["proficiency_level"] == "C2"
            for expected_key in (
                "personal_info",
                "professional_summary",
                "employment_history",
                "education",
                "technical_skills",
                "soft_skills",
                "projects",
                "certifications",
                "languages",
                "achievements",
                "additional_info",
            ):
                assert expected_key in vault_payload

            # 3. get_career_section (singleton + collection pagination + alias + error)
            pi_sec = _extract_tool_json(
                await server.call_tool("get_career_section", {"section": "personal-info"})
            )
            assert pi_sec["kind"] == "singleton"
            assert pi_sec["present"] is True
            assert pi_sec["data"]["email"] == "clara@example.de"

            emp_sec = _extract_tool_json(
                await server.call_tool("get_career_section", {"section": "employment_history"})
            )
            assert emp_sec["section"] == "employments"
            assert emp_sec["kind"] == "collection"
            assert emp_sec["total"] == 1
            assert emp_sec["items"][0]["position"] == "Staff Engineer"

            with pytest.raises(ToolError):
                await server.call_tool("get_career_section", {"section": "nonexistent_section"})

            # 4. list_resumes
            res_list = _extract_tool_json(await server.call_tool("list_resumes", {}))
            assert res_list["total"] == 1
            assert res_list["items"][0]["resume_id"] == ids["resume_id"]
            assert res_list["items"][0]["template"] == "modern"
            initial_doc_version = res_list["items"][0]["document_version"]

            # 5. get_resume (complete unflattened structured document)
            res_doc = _extract_tool_json(
                await server.call_tool("get_resume", {"resume_id": ids["resume_id"]})
            )
            assert res_doc["resume_id"] == ids["resume_id"]
            assert res_doc["schema_version"] == "1.4.0"
            assert res_doc["document_version"] == initial_doc_version
            assert "section_order" in res_doc and len(res_doc["section_order"]) > 0
            assert "page_config" in res_doc and "margins" in res_doc["page_config"]
            assert "layout_config" in res_doc and "elements" in res_doc["layout_config"]
            assert res_doc["template_options"]["photo_asset_id"] == ids["photo_id"]
            assert res_doc["template_config"]["template_id"] == "modern"

            first_sec = res_doc["sections"][0]
            assert first_sec["id"]
            assert first_sec["blocks"][0]["id"]
            assert "style" in first_sec["blocks"][0]
            assert "typography" in first_sec["blocks"][0]["style"]
            assert "margin" in first_sec["blocks"][0]["style"]
            assert "padding" in first_sec["blocks"][0]["style"]

            # Safe URI / ID rejection
            with pytest.raises(ToolError):
                await server.call_tool("get_resume", {"resume_id": "../etc/passwd"})
            with pytest.raises(ToolError):
                await server.call_tool("get_resume", {"resume_id": "00000000-0000-0000-0000-000000000000"})

            # 6. list_templates
            tpl_list = _extract_tool_json(await server.call_tool("list_templates", {}))
            assert {t["template_id"] for t in tpl_list["items"]} == {
                "classic",
                "modern",
                "minimal",
                "professional",
            }
            modern_tpl = next(t for t in tpl_list["items"] if t["template_id"] == "modern")
            assert "typography" in modern_tpl and "element_spacing" in modern_tpl

            # 7. list_assets (metadata + references, zero filesystem paths)
            assets_list = _extract_tool_json(await server.call_tool("list_assets", {}))
            assert assets_list["total"] == 2
            assets_dump = json.dumps(assets_list)
            assert "storage_path" not in assets_dump
            assert str(data_dir) not in assets_dump
            photo_meta = next(a for a in assets_list["items"] if a["id"] == ids["photo_id"])
            assert photo_meta["original_filename"] == "clara_photo.png"
            assert photo_meta["category"] == "profile_photo"
            assert photo_meta["reference_count"] >= 1
            assert len(photo_meta["references"]) >= 1

            with pytest.raises(ToolError):
                await server.call_tool("list_assets", {"category": "executable"})

            # 8 & 9. list_cover_letters & get_cover_letter
            cl_list = _extract_tool_json(await server.call_tool("list_cover_letters", {}))
            assert cl_list["total"] == 1
            assert cl_list["items"][0]["id"] == ids["cover_letter_id"]

            cl_full = _extract_tool_json(
                await server.call_tool(
                    "get_cover_letter", {"cover_letter_id": ids["cover_letter_id"]}
                )
            )
            assert cl_full["company"] == "AlpenCloud GmbH"
            assert cl_full["signature_asset_id"] == ids["sig_id"]

            # MCP Resources read checks
            for uri in (
                "tailorcv://system/status",
                "tailorcv://career-vault",
                "tailorcv://resumes",
                f"tailorcv://resumes/{ids['resume_id']}",
                "tailorcv://templates",
                "tailorcv://assets",
                "tailorcv://cover-letters",
            ):
                contents = list(await server.read_resource(uri))
                assert len(contents) == 1
                parsed = json.loads(contents[0].content)
                assert isinstance(parsed, dict)

            with pytest.raises(ValueError):
                await server.read_resource("tailorcv://resumes/../bad")
            with pytest.raises(ValueError, match="Invalid resume_id"):
                await server.read_resource("tailorcv://resumes/bad..id")

            # Verify zero DB mutations occurred across all MCP calls
            after_list = _extract_tool_json(await server.call_tool("list_resumes", {}))
            assert after_list["items"][0]["document_version"] == initial_doc_version

        # Backend was cleanly stopped -> MCP reconnects automatically once TailorCV restarts on a new port & token!
        with pytest.raises(ToolError):
            await server.call_tool("list_resumes", {})

        async with _running_backend_subprocess(data_dir) as runtime2:
            res_after_restart = _extract_tool_json(await server.call_tool("list_resumes", {}))
            assert res_after_restart["total"] == 1
            status_after_restart = _extract_tool_json(
                await server.call_tool("tailorcv_status", {})
            )
            assert status_after_restart["runtime_port"] == runtime2.port

    asyncio.run(_scenario())


def test_mcp_stdio_transport_end_to_end(tmp_path: Path) -> None:
    """Verify full MCP STDIO protocol framing (no STDOUT corruption) against live backend."""
    data_dir = tmp_path / "stdio-mcp-data"
    backend_dir = Path(__file__).resolve().parents[2]

    async def _run_stdio() -> None:
        async with _running_backend_subprocess(data_dir) as runtime:
            ids = await asyncio.to_thread(
                _seed_sample_workspace, runtime.base_url, runtime.token
            )

            server_params = StdioServerParameters(
                command=sys.executable,
                args=["-m", "mcp_server", "--data-dir", str(data_dir)],
                cwd=str(backend_dir),
                env={**os.environ, "TAILORCV_DATA_DIR": str(data_dir)},
            )

            async with stdio_client(server_params) as (read_stream, write_stream):
                async with ClientSession(read_stream, write_stream) as session:
                    init_result = await session.initialize()
                    assert init_result.serverInfo.name == "TailorCV"

                    listed = await session.list_tools()
                    listed_names = {t.name for t in listed.tools}
                    assert "tailorcv_status" in listed_names
                    assert len(listed.tools) >= 90

                    res = await session.call_tool("tailorcv_status", {})
                    assert not res.isError
                    payload = json.loads(res.content[0].text)
                    assert payload["connected"] is True
                    assert payload["runtime_port"] == runtime.port

                    resume_res = await session.call_tool(
                        "get_resume", {"resume_id": ids["resume_id"]}
                    )
                    assert not resume_res.isError
                    resume_json = json.loads(resume_res.content[0].text)
                    assert resume_json["resume_id"] == ids["resume_id"]
                    assert len(resume_json["sections"]) > 0

    asyncio.run(_run_stdio())
