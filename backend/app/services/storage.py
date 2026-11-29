"""Upload handling.

Uploads are untrusted input, so:

* the filename is **generated**, never the client's - a client-supplied name is
  a path traversal and an overwrite primitive;
* the content type is checked against the file's **magic bytes**, not the
  declared header, which is trivially forged;
* the size cap is enforced while streaming, so a large upload is rejected before
  it is buffered rather than after.
"""

from __future__ import annotations

import uuid
from pathlib import Path
from typing import BinaryIO, Final

from fastapi import HTTPException, UploadFile, status

from app.config import settings

#: Leading bytes that identify each format we accept.
_SIGNATURES: Final[dict[str, tuple[bytes, ...]]] = {
    "image/jpeg": (b"\xff\xd8\xff",),
    "image/png": (b"\x89PNG\r\n\x1a\n",),
    "application/pdf": (b"%PDF-",),
}
_EXTENSIONS: Final[dict[str, str]] = {
    "image/jpeg": ".jpg",
    "image/png": ".png",
    "application/pdf": ".pdf",
}

IMAGE_TYPES: Final = ("image/jpeg", "image/png")
PDF_TYPES: Final = ("application/pdf",)

_CHUNK = 1024 * 1024


def _detect(head: bytes) -> str | None:
    for media_type, signatures in _SIGNATURES.items():
        if any(head.startswith(signature) for signature in signatures):
            return media_type
    return None


def _store(
    source: BinaryIO, directory: Path, allowed: tuple[str, ...], head: bytes
) -> tuple[Path, str]:
    detected = _detect(head)
    if detected is None or detected not in allowed:
        pretty = ", ".join(_EXTENSIONS[a].lstrip(".").upper() for a in allowed)
        raise HTTPException(
            status.HTTP_415_UNSUPPORTED_MEDIA_TYPE,
            f"That file is not a {pretty}.",
        )

    directory.mkdir(parents=True, exist_ok=True)
    # Generated name: the client's filename never reaches the filesystem.
    path = directory / f"{uuid.uuid4().hex}{_EXTENSIONS[detected]}"

    written = 0
    with path.open("wb") as destination:
        destination.write(head)
        written += len(head)
        while chunk := source.read(_CHUNK):
            written += len(chunk)
            if written > settings.max_upload_bytes:
                destination.close()
                path.unlink(missing_ok=True)
                limit = settings.max_upload_bytes // (1024 * 1024)
                raise HTTPException(
                    status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                    f"That file is larger than {limit} MB.",
                )
            destination.write(chunk)

    if written == 0:
        path.unlink(missing_ok=True)
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "That file is empty.")
    return path, detected


def save_upload(
    upload: UploadFile, directory: Path, allowed: tuple[str, ...]
) -> tuple[Path, str]:
    head = upload.file.read(16)
    return _store(upload.file, directory, allowed, head)


def save_scan(upload: UploadFile) -> tuple[Path, str]:
    return save_upload(upload, settings.scans_dir, IMAGE_TYPES)


def save_report_pdf(upload: UploadFile) -> tuple[Path, str]:
    return save_upload(upload, settings.reports_dir, PDF_TYPES)


def relative(path: Path) -> str:
    """Storage-relative path for the database, never an absolute one.

    Absolute paths in rows break the moment the volume is mounted elsewhere.
    """
    try:
        return str(path.relative_to(settings.storage_dir)).replace("\\", "/")
    except ValueError:
        return path.name


def absolute(stored: str) -> Path:
    """Resolve a stored path, refusing anything that escapes the storage root."""
    candidate = (settings.storage_dir / stored).resolve()
    root = settings.storage_dir.resolve()
    if not candidate.is_relative_to(root):
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Invalid file path")
    return candidate
