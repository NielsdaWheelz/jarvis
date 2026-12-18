"""One exported recovery cut and its reproducible database inventory."""

import hashlib
import json
import os
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text

POSTGRES_BIN = Path("/usr/lib/postgresql/16/bin")
TABLE_KEYS = {
    "message": "id",
    "owner_shown": "message_id",
    "workspace_block": "id",
    "workspace_grant_subject": "grant_id",
    "workspace_approval": "id",
    "action": "id",
    "model_decision": 'decision_id COLLATE "C"',
    "read_position": 'position COLLATE "C"',
    "native_attempt": 'conversation_id COLLATE "C", attempt_seq',
    "native_invocation": "id",
    "native_input_delivery": "attempt_id, message_id",
    "work_reminder": "item_id",
    "work_command": "id",
    "work_action_plan": "id",
    "work_occurrence": "id",
    "nexus_library_command": "id",
    "attachment": "id",
    "event_cursor": 'account_id COLLATE "C"',
    "gmail_usage": 'project_id COLLATE "C"',
    "home_notice": "id",
    "mail_editor_operation": 'google_sub COLLATE "C", draft_id COLLATE "C"',
    "alembic_version": 'version_num COLLATE "C"',
    "owner_chat_route": 'conversation_id COLLATE "C"',
    "agy_session_binding": "id",
    "agy_chat_turn": "app_turn_id",
    "agy_permission_receipt": 'app_turn_id, permission_id COLLATE "C"',
}
SEQUENCES = ("message_control_sequence",)
# A new app schema can ship before its restore boundary is qualified.
SCHEMA_REVISION = "0044"
VECTOR_VERSION = "0.8.6"
WRITER_ROLES = ("jarvis_migrator", "jarvis_runtime")
BACKUP_ROLE = "jarvis_backup"
RESTORE_ROLES = (*WRITER_ROLES, BACKUP_ROLE)
LO_CONSTRUCTORS = (
    "pg_catalog.lo_create(oid)",
    "pg_catalog.lo_creat(integer)",
    "pg_catalog.lo_from_bytea(oid,bytea)",
)
LO_GRANTS_SQL = f"""
REVOKE EXECUTE ON FUNCTION {", ".join(LO_CONSTRUCTORS)} FROM PUBLIC;
GRANT EXECUTE ON FUNCTION {", ".join(LO_CONSTRUCTORS)} TO {", ".join(WRITER_ROLES)};
"""


def lo_write_permission(role_expression):
    allowed = " OR ".join(
        f"has_function_privilege({role_expression}, '{function}', 'EXECUTE')"
        for function in LO_CONSTRUCTORS
    )
    return f"({allowed})"


async def set_inventory_output_format(conn):
    await conn.execute(
        text("""
            SELECT pg_catalog.set_config('TimeZone', 'UTC', true),
                   pg_catalog.set_config('DateStyle', 'ISO, YMD', true),
                   pg_catalog.set_config('IntervalStyle', 'postgres', true),
                   pg_catalog.set_config('extra_float_digits', '3', true),
                   pg_catalog.set_config('bytea_output', 'hex', true)
        """)
    )


async def table_inventory(conn, *, projections=None):
    await set_inventory_output_format(conn)
    projections = projections or {}
    return {
        table: await row_inventory(
            conn, projections.get(table, f"public.{table}"), keys
        )
        for table, keys in TABLE_KEYS.items()
    }


async def row_inventory(conn, rows, order_by):
    # Only fixed-size hashes cross the connection. Original JSON survives.
    query = f"""SELECT sha256(convert_to(row_to_json(original)::text, 'UTF8'))
                FROM {rows} original ORDER BY {order_by}"""
    digest, count = hashlib.sha256(), 0
    async for row in (await conn.stream(text(query))).scalars():
        digest.update(row)
        count += 1
    return [count, digest.hexdigest()]


def pg_environment(url):
    host = url.host or url.query.get("host")
    if not host or not url.database or set(url.query) - {"host", "sslmode"}:
        raise RuntimeError("unsupported PostgreSQL endpoint")
    environment = {
        "PATH": os.defpath,
        "LC_ALL": "C",
        "PGHOST": host,
        "PGPORT": str(url.port or 5432),
        "PGDATABASE": url.database,
        "PGUSER": url.username or "",
        "PGSSLMODE": url.query.get("sslmode", "prefer"),
    }
    if url.password is not None:
        environment["PGPASSWORD"] = url.password
    elif passfile := os.environ.get("PGPASSFILE"):
        environment["PGPASSFILE"] = passfile
    return environment


