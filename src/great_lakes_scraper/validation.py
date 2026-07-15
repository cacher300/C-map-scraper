from __future__ import annotations

import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError


@dataclass(frozen=True, slots=True)
class ValidationResult:
    ok: bool
    byte_count: int = 0
    sha256: str | None = None
    error: str | None = None


def looks_like_html_or_json(data: bytes) -> bool:
    prefix = data[:256].lstrip().lower()
    return prefix.startswith((b"<!doctype", b"<html", b"{", b"["))


def validate_jpeg_bytes(data: bytes) -> ValidationResult:
    if not data:
        return ValidationResult(False, 0, None, "empty body")
    if looks_like_html_or_json(data):
        return ValidationResult(False, len(data), None, "html/json response")
    if not data.startswith(b"\xff\xd8"):
        try:
            with Image.open(BytesIO(data)) as img:
                img.verify()
        except (UnidentifiedImageError, OSError) as exc:
            return ValidationResult(False, len(data), None, f"not a valid image: {exc}")
    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
    except (UnidentifiedImageError, OSError) as exc:
        return ValidationResult(False, len(data), None, f"jpeg verification failed: {exc}")
    return ValidationResult(True, len(data), hashlib.sha256(data).hexdigest(), None)


def validate_jpeg_file(path: Path) -> ValidationResult:
    if not path.exists():
        return ValidationResult(False, 0, None, "missing file")
    data = path.read_bytes()
    return validate_jpeg_bytes(data)
