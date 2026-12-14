from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import platform
import subprocess
import urllib.error
import urllib.request
from uuid import uuid4


RUNTIME_FILENAME = "runtime.json"


@dataclass(frozen=True)
class RuntimeDiscoveryInfo:
    """Validated local backend runtime descriptor stored in <data_dir>/runtime.json."""

    pid: int
    host: str
    port: int
    base_url: str
    data_dir: str
    token: str
    env: str
    started_at: str


def _windows_current_user_sid() -> str | None:
    """Resolve the current Windows user's SID string via Win32 Advapi32."""
    if os.name != "nt":
        return None
    try:
        advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

        token_handle = wintypes.HANDLE()
        TOKEN_QUERY = 0x0008
        current_proc = kernel32.GetCurrentProcess()
        if not advapi32.OpenProcessToken(current_proc, TOKEN_QUERY, ctypes.byref(token_handle)):
            return None
        try:
            needed = wintypes.DWORD(0)
            TokenUser = 1
            advapi32.GetTokenInformation(token_handle, TokenUser, None, 0, ctypes.byref(needed))
            if needed.value == 0:
                return None
            buf = (ctypes.c_byte * needed.value)()
            if not advapi32.GetTokenInformation(
                token_handle, TokenUser, buf, needed.value, ctypes.byref(needed)
            ):
                return None
            # First pointer in TOKEN_USER struct is PSID
            psid = ctypes.cast(buf, ctypes.POINTER(ctypes.c_void_p))[0]
            sid_str_ptr = ctypes.c_wchar_p()
            if not advapi32.ConvertSidToStringSidW(psid, ctypes.byref(sid_str_ptr)):
                return None
            try:
                return sid_str_ptr.value
            finally:
                kernel32.LocalFree(sid_str_ptr)
        finally:
            kernel32.CloseHandle(token_handle)
    except Exception:
        return None


def restrict_file_to_current_user(path: Path) -> None:
    """Restrict runtime discovery file ACLs/mode to the current local user only."""
    if os.name != "nt":
        os.chmod(path, 0o600)
        return

    sid = _windows_current_user_sid()
    principal = f"*{sid}" if sid else (os.environ.get("USERNAME") or "").strip()
    if not principal:
        return

    creation_flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    subprocess.run(
        [
            "icacls",
            str(path),
            "/inheritance:r",
            "/grant:r",
            f"{principal}:(R,W,D)",
        ],
        check=False,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=creation_flags,
        timeout=5,
    )


def write_runtime_info_atomic(
    runtime_path: Path,
    *,
    pid: int,
    host: str,
    port: int,
    data_dir: Path,
    token: str,
    env: str,
) -> RuntimeDiscoveryInfo:
    """Atomically write runtime.json restricted to the current user."""
    runtime_path.parent.mkdir(parents=True, exist_ok=True)
    connect_host = "127.0.0.1" if host in {"0.0.0.0", "::", ""} else host
    info = RuntimeDiscoveryInfo(
        pid=pid,
        host=connect_host,
        port=port,
        base_url=f"http://{connect_host}:{port}",
        data_dir=str(data_dir.resolve()),
        token=token,
        env=env,
        started_at=datetime.now(timezone.utc).isoformat(),
    )
    payload = json.dumps(
        {
            "pid": info.pid,
            "host": info.host,
            "port": info.port,
            "base_url": info.base_url,
            "data_dir": info.data_dir,
            "token": info.token,
            "env": info.env,
            "started_at": info.started_at,
        },
        indent=2,
    )

    tmp_path = runtime_path.parent / f".runtime.{pid}.{uuid4().hex[:8]}.tmp"
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(str(tmp_path), flags, 0o600)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(payload)
            fh.flush()
            os.fsync(fh.fileno())
        restrict_file_to_current_user(tmp_path)
        os.replace(tmp_path, runtime_path)
    finally:
        if tmp_path.exists():
            try:
                tmp_path.unlink(missing_ok=True)
            except OSError:
                pass
    return info


