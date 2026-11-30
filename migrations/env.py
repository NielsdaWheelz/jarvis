from __future__ import annotations

import asyncio
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import Connection, pool, text
from sqlalchemy.ext.asyncio import async_engine_from_config

from jarvis.db import metadata, normalize_database_url

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = metadata


def migration_database_url() -> str:
    database_url = os.environ.get("JARVIS_MIGRATION_DATABASE_URL")
    if database_url is None:
        msg = "JARVIS_MIGRATION_DATABASE_URL is required"
        raise RuntimeError(msg)
    return normalize_database_url(database_url)


def do_run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        if not context.get_context().get_current_heads():
            # Record the provisioned database before Alembic might create its
            # version table. Only an actual root upgrade acts on this evidence.
            config.attributes["occupied_before_migration"] = connection.scalar(
                text("""
                SELECT EXISTS (
                    SELECT FROM pg_namespace WHERE nspname NOT IN
                        ('public', 'information_schema', 'pg_catalog')
                        AND nspname !~ '^pg_(toast|temp)'
                    UNION ALL SELECT FROM pg_largeobject_metadata
                    UNION ALL SELECT FROM pg_extension
                        WHERE extname NOT IN ('plpgsql', 'vector')
                    UNION ALL SELECT FROM pg_depend d
                        WHERE d.refclassid = 'pg_namespace'::regclass
                        AND d.refobjid = 'public'::regnamespace
                        AND d.classid <> 'pg_extension'::regclass
                        AND NOT EXISTS (
                            SELECT FROM pg_depend member
                            WHERE member.classid = d.classid
                            AND member.objid = d.objid AND member.deptype = 'e'
                            AND member.refclassid = 'pg_extension'::regclass
                        )
                )
            """)
            )
        context.run_migrations()


def run_migrations_offline() -> None:
    context.configure(
        url=migration_database_url(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
    )
    with context.begin_transaction():
        context.run_migrations()


async def run_migrations_online() -> None:
    configuration = config.get_section(config.config_ini_section) or {}
    configuration["sqlalchemy.url"] = migration_database_url()
    connectable = async_engine_from_config(
        configuration,
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    async with connectable.connect() as connection:
        await connection.run_sync(do_run_migrations)
    await connectable.dispose()


if context.is_offline_mode():
    run_migrations_offline()
elif config.attributes.get("connection") is not None:
    do_run_migrations(config.attributes["connection"])
else:
    asyncio.run(run_migrations_online())
