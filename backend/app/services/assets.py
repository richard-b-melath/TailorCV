from __future__ import annotations

import base64
from pathlib import Path, PurePosixPath
import re
import struct
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.orm.attributes import flag_modified

from app.core.config import get_settings
from app.core.events import publish_change_event
from app.db.models import (
    AssetRecord,
    CoverLetterRecord,
    ResumeDocumentRecord,
    TemplateConfigRecord,
)
from app.schemas.assets import (
    ALL_ASSET_CATEGORIES,
    AssetCategory,
    AssetListResponse,
    AssetRead,
    AssetReferenceInfo,
    AssetReferencesResponse,
    AssetUpdateRequest,
    IMAGE_ONLY_CATEGORIES,
)
from app.schemas.career_vault import DeleteResponse


MAX_ASSET_FILE_SIZE = 10 * 1024 * 1024  # 10 MB

EXTENSION_MIME_MAP: dict[str, str] = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".pdf": "application/pdf",
}

IMAGE_MIME_TYPES: frozenset[str] = frozenset({"image/png", "image/jpeg", "image/webp"})


class AssetValidationError(ValueError):
    """Raised when an uploaded asset or update violates validation/security rules."""


class AssetNotFoundError(LookupError):
    """Raised when an asset ID does not exist."""


class AssetInUseError(Exception):
    """Raised when deleting a referenced asset without explicit force=true."""

    def __init__(self, asset_id: str, references: list[AssetReferenceInfo]) -> None:
        self.asset_id = asset_id
        self.references = references
        super().__init__(
            f"Asset '{asset_id}' is currently referenced by {len(references)} item(s)."
        )


def _detect_magic_mime(data: bytes) -> str | None:
    if len(data) >= 8 and data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    if len(data) >= 3 and data.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "image/webp"
    if len(data) >= 5 and data.startswith(b"%PDF-"):
        return "application/pdf"
    return None


def _extract_image_dimensions(data: bytes, mime_type: str) -> tuple[int | None, int | None]:
    if mime_type == "image/png" and len(data) >= 24 and data[12:16] == b"IHDR":
        width, height = struct.unpack(">II", data[16:24])
        if width > 0 and height > 0:
            return int(width), int(height)
        return None, None

    if mime_type == "image/jpeg":
        idx = 2
        length = len(data)
        while idx + 4 < length:
            if data[idx] != 0xFF:
                idx += 1
                continue
            while idx < length and data[idx] == 0xFF:
                idx += 1
            if idx >= length:
                break
            marker = data[idx]
            idx += 1
            if marker in (0xD8, 0xD9, 0x01) or (0xD0 <= marker <= 0xD7):
                continue
            if idx + 2 > length:
                break
            seg_len = struct.unpack(">H", data[idx : idx + 2])[0]
            if seg_len < 2 or idx + seg_len > length:
                break
            if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                if seg_len >= 7:
                    height, width = struct.unpack(">HH", data[idx + 3 : idx + 7])
                    if width > 0 and height > 0:
                        return int(width), int(height)
                break
            idx += seg_len
        return None, None

    if mime_type == "image/webp" and len(data) >= 30:
        chunk = data[12:16]
        if chunk == b"VP8X" and len(data) >= 30:
            width = 1 + int.from_bytes(data[24:27], "little")
            height = 1 + int.from_bytes(data[27:30], "little")
            return width, height
        if chunk == b"VP8 " and len(data) >= 30 and data[23:26] == b"\x9d\x01\x2a":
            width = struct.unpack("<H", data[26:28])[0] & 0x3FFF
            height = struct.unpack("<H", data[28:30])[0] & 0x3FFF
            if width > 0 and height > 0:
                return width, height
        if chunk == b"VP8L" and len(data) >= 25 and data[20] == 0x2F:
            bits = int.from_bytes(data[21:25], "little")
            width = (bits & 0x3FFF) + 1
            height = ((bits >> 14) & 0x3FFF) + 1
            return width, height

    return None, None


