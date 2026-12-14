from __future__ import annotations

import hmac
import secrets
from dataclasses import dataclass

from fastapi import Header, HTTPException, Request, status

from app.core.config import Settings
from app.core.events import set_request_origin


IPC_TOKEN_HEADER = "X-TailorCV-Token"
CLIENT_ORIGIN_HEADER = "X-TailorCV-Client"


@dataclass
class SessionAuthState:
    """Per-session local IPC authentication state attached to FastAPI app.state."""

    token: str
    require_auth: bool

    def verify(self, provided_token: str | None) -> bool:
        if not self.require_auth:
            # Even when dev auth bypass is configured, reject explicitly malformed/wrong tokens.
            if provided_token is None or not provided_token.strip():
                return True
            return hmac.compare_digest(
                provided_token.strip().encode("utf-8"),
                self.token.encode("utf-8"),
            )
        if not provided_token:
            return False
        return hmac.compare_digest(
            provided_token.strip().encode("utf-8"),
            self.token.encode("utf-8"),
        )


def build_session_auth_state(settings: Settings) -> SessionAuthState:
    """Build fresh per-session IPC auth credentials without ever logging secrets."""
    raw = (settings.ipc_token or "").strip()
    is_strong_manual = (
        len(raw) >= 32
        and len(set(raw)) >= 6
        and not any(ch.isspace() for ch in raw)
    )
    token = raw if is_strong_manual else secrets.token_hex(32)
    return SessionAuthState(
        token=token,
        require_auth=settings.effective_require_auth,
    )


async def require_ipc_auth(
    request: Request,
    x_tailorcv_token: str | None = Header(default=None, alias=IPC_TOKEN_HEADER),
    x_tailorcv_client: str | None = Header(default=None, alias=CLIENT_ORIGIN_HEADER),
) -> None:
    """Validate X-TailorCV-Token using constant-time comparison and bind request origin."""
    auth_state: SessionAuthState | None = getattr(request.app.state, "auth_state", None)
    if auth_state is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="IPC authentication state is not initialized.",
        )

    if not auth_state.verify(x_tailorcv_token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid TailorCV IPC token.",
            headers={"WWW-Authenticate": "X-TailorCV-Token"},
        )

    set_request_origin(x_tailorcv_client)
