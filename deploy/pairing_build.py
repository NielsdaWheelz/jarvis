"""Seal and transfer the derived binary memory projection for a stopped cut."""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
from typing import TYPE_CHECKING, Literal
from zipfile import ZIP_DEFLATED, ZipFile

from alembic import command
from alembic.config import Config
from memory_snapshot import row_inventory, set_inventory_output_format
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import Connection, insert, null, select, text, update
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.engine import make_url
from universal_memory.schema import (
    memory_compaction_work,
    memory_lane,
    memory_leaf,
    memory_log,
    memory_node,
    memory_node_child,
    memory_retired_source_record,
    memory_state,
    source_conversation,
    source_record,
)
from universal_memory.tree import verify_pairing

from jarvis.db import APPLICATION_SCHEMA_REVISION, create_engine, normalize_database_url
from jarvis.definitions import session_policy_digest
from jarvis.memory_config import MemoryConfig
from jarvis.ownership import maintenance_ownership

if TYPE_CHECKING:
    from psycopg import AsyncConnection as CopyConnection
    from sqlalchemy.ext.asyncio import AsyncConnection

PAIRING_SCHEMA = "0044"
TABLES = (memory_node, memory_node_child, memory_compaction_work)
ROOT = Path(__file__).resolve().parents[1]


class ArchiveMoved(RuntimeError):
    """The archive no longer matches the staged cutoff."""


class PairingBuild(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)

    format: Literal["jarvis-binary-pairing.v4"]
    cutoff: int = Field(ge=0)
    rebuild_declaration_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    deployment_declaration_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    policy_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    archive_digest: str = Field(pattern=r"^[0-9a-f]{64}$")
    tables: dict[str, str]


async def archive_digest(conn: AsyncConnection, cutoff: int) -> str:
    """Identify immutable admitted evidence independently of embedding progress."""
    if await conn.scalar(text("SELECT leaf_count FROM memory_state")) != cutoff:
        raise ArchiveMoved("archive advanced past the pairing build cutoff")
    await set_inventory_output_format(conn)
    sources = {
        "memory_leaf": ("public.memory_leaf", "position"),
        "source_record": (
            "(SELECT to_jsonb(r)-'embedding' AS body FROM source_record r)",
            "(body->>'id') COLLATE \"C\"",
        ),
        "memory_log": (
            "(SELECT to_jsonb(n)-'embedding' AS body FROM memory_log n)",
            "(body->>'id') COLLATE \"C\"",
        ),
        "memory_summary": (
            "(SELECT to_jsonb(n)-'embedding' AS body FROM memory_summary n)",
            "(body->>'id') COLLATE \"C\"",
        ),
        "retired_source_record": ("public.memory_retired_source_record", "id"),
        "lane_identity": (
            "(SELECT machine,account,provider,activated_at FROM memory_lane)",
            'machine COLLATE "C", account COLLATE "C"',
        ),
        "capture_identity": (
            "(SELECT id,provider,native_id,machine,account,capture_id,relation,"
            "parent_native_id,working_directory,captured_from,capture_after_event_id "
            "FROM source_conversation)",
            "id",
        ),
    }
    inventory = {
        name: await row_inventory(conn, rows, order)
        for name, (rows, order) in sources.items()
    }
    return hashlib.sha256(json.dumps(inventory, sort_keys=True).encode()).hexdigest()


async def verify_graph(
    conn: AsyncConnection, cutoff: int, rebuild_declaration_digest: str
) -> tuple[str, str]:
    state = (
        await conn.execute(
            text("""
            SELECT leaf_count,view_through,leaf_scheduled_through,
                rebuild_declaration_sha256,rebuild_policy_sha256
            FROM memory_state WHERE id=1
        """)
        )
    ).one()
    if tuple(state[:3]) != (cutoff, cutoff, cutoff):
        raise RuntimeError("pairing build has not reached its declared cutoff")
    if state.rebuild_declaration_sha256 != rebuild_declaration_digest:
        raise RuntimeError("offline rebuild used a different or unrecorded declaration")
    if state.rebuild_policy_sha256 != session_policy_digest():
        raise RuntimeError("offline rebuild used a different or unrecorded policy")
    await verify_pairing(conn, cutoff)
    invalid = await conn.scalar(
        text("""
        SELECT EXISTS (SELECT FROM memory_node WHERE last_position>=:cutoff)
            OR (SELECT count(*) FROM memory_leaf)<>:cutoff
    """),
        {"cutoff": cutoff},
    )
    if invalid:
        raise RuntimeError("pairing build differs from the fenced archive inventory")
    return state.rebuild_declaration_sha256, state.rebuild_policy_sha256


def manifest_at(path: Path) -> PairingBuild:
    with ZipFile(path) as bundle:
        manifest = PairingBuild.model_validate_json(bundle.read("manifest.json"))
        names = {table.name for table in TABLES}
        if (
            sorted(bundle.namelist()) != sorted(names | {"manifest.json"})
            or set(manifest.tables) != names
        ):
            raise RuntimeError("pairing build has an incomplete table inventory")
        return manifest


