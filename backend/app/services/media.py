"""Photos for news and forums.

Every upload is decoded and re-encoded. That strips EXIF, which on phone photos
includes the GPS position of wherever the person was standing.
"""

from __future__ import annotations

import io
import re
import uuid
from pathlib import Path

from fastapi import HTTPException, UploadFile, status
from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import settings

NAME = re.compile(r"^[0-9a-f]{32}\.jpg$")
MAX_SIDE = 1600


def save_bytes(data: bytes) -> str:
    try:
        with Image.open(io.BytesIO(data), formats=("JPEG", "PNG", "WEBP")) as source:
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            "Please choose a JPEG, PNG or WebP image.",
        ) from exc
    image.thumbnail((MAX_SIDE, MAX_SIDE))
    settings.media_dir.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.jpg"
    image.save(settings.media_dir / name, "JPEG", quality=84, optimize=True)
    return name


def save_upload(upload: UploadFile) -> str:
    data = upload.file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                            "That image is larger than 12 MB.")
    return save_bytes(data)


def path_for(name: str) -> Path:
    path = settings.media_dir / name
    if not NAME.match(name) or not path.is_file():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Image not found")
    return path


def check(name: str | None) -> str | None:
    """Validate an image name a client wants to attach to a post."""
    if name:
        path_for(name)
    return name or None


def url(name: str | None) -> str | None:
    return f"/media/{name}" if name else None
