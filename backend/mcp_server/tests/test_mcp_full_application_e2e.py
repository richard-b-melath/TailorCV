from __future__ import annotations

import asyncio
import base64
from contextlib import asynccontextmanager, suppress
import json
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
import time
from typing import Any
import zlib

import httpx
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from app.core.runtime_discovery import read_valid_runtime_info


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
    blocks = [
        getattr(b, "text", "") for b in res.content if getattr(b, "type", None) == "text"
    ]
    assert blocks, f"Tool {name} returned no text content"
    return json.loads(blocks[0])


async def _call_expect_error(
    session: ClientSession, name: str, arguments: dict[str, Any]
) -> str:
    res = await session.call_tool(name, arguments)
    assert res.isError is True, f"Expected tool {name} to fail, but it succeeded."
    blocks = [
        getattr(b, "text", "") for b in res.content if getattr(b, "type", None) == "text"
    ]
    return blocks[0] if blocks else ""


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


def test_stage_g_full_application_mcp_read_write_and_project_export_e2e(
    tmp_path: Path,
) -> None:
    """Comprehensive Stage G E2E across all 12 MCP domains, project folders, SSE, and restart recovery."""
    data_dir = tmp_path / "full-app-e2e-data"
    custom_exports_dir = tmp_path / "Custom TailorCV Exports"
    backend_dir = Path(__file__).resolve().parents[2]

    async def _run() -> None:
        server_params = StdioServerParameters(
            command=sys.executable,
            args=["-m", "mcp_server", "--data-dir", str(data_dir)],
            cwd=str(backend_dir),
            env={**os.environ, "TAILORCV_DATA_DIR": str(data_dir)},
        )

        project_id = ""
        resume_id = ""
        cl_id = ""
        package_files: list[str] = []

        async with _backend_process(data_dir) as rt1:
            sse_events: list[dict[str, Any]] = []
            sse_ready = asyncio.Event()
            sse_task = asyncio.create_task(
                _collect_sse_events(rt1.base_url, rt1.token, sse_events, sse_ready)
            )
            try:
                await asyncio.wait_for(sse_ready.wait(), timeout=5.0)
                async with stdio_client(server_params) as (r, w):
                    async with ClientSession(r, w) as session:
                        await session.initialize()

                        # ----------------------------------------------------------
                        # 0. Tool Inventory Verification across all 12 domains
                        # ----------------------------------------------------------
                        tools = (await session.list_tools()).tools
                        tool_names = {t.name for t in tools}
                        required_tools = {
                            # system
                            "tailorcv_status",
                            # career_vault (+ deletes)
                            "get_career_vault",
                            "get_career_section",
                            "populate_career_vault",
                            "create_personal_info",
                            "delete_personal_info",
                            "delete_professional_summary",
                            "delete_additional_info",
                            "delete_employment",
                            "delete_education",
                            "delete_technical_skill",
                            "delete_soft_skill",
                            "delete_project",
                            "delete_certification",
                            "delete_language",
                            "delete_achievement",
                            # application_projects
                            "list_application_projects",
                            "get_application_project",
                            "create_application_project",
                            "update_application_project",
                            "rename_application_project",
                            "archive_application_project",
                            "delete_application_project",
                            "associate_resume_to_project",
                            "detach_resume_from_project",
                            "associate_cover_letter_to_project",
                            "detach_cover_letter_from_project",
                            "list_project_documents",
                            "list_project_exports",
                            # resumes
                            "list_resumes",
                            "get_resume",
                            "create_resume",
                            "update_resume",
                            "duplicate_resume",
                            "archive_resume",
                            "delete_resume",
                            # document_editor
                            "get_resume_schema",
                            "validate_and_migrate_resume",
                            "replace_resume_document",
                            "add_resume_section",
                            "update_resume_section",
                            "reorder_resume_sections",
                            "delete_resume_section",
                            "add_resume_block",
                            "update_resume_block",
                            "reorder_resume_blocks",
                            "duplicate_resume_block",
                            "delete_resume_block",
                            "preview_resume",
                            # layouts
                            "get_resume_layout",
                            "update_resume_page_config",
                            "update_resume_layout_config",
                            "update_resume_template_options",
                            "update_resume_element_style",
                            # templates
                            "list_templates",
                            "get_template",
                            "update_template_config",
                            "duplicate_template",
                            "reset_template_config",
                            "delete_custom_template",
                            # assets
                            "list_assets",
                            "get_asset",
                            "get_asset_references",
                            "upload_asset",
                            "update_asset_metadata",
                            "attach_resume_photo",
                            "detach_resume_photo",
                            "attach_resume_signature",
                            "detach_resume_signature",
                            "attach_block_asset",
                            "detach_block_asset",
                            "delete_asset",
                            # cover_letters
                            "list_cover_letters",
                            "get_cover_letter",
                            "create_cover_letter",
                            "update_cover_letter",
                            "delete_cover_letter",
                            "preview_cover_letter",
                            # versions
                            "list_resume_versions",
                            "get_resume_version",
                            "create_resume_snapshot",
                            "restore_resume_version",
                            # exports & settings
                            "export_resume_pdf",
                            "export_resume_docx",
                            "export_cover_letter_pdf",
                            "export_cover_letter_docx",
                            "export_project_package",
                            "list_export_history",
                            "open_export_folder",
                            "get_export_location",
                            "set_export_location",
                            "reset_export_location",
                            "get_application_settings",
                        }
                        assert required_tools.issubset(tool_names)

                        # ----------------------------------------------------------
                        # 1. Settings domain
                        # ----------------------------------------------------------
                        app_settings = await _call_json(
                            session, "get_application_settings", {}
                        )
                        assert app_settings["app_name"] == "TailorCV"
                        set_loc = await _call_json(
                            session,
                            "set_export_location",
                            {"export_dir": str(custom_exports_dir)},
                        )
                        assert Path(set_loc["export_dir"]).resolve() == custom_exports_dir.resolve()

                        # ----------------------------------------------------------
                        # 2. Career Vault write & confirmed delete across sections
                        # ----------------------------------------------------------
                        await _call_json(
                            session,
                            "create_personal_info",
                            {
                                "first_name": "Clara",
                                "last_name": "Richter",
                                "professional_title": "Data Analyst",
                                "email": "clara.richter@example.de",
                                "city": "Munich",
                                "country": "Germany",
                            },
                        )
                        await _call_json(
                            session,
                            "create_professional_summary",
                            {"summary": "Data & analytics specialist in SQL and Python."},
                        )
                        emp = (
                            await _call_json(
                                session,
                                "create_employment",
                                {
                                    "employer": "Isar Metrics GmbH",
                                    "position": "Working Student Data Analyst",
                                    "start_date": "2023-04",
                                    "is_current": True,
                                    "responsibilities": ["Built KPI reporting in Python and SQL"],
                                },
                            )
                        )["record"]
                        temp_skill = (
                            await _call_json(
                                session,
                                "create_technical_skill",
                                {
                                    "name": "Transient Tool",
                                    "category": "Other",
                                    "proficiency": "beginner",
                                },
                            )
                        )["record"]
                        await _call_expect_error(
                            session,
                            "delete_technical_skill",
                            {"entry_id": temp_skill["id"], "confirm_delete": False},
                        )
                        del_sk = await _call_json(
                            session,
                            "delete_technical_skill",
                            {"entry_id": temp_skill["id"], "confirm_delete": True},
                        )
                        assert del_sk["deleted"] is True

                        # ----------------------------------------------------------
                        # 3. Application Projects CRUD + Rename + Archive + Delete
                        # ----------------------------------------------------------
                        proj = await _call_json(
                            session,
                            "create_application_project",
                            {
                                "name": "BMW Werkstudent Data Analyst",
                                "company": "BMW Group",
                                "role_title": "Werkstudent Data Analyst",
                                "job_url": "https://jobs.example.de/bmw-da",
                                "job_description": "Analyze vehicle telemetry KPIs with SQL & Python.",
                                "notes": "Claude analysis: Emphasize Isar Metrics SQL pipeline.",
                                "tags": ["werkstudent", "munich"],
                            },
                        )
                        project_id = proj["id"]
                        assert proj["folder_slug"] == "BMW_Werkstudent_Data_Analyst"

                        temp_proj = await _call_json(
                            session,
                            "create_application_project",
                            {"name": "Temporary Project To Delete"},
                        )
                        await _call_expect_error(
                            session,
                            "delete_application_project",
                            {"project_id": temp_proj["id"], "confirm_delete": False},
                        )
                        await _call_json(
                            session,
                            "delete_application_project",
                            {"project_id": temp_proj["id"], "confirm_delete": True},
                        )

                        # ----------------------------------------------------------
                        # 4. Resumes & Document Editor + Optimistic Concurrency
                        # ----------------------------------------------------------
                        schema_resp = await _call_json(session, "get_resume_schema", {})
                        assert schema_resp["schema_version"] == "1.4.0"

                        resume = await _call_json(
                            session,
                            "create_resume",
                            {
                                "title": "BMW Data Analyst CV",
                                "template": "modern",
                                "language": "en-GB",
                                "target_role": "Werkstudent Data Analyst",
                                "target_company": "BMW Group",
                                "seed_from_vault": True,
                            },
                        )
                        resume_id = resume["resume_id"]
                        assert resume["document_version"] == 1

                        # Associate to Application Project
                        docs_resp = await _call_json(
                            session,
                            "associate_resume_to_project",
                            {"project_id": project_id, "resume_id": resume_id},
                        )
                        assert len(docs_resp["resumes"]) == 1

                        # Refresh current version and test stale version rejection
                        resume = await _call_json(
                            session, "get_resume", {"resume_id": resume_id}
                        )
                        cur_ver = resume["document_version"]
                        await _call_expect_error(
                            session,
                            "update_resume",
                            {
                                "resume_id": resume_id,
                                "notes": "Should conflict",
                                "expected_version": cur_ver + 99,
                            },
                        )

                        # Add section + blocks + reorder + duplicate + style + delete
                        sec_added = await _call_json(
                            session,
                            "add_resume_section",
                            {
                                "resume_id": resume_id,
                                "section_type": "custom",
                                "title": "Selected Analytics Highlights",
                                "expected_version": cur_ver,
                            },
                        )
                        new_sec = sec_added["sections"][-1]
                        b1_doc = await _call_json(
                            session,
                            "add_resume_block",
                            {
                                "resume_id": resume_id,
                                "section_id": new_sec["id"],
                                "element_type": "paragraph",
                                "content": {"text": "Automated weekly fleet KPI exports."},
                            },
                        )
                        b1_id = b1_doc["sections"][-1]["blocks"][0]["id"]
                        b2_doc = await _call_json(
                            session,
                            "duplicate_resume_block",
                            {
                                "resume_id": resume_id,
                                "section_id": new_sec["id"],
                                "element_id": b1_id,
                            },
                        )
                        b2_id = b2_doc["sections"][-1]["blocks"][1]["id"]
                        reordered_blk_doc = await _call_json(
                            session,
                            "reorder_resume_blocks",
                            {
                                "resume_id": resume_id,
                                "section_id": new_sec["id"],
                                "element_ids": [b2_id, b1_id],
                            },
                        )
                        assert [
                            b["id"] for b in reordered_blk_doc["sections"][-1]["blocks"]
                        ] == [b2_id, b1_id]

                        await _call_expect_error(
                            session,
                            "delete_resume_block",
                            {
                                "resume_id": resume_id,
                                "section_id": new_sec["id"],
                                "element_id": b2_id,
                                "confirm_delete": False,
                            },
                        )
                        await _call_json(
                            session,
                            "delete_resume_block",
                            {
                                "resume_id": resume_id,
                                "section_id": new_sec["id"],
                                "element_id": b2_id,
                                "confirm_delete": True,
                            },
                        )

                        # Duplicate + Archive + Delete test copy of resume
                        dup_res = await _call_json(
                            session,
                            "duplicate_resume",
                            {"resume_id": resume_id, "title": "Disposable Resume Copy"},
                        )
                        arch_res = await _call_json(
                            session,
                            "archive_resume",
                            {"resume_id": dup_res["resume_id"]},
                        )
                        assert arch_res["metadata"]["status"] == "archived"
                        await _call_expect_error(
                            session,
                            "delete_resume",
                            {"resume_id": dup_res["resume_id"], "confirm_delete": False},
                        )
                        await _call_json(
                            session,
                            "delete_resume",
                            {"resume_id": dup_res["resume_id"], "confirm_delete": True},
                        )

                        # ----------------------------------------------------------
                        # 5. Layout, Per-Element Style & Custom Template Duplication
                        # ----------------------------------------------------------
                        styled_doc = await _call_json(
                            session,
                            "update_resume_element_style",
                            {
                                "resume_id": resume_id,
                                "section_id": new_sec["id"],
                                "element_id": b1_id,
                                "alignment": "left",
                                "typography": {"font_weight": 600, "color": "#1e3a5f"},
                                "after_spacing_mm": 3.5,
                            },
                        )
                        assert (
                            styled_doc["sections"][-1]["blocks"][0]["style"]["typography"][
                                "color"
                            ]
                            == "#1e3a5f"
                        )
                        layout_upd = await _call_json(
                            session,
                            "update_resume_layout_config",
                            {
                                "resume_id": resume_id,
                                "global_settings": {"section_spacing_mm": 6.5},
                                "elements": {"section_headings": {"font_size_pt": 11.5}},
                            },
                        )
                        assert (
                            layout_upd["layout_config"]["global_settings"][
                                "section_spacing_mm"
                            ]
                            == 6.5
                        )
                        await _call_json(
                            session,
                            "update_resume_page_config",
                            {
                                "resume_id": resume_id,
                                "margins": {"top_mm": 15.0, "left_mm": 17.0},
                            },
                        )

                        custom_tpl = await _call_json(
                            session,
                            "duplicate_template",
                            {
                                "source_template_id": "modern",
                                "name": "BMW Executive Modern",
                                "template_id": "bmw-modern-custom",
                            },
                        )
                        assert custom_tpl["is_custom"] is True
                        assert custom_tpl["base_template_id"] == "modern"
                        await _call_json(
                            session,
                            "update_template_config",
                            {
                                "template_id": custom_tpl["template_id"],
                                "typography": {"accent_color": "#0f2942"},
                            },
                        )
                        await _call_json(
                            session,
                            "update_resume",
                            {
                                "resume_id": resume_id,
                                "template": custom_tpl["template_id"],
                            },
                        )
                        prev_meta = await _call_json(
                            session,
                            "preview_resume",
                            {"resume_id": resume_id, "include_html": False},
                        )
                        assert prev_meta["template_id"] == "modern"

                        # ----------------------------------------------------------
                        # 6. Assets Upload, Attach, Reference Protection & Delete
                        # ----------------------------------------------------------
                        photo_b64 = base64.b64encode(_make_png(48, 48)).decode("ascii")
                        sig_b64 = base64.b64encode(_make_png(64, 24)).decode("ascii")
                        photo_asset = await _call_json(
                            session,
                            "upload_asset",
                            {
                                "filename": "clara_photo.png",
                                "content_base64": photo_b64,
                                "category": "profile_photo",
                                "name": "Clara Portrait",
                            },
                        )
                        sig_asset = await _call_json(
                            session,
                            "upload_asset",
                            {
                                "filename": "clara_sig.png",
                                "content_base64": sig_b64,
                                "category": "signature",
                                "name": "Clara Signature",
                            },
                        )
                        await _call_json(
                            session,
                            "attach_resume_photo",
                            {
                                "resume_id": resume_id,
                                "asset_id": photo_asset["id"],
                                "enabled": True,
                                "position": "top-right",
                            },
                        )
                        await _call_json(
                            session,
                            "attach_resume_signature",
                            {
                                "resume_id": resume_id,
                                "asset_id": sig_asset["id"],
                                "enabled": True,
                                "signature_place": "Munich",
                                "signature_name": "Clara Richter",
                            },
                        )
                        # Cannot silently delete referenced asset
                        await _call_expect_error(
                            session,
                            "delete_asset",
                            {
                                "asset_id": photo_asset["id"],
                                "confirm_delete": True,
                                "force": False,
                            },
                        )

                        # Upload disposable asset & delete cleanly
                        unused_asset = await _call_json(
                            session,
                            "upload_asset",
                            {
                                "filename": "unused.png",
                                "content_base64": photo_b64,
                                "category": "additional_image",
                            },
                        )
                        await _call_json(
                            session,
                            "delete_asset",
                            {"asset_id": unused_asset["id"], "confirm_delete": True},
                        )

                        # ----------------------------------------------------------
                        # 7. Cover Letter Studio CRUD, Formatting, Link & Preview
                        # ----------------------------------------------------------
                        cl = await _call_json(
                            session,
                            "create_cover_letter",
                            {
                                "title": "BMW Data Analyst Cover Letter",
                                "language": "en-GB",
                                "company": "BMW Group",
                                "recipient": "Hiring Team",
                                "position": "Werkstudent Data Analyst",
                                "introduction": "I am eager to support BMW analytics.",
                                "body": "At Isar Metrics GmbH I built automated Python pipelines.",
                                "signature_asset_id": sig_asset["id"],
                                "linked_resume_id": resume_id,
                                "project_id": project_id,
                                "formatting": {"accent_color": "#0f2942", "font_size_pt": 10.0},
                            },
                        )
                        cl_id = cl["id"]
                        assert cl["project_id"] == project_id
                        assert cl["formatting"]["accent_color"] == "#0f2942"
                        cl_prev = await _call_json(
                            session,
                            "preview_cover_letter",
                            {"cover_letter_id": cl_id, "include_html": True},
                        )
                        assert "#0f2942" in cl_prev["full_html"]

                        # ----------------------------------------------------------
                        # 8. Version History: Origin, Snapshots & Confirmed Restore
                        # ----------------------------------------------------------
                        versions = await _call_json(
                            session, "list_resume_versions", {"resume_id": resume_id}
                        )
                        assert all(v["origin"] == "mcp" for v in versions["items"])
                        snap = await _call_json(
                            session,
                            "create_resume_snapshot",
                            {"resume_id": resume_id, "label": "Pre-restore checkpoint"},
                        )
                        assert snap["save_kind"] == "snapshot"
                        assert snap["origin"] == "mcp"
                        snap_detail = await _call_json(
                            session,
                            "get_resume_version",
                            {"resume_id": resume_id, "version_id": snap["id"]},
                        )
                        assert snap_detail["document_json"]["resume_id"] == resume_id

                        await _call_expect_error(
                            session,
                            "restore_resume_version",
                            {
                                "resume_id": resume_id,
                                "version_id": snap["id"],
                                "confirm_restore": False,
                            },
                        )
                        restored = await _call_json(
                            session,
                            "restore_resume_version",
                            {
                                "resume_id": resume_id,
                                "version_id": snap["id"],
                                "confirm_restore": True,
                            },
                        )
                        assert restored["restored_from_version"] == snap["version_number"]

                        # ----------------------------------------------------------
                        # 9. Complete Project Package Export -> Project Folder/Timestamp
                        # ----------------------------------------------------------
                        pkg = await _call_json(
                            session,
                            "export_project_package",
                            {
                                "project_id": project_id,
                                "resume_id": resume_id,
                                "cover_letter_id": cl_id,
                                "include_pdf": True,
                                "include_docx": True,
                            },
                        )
                        assert pkg["folder_slug"] == "BMW_Werkstudent_Data_Analyst"
                        session_folder = Path(pkg["session_folder"])
                        assert session_folder.is_dir()
                        assert session_folder.parent.name == "BMW_Werkstudent_Data_Analyst"
                        assert session_folder.parent.parent.resolve() == custom_exports_dir.resolve()
                        assert re.match(r"^\d{4}-\d{2}-\d{2}_\d{2}-\d{2}-\d{2}", session_folder.name)

                        exported_names = {ex["filename"]: ex for ex in pkg["exports"]}
                        assert set(exported_names.keys()) == {
                            "CV.pdf",
                            "CV.docx",
                            "Cover_Letter.pdf",
                            "Cover_Letter.docx",
                        }
                        for fname, ex_item in exported_names.items():
                            p = Path(ex_item["saved_path"])
                            assert p.is_file()
                            assert p.parent.resolve() == session_folder.resolve()
                            raw = p.read_bytes()
                            if fname.endswith(".pdf"):
                                assert raw.startswith(b"%PDF-")
                            else:
                                assert raw.startswith(b"PK")
                            package_files.append(str(p))

                        # Reject opening arbitrary directory outside export dir
                        await _call_expect_error(
                            session,
                            "open_export_folder",
                            {"path": str(Path.home())},
                        )

                # Wait briefly for SSE delivery
                deadline = time.monotonic() + 3.0
                topics_seen: set[str] = set()
                while time.monotonic() < deadline:
                    topics_seen = {
                        ev.get("topic")
                        for ev in sse_events
                        if ev.get("origin") == "mcp"
                    }
                    if {
                        "career_vault",
                        "application_project",
                        "resume",
                        "cover_letter",
                        "template",
                        "asset",
                        "settings",
                    }.issubset(topics_seen):
                        break
                    await asyncio.sleep(0.05)

                assert {
                    "career_vault",
                    "application_project",
                    "resume",
                    "cover_letter",
                    "template",
                    "asset",
                    "settings",
                }.issubset(topics_seen)
            finally:
                sse_task.cancel()
                with suppress(asyncio.CancelledError):
                    await sse_task

        # ----------------------------------------------------------
        # 10. Full Restart Persistence & Resource Reads
        # ----------------------------------------------------------
        async with _backend_process(data_dir) as _rt2:
            async with stdio_client(server_params) as (r2, w2):
                async with ClientSession(r2, w2) as session2:
                    await session2.initialize()
                    proj_res = await session2.read_resource("tailorcv://projects")
                    projects_json = json.loads(proj_res.contents[0].text)
                    assert any(p["id"] == project_id for p in projects_json["items"])

                    proj_detail_res = await session2.read_resource(
                        f"tailorcv://projects/{project_id}"
                    )
                    proj_detail = json.loads(proj_detail_res.contents[0].text)
                    assert len(proj_detail["exports"]) == 4
                    assert {e["saved_path"] for e in proj_detail["exports"]} == set(
                        package_files
                    )

                    exp_res = await session2.read_resource("tailorcv://exports")
                    exp_json = json.loads(exp_res.contents[0].text)
                    assert len(exp_json["items"]) >= 4

                    # Clean up employment using confirmed delete after restart too
                    vault = await _call_json(session2, "get_career_vault", {})
                    assert len(vault["employment_history"]) == 1
                    assert vault["employment_history"][0]["id"] == emp["id"]
                    await _call_json(
                        session2,
                        "delete_employment",
                        {"entry_id": emp["id"], "confirm_delete": True},
                    )
                    vault_after = await _call_json(session2, "get_career_vault", {})
                    assert vault_after["employment_history"] == []

    asyncio.run(_run())
