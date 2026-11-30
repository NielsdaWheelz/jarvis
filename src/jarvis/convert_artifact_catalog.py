"""Initialize or check the current publication catalog.

Historical v2 activators recognize a compatible source release by this module path.
"""

from __future__ import annotations

import argparse
import fcntl
import json
from pathlib import Path

from jarvis.home_pages import (
    DEFAULT_EXPORT,
    CatalogFile,
    publication_lock,
    read_catalog,
    read_export,
    replace_publication,
)

_EMPTY = CatalogFile(format=2, home=None, works={}).model_dump_json().encode()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=DEFAULT_EXPORT)
    parser.add_argument(
        "command", choices=("init", "check", "check-empty", "check-created")
    )
    args = parser.parse_args()
    root: Path = args.root
    try:
        lock = fcntl.LOCK_EX if args.command == "init" else fcntl.LOCK_SH
        with publication_lock(root, lock):
            if args.command == "init":
                if any(root.iterdir()):
                    raise ValueError(
                        "catalog initialization requires an empty directory"
                    )
                replace_publication(root / "catalog.json", _EMPTY)
                return

            if (
                args.command == "check-created"
                and (root / "catalog.json").read_bytes() != _EMPTY
            ):
                raise ValueError("reopened catalog differs from the empty catalog")
            catalog = read_catalog(root)
            if args.command != "check" and (
                catalog.works or any(p.name != "catalog.json" for p in root.iterdir())
            ):
                raise ValueError("bootstrap requires an empty catalog and directory")
            members = 0
            for slug, work in catalog.works.items():
                for edition in work.editions:
                    read_export(root / f"{slug}.{edition.rev}.html").decode("utf-8")
                    members += 1
    except (OSError, ValueError, RecursionError) as error:
        parser.exit(1, f"artifact catalog: {error}\n")
    print(
        json.dumps(
            {"status": "verified", "works": len(catalog.works), "members": members}
        )
    )


if __name__ == "__main__":
    main()
