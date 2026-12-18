"""Exercise 0030-0044 in one rollback, or qualify a dump inside the reader image.

docker run --rm --network none -v "$PWD:/repo:ro" -w /repo \
    -e PYTHONPATH=/opt/jarvis/deploy:deploy --entrypoint /opt/jarvis/.venv/bin/python \
    READER_IMAGE \
    -c 'from tests.test_memory_migration import check_restore; check_restore()'
"""

import argparse
import asyncio
import hashlib
import json
import os
import subprocess
from pathlib import Path

from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import Connection, create_engine
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from jarvis.db import normalize_database_url


def check(conn: Connection) -> None:
    config = Config("alembic.ini", attributes={"connection": conn})
    assert ScriptDirectory.from_config(config).get_heads() == ["0044"]
    sql = conn.exec_driver_sql
    assert sql("""
        SELECT current_user = 'jarvis_migrator' AND NOT rolsuper
        FROM pg_roles WHERE rolname = current_user
    """).scalar_one()
    command.upgrade(config, "0042")
    sql("""
        INSERT INTO source_conversation
            (id, provider, native_id, machine, account, captured_from)
        VALUES (gen_random_uuid(), 'jarvis', 'owner', 'devbox', 'jarvis',
                CURRENT_TIMESTAMP)
    """)
    try:
        with conn.begin_nested():
            sql("""
                INSERT INTO source_conversation
                    (id, provider, native_id, machine, account, captured_from)
                VALUES (gen_random_uuid(), 'jarvis', 'other', 'devbox', 'jarvis',
                        CURRENT_TIMESTAMP)
            """)
            command.upgrade(config, "0043")
    except DBAPIError as error:
        assert "multiple Jarvis archive conversations" in str(error)
    else:
        raise AssertionError("ambiguous Jarvis archive was accepted")

    sql("""
        INSERT INTO message (id, role, text, source, source_conversation_id)
        SELECT gen_random_uuid(), 'owner', n::text, 'web', '1'
        FROM generate_series(1, 3) n;
        INSERT INTO native_attempt (id, conversation_id, attempt_seq, owner_epoch,
                                    request_fingerprint, request, armed_at)
        VALUES (gen_random_uuid(), '1', 1, 'owner', repeat('0', 64), '{}',
                CURRENT_TIMESTAMP);
        INSERT INTO native_invocation
            (id, attempt_id, ordinal, native_call_id, tool_id, proposal_digest,
             proposal, frozen_contract, validation)
        SELECT gen_random_uuid(), a.id, n, n::text, 'memory.view', repeat('0', 64),
               '{}', '{"effect":"Read"}', 'accepted'
        FROM native_attempt a CROSS JOIN generate_series(1, 4) n;
        INSERT INTO source_record
            (id, conversation_id, sequence, native_event_id, part, part_count,
             native_digest, role, kind, attributes, text)
        SELECT gen_random_uuid(), c.id, row_number() OVER (), e.event_id, e.part,
               2, 'digest', 'owner', 'text', '{}', 'example'
        FROM source_conversation c CROSS JOIN (
            SELECT 'message:' || id AS event_id, text::integer - 1 AS part
            FROM message WHERE text IN ('1', '2')
            UNION ALL
            SELECT 'invocation:' || id || ':call', 0
            FROM native_invocation WHERE ordinal IN (2, 3)
            UNION ALL
            SELECT 'invocation:' || id || ':reply', 0
            FROM native_invocation WHERE ordinal IN (3, 4)
        ) e;
        GRANT USAGE ON SEQUENCE memory_leaf_position_seq, memory_state_id_seq
            TO jarvis_runtime
    """)
    command.upgrade(config, "0043")
    assert sql("SELECT version_num FROM alembic_version").scalar_one() == "0043"
    assert sql(
        "SELECT memory_published FROM message ORDER BY text"
    ).scalars().all() == [True, False, False]
    assert sql("""
        SELECT memory_publish_state FROM native_invocation ORDER BY ordinal
    """).scalars().all() == ["pending", "call", "reply", "reply"]
    assert sql("""
        SELECT has_column_privilege(
            'jarvis_runtime', 'message', 'memory_published', 'UPDATE')
        AND has_column_privilege(
            'jarvis_runtime', 'native_invocation', 'memory_publish_state', 'UPDATE')
    """).scalar_one()
    assert not sql("""
        SELECT relname FROM pg_class
        WHERE relnamespace = 'public'::regnamespace
          AND relname ~ '^(memory|source)_'
          AND CASE WHEN relkind = 'S' THEN has_sequence_privilege(
              'jarvis_runtime', oid, 'SELECT, UPDATE, USAGE')
          WHEN relkind = 'r' THEN has_any_column_privilege(
              'jarvis_runtime', oid, 'SELECT, INSERT, UPDATE, REFERENCES')
              OR has_table_privilege(
                  'jarvis_runtime', oid, 'DELETE, TRUNCATE, TRIGGER')
          END
    """).all()

    command.upgrade(config, "head")
    assert sql("SELECT version_num FROM alembic_version").scalar_one() == "0044"
    assert not sql("""
        SELECT relname FROM pg_class
        WHERE relnamespace = 'public'::regnamespace
          AND relname ~ '^(memory|source)_'
    """).all()
    assert sql("""
        SELECT proname FROM pg_proc WHERE pronamespace = 'public'::regnamespace
          AND prorettype = 'trigger'::regtype AND proname ~ 'memory'
    """).scalars().all() == ["jarvis_guard_memory_eligibility"]
    assert not sql("""
        SELECT FROM pg_shdepend
        WHERE dbid = (SELECT oid FROM pg_database WHERE datname=current_database())
          AND refclassid='pg_authid'::regclass AND refobjid='jarvis_memory'::regrole
    """).all()


