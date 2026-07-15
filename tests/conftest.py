from __future__ import annotations

from io import BytesIO

import pytest
from PIL import Image


@pytest.fixture()
def jpeg_bytes() -> bytes:
    buf = BytesIO()
    Image.new("RGB", (1, 1), (1, 2, 3)).save(buf, format="JPEG")
    return buf.getvalue()
