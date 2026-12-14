from __future__ import annotations

import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request

from fastapi.testclient import TestClient
from sqlalchemy import text

import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.core.security import build_session_auth_state
from app.core.events import ChangeEventBroker, get_event_broker
from app.core.runtime_discovery import (
    is_process_alive,
    read_valid_runtime_info,
    write_runtime_info_atomic,
)
from app.db.session import get_engine, get_session_factory, reset_db_state
from app.main import create_app


def _setup_env(
    tmp_path: Path,
    monkeypatch,
    *,
    require_auth: bool | None = True,
    env: str = "development",
    ipc_token: str | None = None,
) -> Path:
    data_dir = tmp_path / "tailorcv-stage2-mcp"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    monkeypatch.setenv("TAILORCV_EXPORT_DIR", str(data_dir / "exports"))
    monkeypatch.setenv("TAILORCV_ENV", env)
    if require_auth is None:
        monkeypatch.delenv("TAILORCV_REQUIRE_AUTH", raising=False)
    else:
        monkeypatch.setenv("TAILORCV_REQUIRE_AUTH", "true" if require_auth else "false")
    if ipc_token is None:
        monkeypatch.delenv("TAILORCV_IPC_TOKEN", raising=False)
    else:
        monkeypatch.setenv("TAILORCV_IPC_TOKEN", ipc_token)
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def test_dynamic_port_runtime_discovery_creation_and_graceful_cleanup(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = tmp_path / "live-runtime-data"
    env_vars = dict(os.environ)
    env_vars["TAILORCV_DATA_DIR"] = str(data_dir)
    env_vars["TAILORCV_ENV"] = "production"
    env_vars["TAILORCV_REQUIRE_AUTH"] = "true"
    env_vars.pop("TAILORCV_IPC_TOKEN", None)

    backend_dir = Path(__file__).resolve().parents[1]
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

    runtime_path = data_dir / "runtime.json"
    discovered = None
    try:
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            discovered = read_valid_runtime_info(
                data_dir, probe_health=True, cleanup_stale=False
            )
            if discovered is not None:
                break
            time.sleep(0.2)

        assert discovered is not None, "runtime.json was not published with live backend"
        assert is_process_alive(discovered.pid)
        assert 1 <= discovered.port <= 65535
        assert discovered.port != 8000
        assert discovered.base_url == f"http://127.0.0.1:{discovered.port}"
        assert len(discovered.token) == 64

        # Unauthenticated /health is minimal and free of private info
        with urllib.request.urlopen(f"{discovered.base_url}/health", timeout=2.0) as resp:
            assert resp.status == 200
            health_json = json.loads(resp.read().decode("utf-8"))
        assert health_json == {"status": "ok", "service": "tailorcv"}

        # Protected API route rejects missing token and accepts discovered token
        try:
            urllib.request.urlopen(f"{discovered.base_url}/api/resumes", timeout=2.0)
            raise AssertionError("Expected 401 without token")
        except urllib.error.HTTPError as err:
            assert err.code == 401

        req = urllib.request.Request(
            f"{discovered.base_url}/api/resumes",
            headers={"X-TailorCV-Token": discovered.token},
        )
        with urllib.request.urlopen(req, timeout=2.0) as resp:
            assert resp.status == 200
    finally:
        # Simulate crash / hard kill of backend tree -> stale runtime.json must NOT be trusted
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

    # After simulated hard crash, reader must reject dead runtime.json and clean it up
    assert read_valid_runtime_info(data_dir, probe_health=True, cleanup_stale=True) is None
    assert not runtime_path.exists()

    # Verify graceful shutdown path via TestClient lifespan removes runtime.json immediately
    _setup_env(tmp_path / "graceful", monkeypatch, require_auth=True, env="production")
    graceful_runtime = (tmp_path / "graceful" / "tailorcv-stage2-mcp" / "runtime.json")
    try:
        with TestClient(create_app()):
            assert graceful_runtime.is_file()
        assert not graceful_runtime.exists(), "runtime.json must be removed on graceful shutdown"
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_stale_and_invalid_runtime_info_rejected_and_cleaned(tmp_path: Path) -> None:
    data_dir = tmp_path / "stale-runtime"
    data_dir.mkdir(parents=True, exist_ok=True)
    runtime_path = data_dir / "runtime.json"

    # 1. Corrupt JSON
    runtime_path.write_text("{broken json", encoding="utf-8")
    assert read_valid_runtime_info(data_dir, probe_health=False) is None
    assert not runtime_path.exists()

    # 2. Dead PID
    write_runtime_info_atomic(
        runtime_path,
        pid=999_999_999,
        host="127.0.0.1",
        port=45123,
        data_dir=data_dir,
        token="a" * 64,
        env="production",
    )
    assert read_valid_runtime_info(data_dir, probe_health=False) is None
    assert not runtime_path.exists()

    # 3. Wrong data_dir
    wrong_dir = tmp_path / "other-dir"
    wrong_dir.mkdir(parents=True, exist_ok=True)
    write_runtime_info_atomic(
        runtime_path,
        pid=os.getpid(),
        host="127.0.0.1",
        port=45123,
        data_dir=wrong_dir,
        token="b" * 64,
        env="production",
    )
    assert read_valid_runtime_info(data_dir, probe_health=False) is None
    assert not runtime_path.exists()

    # 4. Alive PID but dead/stale backend port fails liveness probe
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        unused_port = s.getsockname()[1]
    write_runtime_info_atomic(
        runtime_path,
        pid=os.getpid(),
        host="127.0.0.1",
        port=unused_port,
        data_dir=data_dir,
        token="c" * 64,
        env="production",
    )
    assert read_valid_runtime_info(data_dir, probe_health=True) is None
    assert not runtime_path.exists()


def test_ipc_authentication_enforcement_production_lock_and_token_secrecy(
    tmp_path: Path, monkeypatch
) -> None:
    # Even if TAILORCV_REQUIRE_AUTH=false, production MUST enforce authentication
    data_dir = _setup_env(tmp_path, monkeypatch, require_auth=False, env="production")
    try:
        app = create_app()
        with TestClient(app) as client:
            token = app.state.auth_state.token
            assert len(token) == 64

            # /health stays unauthenticated and minimal
            root_health = client.get("/health")
            assert root_health.status_code == 200
            assert root_health.json() == {"status": "ok", "service": "tailorcv"}
            assert str(data_dir) not in root_health.text
            assert token not in root_health.text

            # All sensitive /api endpoints require X-TailorCV-Token
            assert client.get("/api/health").status_code == 401
            assert client.get("/api/system/info").status_code == 401
            assert client.get("/api/resumes").status_code == 401
            assert client.get("/api/career-vault").status_code == 401
            assert client.get("/api/events").status_code == 401
            assert (
                client.get("/api/resumes", headers={"X-TailorCV-Token": "wrong-token"}).status_code
                == 401
            )

            # Query params must NOT authenticate
            assert client.get(f"/api/resumes?token={token}").status_code == 401

            # Valid header succeeds and never exposes token in /api/health or /api/system/info
            headers = {"X-TailorCV-Token": token}
            ok_health = client.get("/api/health", headers=headers)
            assert ok_health.status_code == 200
            assert token not in ok_health.text

            ok_info = client.get("/api/system/info", headers=headers)
            assert ok_info.status_code == 200
            assert token not in ok_info.text

        # Token must never be written to application logs
        log_file = data_dir / "logs" / "backend.log"
        if log_file.is_file():
            assert token not in log_file.read_text(encoding="utf-8")

        # Fresh token per backend session
        reset_db_state()
        app2 = create_app()
        assert app2.state.auth_state.token != token

        # Production CORS restricts headers & rejects non-Tauri origins while permitting Tauri desktop
        with TestClient(app) as client:
            tauri_preflight = client.options(
                "/api/resumes",
                headers={
                    "Origin": "http://tauri.localhost",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "X-TailorCV-Token, Content-Type",
                },
            )
            assert tauri_preflight.status_code == 200
            assert tauri_preflight.headers.get("access-control-allow-origin") == "http://tauri.localhost"
            allowed_headers = (
                tauri_preflight.headers.get("access-control-allow-headers") or ""
            ).lower()
            assert "*" not in allowed_headers
            assert "x-tailorcv-token" in allowed_headers

            evil_preflight = client.options(
                "/api/resumes",
                headers={
                    "Origin": "https://evil.example",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "X-TailorCV-Token",
                },
            )
            assert "access-control-allow-origin" not in evil_preflight.headers

            localhost_preflight = client.options(
                "/api/resumes",
                headers={
                    "Origin": "http://localhost:3000",
                    "Access-Control-Request-Method": "GET",
                    "Access-Control-Request-Headers": "X-TailorCV-Token",
                },
            )
            assert "access-control-allow-origin" not in localhost_preflight.headers

        # Non-loopback host rejected and weak manual IPC token replaced by CSPRNG token
        with pytest.raises(ValidationError):
            Settings(host="0.0.0.0")
        weak_settings = Settings(env="prod", require_auth=False, ipc_token="0" * 64)
        assert weak_settings.effective_require_auth is True
        weak_state = build_session_auth_state(weak_settings)
        assert weak_state.require_auth is True
        assert weak_state.token != "0" * 64
        assert len(weak_state.token) == 64
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_sqlite_pragmas_and_concurrent_operations(tmp_path: Path, monkeypatch) -> None:
    _setup_env(tmp_path, monkeypatch, require_auth=True, env="development")
    try:
        app = create_app()
        token = app.state.auth_state.token
        headers = {"X-TailorCV-Token": token, "X-TailorCV-Client": "mcp"}

        with TestClient(app) as client:
            engine = get_engine()
            with engine.connect() as conn:
                busy_timeout = conn.execute(text("PRAGMA busy_timeout")).scalar_one()
                journal_mode = str(conn.execute(text("PRAGMA journal_mode")).scalar_one()).lower()
                foreign_keys = conn.execute(text("PRAGMA foreign_keys")).scalar_one()
            assert busy_timeout == 15000
            assert journal_mode == "wal"
            assert foreign_keys == 1

            created = client.post(
                "/api/resumes",
                headers=headers,
                json={"title": "Concurrent Resume", "template": "classic", "language": "en-GB"},
            )
            assert created.status_code == 201
            rid = created.json()["resume_id"]

            # Concurrent reads and Career Vault writes across threads via SQLAlchemy sessions
            factory = get_session_factory()

            def _worker(idx: int) -> str:
                with factory() as db:
                    res = db.execute(
                        text("SELECT document_version FROM resume_documents WHERE id = :rid"),
                        {"rid": rid},
                    ).scalar_one()
                    assert res >= 1
                    db.execute(
                        text(
                            "INSERT OR REPLACE INTO app_settings (key, value, updated_at) "
                            "VALUES (:k, :v, CURRENT_TIMESTAMP)"
                        ),
                        {"k": f"concurrency_probe_{idx}", "v": "ok"},
                    )
                    db.commit()
                return "ok"

            with ThreadPoolExecutor(max_workers=6) as pool:
                results = list(pool.map(_worker, range(12)))
            assert results == ["ok"] * 12
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_optimistic_concurrency_rejects_stale_updates_with_409(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch, require_auth=True, env="production")
    try:
        app = create_app()
        headers = {
            "X-TailorCV-Token": app.state.auth_state.token,
            "X-TailorCV-Client": "ui",
        }
        mcp_headers = {
            "X-TailorCV-Token": app.state.auth_state.token,
            "X-TailorCV-Client": "mcp",
        }

        with TestClient(app) as client:
            created = client.post(
                "/api/resumes",
                headers=headers,
                json={"title": "Concurrency Test CV", "template": "modern", "language": "en-GB"},
            )
            assert created.status_code == 201
            v1_doc = created.json()
            rid = v1_doc["resume_id"]
            assert v1_doc["document_version"] == 1

            # MCP edits and saves v2
            mcp_doc = dict(v1_doc)
            mcp_doc["metadata"] = dict(v1_doc["metadata"], target_role="Staff Engineer")
            r2 = client.put(
                f"/api/resumes/{rid}/document?save_mode=manual&expected_version=1",
                headers=mcp_headers,
                json=mcp_doc,
            )
            assert r2.status_code == 200
            assert r2.json()["document_version"] == 2

            # Stale UI autosave still holding v1 MUST receive HTTP 409 Conflict
            stale_ui_doc = dict(v1_doc)
            stale_ui_doc["metadata"] = dict(v1_doc["metadata"], target_role="Stale Overwrite")
            conflict = client.put(
                f"/api/resumes/{rid}/document?save_mode=autosave&expected_version=1",
                headers=headers,
                json=stale_ui_doc,
            )
            assert conflict.status_code == 409
            body = conflict.json()
            assert body["resume_id"] == rid
            assert body["expected_version"] == 1
            assert body["current_version"] == 2

            # If-Match header also enforced
            conflict_if_match = client.put(
                f"/api/resumes/{rid}/document?save_mode=manual",
                headers={**headers, "If-Match": '"1"'},
                json=stale_ui_doc,
            )
            assert conflict_if_match.status_code == 409

            # Verify stored v2 data and version history remain intact
            latest = client.get(f"/api/resumes/{rid}", headers=headers)
            assert latest.status_code == 200
            assert latest.json()["document_version"] == 2
            assert latest.json()["metadata"]["target_role"] == "Staff Engineer"

            versions = client.get(f"/api/resumes/{rid}/versions", headers=headers)
            assert versions.status_code == 200
            assert len(versions.json()) == 2
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_sse_change_events_auth_delivery_and_reconnect(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch, require_auth=True, env="development")
    try:
        app = create_app()
        headers = {
            "X-TailorCV-Token": app.state.auth_state.token,
            "X-TailorCV-Client": "mcp",
        }

        async def _verify_broker_stream_and_reconnect() -> None:
            broker = ChangeEventBroker()

            async def _read_next_change(sub) -> dict:
                async for chunk in sub:
                    if chunk.startswith(":"):
                        continue
                    for line in chunk.splitlines():
                        if line.startswith("data:"):
                            return json.loads(line.split("data:", 1)[1].strip())
                raise AssertionError("Stream ended before event")

            # First connection
            sub1 = broker.subscribe(keepalive_seconds=5.0)
            first_handshake = await anext(sub1)
            assert first_handshake == ": connected\n\n"

            broker.publish("resume", "updated", "res-123", version=4, origin="mcp")
            ev1 = await _read_next_change(sub1)
            assert ev1["topic"] == "resume"
            assert ev1["action"] == "updated"
            assert ev1["record_id"] == "res-123"
            assert ev1["version"] == 4
            assert ev1["origin"] == "mcp"
            await sub1.aclose()

            # Simulate client reconnect after disconnect
            sub2 = broker.subscribe(keepalive_seconds=5.0)
            reconnect_handshake = await anext(sub2)
            assert reconnect_handshake == ": connected\n\n"

            broker.publish("career_vault", "updated", "personal-info", origin="mcp")
            ev2 = await _read_next_change(sub2)
            assert ev2["topic"] == "career_vault"
            assert ev2["record_id"] == "personal-info"
            assert ev2["seq"] > ev1["seq"]
            await sub2.aclose()

        asyncio.run(_verify_broker_stream_and_reconnect())

        # Also verify service routes emit onto the live global broker with X-TailorCV-Client origin
        published: list[dict] = []
        original_publish = get_event_broker().publish

        def _spy_publish(topic, action, record_id, *, version=None, origin=None):
            ev = original_publish(topic, action, record_id, version=version, origin=origin)
            published.append(
                {
                    "topic": ev.topic,
                    "action": ev.action,
                    "record_id": ev.record_id,
                    "version": ev.version,
                    "origin": ev.origin,
                }
            )
            return ev

        monkeypatch.setattr(get_event_broker(), "publish", _spy_publish)

        with TestClient(app) as client:
            vault = client.put(
                "/api/career-vault/personal-info",
                headers=headers,
                json={"first_name": "Max", "last_name": "Muster", "email": "max@example.de"},
            )
            assert vault.status_code == 200
            assert any(
                e["topic"] == "career_vault" and e["origin"] == "mcp" for e in published
            )

            res = client.post(
                "/api/resumes",
                headers=headers,
                json={"title": "SSE Resume", "template": "classic", "language": "de-DE"},
            )
            assert res.status_code == 201
            rid = res.json()["resume_id"]
            assert any(
                e["topic"] == "resume"
                and e["record_id"] == rid
                and e["version"] == 1
                and e["origin"] == "mcp"
                for e in published
            )
    finally:
        reset_db_state()
        get_settings.cache_clear()
