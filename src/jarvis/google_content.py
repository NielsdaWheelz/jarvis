"""Canonical Workspace content hashing with bounded byte windows."""

from __future__ import annotations

import hashlib
import json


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
