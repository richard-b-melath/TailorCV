from __future__ import annotations

from io import BytesIO
from pathlib import Path
import re
import struct
import zlib

from docx import Document as WordDocument
from fastapi.testclient import TestClient
from playwright.sync_api import sync_playwright
import pytest

from app.core.config import get_settings
from app.db.session import reset_db_state
from app.main import create_app


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-stage10-audit"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
    monkeypatch.setenv("TAILORCV_EXPORT_DIR", str(data_dir / "exports"))
    get_settings.cache_clear()
    reset_db_state()
    return data_dir


def _png_chunk(chunk_type: bytes, data: bytes) -> bytes:
    chunk = chunk_type + data
    return (
        struct.pack(">I", len(data))
        + chunk
        + struct.pack(">I", zlib.crc32(chunk) & 0xFFFFFFFF)
    )


def _make_png(width: int = 40, height: int = 50, *, transparent: bool = False) -> bytes:
    color_type = 6 if transparent else 2
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    row = b"\x00" + (b"\x00\x00\x00\x00" if transparent else b"\x22\x48\x80") * width
    idat = zlib.compress(row * height)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _launch_chromium(p):
    for kwargs in (
        {"headless": True},
        {"headless": True, "channel": "msedge"},
        {"headless": True, "channel": "chrome"},
    ):
        try:
            return p.chromium.launch(**kwargs)
        except Exception:
            continue
    raise RuntimeError("No Chromium/Edge executable available for layout inspection.")


