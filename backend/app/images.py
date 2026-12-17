"""Checks for images sent to the API as data URLs."""

from __future__ import annotations

import base64
import binascii
import re

MAX_IMAGE_CHARS = 4_000_000  # about 3 MB of image; the website shrinks photos before sending
_PREFIX = re.compile(r"^data:image/(png|jpeg|jpg|webp);base64,")
_MAGIC = {"png": b"\x89PNG", "jpeg": b"\xff\xd8\xff", "jpg": b"\xff\xd8\xff", "webp": b"RIFF"}


def valid_image(data_url: str) -> bool:
    """True for a PNG, JPEG or WEBP data URL under the size limit whose bytes really are that type."""
    m = _PREFIX.match(data_url or "")
    if not m or len(data_url) > MAX_IMAGE_CHARS:
        return False
    try:
        head = base64.b64decode(data_url[m.end():m.end() + 64], validate=True)
        base64.b64decode(data_url[m.end():], validate=True)
    except (binascii.Error, ValueError):
        return False
    return head.startswith(_MAGIC[m.group(1)])