def check_restore() -> None:
    from memory_backup_credentials import install_login, role_psql
    from memory_backup_hba import scope_backup_hba
    from memory_credentials import ETC, bootstrap_schema
    from memory_reader import INPUT, WORK, main, postgres_command
    from memory_snapshot import (
        POSTGRES_BIN,
        RESTORE_ROLES,
        dump_command,
        pg_environment,
        snapshot,
    )

    async def dump():
        backup = create_async_engine(
            "postgresql+psycopg://jarvis_backup@127.0.0.1:5432/jarvis"
        )
        async with backup.begin() as conn:
            exported, manifest = await snapshot(conn)
            await asyncio.to_thread(
                subprocess.run,
                [*dump_command(exported), "-f", INPUT / "database.dump"],
                env=pg_environment(backup.url),
                check=True,
            )
        await backup.dispose()
        return manifest

    postgres_command(
        "initdb", "-D", "/tmp/source", "--auth-host=scram-sha-256", "--auth-local=trust"
    )
    postgres_command(
        "pg_ctl", "-D", "/tmp/source", "-w", "-l", "/tmp/source/log", "start"
    )
    try:
        postgres_command("createdb", "jarvis")
        role_psql(Path("deploy/postgres-init.sql").read_text())
        engine = create_engine("postgresql+psycopg://jarvis_migrator@/jarvis")
        with engine.connect() as conn:
            bootstrap_schema(conn)
            # Retry before owner initialization must find only the revision.
            bootstrap_schema(conn)
        with engine.begin() as conn:
            check(conn)
        engine.dispose()
        ETC.mkdir()
        scope_backup_hba(role_psql)
        install_login()
        os.environ["PGPASSFILE"] = str(ETC / "database-backup.pass")
        INPUT.mkdir()
        WORK.mkdir()
        manifest = asyncio.run(dump())
        assert b"jarvis_memory" not in subprocess.check_output(
            [
                POSTGRES_BIN / "pg_restore",
                "--schema-only",
                "-f",
                "-",
                INPUT / "database.dump",
            ]
        )
        manifest["uv_lock_sha256"] = hashlib.sha256(
            Path("uv.lock").read_bytes()
        ).hexdigest()
        (INPUT / "manifest.json").write_text(json.dumps(manifest))
    finally:
        postgres_command("pg_ctl", "-D", "/tmp/source", "-w", "-m", "fast", "stop")
    assert set(RESTORE_ROLES) == {"jarvis_migrator", "jarvis_runtime", "jarvis_backup"}
    assert main() == 0


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-database-url", required=True)
    url = normalize_database_url(parser.parse_args().disposable_database_url)
    with create_engine(url).connect() as connection:
        connection.begin()
        check(connection)
