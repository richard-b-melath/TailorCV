from __future__ import annotations

from pathlib import Path
import struct
import zlib

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import reset_db_state
from app.main import create_app


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-stage7-test"
    monkeypatch.setenv("TAILORCV_DATA_DIR", str(data_dir))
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


def _make_png(width: int = 8, height: int = 8, *, transparent: bool = False) -> bytes:
    """Create a valid minimal RGBA/RGB PNG with exact IHDR dimensions."""
    color_type = 6 if transparent else 2
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    bpp = 4 if transparent else 3
    row = b"\x00" + (b"\x00\x00\x00\x00" if transparent else b"\x20\x40\x80") * width
    raw = row * height
    idat = zlib.compress(raw)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def _make_jpeg() -> bytes:
    # Minimal JPEG header + SOF0 marker (width=16, height=12) + EOI
    sof0 = struct.pack(">BHHB", 8, 12, 16, 1) + b"\x01\x11\x00"
    return (
        b"\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x00\x00\x01\x00\x01\x00\x00"
        + b"\xff\xc0"
        + struct.pack(">H", len(sof0) + 2)
        + sof0
        + b"\xff\xd9"
    )


def _make_pdf() -> bytes:
    return b"%PDF-1.4\n1 0 obj\n<< /Type /Catalog >>\nendobj\ntrailer\n<< >>\n%%EOF\n"