@pytest.mark.parametrize("template_id", ["classic", "modern", "minimal", "professional"])
def test_all_four_templates_pdf_docx_short_and_multipage_audit(
    template_id: str, tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        photo_png = _make_png(48, 60, transparent=False)
        sig_png = _make_png(90, 24, transparent=True)

        with TestClient(create_app()) as client:
            client.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Hannah",
                    "last_name": "Keller",
                    "professional_title": "Principal Cloud Architect",
                    "email": "hannah.keller@example.de",
                    "phone": "+49 89 1234567",
                    "city": "München",
                    "country": "Germany",
                },
            )
            photo_id = client.post(
                "/api/assets",
                files={"file": ("portrait.png", photo_png, "image/png")},
                data={"category": "profile_photo", "name": "Portrait"},
            ).json()["id"]
            sig_id = client.post(
                "/api/assets",
                files={"file": ("sig.png", sig_png, "image/png")},
                data={"category": "signature", "name": "Signature"},
            ).json()["id"]

            # 1. One-page resume (photo disabled, signature disabled, custom margins)
            short_cv = client.post(
                "/api/resumes",
                json={
                    "title": f"One Page {template_id}",
                    "template": template_id,
                    "language": "de-DE",
                    "seed_from_vault": True,
                },
            ).json()
            sid = short_cv["resume_id"]

            sum_sec = client.post(
                f"/api/resumes/{sid}/sections",
                json={"section_type": "summary", "title": "Kurzprofil"},
            ).json()["sections"][-1]["id"]
            client.post(
                f"/api/resumes/{sid}/sections/{sum_sec}/blocks",
                json={
                    "element_type": "paragraph",
                    "content": {
                        "text": "Erfahrene Architektin für zuverlässige Plattformen in Europa."
                    },
                },
            )
            exp_sec = client.post(
                f"/api/resumes/{sid}/sections",
                json={"section_type": "experience", "title": "Berufserfahrung"},
            ).json()["sections"][-1]["id"]
            client.post(
                f"/api/resumes/{sid}/sections/{exp_sec}/blocks",
                json={
                    "element_type": "experience_item",
                    "content": {
                        "items": ["API-Latenz um 35 % reduziert."],
                        "fields": {
                            "employer": "IsarSystems GmbH",
                            "position": "Lead Engineer",
                            "location": "München",
                            "start_date": "2022-01",
                            "is_current": True,
                        },
                    },
                },
            )
            client.put(
                f"/api/resumes/{sid}/page-config",
                json={
                    "dimensions": {"format": "A4", "width_mm": 210.0, "height_mm": 297.0, "orientation": "portrait"},
                    "margins": {"top_mm": 24.0, "right_mm": 22.0, "bottom_mm": 24.0, "left_mm": 22.0},
                },
            )
            client.put(
                f"/api/resumes/{sid}/template-options",
                json={"photo_enabled": False, "signature_enabled": False},
            )

            short_pdf = client.post(f"/api/resumes/{sid}/export/pdf").content
            assert short_pdf.startswith(b"%PDF-")
            assert len(re.findall(rb"/Type\s*/Page\b", short_pdf)) == 1
            assert b"/Subtype /Image" not in short_pdf

            short_docx = client.post(f"/api/resumes/{sid}/export/docx").content
            short_word = WordDocument(BytesIO(short_docx))
            assert abs(short_word.sections[0].top_margin.mm - 24.0) < 0.5
            assert abs(short_word.sections[0].left_margin.mm - 22.0) < 0.5
            assert len(short_word.inline_shapes) == 0
            short_text = "\n".join(p.text for p in short_word.paragraphs)
            assert "Hannah Keller" in short_text
            assert "IsarSystems GmbH" in short_text

            # 2. Multi-page resume (photo enabled, signature enabled, long descriptions, custom spacing)
            client.put(
                f"/api/resumes/{sid}/template-options",
                json={
                    "photo_enabled": True,
                    "photo_asset_id": photo_id,
                    "photo_position": "top-right",
                    "signature_enabled": True,
                    "signature_asset_id": sig_id,
                    "signature_place": "München",
                    "signature_date": "2026-12-13",
                    "signature_name": "Hannah Keller",
                    "show_page_numbers": True,
                },
            )
            doc = client.get(f"/api/resumes/{sid}").json()
            doc["layout_config"]["global_settings"]["section_spacing_mm"] = 8.0
            doc["layout_config"]["global_settings"]["paragraph_spacing_mm"] = 3.5
            doc["layout_config"]["global_settings"]["column_gap_mm"] = 7.0
            doc["layout_config"]["elements"]["job_titles"]["after_mm"] = 1.5
            client.put(f"/api/resumes/{sid}/document", json=doc)

            long_desc = (
                "Verantwortlich für verteilte Backend-Services, Null-Ausfall-Migrationen, "
                "Observability-Pipelines, Sicherheits-Audits sowie datenschutzkonforme "
                "Dokumentenverarbeitung auf Windows-, macOS- und Linux-Systemen. "
            ) * 3

            for idx in range(11):
                client.post(
                    f"/api/resumes/{sid}/sections/{exp_sec}/blocks",
                    json={
                        "element_type": "experience_item",
                        "content": {
                            "text": long_desc,
                            "items": [
                                f"Architektur-Leitung für Mandantenplattform #{idx + 1}.",
                                f"Automatisierte CI/CD-Pipelines und SQLite/Postgres-Schema-Migrationen #{idx + 1}.",
                            ],
                            "fields": {
                                "employer": f"AlpineCloud AG {idx + 1}",
                                "position": f"Staff Systems Architect #{idx + 1}",
                                "location": "München / Zürich",
                                "start_date": "2015-03",
                                "end_date": "2021-12",
                                "technologies": ["Python", "FastAPI", "React", "Tauri", "SQLite"],
                            },
                        },
                    },
                )

            rendered = client.get(f"/api/resumes/{sid}/preview").json()
            long_pdf = client.post(f"/api/resumes/{sid}/export/pdf").content
            assert long_pdf.startswith(b"%PDF-")
            assert len(re.findall(rb"/Type\s*/Page\b", long_pdf)) >= 2
            assert b"/Subtype /Image" in long_pdf

            long_docx = client.post(f"/api/resumes/{sid}/export/docx").content
            long_word = WordDocument(BytesIO(long_docx))
            assert len(long_word.inline_shapes) >= 2
            full_docx_text = "\n".join(p.text for p in long_word.paragraphs) + "\n" + "\n".join(
                cell.text for t in long_word.tables for r in t.rows for cell in r.cells
            )
            assert "Hannah Keller" in full_docx_text
            assert "AlpineCloud AG 11" in full_docx_text
            assert "IsarSystems GmbH" in full_docx_text

            # 3. Inspect rendered geometry in Chromium print media for clipping / overlaps
            with sync_playwright() as p:
                browser = _launch_chromium(p)
                try:
                    page = browser.new_page(viewport={"width": 794, "height": 1123})
                    page.set_content(rendered["full_html"], wait_until="load")
                    page.emulate_media(media="print")
                    metrics = page.evaluate(
                        """() => {
                          const overflowX = document.documentElement.scrollWidth - document.documentElement.clientWidth;
                          const headerMain = document.querySelector('.tcv-header-main')?.getBoundingClientRect();
                          const photoBox = document.querySelector('.tcv-photo-box')?.getBoundingClientRect();
                          let headerOverlap = false;
                          if (headerMain && photoBox) {
                            headerOverlap = !(headerMain.right <= photoBox.left + 1 || photoBox.right <= headerMain.left + 1);
                          }
                          const units = Array.from(document.querySelectorAll('.tcv-unit')).map(el => {
                            const r = el.getBoundingClientRect();
                            return { top: r.top, bottom: r.bottom, height: r.height };
                          });
                          let unitOverlap = false;
                          for (let i = 0; i < units.length - 1; i++) {
                            if (units[i].bottom > units[i + 1].top + 1.5) {
                              unitOverlap = true;
                              break;
                            }
                          }
                          return { overflowX, headerOverlap, unitOverlap, unitCount: units.length };
                        }"""
                    )
                    assert metrics["overflowX"] <= 2, f"{template_id} horizontal overflow: {metrics}"
                    assert metrics["headerOverlap"] is False, f"{template_id} header/photo overlap"
                    assert metrics["unitOverlap"] is False, f"{template_id} sequential block overlap"
                    assert metrics["unitCount"] >= 10
                finally:
                    browser.close()
    finally:
        reset_db_state()
        get_settings.cache_clear()
