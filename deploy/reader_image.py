"""Load an offline reader and verify the bytes used by the local Docker engine."""

import hashlib
import json
import os
import subprocess
import tarfile
import time
from uuid import uuid4


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def archive_blob(bundle, descriptor, *, document=False):
    algorithm, digest = descriptor["digest"].split(":", 1)
    member = bundle.getmember(f"blobs/{algorithm}/{digest}")
    require(member.size == descriptor["size"], "reader archive blob size differs")
    with bundle.extractfile(member) as source:
        require(
            hashlib.file_digest(source, algorithm).hexdigest() == digest,
            "reader archive blob digest differs",
        )
        if document:
            source.seek(0)
            return json.load(source)


def contains_reader(bundle, descriptor, selected, manifest=None):
    try:
        if manifest is None:
            manifest = archive_blob(bundle, descriptor, document=True)
        if "manifests" in manifest:
            return any(
                contains_reader(bundle, child, selected)
                for child in manifest["manifests"]
            )
        if selected is not None and descriptor["digest"] != selected:
            return False
        config = archive_blob(bundle, manifest["config"], document=True)
        if not isinstance(config, dict) or config.get("os") != "linux":
            return False
        for layer in manifest["layers"]:
            archive_blob(bundle, layer)
        return True
    except (KeyError, TypeError, ValueError):
        # A sparse export can omit a sibling. The selected payload must be complete.
        return False


def docker(
    *args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, timeout=None, check=True
):
    return subprocess.run(
        ["docker", *args], stdout=stdout, stderr=stderr, timeout=timeout, check=check
    )


class ReaderImage:
    def __init__(self, archive, image):
        runtime = json.loads(docker("context", "inspect", stderr=None).stdout)[0][
            "Endpoints"
        ]["docker"]["Host"]
        require(
            runtime.startswith("unix://")
            and not os.environ.get("DOCKER_CONTEXT")
            and not os.environ.get("DOCKER_HOST"),
            "select a local docker engine through its native context",
        )
        with tarfile.open(archive) as bundle:
            (self.descriptor,) = json.load(bundle.extractfile("index.json"))[
                "manifests"
            ]
            require(
                self.descriptor["digest"] == image, "archive names a different reader"
            )
            self.root = archive_blob(bundle, self.descriptor, document=True)
        docker("image", "load", "--input", archive, stdout=subprocess.DEVNULL)
        self.archive = archive
        self.image = image

    def run(self, options, command=(), *, deadline=None, stderr=subprocess.DEVNULL):
        def remaining():
            if deadline is not None:
                seconds = deadline - time.monotonic()
                require(seconds > 0, "restore missed the two-hour deadline")
                return seconds

        container = f"jarvis-memory-restore-{uuid4().hex}"
        try:
            container = (
                docker(
                    "create",
                    "--rm",
                    "--pull",
                    "never",
                    "--network",
                    "none",
                    "--name",
                    container,
                    *options,
                    self.image,
                    *command,
                    stderr=stderr,
                    timeout=remaining(),
                )
                .stdout.decode()
                .strip()
            )
            info = json.loads(
                docker("container", "inspect", container, timeout=remaining()).stdout
            )[0]
            require(
                info["Image"] == self.image, "container selected another reader image"
            )
            selected = (info.get("ImageManifestDescriptor") or {}).get("digest")
            result = docker(
                "start",
                "--attach",
                container,
                stderr=stderr,
                timeout=remaining(),
                check=False,
            )
        finally:
            docker(
                "rm",
                "--force",
                "--volumes",
                container,
                stdout=subprocess.DEVNULL,
                timeout=30,
                check=False,
            )
        if result.returncode == 0:
            with tarfile.open(self.archive) as bundle:
                require(
                    contains_reader(bundle, self.descriptor, selected, self.root),
                    "reader archive lacks a complete runnable image",
                )
            remaining()
        return result
