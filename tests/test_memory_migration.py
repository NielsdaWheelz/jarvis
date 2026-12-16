"""Exercise 0030-0043 on an empty provisioned PostgreSQL database in one rollback."""

import argparse

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine
from sqlalchemy.exc import DBAPIError

from jarvis.db import normalize_database_url


def check(url: str) -> None:
    engine = create_engine(normalize_database_url(url))
    with engine.connect() as conn:
        conn.begin()
        config = Config("alembic.ini", attributes={"connection": conn})
        command.upgrade(config, "0042")
        sql = conn.exec_driver_sql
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
                command.upgrade(config, "head")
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
        command.upgrade(config, "head")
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


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-database-url", required=True)
    check(parser.parse_args().disposable_database_url)