async def database_inventory(conn):
    rows = await conn.execute(
        text("""
            SELECT nspname, relname, relkind
            FROM pg_class JOIN pg_namespace ON pg_namespace.oid = relnamespace
            WHERE relkind IN ('r', 'p', 'S', 'f', 'm', 'v')
            AND nspname NOT IN ('information_schema', 'pg_catalog')
            AND nspname !~ '^pg_(toast|temp)'
        """)
    )
    if set(rows.tuples()) != {
        *(("public", name, "r") for name in TABLE_KEYS),
        *(("public", name, "S") for name in SEQUENCES),
    } or await conn.scalar(text("SELECT EXISTS(SELECT FROM pg_largeobject_metadata)")):
        raise RuntimeError("unexpected database object roster")
    revision = await conn.scalar(text("SELECT version_num FROM public.alembic_version"))
    version = int(await conn.scalar(text("SHOW server_version_num"))) // 10_000
    vector = await conn.scalar(
        text("""
        SELECT extversion FROM pg_extension JOIN pg_namespace n ON n.oid = extnamespace
        WHERE extname = 'vector' AND nspname = 'public'
    """)
    )
    if (revision, version, vector) != (SCHEMA_REVISION, 16, VECTOR_VERSION):
        raise RuntimeError(
            "unsupported PostgreSQL, vector extension, or Alembic revision"
        )

    return {
        "postgres_major": version,
        "vector_version": vector,
        "schema_revision": revision,
        "database": await database_identity(conn),
    }


async def database_identity(conn):
    db = dict(
        (
            await conn.execute(
                text("""
                    SELECT datname AS name, pg_get_userbyid(datdba) AS owner,
                    pg_encoding_to_char(encoding) AS encoding, datcollate AS collate,
                    datctype AS ctype, datlocprovider AS locale_provider
                    FROM pg_database WHERE datname = current_database()
                """)
            )
        )
        .mappings()
        .one()
    )
    if (db["name"], db["owner"], db["encoding"], db["locale_provider"]) != (
        "jarvis",
        "jarvis_migrator",
        "UTF8",
        "c",
    ):
        raise RuntimeError("unsupported database identity or locale")
    db["acl"] = sorted(
        list(row)
        for row in await conn.execute(
            text("""
                SELECT CASE WHEN grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(grantee)
                END AS role, pg_get_userbyid(grantor) AS grantor, privilege_type,
                is_grantable
                FROM pg_database CROSS JOIN LATERAL
                    aclexplode(coalesce(datacl, acldefault('d', datdba)))
                WHERE datname = current_database()
            """)
        )
    )
    if any(
        role not in (*RESTORE_ROLES, "PUBLIC")
        or grantor != db["owner"]
        or privilege not in {"CONNECT", "CREATE", "TEMPORARY"}
        for role, grantor, privilege, _ in db["acl"]
    ):
        raise RuntimeError("unexpected database-level grant")
    return db