async def check_fence(
    conn: AsyncConnection, path: Path, deployment_declaration_digest: str
) -> PairingBuild:
    manifest = manifest_at(path)
    if manifest.deployment_declaration_digest != deployment_declaration_digest:
        raise RuntimeError("deployment declaration differs from the pairing build")
    if manifest.policy_digest != session_policy_digest():
        raise RuntimeError("pairing build uses a different runtime policy")
    if manifest.archive_digest != await archive_digest(conn, manifest.cutoff):
        raise ArchiveMoved("stopped archive differs from the pairing build")
    return manifest


async def copied_rows(conn: AsyncConnection, table, output=None) -> str:
    driver: CopyConnection = (await conn.get_raw_connection()).driver_connection
    columns = ",".join(f'"{column.name}"' for column in table.columns)
    key = ",".join(f'"{column.name}"' for column in table.primary_key)
    digest = hashlib.sha256()
    async with driver.cursor().copy(
        f"COPY (SELECT {columns} FROM public.{table.name} ORDER BY {key}) "
        "TO STDOUT BINARY"
    ) as copy:
        async for chunk in copy:
            if output is not None:
                output.write(chunk)
            digest.update(chunk)
    return digest.hexdigest()


async def verify_rehearsed_build(
    conn: AsyncConnection, path: Path, deployment_declaration_digest: str
) -> PairingBuild:
    manifest = await check_fence(conn, path, deployment_declaration_digest)
    await verify_graph(conn, manifest.cutoff, manifest.rebuild_declaration_digest)
    if {
        table.name: await copied_rows(conn, table) for table in TABLES
    } != manifest.tables:
        raise RuntimeError("rehearsed graph differs from the pairing build")
    return manifest


async def export_build(
    conn: AsyncConnection,
    path: Path,
    rebuild_declaration: Path,
    deployment_declaration: Path,
) -> PairingBuild:
    rebuild, rebuild_digest = MemoryConfig.load_effective(rebuild_declaration)
    deployment, deployment_digest = MemoryConfig.load_effective(deployment_declaration)
    if (
        rebuild.processors != deployment.processors
        or rebuild.admitted_lanes != deployment.admitted_lanes
        or rebuild.nexus_admitted_owner != deployment.nexus_admitted_owner
    ):
        raise RuntimeError("memory processing authority differs between declarations")
    cutoff = await conn.scalar(select(memory_state.c.leaf_count))
    if cutoff is None:
        raise RuntimeError("missing memory state")
    observed_rebuild, observed_policy = await verify_graph(conn, cutoff, rebuild_digest)
    source = await archive_digest(conn, cutoff)
    tables: dict[str, str] = {}
    with path.open("xb") as file, ZipFile(file, "w", ZIP_DEFLATED) as bundle:
        for table in TABLES:
            with bundle.open(table.name, "w", force_zip64=True) as entry:
                tables[table.name] = await copied_rows(conn, table, entry)
        manifest = PairingBuild(
            format="jarvis-binary-pairing.v4",
            cutoff=cutoff,
            rebuild_declaration_digest=observed_rebuild,
            deployment_declaration_digest=deployment_digest,
            policy_digest=observed_policy,
            archive_digest=source,
            tables=tables,
        )
        bundle.writestr("manifest.json", manifest.model_dump_json())
    return manifest


async def install_build(
    conn: AsyncConnection, path: Path, deployment_declaration_digest: str
) -> PairingBuild:
    manifest = await check_fence(conn, path, deployment_declaration_digest)
    if any([await conn.scalar(select(table).limit(1)) is not None for table in TABLES]):
        raise RuntimeError("pairing import requires an empty target projection")
    driver: CopyConnection = (await conn.get_raw_connection()).driver_connection
    with ZipFile(path) as bundle:
        for table in TABLES:
            columns = ",".join(f'"{column.name}"' for column in table.columns)
            async with driver.cursor().copy(
                f"COPY public.{table.name} ({columns}) FROM STDIN BINARY"
            ) as copy:
                with bundle.open(table.name) as entry:
                    while chunk := entry.read(256 * 1024):
                        await copy.write(chunk)
            if await copied_rows(conn, table) != manifest.tables[table.name]:
                raise RuntimeError(f"pairing build changed table {table.name}")
    await conn.execute(
        update(memory_state)
        .where(memory_state.c.id == 1)
        .values(
            view_through=manifest.cutoff,
            leaf_scheduled_through=manifest.cutoff,
            rebuild_declaration_sha256=manifest.rebuild_declaration_digest,
            rebuild_policy_sha256=manifest.policy_digest,
        )
    )
    await verify_graph(conn, manifest.cutoff, manifest.rebuild_declaration_digest)
    for table in (memory_node, memory_compaction_work):
        next_id = await conn.scalar(
            text(f"SELECT COALESCE(max(id),0)+1 FROM {table.name}")
        )
        await conn.execute(
            text(f"ALTER SEQUENCE {table.name}_id_seq RESTART WITH {int(next_id)}")
        )
    return manifest


