"""Canonical Workspace content hashing with bounded byte windows."""

from __future__ import annotations

import base64
import binascii
import hashlib
import json

ATTACHMENT_MAX_BYTES = 100 * 1_024 * 1_024


class ProviderContentTooLarge(ValueError):
    pass


class OriginalTooLarge(ProviderContentTooLarge):
    """The selected decoded original exceeds its admitted byte bound."""


def bounded_utf8[T: str | None](value: T, maximum: int, name: str) -> T:
    if value is not None and len(value.encode()) > maximum:
        raise ProviderContentTooLarge(f"{name} exceeds its UTF-8 byte bound")
    return value


def decode_gmail_body(
    data: str, *, maximum: int | None = ATTACHMENT_MAX_BYTES
) -> bytes:
    if maximum is not None and len(data) > (maximum + 2) // 3 * 4:
        raise OriginalTooLarge
    try:
        decoded = base64.b64decode(
            (data + "=" * (-len(data) % 4)).encode("ascii"),
            altchars=b"-_",
            validate=True,
        )
    except (UnicodeEncodeError, binascii.Error, ValueError) as exc:
        raise ValueError("Gmail MIME data is malformed") from exc
    if maximum is not None and len(decoded) > maximum:
        raise OriginalTooLarge
    return decoded


def projection_window(
    value: object, *, text: bool, offset: int, maximum: int
) -> tuple[bytes, int, str]:
    """Hash the complete UTF-8 value. Keep only the requested bytes and lookahead."""
    if text:
        if not isinstance(value, str):
            raise ValueError("text projection is not text")
        fragments = (value,)
    else:
        fragments = json.JSONEncoder(
            ensure_ascii=False, allow_nan=False, sort_keys=True, separators=(",", ":")
        ).iterencode(value)

    digest = hashlib.sha256()
    window = bytearray()
    total = 0
    end = offset + maximum + 4
    for fragment in fragments:
        for first in range(0, len(fragment), 65_536):
            encoded = fragment[first : first + 65_536].encode("utf-8")
            following = total + len(encoded)
            if total < end and offset < following:
                window.extend(encoded[max(0, offset - total) : end - total])
            digest.update(encoded)
            total = following
    if total > 2**53 - 1:
        raise ValueError("projection exceeds byte-offset range")
    return bytes(window), total, digest.hexdigest()
