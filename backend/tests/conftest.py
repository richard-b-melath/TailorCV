from __future__ import annotations

import pytest

from app.core.config import get_settings


@pytest.fixture(autouse=True)
def _default_dev_test_auth_bypass(monkeypatch: pytest.MonkeyPatch) -> None:
    """Allow existing Stage 1-10 unauthenticated API regression tests to run cleanly.

    Auth enforcement and production lock-down are tested explicitly in
    test_mcp_stage2_foundations.py by clearing/overriding this env var.
    """
    monkeypatch.setenv("TAILORCV_REQUIRE_AUTH", "false")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()
