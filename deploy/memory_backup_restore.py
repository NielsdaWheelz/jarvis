"""Operator-side staging and reporting for a network-isolated memory restore."""

import fcntl
import json
import os
import plistlib
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path

from memory_backup_storage import (
    GENERATION,
    IMAGE_ID,
    MANIFEST_LIMIT,
    Bucket,
    measure,
    settings,
)
from reader_image import ReaderImage

from jarvis._atomic_json import read_private_json, replace_private_json, sync_directory

DEADLINE_SECONDS = 7200
HELD_FILES = ("manifest.age", "database.age", "reader.tar")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def volume_info(path):
    device = (
        subprocess.check_output(["df", "-P", path], text=True)
        .splitlines()[1]
        .split(maxsplit=1)[0]
    )
    return plistlib.loads(
        subprocess.check_output(["diskutil", "info", "-plist", device])
    )


def private(path, mode):
    info = path.lstat()
    return (
        stat.S_IMODE(info.st_mode) == mode
        and info.st_uid == os.getuid()
        and not stat.S_ISLNK(info.st_mode)
    )


def decrypt(kit, source, target):
    with target.open("xb") as output:
        subprocess.run(
            ["age", "--decrypt", "--identity", kit / "identity", source],
            stdout=output,
            stderr=subprocess.DEVNULL,
            check=True,
        )


def download(config, generation, name, target, limit):
    with target.open("xb") as output:
        return config.read(f"{generation}/{name}", output, limit=limit)


def isolated_read(stage, reader, deadline):
    work = stage / "work"
    work.mkdir(mode=0o700)
    result = reader.run(
        [
            "--mount",
            f"type=bind,src={stage},dst=/input,readonly",
            "--mount",
            f"type=bind,src={work},dst=/work",
        ],
        deadline=deadline,
    )
    return json.loads(result.stdout), result.returncode


def full_sync(fd):
    fcntl.fcntl(fd, fcntl.F_FULLFSYNC)


def held_identity(directory):
    # Generation names and hashes also match a byte-for-byte owner reimport.
    if not directory.is_dir() or not private(directory, 0o700):
        return None
    if {path.name for path in directory.iterdir()} != set(HELD_FILES):
        return None
    identity = {}
    for name in (".", *HELD_FILES):
        path = directory / name
        if name != "." and (not path.is_file() or not private(path, 0o600)):
            return None
        item = path.lstat()
        identity[name] = [item.st_dev, item.st_ino, item.st_ctime_ns]
    return identity


def select_held(kit, generation, stage, image_archive, files, *, apfs):
    directory = kit / "held"
    directory.mkdir(mode=0o700, exist_ok=True)
    require(private(directory, 0o700), "held storage must be owner-private")
    sync_directory(kit)
    selected = directory / "current.json"
    receipt = read_private_json(selected)
    if receipt is not None:
        previous = receipt["generation"]
        require(re.fullmatch(GENERATION, previous), "invalid held generation")
        if generation.split("-")[0] <= previous.split("-")[0]:
            # A prior attempt may have replaced the pointer just before a failed sync.
            sync_directory(directory, full_sync)
            return previous, None
    candidate = directory / generation
    existing = candidate.exists() or candidate.is_symlink()
    if existing:
        require(
            held_identity(candidate) is not None,
            f"held/{generation} is occupied; move it aside before retrying",
        )
    with tempfile.TemporaryDirectory(dir=directory) as scratch:
        staged = candidate if existing else Path(scratch)
        for name in HELD_FILES:
            source = image_archive if name == "reader.tar" else stage / name
            target = staged / name
            if not existing:
                shutil.copyfile(source, target)
            with target.open("rb") as stream:
                os.fsync(stream.fileno())
            if name == "reader.tar":
                files[name] = measure(source)
            require(
                measure(target) == files[name],
                f"held/{generation}/{name} differs; move the conflicting copy aside"
                if existing
                else "held ciphertext or image mismatch",
            )
        sync_directory(staged)
        selection = {"generation": generation, "files": files}
        if not existing:
            os.rename(staged, candidate)
            if apfs and candidate.stat().st_dev == kit.stat().st_dev:
                selection["owned"] = held_identity(candidate)
                require(
                    selection["owned"] is not None,
                    "new held copy changed before selection",
                )
        sync_directory(directory)
        # Flush the held volume through the pointer bytes, then through its rename.
        replace_private_json(selected, selection, sync=full_sync)
    return generation, receipt


def retire_held(directory, owned):
    if not directory.exists() and not directory.is_symlink():
        return True
    if not owned or held_identity(directory) != owned:
        return False
    for name in HELD_FILES:
        (directory / name).unlink()
    directory.rmdir()
    return True