def _sanitize_original_filename(raw_filename: str | None) -> tuple[str, str, str]:
    if not raw_filename:
        raise AssetValidationError("Uploaded file must include a filename.")
    if "\x00" in raw_filename or "/" in raw_filename or "\\" in raw_filename or ".." in raw_filename:
        raise AssetValidationError(
            "Invalid filename: path separators and traversal segments are not allowed."
        )
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "-", raw_filename.strip()).strip(".-")
    if not cleaned or "." not in cleaned:
        raise AssetValidationError("Uploaded file must have a valid filename and extension.")
    stem, _, ext_raw = cleaned.rpartition(".")
    ext = f".{ext_raw.lower()}"
    safe_stem = (stem.strip(".-") or "asset")[:80]
    safe_display_filename = f"{safe_stem}{ext}"
    return safe_display_filename, safe_stem, ext


class AssetLibraryService:
    """Service managing reusable local files in the Asset Library and SQLite metadata."""

    def __init__(self, db: Session, assets_dir: Path | None = None) -> None:
        self.db = db
        resolved_dir = assets_dir or get_settings().paths.assets_dir
        resolved_dir.mkdir(parents=True, exist_ok=True)
        self.assets_dir = resolved_dir.resolve()

    def _resolve_safe_path(self, relative_storage_path: str) -> Path:
        if not relative_storage_path or "\x00" in relative_storage_path:
            raise AssetValidationError("Invalid asset storage path.")
        candidate = (self.assets_dir / relative_storage_path).resolve()
        if not candidate.is_relative_to(self.assets_dir):
            raise AssetValidationError("Asset path escapes the managed Asset Library directory.")
        return candidate

    def _validate_category(self, category: str) -> AssetCategory:
        if category not in ALL_ASSET_CATEGORIES:
            raise AssetValidationError(f"Unsupported asset category: '{category}'.")
        return category  # type: ignore[return-value]

    def _collect_all_references(self) -> dict[str, list[AssetReferenceInfo]]:
        refs: dict[str, list[AssetReferenceInfo]] = {}
        seen: set[tuple[str, str, str, str]] = set()

        def add_ref(
            asset_id: str | None,
            source_type: str,
            source_id: str,
            title: str,
            usage: str,
        ) -> None:
            if not asset_id or not isinstance(asset_id, str):
                return
            dedupe_key = (asset_id, source_type, source_id, usage)
            if dedupe_key in seen:
                return
            seen.add(dedupe_key)
            refs.setdefault(asset_id, []).append(
                AssetReferenceInfo(
                    source_type=source_type,  # type: ignore[arg-type]
                    source_id=source_id,
                    title=title,
                    usage=usage,
                )
            )

        resumes = self.db.scalars(select(ResumeDocumentRecord)).all()
        for rec in resumes:
            payload = rec.document_json if isinstance(rec.document_json, dict) else {}
            metadata = payload.get("metadata") if isinstance(payload.get("metadata"), dict) else {}
            title = str(metadata.get("title") or rec.title or f"Resume {rec.id[:8]}")
            tpl_opts = (
                payload.get("template_options")
                if isinstance(payload.get("template_options"), dict)
                else {}
            )
            add_ref(tpl_opts.get("photo_asset_id"), "resume", rec.id, title, "photo")
            add_ref(
                tpl_opts.get("signature_asset_id"),
                "resume",
                rec.id,
                title,
                "signature",
            )
            sections = payload.get("sections") if isinstance(payload.get("sections"), list) else []
            for section in sections:
                if not isinstance(section, dict):
                    continue
                blocks = (
                    section.get("blocks")
                    if isinstance(section.get("blocks"), list)
                    else (
                        section.get("elements")
                        if isinstance(section.get("elements"), list)
                        else []
                    )
                )
                for block in blocks:
                    if not isinstance(block, dict):
                        continue
                    asset_ref = block.get("asset_ref")
                    if isinstance(asset_ref, dict):
                        add_ref(
                            asset_ref.get("asset_id"),
                            "resume",
                            rec.id,
                            title,
                            "content_block",
                        )

        template_records = self.db.scalars(select(TemplateConfigRecord)).all()
        for tpl in template_records:
            cfg = tpl.config_json if isinstance(tpl.config_json, dict) else {}
            layout = cfg.get("layout") if isinstance(cfg.get("layout"), dict) else {}
            tpl_title = str(cfg.get("name") or f"Template {tpl.template_id}")
            add_ref(
                layout.get("photo_asset_id"),
                "template_config",
                tpl.template_id,
                tpl_title,
                "template_photo",
            )
            add_ref(
                layout.get("signature_asset_id"),
                "template_config",
                tpl.template_id,
                tpl_title,
                "template_signature",
            )

        cover_letters = self.db.scalars(select(CoverLetterRecord)).all()
        for cl in cover_letters:
            add_ref(
                cl.signature_asset_id,
                "cover_letter",
                cl.id,
                cl.title,
                "signature",
            )

        return refs

    def _to_read(
        self,
        record: AssetRecord,
        references: list[AssetReferenceInfo] | None = None,
    ) -> AssetRead:
        ref_list = references if references is not None else []
        return AssetRead(
            id=record.id,
            name=record.name,
            original_filename=record.original_filename,
            category=record.category,  # type: ignore[arg-type]
            mime_type=record.mime_type,
            file_size=record.file_size,
            description=record.description,
            width_px=record.width_px,
            height_px=record.height_px,
            file_url=f"/api/assets/{record.id}/file",
            is_image=record.mime_type in IMAGE_MIME_TYPES,
            reference_count=len(ref_list),
            references=ref_list,
            created_at=record.created_at,
            updated_at=record.updated_at,
        )

    def upload_asset(
        self,
        *,
        filename: str | None,
        content: bytes,
        category: str,
        name: str | None = None,
        description: str = "",
        declared_content_type: str | None = None,
    ) -> AssetRead:
        validated_category = self._validate_category(category)
        safe_filename, safe_stem, ext = _sanitize_original_filename(filename)

        if ext not in EXTENSION_MIME_MAP:
            allowed_list = ", ".join(sorted(EXTENSION_MIME_MAP.keys()))
            raise AssetValidationError(
                f"Unsupported file extension '{ext}'. Allowed extensions: {allowed_list}."
            )

        if not content:
            raise AssetValidationError("Uploaded file is empty.")
        if len(content) > MAX_ASSET_FILE_SIZE:
            raise AssetValidationError(
                f"File exceeds maximum allowed size of {MAX_ASSET_FILE_SIZE // (1024 * 1024)} MB."
            )

        expected_mime = EXTENSION_MIME_MAP[ext]
        detected_mime = _detect_magic_mime(content)
        if detected_mime is None or detected_mime != expected_mime:
            raise AssetValidationError(
                f"File contents do not match the '{ext}' file extension ({expected_mime})."
            )

        if (
            declared_content_type
            and declared_content_type != "application/octet-stream"
            and declared_content_type.split(";")[0].strip().lower() != expected_mime
        ):
            # Allow common image/jpg alias for .jpg/.jpeg
            normalized_declared = declared_content_type.split(";")[0].strip().lower()
            if not (expected_mime == "image/jpeg" and normalized_declared == "image/jpg"):
                raise AssetValidationError(
                    f"Declared Content-Type '{normalized_declared}' does not match detected file type '{expected_mime}'."
                )

        if validated_category in IMAGE_ONLY_CATEGORIES and expected_mime not in IMAGE_MIME_TYPES:
            raise AssetValidationError(
                f"Category '{validated_category}' only accepts image files (PNG, JPEG, WebP)."
            )

        width_px, height_px = (
            _extract_image_dimensions(content, expected_mime)
            if expected_mime in IMAGE_MIME_TYPES
            else (None, None)
        )

        asset_id = str(uuid4())
        rel_path = PurePosixPath(validated_category) / f"{asset_id}_{safe_stem}{ext}"
        target_path = self._resolve_safe_path(str(rel_path))
        target_path.parent.mkdir(parents=True, exist_ok=True)
        target_path.write_bytes(content)

        display_name = (name or "").strip() or safe_stem.replace("-", " ").replace("_", " ").strip()
        if not display_name:
            display_name = safe_stem
        display_name = display_name[:200]
        clean_desc = (description or "").strip()[:2000]

        record = AssetRecord(
            id=asset_id,
            name=display_name,
            original_filename=safe_filename,
            category=validated_category,
            mime_type=expected_mime,
            file_size=len(content),
            storage_path=str(rel_path),
            description=clean_desc,
            width_px=width_px,
            height_px=height_px,
        )
        self.db.add(record)
        self.db.commit()
        self.db.refresh(record)
        publish_change_event("asset", "created", record.id)
        return self._to_read(record, [])

    def list_assets(
        self,
        *,
        category: str | None = None,
        q: str | None = None,
    ) -> AssetListResponse:
        stmt = select(AssetRecord).order_by(AssetRecord.updated_at.desc())
        if category:
            validated_category = self._validate_category(category)
            stmt = stmt.where(AssetRecord.category == validated_category)

        records = list(self.db.scalars(stmt).all())
        if q and q.strip():
            needle = q.strip().lower()
            records = [
                rec
                for rec in records
                if needle in rec.name.lower()
                or needle in rec.original_filename.lower()
                or needle in rec.description.lower()
            ]

        all_refs = self._collect_all_references()
        items = [self._to_read(rec, all_refs.get(rec.id, [])) for rec in records]
        return AssetListResponse(items=items, total=len(items))

    def get_asset(self, asset_id: str) -> AssetRead:
        record = self.db.get(AssetRecord, asset_id)
        if record is None:
            raise AssetNotFoundError(f"Asset '{asset_id}' not found.")
        refs = self._collect_all_references().get(asset_id, [])
        return self._to_read(record, refs)

    def get_asset_references(self, asset_id: str) -> AssetReferencesResponse:
        record = self.db.get(AssetRecord, asset_id)
        if record is None:
            raise AssetNotFoundError(f"Asset '{asset_id}' not found.")
        refs = self._collect_all_references().get(asset_id, [])
        return AssetReferencesResponse(
            asset_id=asset_id,
            in_use=len(refs) > 0,
            reference_count=len(refs),
            references=refs,
        )

    def get_asset_file(self, asset_id: str) -> tuple[AssetRecord, Path]:
        record = self.db.get(AssetRecord, asset_id)
        if record is None:
            raise AssetNotFoundError(f"Asset '{asset_id}' not found.")
        disk_path = self._resolve_safe_path(record.storage_path)
        if not disk_path.is_file():
            raise AssetNotFoundError(f"Asset file for '{asset_id}' is missing on disk.")
        return record, disk_path

    def get_asset_data_url(self, asset_id: str) -> str | None:
        record = self.db.get(AssetRecord, asset_id)
        if record is None or record.mime_type not in IMAGE_MIME_TYPES:
            return None
        try:
            disk_path = self._resolve_safe_path(record.storage_path)
            if not disk_path.is_file():
                return None
            raw = disk_path.read_bytes()
        except AssetValidationError:
            return None
        encoded = base64.b64encode(raw).decode("ascii")
        return f"data:{record.mime_type};base64,{encoded}"

    def build_image_data_url_map(self, asset_ids: set[str]) -> dict[str, str]:
        if not asset_ids:
            return {}
        resolved: dict[str, str] = {}
        for asset_id in asset_ids:
            data_url = self.get_asset_data_url(asset_id)
            if data_url:
                resolved[asset_id] = data_url
        return resolved

    def update_asset(self, asset_id: str, payload: AssetUpdateRequest) -> AssetRead:
        record = self.db.get(AssetRecord, asset_id)
        if record is None:
            raise AssetNotFoundError(f"Asset '{asset_id}' not found.")

        if payload.category is not None:
            validated_cat = self._validate_category(payload.category)
            if validated_cat in IMAGE_ONLY_CATEGORIES and record.mime_type not in IMAGE_MIME_TYPES:
                raise AssetValidationError(
                    f"Cannot recategorize a '{record.mime_type}' file into image category '{validated_cat}'."
                )
            record.category = validated_cat

        if payload.name is not None:
            trimmed = payload.name.strip()
            if not trimmed:
                raise AssetValidationError("Asset name cannot be empty.")
            record.name = trimmed

        if payload.description is not None:
            record.description = payload.description.strip()

        self.db.commit()
        self.db.refresh(record)
        refs = self._collect_all_references().get(asset_id, [])
        publish_change_event("asset", "updated", asset_id)
        return self._to_read(record, refs)

    def _detach_asset_references(self, asset_id: str) -> None:
        resumes = self.db.scalars(select(ResumeDocumentRecord)).all()
        for rec in resumes:
            payload = dict(rec.document_json) if isinstance(rec.document_json, dict) else {}
            changed = False
            tpl_opts = payload.get("template_options")
            if isinstance(tpl_opts, dict):
                updated_opts = dict(tpl_opts)
                if updated_opts.get("photo_asset_id") == asset_id:
                    updated_opts["photo_asset_id"] = None
                    if not updated_opts.get("photo_data_url"):
                        updated_opts["photo_enabled"] = False
                    changed = True
                if updated_opts.get("signature_asset_id") == asset_id:
                    updated_opts["signature_asset_id"] = None
                    changed = True
                if changed:
                    payload["template_options"] = updated_opts
            sections = payload.get("sections")
            if isinstance(sections, list):
                new_sections = []
                for section in sections:
                    if not isinstance(section, dict):
                        new_sections.append(section)
                        continue
                    key_name = (
                        "blocks"
                        if isinstance(section.get("blocks"), list)
                        else ("elements" if isinstance(section.get("elements"), list) else "")
                    )
                    if not key_name:
                        new_sections.append(section)
                        continue
                    blocks = section.get(key_name)
                    section_changed = False
                    new_blocks = []
                    for blk in blocks:
                        if isinstance(blk, dict) and isinstance(blk.get("asset_ref"), dict):
                            if blk["asset_ref"].get("asset_id") == asset_id:
                                blk_copy = dict(blk)
                                blk_copy["asset_ref"] = None
                                new_blocks.append(blk_copy)
                                section_changed = True
                                changed = True
                                continue
                        new_blocks.append(blk)
                    if section_changed:
                        sec_copy = dict(section)
                        sec_copy[key_name] = new_blocks
                        new_sections.append(sec_copy)
                    else:
                        new_sections.append(section)
                if changed:
                    payload["sections"] = new_sections
            if changed:
                rec.document_json = payload
                flag_modified(rec, "document_json")

        templates = self.db.scalars(select(TemplateConfigRecord)).all()
        for tpl in templates:
            cfg = dict(tpl.config_json) if isinstance(tpl.config_json, dict) else {}
            layout = cfg.get("layout")
            if isinstance(layout, dict):
                layout_copy = dict(layout)
                tpl_changed = False
                if layout_copy.get("photo_asset_id") == asset_id:
                    layout_copy["photo_asset_id"] = None
                    if not layout_copy.get("photo_data_url"):
                        layout_copy["photo_enabled"] = False
                    tpl_changed = True
                if layout_copy.get("signature_asset_id") == asset_id:
                    layout_copy["signature_asset_id"] = None
                    tpl_changed = True
                if tpl_changed:
                    cfg["layout"] = layout_copy
                    tpl.config_json = cfg
                    flag_modified(tpl, "config_json")

        cover_letters = self.db.scalars(select(CoverLetterRecord)).all()
        for cl in cover_letters:
            if cl.signature_asset_id == asset_id:
                cl.signature_asset_id = None

    def delete_asset(self, asset_id: str, *, force: bool = False) -> DeleteResponse:
        record = self.db.get(AssetRecord, asset_id)
        if record is None:
            raise AssetNotFoundError(f"Asset '{asset_id}' not found.")

        refs = self._collect_all_references().get(asset_id, [])
        if refs and not force:
            raise AssetInUseError(asset_id, refs)

        if refs and force:
            self._detach_asset_references(asset_id)

        disk_path = self._resolve_safe_path(record.storage_path)
        self.db.delete(record)
        self.db.commit()

        if disk_path.is_file():
            disk_path.unlink(missing_ok=True)

        publish_change_event("asset", "deleted", asset_id)
        return DeleteResponse(deleted=True, id=asset_id)
