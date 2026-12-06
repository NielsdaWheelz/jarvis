from __future__ import annotations

import json
import os
import stat
import tempfile
from collections.abc import Callable, Iterator, Mapping
from contextlib import contextmanager
from pathlib import Path
from typing import BinaryIO, cast


def read_private_json(path: Path) -> Mapping[str, object] | None:
    if not path.exists():
        return None
    if not path.is_file() or stat.S_IMODE(path.stat().st_mode) != 0o600:
        raise ValueError("private runtime state must be a mode-0600 regular file")
    try:
        value: object = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as error:
        raise ValueError("private runtime state is unreadable") from error
    if not isinstance(value, dict):
        raise ValueError("private runtime state must be a JSON object")
    return cast("dict[str, object]", value)


def replace_private_json(
    path: Path, value: Mapping[str, object], *, sync: Callable[[int], object] = os.fsync
) -> None:
    with private_output(path, sync=sync) as stream:
        encoded = json.dumps(
            value, ensure_ascii=False, separators=(",", ":"), sort_keys=True
        )
        stream.write((encoded + "\n").encode())


@contextmanager
def private_output(
    path: Path, *, sync: Callable[[int], object] = os.fsync
) -> Iterator[BinaryIO]:
    """Publish complete private output after its writer exits successfully."""
    parent = path.parent
    if not path.is_absolute() or not parent.is_dir():
        raise ValueError("runtime-state path must be absolute with an existing parent")
    if stat.S_IMODE(parent.stat().st_mode) & 0o077:
        raise ValueError(
            "runtime-state directory must not be accessible by group or other"
        )

    with _atomic_output(path, 0o600, sync=sync) as stream:
        yield stream


def sync_directory(path: Path, sync: Callable[[int], object] = os.fsync) -> None:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY)
    try:
        sync(fd)
    finally:
        os.close(fd)


def replace_bytes(
    path: Path, payload: bytes, mode: int, *, sync: Callable[[int], object] = os.fsync
) -> None:
    """Publish complete bytes durably in an existing directory."""
    with _atomic_output(path, mode, sync=sync) as stream:
        stream.write(payload)


@contextmanager
def _atomic_output(
    path: Path, mode: int, *, sync: Callable[[int], object]
) -> Iterator[BinaryIO]:
    descriptor, temporary_name = tempfile.mkstemp(
        prefix=f".{path.name}.", dir=path.parent
    )
    temporary = Path(temporary_name)
    try:
        with os.fdopen(descriptor, "wb") as stream:
            os.fchmod(stream.fileno(), mode)
            yield stream
            stream.flush()
            sync(stream.fileno())
        os.replace(temporary, path)
        sync_directory(path.parent, sync)
    finally:
        temporary.unlink(missing_ok=True)
