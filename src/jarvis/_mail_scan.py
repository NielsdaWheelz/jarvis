"""Verify one staged mail file and inspect its original bytes in an isolated worker."""

from __future__ import annotations

import hashlib
import json
import os
import sys
from typing import BinaryIO, cast

from pydantic_core import SchemaValidator, core_schema

from jarvis._secrets import SECRET_MARKER

MAIL_MAX_BYTES = 25_000_000
SECRET_FOUND = 10
BYTES_CHANGED = 11


def verified_bytes(stream: BinaryIO, size: int, digest: str) -> bytes | None:
    if not 0 <= size <= MAIL_MAX_BYTES:
        return None
    data = stream.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        return None
    return data


def _scan(fd: int, size: int, digest: str) -> int:
    with os.fdopen(fd, "rb") as stream:
        stream.seek(0)
        data = verified_bytes(stream, size, digest)
    if data is None:
        return BYTES_CHANGED
    secrets = cast(list[str], json.load(sys.stdin))
    if any(secret and secret.encode() in data for secret in secrets):
        return SECRET_FOUND
    matcher = SchemaValidator(
        core_schema.str_schema(
            pattern="(?i)" + SECRET_MARKER, regex_engine="rust-regex"
        )
    )
    return (
        SECRET_FOUND
        if matcher.isinstance_python(data.decode("utf-8", "replace"))
        else 0
    )


if __name__ == "__main__":
    raise SystemExit(_scan(int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]))
