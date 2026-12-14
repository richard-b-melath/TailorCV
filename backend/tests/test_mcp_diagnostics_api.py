from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import sys
import time

from fastapi.testclient import TestClient
import httpx

from app.core.config import get_settings
from app.core.runtime_discovery import read_valid_runtime_info
from app.core.security import build_session_auth_state
from app.db.session import reset_db_state
from app.main import create_app
from app.services.mcp_diagnostics import sanitize_text


def test_mcp_status_diagnostics_and_secret_scrubbing(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = tmp_path / "diag-data"
    fake_claude_dir = tmp_path / "AppDataRoaming" / "Claude"
    fake_claude_dir.mkdir(parents=True, exist_ok=True)
    fake_claude_cfg = fake_claude_dir / "claude_desktop_config.json"
    fake_claude_cfg.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "lifeos": {"command": "lifeos-mcp.exe", "args": []},
                    "tailorcv": {
                        "command": sys.executable,
                        "args": ["-u", "-m", "mcp_server", "--data-dir", str(data_dir)],
                        "cwd": str(Path(__file__).resolve().parents[1]),
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    monkeypatch.setenv("TAILORCV_ENV", "production")
    monkeypatch.setenv("TAILORCV_REQUIRE_AUTH", "true")
    monkeypatch.setenv("APPDATA", str(tmp_path / "AppDataRoaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "AppDataLocal"))
    get_settings.cache_clear()
    reset_db_state()

    try:
        app = create_app()
        auth_state = build_session_auth_state(get_settings())
        app.state.auth_state = auth_state
        headers = {"X-TailorCV-Token": auth_state.token, "X-TailorCV-Client": "ui"}

        with TestClient(app) as client:
            assert client.get("/api/mcp/status").status_code == 401

            # Seed private Career Vault info to verify diagnostics never leak it
            vault_res = client.put(
                "/api/career-vault/personal-info",
                headers=headers,
                json={
                    "first_name": "SecretCandidate",
                    "last_name": "PrivatePerson",
                    "email": "secret.person@example.invalid",
                },
            )
            assert vault_res.status_code == 200

            # 1. GET /api/mcp/status
            st_res = client.get("/api/mcp/status", headers=headers)
            assert st_res.status_code == 200
            st = st_res.json()
            assert st["mcp_enabled"] is True
            assert st["read_only"] is False
            assert st["registered_tool_count"] >= 120
            assert len(st["tools_by_domain"]) == 12
            assert st["ipc_auth_enforced"] is True
            assert st["ipc_token_configured"] is True
            assert st["claude_desktop"]["config_detected"] is True
            assert st["claude_desktop"]["tailorcv_configured"] is True
            assert st["claude_desktop"]["other_servers_count"] == 1
            assert st["claude_desktop"]["connection_status"] == "not_observable"
            assert auth_state.token not in st_res.text
            assert "SecretCandidate" not in st_res.text

            # 2. POST /api/mcp/diagnostics
            diag_res = client.post("/api/mcp/diagnostics", headers=headers)
            assert diag_res.status_code == 200
            diag = diag_res.json()
            checks_by_id = {c["id"]: c for c in diag["checks"]}
            assert checks_by_id["runtime_discovery"]["status"] == "PASS"
            assert checks_by_id["ipc_auth"]["status"] == "PASS"
            assert checks_by_id["database"]["status"] == "PASS"
            assert checks_by_id["alembic_revision"]["status"] == "PASS"
            assert checks_by_id["required_routes"]["status"] == "PASS"
            assert checks_by_id["mcp_registration"]["status"] == "PASS"
            assert checks_by_id["write_access_isolated"]["status"] == "PASS"
            assert checks_by_id["write_access_isolated"]["details"]["user_db_modified"] is False
            assert checks_by_id["claude_session"]["status"] == "NOT OBSERVABLE"
            assert auth_state.token not in diag_res.text
            assert "SecretCandidate" not in diag_res.text

            # Real user DB remains untouched
            pi_after = client.get("/api/career-vault/personal-info", headers=headers).json()
            assert pi_after["first_name"] == "SecretCandidate"
            assert len(client.get("/api/projects", headers=headers).json()) == 0
            assert len(client.get("/api/resumes", headers=headers).json()) == 0

            # 3. GET /api/mcp/logs & redaction check
            logs_res = client.get("/api/mcp/logs", headers=headers)
            assert logs_res.status_code == 200
            assert auth_state.token not in logs_res.text
            assert (
                sanitize_text(f"X-TailorCV-Token: {auth_state.token}")
                == "X-TailorCV-Token: [REDACTED]"
            )
            assert (
                sanitize_text(r"C:\Users\jane.doe\AppData\Roaming\TailorCV\runtime.json")
                == r"C:\Users\<USER>\AppData\Roaming\TailorCV\runtime.json"
                or "%USERPROFILE%" in sanitize_text(str(Path.home() / "runtime.json"))
            )
            assert sanitize_text("/home/jane.doe/.config/Claude/cfg.json") == "/home/<USER>/.config/Claude/cfg.json"
            assert sanitize_text("contact jane.doe@example.com") == "contact [REDACTED_EMAIL]"
            home_user = Path.home().name
            if home_user and len(home_user) >= 3:
                assert f"\\{home_user}\\" not in st_res.text
                assert f"\\{home_user}\\" not in diag_res.text
                assert f"\\{home_user}\\" not in logs_res.text
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_mcp_live_handshake_endpoint_and_wrong_python_error_explanation(
    tmp_path: Path,
) -> None:
    data_dir = tmp_path / "live-diag-data"
    backend_dir = Path(__file__).resolve().parents[1]
    fake_roaming = tmp_path / "AppDataRoaming"
    fake_claude_dir = fake_roaming / "Claude"
    fake_claude_dir.mkdir(parents=True, exist_ok=True)
    cfg_file = fake_claude_dir / "claude_desktop_config.json"
    cfg_file.write_text(
        json.dumps(
            {
                "mcpServers": {
                    "lifeos": {"command": "lifeos-mcp.exe", "args": []},
                    "tailorcv": {
                        "command": sys.executable,
                        "args": ["-u", "-m", "mcp_server", "--data-dir", str(data_dir)],
                        "cwd": str(backend_dir),
                    },
                }
            }
        ),
        encoding="utf-8",
    )

    env_vars = dict(os.environ)
    env_vars["TAILORCV_DATA_DIR"] = str(data_dir)
    env_vars["TAILORCV_EXPORT_DIR"] = str(data_dir / "exports")
    env_vars["TAILORCV_ENV"] = "production"
    env_vars["TAILORCV_REQUIRE_AUTH"] = "true"
    env_vars["APPDATA"] = str(fake_roaming)
    env_vars["LOCALAPPDATA"] = str(tmp_path / "AppDataLocal")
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
            discovered = read_valid_runtime_info(data_dir, probe_health=True, cleanup_stale=False)
            if discovered is not None:
                break
            time.sleep(0.2)
        assert discovered is not None

        headers = {"X-TailorCV-Token": discovered.token, "X-TailorCV-Client": "ui"}
        with httpx.Client(base_url=discovered.base_url, headers=headers, timeout=30.0) as http:
            # Test valid live MCP handshake
            hs_res = http.post("/api/mcp/test-connection")
            assert hs_res.status_code == 200
            hs = hs_res.json()
            assert hs["success"] is True
            assert hs["tool_count"] >= 120
            assert hs["resource_count"] == 8
            assert hs["resource_template_count"] == 2
            assert hs["read_only"] is False
            assert hs["tailorcv_status_response"]["read_only"] is False
            assert hs["tailorcv_status_response"]["capabilities"]["mcp_enabled"] is True
            assert discovered.token not in hs_res.text

            # Now simulate wrong python executable in claude_desktop_config.json (lifeos untouched!)
            cfg_file.write_text(
                json.dumps(
                    {
                        "mcpServers": {
                            "lifeos": {"command": "lifeos-mcp.exe", "args": []},
                            "tailorcv": {
                                "command": str(tmp_path / "nonexistent_python.exe"),
                                "args": ["-m", "mcp_server"],
                                "cwd": str(backend_dir),
                            },
                        }
                    }
                ),
                encoding="utf-8",
            )
            bad_hs = http.post("/api/mcp/test-connection").json()
            assert bad_hs["success"] is False
            assert bad_hs["error_explanation"]["error_code"] == "MCP_WRONG_PYTHON"
            assert "lifeos" in json.loads(cfg_file.read_text(encoding="utf-8"))["mcpServers"]
    finally:
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
