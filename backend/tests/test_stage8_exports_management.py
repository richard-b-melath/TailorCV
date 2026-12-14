from __future__ import annotations

from io import BytesIO
from pathlib import Path
import re
import struct
import zipfile
import zlib

from docx import Document as WordDocument
from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.session import reset_db_state
from app.main import create_app


def _setup_env(tmp_path: Path, monkeypatch) -> Path:
    data_dir = tmp_path / "tailorcv-stage8-test"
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


def _make_png(width: int = 24, height: int = 24, *, transparent: bool = False) -> bytes:
    color_type = 6 if transparent else 2
    ihdr = struct.pack(">IIBBBBB", width, height, 8, color_type, 0, 0, 0)
    row = b"\x00" + (b"\x00\x00\x00\x00" if transparent else b"\x25\x55\x90") * width
    idat = zlib.compress(row * height)
    return (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", idat)
        + _png_chunk(b"IEND", b"")
    )


def test_pdf_docx_multipage_versions_autosave_and_export_history(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        photo_png = _make_png(48, 60, transparent=False)
        sig_png = _make_png(80, 24, transparent=True)

        with TestClient(create_app()) as client:
            # 1. Seed Career Vault + Assets
            client.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Elena",
                    "last_name": "Schmidt",
                    "professional_title": "Staff Backend Architect",
                    "email": "elena@example.de",
                    "phone": "+49 30 5551234",
                    "city": "Berlin",
                    "country": "Germany",
                },
            )
            photo_id = client.post(
                "/api/assets",
                files={"file": ("headshot.png", photo_png, "image/png")},
                data={"category": "profile_photo", "name": "Elena Portrait"},
            ).json()["id"]
            sig_id = client.post(
                "/api/assets",
                files={"file": ("signature.png", sig_png, "image/png")},
                data={"category": "signature", "name": "Elena Signature"},
            ).json()["id"]

            # 2. Create multiple resumes, rename, duplicate
            r1 = client.post(
                "/api/resumes",
                json={
                    "title": "Initial Resume Title",
                    "template": "modern",
                    "language": "de-DE",
                },
            ).json()
            r1_id = r1["resume_id"]

            r2 = client.post(
                "/api/resumes",
                json={"title": "Second CV", "template": "classic", "language": "en-GB"},
            ).json()
            dup = client.post(f"/api/resumes/{r2['resume_id']}/duplicate").json()
            assert len(client.get("/api/resumes").json()) == 3

            renamed = client.patch(
                f"/api/resumes/{r1_id}",
                json={"title": "Staff Backend CV (Munich)"},
            )
            assert renamed.status_code == 200
            r1_doc = client.post(
                f"/api/resumes/{r1_id}/sections",
                json={"section_type": "summary", "title": "Kurzprofil"},
            ).json()
            sum_sec = next(s for s in r1_doc["sections"] if s["section_type"] == "summary")
            r1_doc = client.post(
                f"/api/resumes/{r1_id}/sections/{sum_sec['id']}/blocks",
                json={
                    "element_type": "paragraph",
                    "content": {"text": "Initial summary draft"},
                },
            ).json()

            # 3. Autosave & manual draft updates + version restoration
            v3_payload = {**r1_doc}
            v3_payload["sections"] = [
                {
                    **s,
                    "blocks": (
                        [
                            {
                                **s["blocks"][0],
                                "content": {
                                    **s["blocks"][0]["content"],
                                    "text": "Version 3 Autosaved Summary Text",
                                },
                            }
                        ]
                        if s["id"] == sum_sec["id"]
                        else s["blocks"]
                    ),
                }
                for s in r1_doc["sections"]
            ]
            autosaved = client.put(
                f"/api/resumes/{r1_id}/document",
                params={"save_mode": "autosave"},
                json=v3_payload,
            )
            assert autosaved.status_code == 200
            autosaved_doc = autosaved.json()

            # Attach photo, signature & enough experience entries to produce a 2+ page A4 PDF
            client.put(
                f"/api/resumes/{r1_id}/template-options",
                json={
                    "photo_enabled": True,
                    "photo_asset_id": photo_id,
                    "signature_enabled": True,
                    "signature_asset_id": sig_id,
                    "signature_place": "Berlin",
                    "signature_date": "2026-12-13",
                    "signature_name": "Elena Schmidt",
                    "show_page_numbers": True,
                },
            )
            exp_sec_id = client.post(
                f"/api/resumes/{r1_id}/sections",
                json={"section_type": "experience", "title": "Berufserfahrung"},
            ).json()["sections"][-1]["id"]
            for idx in range(10):
                client.post(
                    f"/api/resumes/{r1_id}/sections/{exp_sec_id}/blocks",
                    json={
                        "element_type": "experience_item",
                        "content": {
                            "label": f"Lead Software Engineer #{idx + 1}",
                            "items": [
                                f"Designed resilient distributed microservices for cluster #{idx + 1}.",
                                f"Reduced tail p99 latency by {20 + idx}% across European edge nodes.",
                                f"Mentored cross-functional teams using Python, FastAPI, PostgreSQL, and Kubernetes.",
                            ],
                            "fields": {
                                "employer": f"EuroCloud GmbH {idx + 1}",
                                "position": f"Lead Software Engineer #{idx + 1}",
                                "location": "Berlin / München",
                                "start_date": "2019-01",
                                "end_date": "2025-12",
                                "technologies": ["Python", "FastAPI", "PostgreSQL", "Docker"],
                            },
                        },
                    },
                )

            # Check version list & restore to the autosaved version
            versions = client.get(f"/api/resumes/{r1_id}/versions").json()
            assert any(v["save_kind"] == "autosave" for v in versions)
            autosave_ver = next(v for v in versions if v["save_kind"] == "autosave")

            # Export multi-page PDF & DOCX BEFORE restore so both photo+sig+10 jobs are present
            pdf_res = client.post(f"/api/resumes/{r1_id}/export/pdf")
            assert pdf_res.status_code == 200
            assert pdf_res.headers["content-type"].startswith("application/pdf")
            pdf_bytes = pdf_res.content
            assert pdf_bytes.startswith(b"%PDF-")
            assert len(pdf_bytes) > 10_000
            # Verify multi-page PDF structure (/Type /Page entries, fonts, embedded images)
            page_count = len(re.findall(rb"/Type\s*/Page\b", pdf_bytes))
            assert page_count >= 2
            assert b"/Font" in pdf_bytes
            assert b"/Subtype /Image" in pdf_bytes

            docx_res = client.post(f"/api/resumes/{r1_id}/export/docx")
            assert docx_res.status_code == 200
            docx_bytes = docx_res.content
            parsed_docx = WordDocument(BytesIO(docx_bytes))
            assert abs(parsed_docx.sections[0].page_width.mm - 210.0) < 0.5
            assert abs(parsed_docx.sections[0].page_height.mm - 297.0) < 0.5
            # Photo + signature shapes embedded cleanly
            assert len(parsed_docx.inline_shapes) >= 2
            all_text = "\n".join(p.text for p in parsed_docx.paragraphs) + "\n" + "\n".join(
                cell.text for tbl in parsed_docx.tables for row in tbl.rows for cell in row.cells
            )
            assert "Elena Schmidt" in all_text
            assert "EuroCloud GmbH 1" in all_text
            assert "Designed resilient distributed microservices" in all_text

            # Verify Export History and re-download
            exp_hist = client.get(f"/api/resumes/{r1_id}/exports").json()
            assert [e["format"] for e in exp_hist] == ["docx", "pdf"]
            dl_pdf = client.get(exp_hist[1]["download_url"])
            assert dl_pdf.status_code == 200
            assert dl_pdf.content == pdf_bytes

            # Restore back to autosaved snapshot and verify content rolls back cleanly
            restored = client.post(
                f"/api/resumes/{r1_id}/versions/{autosave_ver['id']}/restore"
            )
            assert restored.status_code == 200
            restored_doc = restored.json()["document"]
            assert restored_doc["document_version"] > autosaved_doc["document_version"]
            assert all(s["id"] != exp_sec_id for s in restored_doc["sections"])
            restored_summary = next(
                s for s in restored_doc["sections"] if s["section_type"] == "summary"
            )
            assert (
                restored_summary["blocks"][0]["content"]["text"]
                == "Version 3 Autosaved Summary Text"
            )
    finally:
        reset_db_state()
        get_settings.cache_clear()