def restore(location, generation, destination, started_utc, started):
    require(sys.platform == "darwin", "run the restore from the mac")
    require(
        location in {"r2", "held"} and re.fullmatch(GENERATION, generation),
        "select an exact r2 or held generation",
    )
    kit = Path(os.environ["JARVIS_RECOVERY_KIT"]).resolve(strict=True)
    require(
        private(kit, 0o700) and private(kit / "identity", 0o600),
        "owner kit and age identity must be private",
    )
    require(kit.is_dir() and (kit / "identity").is_file(), "invalid owner kit")
    kit_volume = volume_info(kit)
    require(
        kit_volume.get("FileVault") is True
        and volume_info(destination.parent).get("FileVault") is True,
        "owner kit and restore directory must be on filevault volumes",
    )
    destination.mkdir(mode=0o700)
    report = {"generation": generation, "location": location}
    phase = "stage selected generation"
    try:
        with (kit / ".held-lock").open("a+b") as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            with tempfile.TemporaryDirectory(dir=destination) as scratch:
                stage = Path(scratch)
                ciphertext = stage
                if location == "r2":
                    config = kit / "restore.json"
                    require(
                        private(config, 0o600), "R2 restore settings must be private"
                    )
                    bucket = Bucket(settings(config.read_bytes(), set()))
                    manifest_file = download(
                        bucket,
                        generation,
                        "manifest.age",
                        stage / "manifest.age",
                        MANIFEST_LIMIT,
                    )
                else:
                    held = kit / "held"
                    receipt = read_private_json(held / "current.json")
                    require(
                        receipt and receipt["generation"] == generation,
                        "requested generation is not the held copy",
                    )
                    ciphertext = held / generation
                    for file in HELD_FILES:
                        require(
                            measure(ciphertext / file) == receipt["files"][file],
                            f"held {file} differs from its verified copy",
                        )
                    observed = receipt["files"]["database.age"]
                    archive = ciphertext / "reader.tar"

                phase = "decrypt and validate manifest"
                manifest_path = stage / "manifest.json"
                decrypt(kit, ciphertext / "manifest.age", manifest_path)
                manifest = json.loads(manifest_path.read_bytes())
                image = manifest["reader_image"]
                cut = datetime.fromisoformat(manifest["cut_utc"])
                require(
                    manifest["version"] == 1
                    and manifest["generation"] == generation
                    and cut.utcoffset() == timedelta(0)
                    and generation.startswith(cut.strftime("%Y%m%dT%H%M%S%fZ") + "-")
                    and re.fullmatch(IMAGE_ID, image),
                    "manifest version, generation, cut or reader identity differs",
                )
                expected = manifest["ciphertext"]
                require(
                    isinstance(expected["bytes"], int)
                    and expected["bytes"] > 0
                    and re.fullmatch(r"[0-9a-f]{64}", expected["sha256"]),
                    "invalid ciphertext inventory",
                )
                age = (started_utc - cut).total_seconds()
                require(age >= 0, "selected backup cut is in the future")
                report.update(
                    cut_utc=manifest["cut_utc"],
                    cut_age_seconds=round(age),
                    within_24_hours=age <= 86400,
                )
                phase = "fetch and verify dump ciphertext"
                if location == "r2":
                    observed = download(
                        bucket,
                        generation,
                        "database.age",
                        stage / "database.age",
                        expected["bytes"],
                    )
                    archive = kit / "readers" / f"{image.removeprefix('sha256:')}.tar"
                require(
                    observed == expected, "dump ciphertext differs from the manifest"
                )
                phase = "decrypt dump and load pinned reader"
                decrypt(kit, ciphertext / "database.age", stage / "database.dump")
                reader = ReaderImage(archive, image)
                phase = "restore and verify isolated memory reads"
                remaining = DEADLINE_SECONDS - (time.monotonic() - started)
                require(
                    remaining > 0, "restore missed the two-hour deadline before reading"
                )
                reader_report, exit_code = isolated_read(
                    stage, reader, started + DEADLINE_SECONDS
                )
                elapsed = time.monotonic() - started
                report.update(reader=reader_report, seconds_to_read=round(elapsed, 3))
                require(
                    exit_code == 0, "isolated database or witness comparison failed"
                )
                require(
                    elapsed <= DEADLINE_SECONDS,
                    "verified reads missed the two-hour deadline",
                )
                if location == "r2":
                    phase = "verify and select held recovery copy"
                    apfs = kit_volume.get("FilesystemType") == "apfs"
                    report["held_generation"], previous = select_held(
                        kit,
                        generation,
                        stage,
                        archive,
                        {"manifest.age": manifest_file, "database.age": observed},
                        apfs=apfs,
                    )
                    if previous:
                        phase = "retire previous held recovery copy"
                        path = Path("held") / previous["generation"]
                        report["preserved_held_path"] = str(path)
                        if retire_held(
                            kit / path, previous.get("owned") if apfs else None
                        ):
                            del report["preserved_held_path"]
        report["result"] = "verified"
    except Exception as error:
        report.update(
            result="failed",
            failed_phase=phase,
            error=str(error) if type(error) is ValueError else type(error).__name__,
            elapsed_seconds=round(time.monotonic() - started, 3),
        )
    replace_private_json(destination / "restore-report.json", report)
    print(f"{report['result']}. private report: {destination / 'restore-report.json'}")
    return 0 if report["result"] == "verified" else 1


if __name__ == "__main__":
    started = time.monotonic()
    started_utc = datetime.now(UTC)
    os.umask(0o077)
    try:
        if len(sys.argv) != 3 or "/" not in sys.argv[1]:
            raise ValueError(
                "usage: deploy/memory-restore {r2|held}/GENERATION NEW_PRIVATE_DIR"
            )
        location, generation = sys.argv[1].split("/", 1)
        sys.exit(
            restore(
                location, generation, Path(sys.argv[2]).absolute(), started_utc, started
            )
        )
    except (KeyError, ValueError, OSError, subprocess.SubprocessError) as error:
        print(
            str(error) if type(error) is ValueError else type(error).__name__,
            file=sys.stderr,
        )
        sys.exit(1)
