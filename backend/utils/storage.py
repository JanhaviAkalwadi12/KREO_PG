import os
from pathlib import Path
import secrets
from typing import Tuple

import httpx

from backend.config import get_settings
from backend.utils.validators import sanitize_filename

ALLOWED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".pdf"}
ALLOWED_MIME_TYPES = {
    "image/jpeg",
    "image/png",
    "image/webp",
    "application/pdf",
}


def validate_upload_file(filename: str, content_type: str, data: bytes) -> Tuple[str, str]:
    settings = get_settings()
    if len(data) == 0:
        raise ValueError("Uploaded file is empty.")
    if len(data) > settings.max_upload_bytes:
        raise ValueError(f"File exceeds maximum size of {settings.MAX_UPLOAD_SIZE_MB} MB.")

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise ValueError("Unsupported file extension. Allowed: JPG, PNG, WEBP, PDF.")
    if content_type not in ALLOWED_MIME_TYPES:
        raise ValueError("Unsupported MIME type. Allowed: JPEG, PNG, WEBP, PDF.")

    # Verify magic bytes
    if ext in {".jpg", ".jpeg"} and not data.startswith(b"\xff\xd8\xff"):
        raise ValueError("Invalid JPEG file signature.")
    if ext == ".png" and not data.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid PNG file signature.")
    if ext == ".webp" and not (data[:4] == b"RIFF" and data[8:12] == b"WEBP"):
        raise ValueError("Invalid WEBP file signature.")
    if ext == ".pdf" and not data.startswith(b"%PDF"):
        raise ValueError("Invalid PDF file signature.")

    return safe_name, ext


def save_private_file(folder: str, filename: str, content_type: str, data: bytes) -> Tuple[str, str]:
    settings = get_settings()
    safe_name, ext = validate_upload_file(filename, content_type, data)
    key = f"{folder}/{secrets.token_hex(12)}_{safe_name}"

    backend = settings.STORAGE_BACKEND.lower()
    if backend == "supabase" and settings.SUPABASE_URL and settings.SUPABASE_SERVICE_ROLE_KEY:
        url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/{settings.SUPABASE_STORAGE_BUCKET}/{key}"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
            "Content-Type": content_type,
        }
        with httpx.Client(timeout=20.0) as client:
            resp = client.post(url, headers=headers, content=data)
            if resp.status_code not in (200, 201):
                raise RuntimeError(f"Supabase storage upload failed ({resp.status_code})")
        return "supabase", key

    # Local private directory (never served statically). On Vercel fallback to /tmp if local selected.
    base_dir = Path("/tmp/pgms_uploads" if os.getenv("VERCEL") else settings.LOCAL_UPLOAD_DIR)
    target = (base_dir / key).resolve()
    if not str(target).startswith(str(base_dir.resolve())):
        raise ValueError("Invalid storage path.")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)
    return "local", key


def read_private_file(storage_backend: str, storage_key: str) -> bytes:
    settings = get_settings()
    if storage_backend == "supabase":
        url = f"{settings.SUPABASE_URL.rstrip('/')}/storage/v1/object/authenticated/{settings.SUPABASE_STORAGE_BUCKET}/{storage_key}"
        headers = {
            "Authorization": f"Bearer {settings.SUPABASE_SERVICE_ROLE_KEY}",
            "apikey": settings.SUPABASE_SERVICE_ROLE_KEY,
        }
        with httpx.Client(timeout=20.0) as client:
            resp = client.get(url, headers=headers)
            if resp.status_code != 200:
                raise FileNotFoundError("Document could not be retrieved from Supabase storage.")
            return resp.content

    base_dir = Path("/tmp/pgms_uploads" if os.getenv("VERCEL") else settings.LOCAL_UPLOAD_DIR)
    target = (base_dir / storage_key).resolve()
    if not str(target).startswith(str(base_dir.resolve())) or not target.exists():
        raise FileNotFoundError("Document not found on storage.")
    return target.read_bytes()
