import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile

UPLOAD_DIR = Path(__file__).resolve().parents[2] / "uploads"
MAX_PHOTO_SIZE = 5 * 1024 * 1024
PHOTO_CONTENT_TYPES = {
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".png": "image/png",
    ".webp": "image/webp",
}


def _has_valid_photo_signature(header: bytes, content_type: str) -> bool:
    if content_type == "image/jpeg":
        return header.startswith(b"\xff\xd8\xff")
    if content_type == "image/png":
        return header.startswith(b"\x89PNG\r\n\x1a\n")
    if content_type == "image/webp":
        return header[:4] == b"RIFF" and header[8:12] == b"WEBP"
    return False


def delete_uploaded_file(filename: str | None) -> None:
    if not filename:
        return
    upload_dir = Path(UPLOAD_DIR).resolve()
    relative_path = Path(filename)
    if relative_path.is_absolute() or relative_path.name != filename:
        return
    path = (upload_dir / relative_path).resolve()
    if path.parent != upload_dir:
        return
    path.unlink(missing_ok=True)


def save_uploaded_photo(photo: UploadFile) -> str:
    extension = Path(photo.filename or "").suffix.lower()
    content_type = (photo.content_type or "").lower().strip()
    if extension not in PHOTO_CONTENT_TYPES:
        raise HTTPException(400, "Only JPG, PNG, and WEBP photos are allowed")
    if content_type != PHOTO_CONTENT_TYPES[extension]:
        raise HTTPException(400, "Photo extension and MIME type do not match")

    upload_dir = Path(UPLOAD_DIR)
    upload_dir.mkdir(parents=True, exist_ok=True)
    filename = f"{uuid.uuid4().hex}{extension}"
    path = upload_dir / filename
    size = 0
    header = bytearray()
    saved = False
    try:
        with path.open("wb") as output:
            while True:
                chunk = photo.file.read(64 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_PHOTO_SIZE:
                    raise HTTPException(413, "Photo must be 5 MB or smaller")
                if len(header) < 12:
                    header.extend(chunk[: 12 - len(header)])
                output.write(chunk)
        if not _has_valid_photo_signature(bytes(header), content_type):
            raise HTTPException(
                400, "Photo contents do not match the declared image type"
            )
        saved = True
        return filename
    finally:
        if not saved:
            delete_uploaded_file(filename)