def test_asset_library_security_crud_search_and_persistence(
    tmp_path: Path, monkeypatch
) -> None:
    data_dir = _setup_env(tmp_path, monkeypatch)
    try:
        png_bytes = _make_png(120, 160)
        jpg_bytes = _make_jpeg()
        pdf_bytes = _make_pdf()

        with TestClient(create_app()) as client:
            # 1. Security rejections
            bad_ext = client.post(
                "/api/assets",
                files={"file": ("vector.svg", b"<svg></svg>", "image/svg+xml")},
                data={"category": "additional_image"},
            )
            assert bad_ext.status_code == 400

            bad_empty = client.post(
                "/api/assets",
                files={"file": ("empty.png", b"", "image/png")},
                data={"category": "profile_photo"},
            )
            assert bad_empty.status_code == 400

            bad_magic = client.post(
                "/api/assets",
                files={"file": ("fake.png", b"<html>alert(1)</html>", "image/png")},
                data={"category": "profile_photo"},
            )
            assert bad_magic.status_code == 400

            bad_pdf_cat = client.post(
                "/api/assets",
                files={"file": ("doc.pdf", pdf_bytes, "application/pdf")},
                data={"category": "profile_photo"},
            )
            assert bad_pdf_cat.status_code == 400

            bad_traversal = client.post(
                "/api/assets",
                files={"file": ("../../etc/passwd.png", png_bytes, "image/png")},
                data={"category": "profile_photo"},
            )
            assert bad_traversal.status_code == 400

            oversized = client.post(
                "/api/assets",
                files={"file": ("huge.png", b"\x89PNG\r\n\x1a\n" + b"0" * (10 * 1024 * 1024 + 5), "image/png")},
                data={"category": "profile_photo"},
            )
            assert oversized.status_code == 400

            # 2. Valid uploads across categories
            photo = client.post(
                "/api/assets",
                files={"file": ("Portrait 2026!.png", png_bytes, "image/png")},
                data={
                    "category": "profile_photo",
                    "name": "Bewerbungsfoto Studio",
                    "description": "High-res headshot",
                },
            )
            assert photo.status_code == 201
            photo_data = photo.json()
            assert photo_data["width_px"] == 120
            assert photo_data["height_px"] == 160
            assert photo_data["is_image"] is True
            assert photo_data["category"] == "profile_photo"

            cert = client.post(
                "/api/assets",
                files={"file": ("Arbeitszeugnis.pdf", pdf_bytes, "application/pdf")},
                data={
                    "category": "certificate",
                    "description": "Reference letter from AlpenTech",
                },
            )
            assert cert.status_code == 201
            assert cert.json()["is_image"] is False

            other_doc = client.post(
                "/api/assets",
                files={"file": ("portfolio_cover.jpg", jpg_bytes, "image/jpeg")},
                data={"category": "additional_image"},
            )
            assert other_doc.status_code == 201
            assert other_doc.json()["width_px"] == 16
            assert other_doc.json()["height_px"] == 12

            # 3. Preview download & file existence inside data_dir/assets
            file_res = client.get(f"/api/assets/{photo_data['id']}/file")
            assert file_res.status_code == 200
            assert file_res.headers["content-type"].startswith("image/png")
            assert file_res.content == png_bytes

            saved_files = list((data_dir / "assets").rglob("*"))
            assert any(p.is_file() and p.name.startswith(photo_data["id"]) for p in saved_files)

            # 4. Search & category filtering & rename/recategorize
            filtered = client.get("/api/assets", params={"q": "AlpenTech"})
            assert filtered.status_code == 200
            assert filtered.json()["total"] == 1
            assert filtered.json()["items"][0]["id"] == cert.json()["id"]

            cat_filtered = client.get("/api/assets", params={"category": "profile_photo"})
            assert cat_filtered.json()["total"] == 1

            # Reject moving PDF to signature
            bad_recat = client.patch(
                f"/api/assets/{cert.json()['id']}",
                json={"category": "signature"},
            )
            assert bad_recat.status_code == 400

            updated = client.patch(
                f"/api/assets/{other_doc.json()['id']}",
                json={
                    "name": "Header Accent Photo",
                    "category": "other_document",
                    "description": "Updated description",
                },
            )
            assert updated.status_code == 200
            assert updated.json()["name"] == "Header Accent Photo"
            assert updated.json()["category"] == "other_document"

        # 5. Restart persistence check
        with TestClient(create_app()) as client_restarted:
            listed = client_restarted.get("/api/assets")
            assert listed.status_code == 200
            assert listed.json()["total"] == 3
            re_file = client_restarted.get(f"/api/assets/{photo_data['id']}/file")
            assert re_file.status_code == 200
            assert re_file.content == png_bytes
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_optional_photo_no_placeholder_signature_and_deletion_warning(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        photo_png = _make_png(40, 50, transparent=False)
        sig_png = _make_png(60, 20, transparent=True)

        with TestClient(create_app()) as client:
            photo_id = client.post(
                "/api/assets",
                files={"file": ("portrait.png", photo_png, "image/png")},
                data={"category": "profile_photo", "name": "CV Portrait"},
            ).json()["id"]
            sig_id = client.post(
                "/api/assets",
                files={"file": ("sign_transparent.png", sig_png, "image/png")},
                data={"category": "signature", "name": "Handwritten Signature"},
            ).json()["id"]

            resume = client.post(
                "/api/resumes",
                json={
                    "title": "Application Engineer CV",
                    "template": "classic",
                    "language": "de-DE",
                },
            ).json()
            resume_id = resume["resume_id"]

            # 1. Enabling photo without selecting/uploading one MUST NOT emit placeholder box
            no_placeholder_opts = client.put(
                f"/api/resumes/{resume_id}/template-options",
                json={"photo_enabled": True, "signature_enabled": False},
            )
            assert no_placeholder_opts.status_code == 200
            empty_photo_preview = client.get(f"/api/resumes/{resume_id}/preview").json()
            assert "tcv-photo-placeholder" not in empty_photo_preview["full_html"]
            assert '<div class="tcv-photo-box' not in empty_photo_preview["full_html"]
            assert "tcv-photo-box" not in empty_photo_preview["header_html"]
            assert '<div class="tcv-signature' not in empty_photo_preview["full_html"]

            # 2. Attach Asset Library photo (with crop/alignment/radius) & transparent PNG signature
            configured = client.put(
                f"/api/resumes/{resume_id}/template-options",
                json={
                    "photo_enabled": True,
                    "photo_asset_id": photo_id,
                    "photo_position": "top-left",
                    "photo_alignment": "center",
                    "photo_width_mm": 32.0,
                    "photo_height_mm": 40.0,
                    "photo_border_radius_mm": 16.0,
                    "photo_crop": {
                        "zoom": 1.35,
                        "offset_x_pct": 8.0,
                        "offset_y_pct": -6.0,
                    },
                    "signature_enabled": True,
                    "signature_asset_id": sig_id,
                    "signature_width_mm": 52.0,
                    "signature_height_mm": 16.0,
                    "signature_alignment": "left",
                    "signature_position": "bottom-left",
                    "signature_spacing_before_mm": 12.0,
                    "signature_spacing_after_mm": 4.0,
                    "signature_place": "",
                    "signature_date": "",
                    "signature_name": "",
                },
            )
            assert configured.status_code == 200

            rendered = client.get(f"/api/resumes/{resume_id}/preview").json()
            html = rendered["full_html"]
            css = rendered["css"]
            assert "tcv-photo-box tcv-photo-box--align-center" in html
            assert "tcv-header--photo-left" in html
            assert "data:image/png;base64," in html
            assert "scale(1.35)" in html
            assert "--tcv-photo-radius: 16.0mm;" in css
            assert "tcv-signature--bottom-left" in html
            assert "tcv-signature-sign--align-left" in html
            assert "tcv-signature-img" in html
            assert "background: transparent;" in css
            assert "--tcv-sig-w: 52.0mm;" in css
            assert "--tcv-sig-before: 12.0mm;" in css
            # Optional location/date and typed name omitted cleanly when left blank
            assert '<div class="tcv-signature-place' not in html
            assert "Ort, Datum" not in html
            assert "Unterschrift" not in html

            # 3. References check & deletion warning (HTTP 409)
            refs = client.get(f"/api/assets/{photo_id}/references")
            assert refs.status_code == 200
            assert refs.json()["in_use"] is True
            assert refs.json()["references"][0]["title"] == "Application Engineer CV"

            blocked_del = client.delete(f"/api/assets/{photo_id}")
            assert blocked_del.status_code == 409
            conflict = blocked_del.json()
            assert conflict["asset_id"] == photo_id
            assert len(conflict["references"]) == 1

            # Asset still intact after blocked delete
            assert client.get(f"/api/assets/{photo_id}/file").status_code == 200

            # 4. Explicit force=true delete removes asset & detaches dangling references
            forced_del = client.delete(f"/api/assets/{photo_id}", params={"force": "true"})
            assert forced_del.status_code == 200
            assert client.get(f"/api/assets/{photo_id}").status_code == 404

            post_del_resume = client.get(f"/api/resumes/{resume_id}").json()
            assert post_del_resume["template_options"]["photo_asset_id"] is None
            assert post_del_resume["template_options"]["photo_enabled"] is False
            post_del_preview = client.get(f"/api/resumes/{resume_id}/preview")
            assert post_del_preview.status_code == 200
            assert '<div class="tcv-photo-box' not in post_del_preview.json()["full_html"]
            assert "tcv-photo-box" not in post_del_preview.json()["header_html"]
    finally:
        reset_db_state()
        get_settings.cache_clear()
