"""Qualify originals and publish native files for a single Gmail draft action."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import logging
import mimetypes
import os
import re
import shutil
import stat
import sys
import tempfile
import time
import unicodedata
from collections.abc import Awaitable, Callable, Collection, Iterator
from contextlib import ExitStack, contextmanager, suppress
from pathlib import Path
from typing import TYPE_CHECKING, Annotated, BinaryIO, Literal, Protocol
from uuid import UUID, uuid4

from pydantic import Field, ValidationError, field_validator

from jarvis._mail_scan import BYTES_CHANGED, SECRET_FOUND, regular_file, verified_bytes
from jarvis._mail_scan import MAIL_MAX_BYTES as MAIL_MAX_BYTES
from jarvis._model import ClosedModel
from jarvis._secrets import contains_secret
from jarvis._thread_io import finish_entered, joined_thread
from jarvis.home_refs import DriveId
from jarvis.read_tools import ATTACHMENT_MAX_BYTES
from jarvis.workspace_mcp import WorkspaceError

if TYPE_CHECKING:
    from jarvis.workspace_write_models import DriveSourceFile

NATIVE_MAIL_ROOT = Path("/var/lib/jarvis-notes/.git/jarvis-mail")
MAIL_STAGE_ROOT = Path("/var/lib/jarvis/mail-stage")
MAIL_MAX_FILES = 10
INTAKE_SECONDS = 60
_MANIFEST_BYTES = 4_096
_CHUNK_BYTES = 1024 * 1024
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
_MEDIA_TYPE = re.compile(
    r"(?:application|audio|font|haptics|image|model|text|video)/"
    r"[a-z0-9][a-z0-9!#$&^_.+-]{0,126}"
)


def _basename(name: str) -> str:
    if (
        not name
        or name in {".", ".."}
        or "/" in name
        or "\\" in name
        or any(
            unicodedata.category(character) in {"Cc", "Cf", "Cs", "Zl", "Zp"}
            for character in name
        )
        or len(name.encode("utf-8")) > 255
    ):
        raise ValueError("expected a basename of at most 255 utf-8 bytes")
    return name


def canonical_media_type(media_type: str | None) -> str:
    value = media_type.lower() if media_type else ""
    return value if _MEDIA_TYPE.fullmatch(value) else "application/octet-stream"


class MailFile(ClosedModel):
    filename: str
    media_type: str
    size_bytes: Annotated[int, Field(strict=True, ge=0)]
    sha256: Sha256

    @field_validator("filename")
    @classmethod
    def basename(cls, value: str) -> str:
        return _basename(value)

    @field_validator("media_type")
    @classmethod
    def canonical_type(cls, value: str) -> str:
        if canonical_media_type(value) != value:
            raise ValueError("expected a canonical media type")
        return value


class DriveMailFileRef(ClosedModel):
    kind: Literal["drive_file"]
    subject: DriveId
    id: DriveId
    export_type: (
        Annotated[str, Field(pattern=r"^[a-z0-9.+-]+/[a-z0-9.+-]+$", max_length=255)]
        | None
    ) = None


class NativeFileRef(ClosedModel):
    kind: Literal["native"]
    id: UUID
    manifest_sha256: Sha256


NewMailFile = Annotated[DriveMailFileRef | NativeFileRef, Field(discriminator="kind")]


class _NativeManifest(MailFile):
    id: UUID


class NativePublication(ClosedModel):
    ref: NativeFileRef
    file: MailFile


class FileUnavailable(ClosedModel):
    type: Literal["FileUnavailable"] = "FileUnavailable"
    slot: Annotated[int, Field(ge=1)]
    reason: Annotated[str, Field(min_length=1, max_length=96)]


class MailLimit(ClosedModel):
    type: Literal["MailLimit"] = "MailLimit"
    measure: Literal["files", "decoded_bytes", "mime_bytes", "multipart_bytes"]
    actual: Annotated[int, Field(ge=0)]
    maximum: Annotated[int, Field(ge=0)]


class MailFileFailure(ValueError):
    def __init__(self, detail: FileUnavailable | MailLimit):
        super().__init__(detail.type)
        self.detail = detail

    @property
    def error(self) -> dict[str, object]:
        return self.detail.model_dump(mode="json")


@contextmanager
def _directory(path: Path | str, parent: int | None = None) -> Iterator[int]:
    fd = os.open(path, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW, dir_fd=parent)
    try:
        yield fd
    finally:
        os.close(fd)


def _copy(
    source: BinaryIO, output: BinaryIO, maximum: int, deadline: float
) -> tuple[int, str]:
    size = 0
    digest = hashlib.sha256()
    while True:
        if time.monotonic() >= deadline:
            raise TimeoutError("mail file intake deadline")
        chunk = source.read(min(_CHUNK_BYTES, maximum + 1 - size))
        if not chunk:
            return size, digest.hexdigest()
        size += len(chunk)
        if size > maximum:
            return size, ""
        digest.update(chunk)
        output.write(chunk)


def _native_manifest(root: Path, ref: NativeFileRef) -> MailFile:
    with (
        _directory(root) as directory,
        _directory(str(ref.id), directory) as publication,
        regular_file(publication, "manifest.json") as source,
    ):
        data = source.read(_MANIFEST_BYTES + 1)
    if (
        len(data) > _MANIFEST_BYTES
        or hashlib.sha256(data).hexdigest() != ref.manifest_sha256
    ):
        raise ValueError("native manifest digest mismatch")
    manifest = _NativeManifest.model_validate_json(data)
    if manifest.id != ref.id:
        raise ValueError("native manifest id mismatch")
    return MailFile.model_validate(manifest.model_dump(exclude={"id"}))


@contextmanager
def native_file(root: Path, ref: NativeFileRef) -> Iterator[tuple[MailFile, BinaryIO]]:
    descriptor = _native_manifest(root, ref)
    with (
        _directory(root) as directory,
        _directory(str(ref.id), directory) as entry,
        regular_file(entry, "original") as original,
    ):
        yield descriptor, original


def publish_native(
    source: Path, name: str | None, *, root: Path = NATIVE_MAIL_ROOT
) -> NativePublication:
    source = Path(os.path.abspath(source))
    name = _basename(source.name if name is None else name)
    media_type, encoding = mimetypes.guess_type(name)
    identifier = uuid4()
    incoming = root / "incoming"
    transfer = source.is_relative_to(incoming)
    with ExitStack() as entries:
        directory = entries.enter_context(_directory(root))
        if transfer:
            if source.parent.parent != incoming:
                raise ValueError("expected an incoming request directory and file")
            incoming_fd = entries.enter_context(_directory("incoming", directory))
            source_fd = entries.enter_context(
                _directory(source.parent.name, incoming_fd)
            )
            if stat.S_IMODE(os.fstat(source_fd).st_mode) != 0o700:
                raise ValueError("incoming request directory must be private")
        else:
            source_fd = entries.enter_context(_directory(source.parent))
        stream = entries.enter_context(regular_file(source_fd, source.name))
        temporary = Path(tempfile.mkdtemp(prefix=".prepare-", dir=root))
        try:
            group = os.fstat(directory).st_gid
            with _directory(temporary) as publication:
                os.fchown(publication, -1, group)
                with (temporary / "original").open("xb") as output:
                    size, digest = _copy(
                        stream,
                        output,
                        ATTACHMENT_MAX_BYTES,
                        time.monotonic() + INTAKE_SECONDS,
                    )
                    if size > ATTACHMENT_MAX_BYTES:
                        raise ValueError("file exceeds 100 mib")
                    os.fchown(output.fileno(), -1, group)
                    os.fchmod(output.fileno(), 0o640)
                    output.flush()
                    os.fsync(output.fileno())
                manifest = _NativeManifest(
                    id=identifier,
                    filename=name,
                    media_type=canonical_media_type(None if encoding else media_type),
                    size_bytes=size,
                    sha256=digest,
                )
                encoded = manifest.model_dump_json().encode()
                with (temporary / "manifest.json").open("xb") as output:
                    os.fchown(output.fileno(), -1, group)
                    os.fchmod(output.fileno(), 0o640)
                    output.write(encoded)
                    output.flush()
                    os.fsync(output.fileno())
                os.fchmod(publication, 0o750)
                os.fsync(publication)
            os.rename(
                temporary.name,
                str(identifier),
                src_dir_fd=directory,
                dst_dir_fd=directory,
            )
            os.fsync(directory)
            if transfer:
                os.unlink(source.name, dir_fd=source_fd)
                os.fsync(source_fd)
        finally:
            if temporary.exists():
                shutil.rmtree(temporary)
    return NativePublication(
        ref=NativeFileRef(
            kind="native",
            id=identifier,
            manifest_sha256=hashlib.sha256(encoded).hexdigest(),
        ),
        file=MailFile.model_validate(manifest.model_dump(exclude={"id"})),
    )


class DriveMailReader(Protocol):
    async def drive_file(
        self,
        subject: str,
        id: str,
        export_type: str | None,
        *,
        destination: Path,
        maximum: int,
        invocation_id: str,
        before_send: Callable[[], Awaitable[None]],
    ) -> DriveSourceFile: ...


class MailFiles:
    def __init__(
        self,
        google: DriveMailReader | None,
        host_secrets: tuple[str, ...],
        *,
        native_root: Path = NATIVE_MAIL_ROOT,
        stage_root: Path = MAIL_STAGE_ROOT,
    ) -> None:
        self._google = google
        self._secrets = host_secrets
        self._native = native_root
        self._stage = stage_root

    async def stage(
        self,
        action_id: UUID,
        sources: tuple[NewMailFile, ...],
        *,
        invocation_id: str,
        before_send: Callable[[], Awaitable[None]],
    ) -> tuple[MailFile, ...]:
        if len(sources) > MAIL_MAX_FILES:
            raise MailFileFailure(
                MailLimit(measure="files", actual=len(sources), maximum=MAIL_MAX_FILES)
            )
        if not sources:
            return ()
        deadline = time.monotonic() + INTAKE_SECONDS
        files: list[MailFile] = []
        slot, total = 1, 0
        try:
            async with asyncio.timeout(INTAKE_SECONDS):
                with _directory(self._stage) as root:
                    os.mkdir(str(action_id), mode=0o700, dir_fd=root)
                    try:
                        with _directory(str(action_id), root) as staged:
                            for slot, source in enumerate(sources, 1):
                                with ExitStack() as opened:
                                    body: BinaryIO | None = None
                                    if isinstance(source, DriveMailFileRef):
                                        if self._google is None:
                                            raise MailFileFailure(
                                                FileUnavailable(
                                                    slot=slot,
                                                    reason="drive_disconnected",
                                                )
                                            )
                                        downloaded = await self._google.drive_file(
                                            source.subject,
                                            source.id,
                                            source.export_type,
                                            destination=self._stage
                                            / str(action_id)
                                            / str(slot),
                                            maximum=MAIL_MAX_BYTES - total,
                                            invocation_id=invocation_id,
                                            before_send=before_send,
                                        )
                                        descriptor = MailFile(
                                            filename=downloaded.name,
                                            media_type=canonical_media_type(
                                                downloaded.media_type
                                            ),
                                            size_bytes=downloaded.size,
                                            sha256=downloaded.sha256,
                                        )
                                    else:
                                        descriptor, body = opened.enter_context(
                                            native_file(self._native, source)
                                        )
                                    if contains_secret(
                                        descriptor.filename, self._secrets
                                    ):
                                        raise MailFileFailure(
                                            FileUnavailable(slot=slot, reason="secret")
                                        )
                                    total += descriptor.size_bytes
                                    if total > MAIL_MAX_BYTES:
                                        raise MailFileFailure(
                                            MailLimit(
                                                measure="decoded_bytes",
                                                actual=total,
                                                maximum=MAIL_MAX_BYTES,
                                            )
                                        )
                                    if body is None:
                                        with regular_file(
                                            staged, str(slot)
                                        ) as downloaded_file:
                                            await joined_thread(
                                                os.fsync, downloaded_file.fileno()
                                            )
                                    else:
                                        await joined_thread(
                                            self._copy_slot,
                                            staged,
                                            slot,
                                            descriptor,
                                            body,
                                            deadline,
                                        )
                                files.append(descriptor)
                            os.fsync(staged)
                        os.fsync(root)
                        await self._inspect(action_id, files, deadline)
                    except BaseException:
                        await self.discard(action_id)
                        raise
        except MailFileFailure as exc:
            if isinstance(exc.detail, FileUnavailable):
                logging.getLogger(__name__).info(
                    "mail file unavailable: slot=%d reason=%s",
                    exc.detail.slot,
                    exc.detail.reason,
                )
            raise
        except WorkspaceError as exc:
            raise MailFileFailure(
                FileUnavailable(slot=slot, reason="drive_" + exc.kind)
            ) from exc
        except ValidationError as exc:
            raise MailFileFailure(
                FileUnavailable(slot=slot, reason="invalid_file")
            ) from exc
        except ValueError as exc:
            raise MailFileFailure(
                FileUnavailable(slot=slot, reason="digest_mismatch")
            ) from exc
        except (OSError, TimeoutError) as exc:
            raise MailFileFailure(
                FileUnavailable(slot=slot, reason="local_io")
            ) from exc
        return tuple(files)

    @staticmethod
    def _copy_slot(
        directory: int,
        slot: int,
        descriptor: MailFile,
        source: BinaryIO,
        deadline: float,
    ) -> None:
        fd = os.open(
            str(slot),
            os.O_CREAT | os.O_EXCL | os.O_WRONLY,
            0o600,
            dir_fd=directory,
        )
        with os.fdopen(fd, "wb") as output:
            size, digest = _copy(source, output, descriptor.size_bytes, deadline)
            if (size, digest) != (descriptor.size_bytes, descriptor.sha256):
                raise MailFileFailure(
                    FileUnavailable(slot=slot, reason="digest_mismatch")
                )
            output.flush()
            os.fsync(fd)

    async def _inspect(
        self, action_id: UUID, files: list[MailFile], deadline: float
    ) -> None:
        # The blocking matcher runs in one disposable process. Only a verified
        # slot advances the loop, so a timeout still identifies its original file.
        slot = 1
        try:
            async with asyncio.timeout(max(0.0, deadline - time.monotonic())):
                with (
                    _directory(self._stage) as root,
                    _directory(str(action_id), root) as staged,
                ):
                    worker = await asyncio.create_subprocess_exec(
                        sys.executable,
                        "-I",
                        "-m",
                        "jarvis._mail_scan",
                        str(staged),
                        env={},
                        stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.DEVNULL,
                        pass_fds=(staged,),
                    )
                    try:
                        assert worker.stdin is not None and worker.stdout is not None
                        worker.stdin.write(json.dumps(self._secrets).encode() + b"\n")
                        for slot, file in enumerate(files, 1):
                            worker.stdin.write(
                                f"{file.size_bytes} {file.sha256}\n".encode()
                            )
                            await worker.stdin.drain()
                            if await worker.stdout.read(1) != b"+":
                                verdict = await worker.wait()
                                if verdict == SECRET_FOUND:
                                    raise MailFileFailure(
                                        FileUnavailable(slot=slot, reason="secret")
                                    )
                                if verdict == BYTES_CHANGED:
                                    raise MailFileFailure(
                                        FileUnavailable(
                                            slot=slot, reason="digest_mismatch"
                                        )
                                    )
                                raise OSError("mail file scan failed")
                            if time.monotonic() >= deadline:
                                raise OSError("mail file scan timed out")
                        worker.stdin.close()
                        if await worker.wait() != 0:
                            raise OSError("mail file scan failed")
                    finally:
                        if worker.returncode is None:
                            with suppress(ProcessLookupError):
                                worker.kill()
                            await finish_entered(asyncio.create_task(worker.wait()))
        except OSError as exc:
            raise MailFileFailure(
                FileUnavailable(slot=slot, reason="local_io")
            ) from exc

    async def read(self, action_id: UUID, slot: int, expected: MailFile) -> bytes:
        if not 1 <= slot <= MAIL_MAX_FILES or expected.size_bytes > MAIL_MAX_BYTES:
            raise ValueError("invalid staged file contract")
        return await joined_thread(self._read, action_id, slot, expected)

    def _read(self, action_id: UUID, slot: int, expected: MailFile) -> bytes:
        try:
            with (
                _directory(self._stage) as directory,
                _directory(str(action_id), directory) as action,
                regular_file(action, str(slot)) as stream,
            ):
                data = verified_bytes(stream, expected.size_bytes, expected.sha256)
        except OSError as exc:
            raise MailFileFailure(
                FileUnavailable(slot=slot, reason="local_io")
            ) from exc
        if data is None:
            raise MailFileFailure(FileUnavailable(slot=slot, reason="digest_mismatch"))
        return data

    def _discard(self, action_id: UUID) -> None:
        with _directory(self._stage) as directory:
            try:
                shutil.rmtree(str(action_id), dir_fd=directory)
            except FileNotFoundError:
                return
            os.fsync(directory)

    async def discard(self, action_id: UUID) -> None:
        await joined_thread(self._discard, action_id)

    async def sweep(self, needed: Collection[UUID]) -> None:
        def remove_orphans() -> None:
            with _directory(self._stage) as directory:
                for leaf in os.listdir(directory):
                    try:
                        identifier = UUID(leaf)
                    except ValueError:
                        continue
                    if leaf == str(identifier) and identifier not in needed:
                        self._discard(identifier)

        await joined_thread(remove_orphans)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    prepare = commands.add_parser("prepare")
    prepare.add_argument("path", type=Path)
    prepare.add_argument("--name")
    args = parser.parse_args()
    try:
        result = publish_native(args.path, args.name)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"jarvis-mail-file: {exc}\n")
    print(result.model_dump_json())


if __name__ == "__main__":
    main()