async def append_archive_delta(source: AsyncConnection, target: AsyncConnection) -> int:
    await source.execute(
        text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
    )
    start = await target.scalar(select(memory_state.c.leaf_count).with_for_update())
    cutoff = await source.scalar(text("SELECT leaf_count FROM memory_state"))
    if start is None or cutoff is None or start > cutoff:
        raise ArchiveMoved("archive delta starts outside its source cutoff")
    positions = memory_leaf.c.position
    admitted = positions.between(start, cutoff - 1)
    delta = (
        (memory_lane, select(memory_lane), True),
        (source_conversation, select(source_conversation), True),
        (memory_retired_source_record, select(memory_retired_source_record), True),
        (
            source_record,
            select(source_record)
            .join(memory_leaf, memory_leaf.c.source_record_id == source_record.c.id)
            .where(admitted)
            .order_by(positions),
            False,
        ),
        (
            memory_log,
            select(memory_log)
            .join(memory_leaf, memory_leaf.c.note_id == memory_log.c.id)
            .where(admitted)
            .order_by(positions),
            False,
        ),
        (memory_leaf, select(memory_leaf).where(admitted).order_by(positions), False),
    )
    for table, rows, known_identities in delta:
        if table is source_conversation:
            proposed = postgres_insert(table)
            statement = proposed.on_conflict_do_update(
                index_elements=[table.c.id],
                set_={
                    "baseline_error": None,
                    "captured_from": proposed.excluded.captured_from,
                    "capture_after_event_id": proposed.excluded.capture_after_event_id,
                },
                where=table.c.baseline_error.is_not(None)
                & proposed.excluded.baseline_error.is_(None),
            )
        else:
            statement = (
                postgres_insert(table).on_conflict_do_nothing()
                if known_identities
                else insert(table)
            )
        async with source.stream(rows) as records:
            async for batch in records.mappings().partitions(64):
                await target.execute(
                    statement.values(
                        [
                            {
                                name: null() if value is None else value
                                for name, value in row.items()
                            }
                            for row in batch
                        ]
                    )
                )
    await target.execute(
        update(memory_state).where(memory_state.c.id == 1).values(leaf_count=cutoff)
    )
    if await archive_digest(source, cutoff) != await archive_digest(target, cutoff):
        raise ArchiveMoved("archive delta failed exact source reconciliation")
    return cutoff


def upgrade_copy(conn: Connection) -> None:
    config = Config(str(ROOT / "alembic.ini"))
    config.set_main_option("script_location", str(ROOT / "migrations"))
    config.attributes["connection"] = conn
    command.upgrade(config, APPLICATION_SCHEMA_REVISION)


async def run(args: argparse.Namespace) -> None:
    url = make_url(normalize_database_url(os.environ["JARVIS_MIGRATION_DATABASE_URL"]))
    if args.operation != "check-fence" and (
        url.host != "127.0.0.1" or url.username != "jarvis_migrator"
    ):
        raise RuntimeError("use the local archive copy and its migrator role")
    engine = create_engine(url.render_as_string(hide_password=False))
    try:
        if args.operation == "check-fence":
            async with engine.begin() as conn, asyncio.timeout(120):
                await conn.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ READ ONLY")
                )
                result = await check_fence(conn, args.path, args.declaration_digest)
        else:
            async with (
                maintenance_ownership(engine) as database,
                database.begin() as conn,
            ):
                await conn.execute(
                    text("SET TRANSACTION ISOLATION LEVEL REPEATABLE READ")
                )
                if args.operation in {"stage-copy", "import-for-rehearsal"}:
                    await conn.run_sync(upgrade_copy)
                if args.operation == "stage-copy":
                    return
                if args.operation == "append-archive-delta":
                    source = create_engine(
                        os.environ["JARVIS_PAIRING_SOURCE_DATABASE_URL"]
                    )
                    try:
                        async with source.begin() as origin:
                            cutoff = await append_archive_delta(origin, conn)
                    finally:
                        await source.dispose()
                    print(json.dumps({"archive_cutoff": cutoff}))
                    return
                if args.operation == "export-build":
                    result = await export_build(
                        conn,
                        args.path,
                        args.rebuild_declaration,
                        args.deployment_declaration,
                    )
                else:
                    result = await install_build(
                        conn, args.path, args.declaration_digest
                    )
        print(result.model_dump_json())
    finally:
        await engine.dispose()


if __name__ == "__main__":
    os.umask(0o077)
    parser = argparse.ArgumentParser(description=__doc__)
    operations = parser.add_subparsers(dest="operation", required=True)
    operations.add_parser("stage-copy")
    operations.add_parser("append-archive-delta")
    export = operations.add_parser("export-build")
    export.add_argument("path", type=Path)
    export.add_argument("--rebuild-declaration", type=Path, required=True)
    export.add_argument("--deployment-declaration", type=Path, required=True)
    for operation in ("import-for-rehearsal", "check-fence"):
        request = operations.add_parser(operation)
        request.add_argument("path", type=Path)
        request.add_argument("--declaration-digest", required=True)
    try:
        asyncio.run(run(parser.parse_args()))
    except (ArchiveMoved, TimeoutError):
        raise SystemExit(75) from None