def remove_runtime_info(
    runtime_path: Path,
    *,
    expected_pid: int | None = None,
    expected_token: str | None = None,
) -> bool:
    """Remove runtime.json only if it belongs to the exiting backend instance."""
    if not runtime_path.is_file():
        return False
    if expected_pid is not None or expected_token is not None:
        try:
            raw = json.loads(runtime_path.read_text(encoding="utf-8"))
        except Exception:
            raw = None
        if isinstance(raw, dict):
            if expected_pid is not None and raw.get("pid") != expected_pid:
                return False
            if expected_token is not None and raw.get("token") != expected_token:
                return False
    try:
        runtime_path.unlink(missing_ok=True)
        return True
    except OSError:
        return False


def is_process_alive(pid: int) -> bool:
    """Check whether a local OS process with the given PID is currently running."""
    if not isinstance(pid, int) or pid <= 0:
        return False
    if os.name == "nt":
        try:
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            STILL_ACTIVE = 259
            handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not handle:
                # ERROR_ACCESS_DENIED (5) means process exists under another token; otherwise gone
                return ctypes.get_last_error() == 5
            try:
                exit_code = wintypes.DWORD(0)
                if not kernel32.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                    return False
                return exit_code.value == STILL_ACTIVE
            finally:
                kernel32.CloseHandle(handle)
        except Exception:
            return False

    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False


def _probe_live_backend(base_url: str, token: str, timeout: float = 0.8) -> bool:
    """Verify the backend at base_url is alive AND accepts the discovered IPC token."""
    try:
        with urllib.request.urlopen(f"{base_url}/health", timeout=timeout) as resp:
            if resp.status != 200:
                return False
            body = json.loads(resp.read().decode("utf-8"))
            if not isinstance(body, dict) or "status" not in body:
                return False
        req = urllib.request.Request(
            f"{base_url}/api/health",
            headers={"X-TailorCV-Token": token},
            method="GET",
        )
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return resp.status == 200
    except (urllib.error.URLError, urllib.error.HTTPError, OSError, ValueError):
        return False


def read_valid_runtime_info(
    data_dir: Path,
    *,
    probe_health: bool = True,
    cleanup_stale: bool = True,
) -> RuntimeDiscoveryInfo | None:
    """Read, validate, and verify liveness of <data_dir>/runtime.json."""
    resolved_dir = data_dir.expanduser().resolve()
    runtime_path = resolved_dir / RUNTIME_FILENAME
    if not runtime_path.is_file():
        return None

    def _reject_stale() -> None:
        if cleanup_stale:
            try:
                runtime_path.unlink(missing_ok=True)
            except OSError:
                pass

    try:
        raw = json.loads(runtime_path.read_text(encoding="utf-8"))
    except Exception:
        _reject_stale()
        return None

    if not isinstance(raw, dict):
        _reject_stale()
        return None

    pid = raw.get("pid")
    host = raw.get("host")
    port = raw.get("port")
    base_url = raw.get("base_url")
    raw_dir = raw.get("data_dir")
    token = raw.get("token")
    env = raw.get("env", "production")
    started_at = raw.get("started_at", "")

    if (
        not isinstance(pid, int)
        or pid <= 0
        or not isinstance(port, int)
        or not (1 <= port <= 65535)
        or not isinstance(host, str)
        or host not in {"127.0.0.1", "localhost"}
        or not isinstance(base_url, str)
        or base_url != f"http://{host}:{port}"
        or not isinstance(raw_dir, str)
        or not isinstance(token, str)
        or len(token) < 32
    ):
        _reject_stale()
        return None

    try:
        if Path(raw_dir).resolve() != resolved_dir:
            _reject_stale()
            return None
    except OSError:
        _reject_stale()
        return None

    if not is_process_alive(pid):
        _reject_stale()
        return None

    if probe_health and not _probe_live_backend(base_url, token):
        _reject_stale()
        return None

    return RuntimeDiscoveryInfo(
        pid=pid,
        host=host,
        port=port,
        base_url=base_url,
        data_dir=str(resolved_dir),
        token=token,
        env=str(env),
        started_at=str(started_at),
    )


def describe_runtime_file_security(runtime_path: Path) -> str:
    """Return platform summary string (for diagnostics/tests, never logging secrets)."""
    return f"{platform.system()}:{runtime_path.name}"
