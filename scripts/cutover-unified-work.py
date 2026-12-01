"""Replace stopped, imported Jarvis todo storage with reminder-only storage.

Run against JARVIS_MIGRATION_DATABASE_URL. The manifest comes from exact Nexus
import readback against the frozen Jarvis backup. Keep ingress and workers held
until both stores and the signed-in owner round trip pass qualification.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
from zoneinfo import ZoneInfo

from alembic import command
from alembic.config import Config
from sqlalchemy import Connection, create_engine, text

from jarvis.database_config import normalize_database_url
from jarvis.ownership import DEPLOYMENT_LOCK_KEY, MEMORY_LOCK_KEY
from jarvis.work_cutover import Manifest, bind_migration, verify_cutover

_ROOT = Path(__file__).resolve().parents[1]


def _apply(db: Connection, manifest: Manifest, *, verify_only: bool) -> None:
    for key in (DEPLOYMENT_LOCK_KEY, MEMORY_LOCK_KEY):
        if not db.scalar(text("SELECT pg_try_advisory_xact_lock(:key)"), {"key": key}):
            raise ValueError(
                "stop the Jarvis runtime and memory writers before cutover"
            )
    if not verify_only:
        if db.scalar(text("SELECT version_num FROM alembic_version")) != "0039":
            raise ValueError("cutover requires the stopped legacy schema at 0039")
        config = Config(str(_ROOT / "alembic.ini"))
        config.set_main_option("script_location", str(_ROOT / "migrations"))
        bind_migration(config, db, manifest)
        command.upgrade(config, "0040")
    if db.scalar(text("SELECT version_num FROM alembic_version")) != "0040":
        raise ValueError("the Jarvis work migration did not reach 0040")
    verify_cutover(db, manifest)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    args = parser.parse_args()
    manifest = Manifest.model_validate_json(args.manifest.read_bytes())
    if manifest.jarvis_scope != os.environ["JARVIS_OWNER_SCOPE"]:
        raise ValueError("manifest addresses another Jarvis owner")
    if ZoneInfo(manifest.jarvis_zone).key != os.environ["JARVIS_OWNER_TIMEZONE"]:
        raise ValueError("manifest does not use the Jarvis owner's existing zone")
    engine = create_engine(
        normalize_database_url(os.environ["JARVIS_MIGRATION_DATABASE_URL"]),
        hide_parameters=True,
    )
    try:
        with engine.begin() as db:
            _apply(db, manifest, verify_only=args.verify_only)
        print(json.dumps(manifest.model_dump(mode="json"), sort_keys=True))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
