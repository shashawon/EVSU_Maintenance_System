"""Private request evidence. Files are never mounted as static content."""

from io import BytesIO
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile
from fastapi.responses import FileResponse
from PIL import Image

from app.config import UPLOAD_DIR
from app.models import Attachment

MAX_BYTES = 5 * 1024 * 1024
TYPES = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}


def validate(photo: UploadFile):
    suffix = Path(photo.filename or "").suffix.lower()
    expected = TYPES.get(suffix)
    if not expected or photo.content_type != f"image/{expected.lower()}":
        raise HTTPException(422, "Provide a JPG, JPEG, PNG or WEBP with matching MIME type")
    data = photo.file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Photo exceeds 5 MiB")
    try:
        with Image.open(BytesIO(data), formats=[expected]) as image:
            image.verify()
        with Image.open(BytesIO(data), formats=[expected]) as image:
            image.load()
    except (OSError, ValueError, SyntaxError, Image.DecompressionBombError):
        raise HTTPException(422, "Invalid or mismatched photo contents") from None
    return suffix, data


def commit_with_photo(db, request_id, kind, evidence):
    suffix, data = evidence
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = UPLOAD_DIR / (uuid4().hex + suffix)
    output = path.open("xb")
    try:
        with output:
            output.write(data)
        db.add(Attachment(request_id=request_id, attachment_type=kind, filename=path.name))
        db.commit()
    except Exception:
        path.unlink(missing_ok=True)
        raise


def download(filename):
    path = (UPLOAD_DIR / filename).resolve()
    if path.parent != UPLOAD_DIR.resolve() or path.suffix not in TYPES or not path.is_file():
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, media_type="image/" + TYPES[path.suffix].lower(),
                        headers={"Cache-Control": "private, no-store",
                                 "X-Content-Type-Options": "nosniff"})
