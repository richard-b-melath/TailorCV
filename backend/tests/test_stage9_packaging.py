from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

from app.core.config import get_settings
from app.main import _parse_cli_args


def test_cli_arg_parsing_and_dynamic_data_dir(tmp_path: Path, monkeypatch) -> None:
    custom_dir = tmp_path / "desktop-appdata"
    args = _parse_cli_args(
        [
            "--host",
            "127.0.0.1",
            "--port",
            "19234",
            "--data-dir",
            str(custom_dir),
            "--env",
            "production",
        ]
    )
    assert args.host == "127.0.0.1"
    assert args.port == 19234
    assert args.data_dir == str(custom_dir)
    assert args.env == "production"

    monkeypatch.setenv("TAILORCV_DATA_DIR", str(custom_dir))
    monkeypatch.setenv("TAILORCV_PORT", "19234")
    monkeypatch.setenv("TAILORCV_ENV", "production")
    get_settings.cache_clear()
    try:
        settings = get_settings()
        assert settings.port == 19234
        assert settings.env == "production"
        assert settings.paths.root == custom_dir.resolve()
        settings.paths.ensure_all()
        assert settings.paths.db_dir.is_dir()
        assert settings.paths.assets_dir.is_dir()
        assert settings.paths.exports_dir.is_dir()
    finally:
        get_settings.cache_clear()


def test_pdf_export_fallback_retries_system_channel_when_bundled_missing() -> None:
    from app.services.pdf_export import render_html_to_pdf_bytes

    attempts: list[dict] = []

    class _FakePage:
        def set_content(self, html: str, wait_until: str = "load") -> None:
            return None

        def emulate_media(self, media: str = "print") -> None:
            return None

        def evaluate(self, script: str) -> None:
            return None

        def pdf(self, **kwargs) -> bytes:
            return b"%PDF-1.4\n%fallback-ok\n%%EOF"

    class _FakeBrowser:
        def new_page(self) -> _FakePage:
            return _FakePage()

        def close(self) -> None:
            return None

    class _FakeChromium:
        def launch(self, **kwargs):
            attempts.append(kwargs)
            if "channel" not in kwargs:
                raise RuntimeError("Bundled chromium missing")
            return _FakeBrowser()

    class _FakePlaywright:
        chromium = _FakeChromium()

    class _FakeManager:
        def __enter__(self):
            return _FakePlaywright()

        def __exit__(self, *args):
            return False

    with patch("playwright.sync_api.sync_playwright", return_value=_FakeManager()):
        out = render_html_to_pdf_bytes(full_html="<html><body>Hello</body></html>")
        assert out.startswith(b"%PDF-")
        assert attempts == [{"headless": True}, {"headless": True, "channel": "msedge"}]