def test_cover_letter_studio_bilingual_and_full_backup_restore(
    tmp_path: Path, monkeypatch
) -> None:
    _setup_env(tmp_path, monkeypatch)
    try:
        sig_png = _make_png(60, 20, transparent=True)

        with TestClient(create_app()) as client:
            client.put(
                "/api/career-vault/personal-info",
                json={
                    "first_name": "Lukas",
                    "last_name": "Meier",
                    "email": "lukas@example.de",
                    "city": "Hamburg",
                    "country": "Germany",
                },
            )
            sig_id = client.post(
                "/api/assets",
                files={"file": ("sig.png", sig_png, "image/png")},
                data={"category": "signature", "name": "Lukas Sign"},
            ).json()["id"]

            # 1. Cover Letter Studio (DE & EN)
            cl_de = client.post(
                "/api/cover-letters",
                json={
                    "title": "Anschreiben CloudTech",
                    "language": "de-DE",
                    "company": "CloudTech AG",
                    "recipient": "Frau Dr. Weber",
                    "position": "Senior Platform Engineer",
                    "introduction": "Mit großem Interesse habe ich Ihre Ausschreibung gelesen.",
                    "body": "In meinen letzten Projekten habe ich Kubernetes-Plattformen skaliert.",
                    "signature_asset_id": sig_id,
                    "prefill_from_vault": True,
                },
            )
            assert cl_de.status_code == 201
            cl_de_data = cl_de.json()
            assert cl_de_data["sender_name"] == "Lukas Meier"
            assert "Bewerbung als Senior Platform Engineer" in cl_de_data["subject"]
            assert "Mit freundlichen Grüßen" in cl_de_data["closing"]

            cl_en = client.post(
                "/api/cover-letters",
                json={
                    "title": "Cover Letter EuroSaaS",
                    "language": "en-GB",
                    "company": "EuroSaaS Ltd",
                    "recipient": "Mr. John Davis",
                    "position": "Staff SRE",
                    "introduction": "I am writing to apply for the Staff SRE position.",
                    "body": "Over the past eight years I have led observability initiatives.",
                },
            ).json()
            assert cl_en["closing"] == "Sincerely,"

            # Preview & export DE cover letter to PDF & DOCX
            prev = client.get(f"/api/cover-letters/{cl_de_data['id']}/preview")
            assert prev.status_code == 200
            assert "CloudTech AG" in prev.json()["full_html"]
            assert "data:image/png;base64," in prev.json()["full_html"]

            cl_pdf = client.post(f"/api/cover-letters/{cl_de_data['id']}/export/pdf")
            assert cl_pdf.status_code == 200
            assert cl_pdf.content.startswith(b"%PDF-")

            cl_docx = client.post(f"/api/cover-letters/{cl_de_data['id']}/export/docx")
            assert cl_docx.status_code == 200
            cl_doc = WordDocument(BytesIO(cl_docx.content))
            cl_text = "\n".join(p.text for p in cl_doc.paragraphs)
            assert "CloudTech AG" in cl_text
            assert "Senior Platform Engineer" in cl_text
            assert len(cl_doc.inline_shapes) == 1

            # Create a resume to include in backup
            res = client.post(
                "/api/resumes",
                json={"title": "Backup Verified CV", "template": "classic", "language": "de-DE"},
            ).json()

            # 2. Export complete ZIP backup
            backup_res = client.get("/api/backup/export")
            assert backup_res.status_code == 200
            assert backup_res.headers["content-type"] == "application/zip"
            backup_zip_bytes = backup_res.content

            with zipfile.ZipFile(BytesIO(backup_zip_bytes), "r") as zf:
                names = zf.namelist()
                assert "manifest.json" in names
                assert "database.json" in names
                assert any(n.startswith("assets/") for n in names)

            # 3. Mutate workspace state (delete resume, delete cover letter, wipe asset)
            assert client.delete(f"/api/resumes/{res['resume_id']}").status_code == 200
            assert client.delete(f"/api/cover-letters/{cl_en['id']}").status_code == 200
            assert client.delete(f"/api/cover-letters/{cl_de_data['id']}").status_code == 200
            assert client.delete(f"/api/assets/{sig_id}").status_code == 200
            assert client.get("/api/resumes").json() == []
            assert client.get("/api/assets").json()["total"] == 0

            # Security: reject malicious zip-slip backup archive
            slip_buf = BytesIO()
            with zipfile.ZipFile(slip_buf, "w") as bad_zf:
                bad_zf.writestr("../../evil.txt", "pwned")
            bad_restore = client.post(
                "/api/backup/restore",
                files={"file": ("evil.zip", slip_buf.getvalue(), "application/zip")},
            )
            assert bad_restore.status_code == 400

            # 4. Restore valid backup and verify full workspace recovery
            restore_res = client.post(
                "/api/backup/restore",
                files={"file": ("backup.zip", backup_zip_bytes, "application/zip")},
            )
            assert restore_res.status_code == 200
            summary = restore_res.json()
            assert summary["restored"] is True
            assert summary["restored_asset_files"] == 1
            assert summary["restored_counts"]["resume_documents"] == 1
            assert summary["restored_counts"]["cover_letters"] == 2

            assert client.get("/api/resumes").json()[0]["title"] == "Backup Verified CV"
            assert len(client.get("/api/cover-letters").json()) == 2
            restored_sig = client.get(f"/api/assets/{sig_id}/file")
            assert restored_sig.status_code == 200
            assert restored_sig.content == sig_png
    finally:
        reset_db_state()
        get_settings.cache_clear()
