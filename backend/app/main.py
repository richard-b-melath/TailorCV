from __future__ import annotations

import argparse
from contextlib import asynccontextmanager
import logging
from logging.handlers import RotatingFileHandler
import os
import socket
import sys

from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session
import uvicorn

from app.api.router import api_router
from app.api.routes.health import minimal_health_check
from app.core.config import IS_FROZEN, Settings, get_settings
from app.core.runtime_discovery import remove_runtime_info, write_runtime_info_atomic
from app.core.security import build_session_auth_state
from app.db.migrations import run_migrations
from app.db.session import get_db
from app.schemas.health import MinimalHealthResponse


def _configure_file_logging(settings: Settings) -> None:
    settings.paths.ensure_all()
    log_path = settings.paths.logs_dir / "backend.log"
    root_logger = logging.getLogger("tailorcv")
    if any(
        isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", "") == str(log_path)
        for h in root_logger.handlers
    ):
        return
    root_logger.setLevel(logging.INFO)
    handler = RotatingFileHandler(
        log_path, maxBytes=2 * 1024 * 1024, backupCount=3, encoding="utf-8"
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s [%(levelname)s] %(name)s: %(message)s")
    )
    root_logger.addHandler(handler)


@asynccontextmanager
async def lifespan(application: FastAPI):
    settings = get_settings()
    settings.paths.ensure_all()
    _configure_file_logging(settings)
    logging.getLogger("tailorcv").info(
        "Starting TailorCV backend (env=%s, data_dir=%s)",
        settings.env,
        settings.paths.root,
    )
    run_migrations()

    auth_state = getattr(application.state, "auth_state", None)
    bound_port = getattr(application.state, "bound_port", None) or settings.port
    runtime_path = settings.paths.runtime_file
    current_pid = os.getpid()
    if auth_state is not None:
        write_runtime_info_atomic(
            runtime_path,
            pid=current_pid,
            host=settings.host,
            port=int(bound_port),
            data_dir=settings.paths.root,
            token=auth_state.token,
            env=settings.env,
        )

    try:
        yield
    finally:
        remove_runtime_info(
            runtime_path,
            expected_pid=current_pid,
            expected_token=auth_state.token if auth_state is not None else None,
        )
        logging.getLogger("tailorcv").info("TailorCV backend shutdown complete.")


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=f"{settings.app_name} Local Service",
        version=settings.app_version,
        description=settings.tagline,
        lifespan=lifespan,
    )
    application.state.auth_state = build_session_auth_state(settings)
    application.state.bound_port = settings.port

    is_prod = settings.env.strip().lower() not in {"development", "dev", "test"}
    cors_regex = (
        r"^tauri://localhost$|^https?://tauri\.localhost$"
        if is_prod
        else r"^https?://(localhost|127\.0\.0\.1|tauri\.localhost)(:\d+)?$|^tauri://localhost$"
    )
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_origin_regex=cors_regex,
        allow_credentials=False,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Accept",
            "Cache-Control",
            "Content-Type",
            "X-TailorCV-Client",
            "X-TailorCV-Token",
        ],
        expose_headers=[
            "Content-Disposition",
            "X-TailorCV-Export-Id",
            "X-TailorCV-Export-Path",
            "X-TailorCV-Export-Folder",
        ],
    )

    application.include_router(api_router)

    @application.get("/health", response_model=MinimalHealthResponse, tags=["system"])
    def root_health(db: Session = Depends(get_db)) -> MinimalHealthResponse:
        return minimal_health_check(db=db)

    return application


app = create_app()


def _parse_cli_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="TailorCV Local Backend Service")
    parser.add_argument("--host", default=None)
    parser.add_argument("--port", type=int, default=None)
    parser.add_argument("--data-dir", default=None)
    parser.add_argument("--env", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> None:
    args = _parse_cli_args(argv)
    changed = False
    if args.host:
        os.environ["TAILORCV_HOST"] = args.host
        changed = True
    if args.port is not None:
        os.environ["TAILORCV_PORT"] = str(args.port)
        changed = True
    if args.data_dir:
        os.environ["TAILORCV_DATA_DIR"] = args.data_dir
        changed = True
    if args.env:
        os.environ["TAILORCV_ENV"] = args.env
        changed = True
    if changed:
        get_settings.cache_clear()

    settings = get_settings()
    settings.paths.ensure_all()
    _configure_file_logging(settings)

    headless_stdio = IS_FROZEN or sys.stdout is None or sys.stderr is None
    active_app = create_app() if changed else app

    bind_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    bind_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    bind_sock.bind((settings.host, settings.port))
    actual_port = bind_sock.getsockname()[1]
    active_app.state.bound_port = actual_port

    config = uvicorn.Config(
        active_app,
        host=settings.host,
        port=actual_port,
        log_level=settings.log_level,
        log_config=None if headless_stdio else uvicorn.config.LOGGING_CONFIG,
        use_colors=not headless_stdio,
        reload=False,
    )
    server = uvicorn.Server(config)
    server.run(sockets=[bind_sock])


if __name__ == "__main__":
    main()
