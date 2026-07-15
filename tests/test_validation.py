from __future__ import annotations

from great_lakes_scraper.validation import validate_jpeg_bytes


def test_valid_jpeg(jpeg_bytes: bytes) -> None:
    result = validate_jpeg_bytes(jpeg_bytes)
    assert result.ok
    assert result.sha256
    assert result.byte_count == len(jpeg_bytes)


def test_empty_html_and_corrupt_rejected() -> None:
    assert not validate_jpeg_bytes(b"").ok
    assert not validate_jpeg_bytes(b"<html>nope</html>").ok
    assert not validate_jpeg_bytes(b"\xff\xd8bad").ok
