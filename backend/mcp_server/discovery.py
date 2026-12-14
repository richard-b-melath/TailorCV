from __future__ import annotations

import logging
from pathlib import Path

from app.core.runtime_discovery import RuntimeDiscoveryInfo, read_valid_runtime_info
from mcp_server.config import McpServerConfig, has_existing_runtime_or_db


logger = logging.getLogger("tailorcv.mcp")


class TailorCVDiscoveryError(RuntimeError):
    """Raised when no live, healthy TailorCV backend runtime can be discovered."""


def discover_active_runtime(config: McpServerConfig) -> RuntimeDiscoveryInfo:
    """Locate, verify PID/health/auth, and return active TailorCV runtime discovery info.

    Never creates a new SQLite database or silently falls back to an unconfigured DB.
    """
    candidates = config.candidate_data_dirs()
    checked_existing_db = False

    for data_dir in candidates:
        if (data_dir / "db" / "tailorcv.db").is_file():
            checked_existing_db = True

        info = read_valid_runtime_info(
            data_dir,
            probe_health=True,
            cleanup_stale=True,
        )
        if info is not None:
            logger.info(
                "Connected to active TailorCV backend (pid=%s, port=%s)",
                info.pid,
                info.port,
            )
            return info

    if config.explicit_data_dir is not None and not has_existing_runtime_or_db(config.explicit_data_dir):
        raise TailorCVDiscoveryError(
            "TailorCV is not running and no existing TailorCV database was found at the configured data directory. "
            "Launch the TailorCV application first and try again."
        )

    if checked_existing_db:
        raise TailorCVDiscoveryError(
            "TailorCV is currently closed or its local backend is not running. "
            "Please launch TailorCV and retry."
        )

    raise TailorCVDiscoveryError(
        "No active TailorCV desktop session was detected. "
        "Please launch the TailorCV application first and retry."
    )
