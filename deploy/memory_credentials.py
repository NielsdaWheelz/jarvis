"""Publish private state under the Jarvis deployment lock."""

import asyncio
import json
import os
import pwd
import subprocess
import sys
import tempfile
from pathlib import Path

ETC = Path("/etc/jarvis")


def publish(path, data, mode=0o600, owner=0, group=0):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        try:
            out.write(data)
            out.flush()
            os.fchown(out.fileno(), owner, group)
            os.fchmod(out.fileno(), mode)
            os.fsync(out.fileno())
            os.replace(out.name, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            Path(out.name).unlink(missing_ok=True)


async def require_initialized_schema(db):
    from sqlalchemy import text

    from jarvis.db import APPLICATION_SCHEMA_REVISION
    from jarvis.messages import MessageStore

    async with db.connect() as conn:
        revision = await conn.scalar(text("SELECT version_num FROM alembic_version"))
    if revision != APPLICATION_SCHEMA_REVISION or await MessageStore(
        db
    ).current_control(os.environ["JARVIS_OWNER_SCOPE"]) not in {"pause", "resume"}:
        raise RuntimeError(
            f"need schema {APPLICATION_SCHEMA_REVISION} and initialized owner control"
        )


def bootstrap_schema(connection):
    from alembic import command
    from alembic.config import Config
    from memory_snapshot import TABLE_KEYS
    from sqlalchemy import text

    from jarvis.db import APPLICATION_SCHEMA_REVISION

    if connection.scalar(text("SELECT to_regclass('public.alembic_version')")) is None:
        config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
        config.attributes["connection"] = connection
        command.upgrade(config, APPLICATION_SCHEMA_REVISION)
        return

    revision = connection.scalar(text("SELECT version_num FROM public.alembic_version"))
    if revision != APPLICATION_SCHEMA_REVISION:
        raise RuntimeError("bootstrap requires the current release schema")
    # A retry before owner initialization can republish the staged credentials.
    # Only the schema revision, memory singleton and Jarvis lane are seeded.
    unseeded = " UNION ALL ".join(
        f"SELECT FROM {table}"
        for table in TABLE_KEYS
        if table not in {"alembic_version", "memory_state", "memory_lane"}
    )
    initial = connection.scalar(
        text("""
        SELECT EXISTS (SELECT FROM memory_state WHERE id = 1 AND leaf_count = 0
            AND view_through = 0 AND main_parts = '[]' AND compact_parts = '[]'
            AND NOT main_shrinking AND NOT compact_shrinking
            AND compaction_error IS NULL
            AND dream_through = 0 AND last_nightly_attempt_at IS NULL)
    """)
    )
    if connection.scalar(text(f"SELECT EXISTS ({unseeded})")) or not initial:
        raise RuntimeError("bootstrap requires an uninitialized database")
    lanes = connection.execute(
        text("""
        SELECT machine, account, provider, activated_at = last_inventory_at
            FROM memory_lane
    """)
    ).all()
    if lanes != [("devbox", "jarvis", "jarvis", True)]:
        raise RuntimeError("unexpected bootstrap memory lane")


async def install_staged(stage, operation):
    from jarvis.db import create_engine
    from jarvis.ownership import deployment_ownership

    engine = create_engine(os.environ["JARVIS_MIGRATION_DATABASE_URL"])
    try:
        async with deployment_ownership(engine) as db:
            bootstrap = operation == "--bootstrap"
            assistant = (stage / "jarvis.env").read_bytes()
            if bootstrap:
                async with db.begin() as conn:
                    await conn.run_sync(bootstrap_schema)
            else:
                old = {
                    key: os.environ[key].encode()
                    for key in ("JARVIS_OWNER_SCOPE", "JARVIS_OWNER_ARCHIVE_KEY")
                }
                entries = dict(
                    row.split(b"=", 1) for row in assistant.splitlines() if b"=" in row
                )
                await require_initialized_schema(db)
                if any(entries.get(k.encode()) != v for k, v in old.items()):
                    raise RuntimeError("need original owner identities")
            if bootstrap or operation == "--install-worker":
                config = json.loads((stage / "agent.json").read_bytes())
                helper = Path(__file__).with_name("install-agent-client")
                await asyncio.to_thread(
                    subprocess.run,
                    [
                        helper,
                        "--bootstrap" if bootstrap else config["change"],
                        *config["agent"],
                    ],
                    check=True,
                )
            for path, mode, group in (
                ("/var/lib/jarvis/connectors", "0700", "jarvis"),
                ("/var/cache/jarvis", "0750", "codex-clients"),
                ("/var/cache/jarvis/files", "0750", "codex-clients"),
            ):
                await asyncio.to_thread(
                    subprocess.run,
                    ["install", "-d", "-m", mode, "-o", "jarvis", "-g", group, path],
                    check=True,
                )
            account = pwd.getpwnam("jarvis")
            os.chown(ETC, 0, account.pw_gid)
            ETC.chmod(0o710)
            publish(ETC / "jarvis.env", assistant)
            publish(
                Path("/var/lib/jarvis/connectors/google-oauth-state.json"),
                (stage / "google-oauth-state.json").read_bytes(),
                0o600,
                account.pw_uid,
                account.pw_gid,
            )
    finally:
        await engine.dispose()


if __name__ == "__main__":
    try:
        if len(sys.argv) not in (2, 3) or sys.argv[2:] not in (
            [],
            ["--bootstrap"],
            ["--install-worker"],
        ):
            raise RuntimeError("invalid private state operation")
        stage, *options = sys.argv[1:]
        asyncio.run(install_staged(Path(stage), options[0] if options else ""))
    except Exception as error:
        # Database exceptions and environment contents are private.
        print(
            str(error) if type(error) is RuntimeError else type(error).__name__,
            file=sys.stderr,
        )
        sys.exit(1)
