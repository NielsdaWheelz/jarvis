"""Verify one staged mail file and inspect its original bytes in an isolated worker."""

from __future__ import annotations

import hashlib
import json
import os
import stat
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from typing import BinaryIO, cast

from pydantic_core import SchemaValidator, core_schema

from jarvis._secrets import SECRET_MARKER

MAIL_MAX_BYTES = 25_000_000
SECRET_FOUND = 10
BYTES_CHANGED = 11


@contextmanager
def regular_file(directory: int, leaf: str) -> Iterator[BinaryIO]:
    fd = os.open(
        leaf,
        os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK,
        dir_fd=directory,
    )
    with os.fdopen(fd, "rb") as stream:
        metadata = os.fstat(fd)
        if not stat.S_ISREG(metadata.st_mode) or metadata.st_nlink != 1:
            raise OSError("expected one regular file")
        yield stream


def verified_bytes(stream: BinaryIO, size: int, digest: str) -> bytes | None:
    if not 0 <= size <= MAIL_MAX_BYTES:
        return None
    data = stream.read(size + 1)
    if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
        return None
    return data


def _scan(directory: int) -> int:
    secrets = cast(list[str], json.loads(sys.stdin.readline()))
    matcher = SchemaValidator(
        core_schema.str_schema(
            pattern="(?i)" + SECRET_MARKER, regex_engine="rust-regex"
        )
    )
    for slot, descriptor in enumerate(sys.stdin, 1):
        size, digest = descriptor.split()
        with regular_file(directory, str(slot)) as stream:
            data = verified_bytes(stream, int(size), digest)
        if data is None:
            return BYTES_CHANGED
        if any(
            secret and secret.encode() in data for secret in secrets
        ) or matcher.isinstance_python(data.decode("utf-8", "replace")):
            return SECRET_FOUND
        sys.stdout.buffer.write(b"+")
        sys.stdout.buffer.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(_scan(int(sys.argv[1])))