async def schema_inventory(conn):
    # Pretty PostgreSQL expressions normalize redundant grouping introduced by
    # parse/dump/restore (for example, BETWEEN inside an AND).
    constructors = ", ".join(
        f"'{signature}'::regprocedure" for signature in LO_CONSTRUCTORS
    )
    queries = {
        "schemas": """
            SELECT nspname, pg_get_userbyid(nspowner)
            FROM pg_namespace
            WHERE nspname NOT IN ('information_schema', 'pg_catalog')
            AND nspname !~ '^pg_(toast|temp)'
        """,
        "extensions": """
            SELECT extname, nspname, extversion, pg_get_userbyid(extowner)
            FROM pg_extension JOIN pg_namespace ON pg_namespace.oid = extnamespace
        """,
        "relations": """
            SELECT relname, relkind, pg_get_userbyid(relowner), relpersistence,
                relrowsecurity, relforcerowsecurity, relreplident, reloptions
            FROM pg_class WHERE relnamespace = 'public'::regnamespace
        """,
        "columns": """
            SELECT c.relname, a.attname, format_type(a.atttypid, a.atttypmod),
                a.attnotnull, a.attidentity, a.attgenerated, l.collname,
                pg_get_expr(d.adbin, d.adrelid, true)
            FROM pg_attribute a JOIN pg_class c ON c.oid = a.attrelid
            LEFT JOIN pg_attrdef d ON d.adrelid = c.oid AND d.adnum = a.attnum
            LEFT JOIN pg_collation l ON l.oid = a.attcollation
            WHERE c.relnamespace = 'public'::regnamespace
                AND c.relkind = 'r' AND a.attnum > 0 AND NOT a.attisdropped
            ORDER BY c.relname COLLATE "C", a.attnum
        """,
        "constraints": """
            SELECT c.relname, p.conname, p.convalidated,
                pg_get_constraintdef(p.oid, true)
            FROM pg_constraint p JOIN pg_class c ON c.oid = p.conrelid
            WHERE c.relnamespace = 'public'::regnamespace
        """,
        "indexes": """
            SELECT c.relname, i.indisvalid, i.indisclustered,
                pg_get_indexdef(c.oid, 0, true)
            FROM pg_class c JOIN pg_index i ON i.indexrelid = c.oid
            WHERE c.relnamespace = 'public'::regnamespace
        """,
        "triggers": """
            SELECT c.relname, t.tgname, t.tgenabled, pg_get_triggerdef(t.oid, true)
            FROM pg_trigger t JOIN pg_class c ON c.oid = t.tgrelid
            WHERE c.relnamespace = 'public'::regnamespace AND NOT t.tgisinternal
        """,
        "functions": """
            SELECT p.proname, pg_get_userbyid(p.proowner), pg_get_functiondef(p.oid)
            FROM pg_proc p WHERE p.pronamespace = 'public'::regnamespace
                AND p.prokind <> 'a'
                AND NOT EXISTS(SELECT FROM pg_depend d
                    WHERE d.classid = 'pg_proc'::regclass AND d.objid = p.oid
                    AND d.refclassid = 'pg_extension'::regclass AND d.deptype = 'e')
        """,
        "sequences": """
            SELECT c.relname, format_type(s.seqtypid, NULL), s.seqstart, s.seqincrement,
                s.seqmax, s.seqmin, s.seqcache, s.seqcycle, t.relname, a.attname
            FROM pg_sequence s JOIN pg_class c ON c.oid = s.seqrelid
            LEFT JOIN pg_depend d ON d.classid = 'pg_class'::regclass
                AND d.objid = c.oid AND d.refclassid = 'pg_class'::regclass
                AND d.deptype IN ('a', 'i')
            LEFT JOIN pg_class t ON t.oid = d.refobjid
            LEFT JOIN pg_attribute a ON a.attrelid = t.oid AND a.attnum = d.refobjsubid
            WHERE c.relnamespace = 'public'::regnamespace
        """,
        "grants": f"""
            WITH acls(kind, name, item, acl) AS (
                SELECT 'schema', nspname, '',
                    coalesce(nspacl, acldefault('n', nspowner))
                FROM pg_namespace WHERE nspname = 'public'
                UNION ALL
                SELECT 'relation', relname, '',
                    coalesce(relacl, acldefault(
                        (CASE WHEN relkind = 'S' THEN 's' ELSE 'r' END)::"char",
                        relowner))
                FROM pg_class WHERE relnamespace = 'public'::regnamespace
                    AND relkind IN ('r', 'S')
                UNION ALL
                SELECT 'column', relname, attname, attacl
                FROM pg_class JOIN pg_attribute ON attrelid = pg_class.oid
                WHERE relnamespace = 'public'::regnamespace AND relkind = 'r'
                    AND attnum > 0 AND NOT attisdropped AND attacl IS NOT NULL
                UNION ALL
                SELECT 'routine', nspname || '.' || proname,
                    pg_get_function_identity_arguments(pg_proc.oid),
                    coalesce(proacl, acldefault('f', proowner))
                FROM pg_proc JOIN pg_namespace ON pg_namespace.oid = pronamespace
                WHERE nspname = 'public' OR pg_proc.oid IN ({constructors})
            )
            SELECT kind, name, item, pg_get_userbyid(grantor),
                CASE WHEN grantee = 0 THEN 'PUBLIC' ELSE pg_get_userbyid(grantee) END,
                privilege_type, is_grantable
            FROM acls CROSS JOIN LATERAL aclexplode(acl)
        """,
    }
    # Catalog rendering needs a stable path. The same transaction can run DDL after it.
    search_path = await conn.scalar(text("SHOW search_path"))
    await conn.execute(text("SET LOCAL search_path = pg_catalog, public"))
    facts = {}
    for name, query in queries.items():
        rows = [list(row) for row in await conn.execute(text(query))]
        # Columns preserve ordinal order. JSON retains the full int64 bounds.
        if name != "columns":
            rows.sort(key=lambda row: json.dumps(row, ensure_ascii=False))
        wire = json.dumps(rows, ensure_ascii=False, separators=(",", ":"))
        facts[name] = hashlib.sha256(wire.encode()).hexdigest()
    await conn.execute(
        text("SELECT pg_catalog.set_config('search_path', :search_path, true)"),
        {"search_path": search_path},
    )
    return facts


def dump_command(snapshot_id):
    return [
        POSTGRES_BIN / "pg_dump",
        "-Fc",
        "--snapshot",
        snapshot_id,
        "--exclude-table-data=public.gmail_usage",
        "--no-password",
    ]


async def snapshot(conn):
    """Export one cut. The caller holds conn's transaction through the full dump."""
    await conn.execute(
        text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    )
    if await conn.scalar(text(f"SELECT {lo_write_permission('current_user')}")):
        raise RuntimeError("backup login can create large objects")
    # Render the cut before inventory normalization, without the session DateStyle.
    snapshot_id, cut = (
        await conn.execute(
            text("""
                SELECT pg_export_snapshot(),
                       pg_catalog.to_json(
                           transaction_timestamp() AT TIME ZONE INTERVAL '00:00'
                       )
            """)
        )
    ).one()
    return snapshot_id, {
        "cut_utc": datetime.fromisoformat(cut).replace(tzinfo=UTC).isoformat(),
        **await database_inventory(conn),
        "schema": await schema_inventory(conn),
        "tables": await table_inventory(
            conn,
            projections={
                "gmail_usage": "(SELECT * FROM public.gmail_usage WHERE false)"
            },
        ),
    }
