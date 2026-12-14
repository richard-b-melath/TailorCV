from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import sys

from mcp_server.config import McpServerConfig


_HEX_SECRET_RE = re.compile(r"\b[0-9a-fA-F]{32,128}\b")


class _TokenRedactionFilter(logging.Filter):
    """Redact IPC secrets or token-shaped hex strings before writing any log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = _HEX_SECRET_RE.sub("[REDACTED_TOKEN]", record.msg)
        if record.args:
            cleaned_args = []
            for arg in record.args if isinstance(record.args, tuple) else (record.args,):
                if isinstance(arg, str):
                    cleaned_args.append(_HEX_SECRET_RE.sub("[REDACTED_TOKEN]", arg))
                else:
                    cleaned_args.append(arg)
            record.args = tuple(cleaned_args)
        return True


def configure_mcp_logging(config: McpServerConfig | None = None) -> logging.Logger:
    """Configure MCP logging strictly to STDERR and optional existing logs dir (never STDOUT)."""
    logger = logging.getLogger("tailorcv.mcp")
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if not any(
        isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stderr
        for h in logger.handlers
    ):
        stderr_handler = logging.StreamHandler(sys.stderr)
        stderr_handler.setFormatter(
            logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
        )
        stderr_handler.addFilter(_TokenRedactionFilter())
        logger.addHandler(stderr_handler)

    # Also route FastMCP / mcp / httpx loggers cleanly to STDERR only (never STDOUT).
    for third_party_name in ("mcp", "httpx", "httpcore"):
        ext_logger = logging.getLogger(third_party_name)
        ext_logger.propagate = False
        if not any(
            isinstance(h, logging.StreamHandler) and getattr(h, "stream", None) is sys.stderr
            for h in ext_logger.handlers
        ):
            ext_handler = logging.StreamHandler(sys.stderr)
            ext_handler.setFormatter(
                logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
            )
            ext_handler.addFilter(_TokenRedactionFilter())
            ext_logger.addHandler(ext_handler)

    # Attach dedicated mcp.log only if an existing TailorCV logs directory is present.
    if config is not None:
        for candidate in config.candidate_data_dirs():
            logs_dir = candidate / "logs"
            if logs_dir.is_dir():
                log_file: Path = logs_dir / "mcp.log"
                if not any(
                    isinstance(h, RotatingFileHandler)
                    and getattr(h, "baseFilename", "") == str(log_file)
                    for h in logger.handlers
                ):
                    file_handler = RotatingFileHandler(
                        log_file,
                        maxBytes=2 * 1024 * 1024,
                        backupCount=3,
                        encoding="utf-8",
                    )
                    file_handler.setFormatter(
                        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
                    )
                    file_handler.addFilter(_TokenRedactionFilter())
                    logger.addHandler(file_handler)
                break

    return logger
