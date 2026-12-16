"""Run the private HTTP contract against a disposable PostgreSQL database at head."""

import argparse
import asyncio
import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import httpx
from llm_agent_kernel import (
    AgentRole,
    CancellationToken,
    InputId,
    NativeDefinition,
    NativeDispatchLineage,
    NativeInvocationProposal,
    NativeRejected,
    ProviderConfiguration,
)
from llm_tools import (
    CapabilityProfile,
    HostTable,
    ProfileId,
    PromptSections,
    RunBudgetState,
    RunLimits,
    ToolCatalog,
    ToolGrant,
    ToolPlan,
    canonical_json_bytes,
)
from provider_runtime.agent_runtime import (
    CredentialRef,
    TextAgentOutput,
    freeze_json_value,
)
from sqlalchemy import insert, select, update

from jarvis.admission import JarvisOwner
from jarvis.db import create_engine, native_attempt, native_invocation, read_position
from jarvis.memory_contract import (
    MEMORY_SAVE_NOTE_SPEC,
    MEMORY_ZOOM_SPEC,
    SaveNoteInput,
)
from jarvis.memory_publication import submission_id
from jarvis.memory_service import MemoryService
from jarvis.memory_tools import memory_family
from jarvis.messages import MessageStore
from jarvis.native_journal import PostgresNativeJournal, dispatch_reply
from jarvis.native_protocol import NATIVE_REQUEST_SCHEMA
from jarvis.native_runtime import _recover_native_note_saves
from jarvis.ownership import deployment_ownership
from jarvis.read_dispatch import ReadToolDispatcher
from jarvis.read_positions import PostgresReadRecorder


class Archive:
    """Single-request HTTP/1.1 server. It can commit before losing the reply."""

    def __init__(self, database):
        self.database = database
        self.events = {}
        self.notes = {}
        self.requests = []
        self.fault = None

    async def handle(self, reader, writer):
        try:
            header = (await reader.readuntil(b"\r\n\r\n")).decode().splitlines()
            method, path, _ = header[0].split()
            fields = httpx.Headers(line.split(": ", 1) for line in header[1:] if line)
            data = await reader.readexactly(int(fields.get("content-length", 0)))
            body = json.loads(data) if data else None
            self.requests.append((method, path, body))
            # Any in-lock HTTP would deadlock here.
            async with asyncio.timeout(1), self.database.connect():
                pass
            fault, self.fault = self.fault, None
            if fault == "outage":
                status, value = 503, {}
            else:
                status, value = self.respond(method, path, body)
            if fault == "drop":
                return
            if fault == "stall":
                await reader.read()
                return
            if fault == "zero":
                value["events"][0]["parts"] = 0
            if fault == "wrong":
                value["events"][0]["event_id"] = "other"
            if fault == "duplicate":
                value["events"].append(value["events"][0])
            payload = json.dumps(value).encode()
            headers = (
                f"HTTP/1.1 {status} response\r\nContent-Length: {len(payload)}\r\n"
                "Connection: close\r\nContent-Type: application/json\r\n\r\n".encode()
            )
            for part in (headers, payload):
                if fault == "slow_reply":
                    await asyncio.sleep(0.3)
                    if reader.at_eof():
                        return
                writer.write(part)
                await writer.drain()
        finally:
            writer.close()
            await writer.wait_closed()

    def respond(self, method, path, body):
        if path == "/v1/ingest":
            assert method == "POST"
            assert body["conversation"] == {"provider": "jarvis"}
            receipts = []
            for event in body["events"]:
                key = event["event_id"]
                assert "secret_omissions" not in event["attributes"]
                assert set(event) <= {
                    "event_id",
                    "kind",
                    "text",
                    "role",
                    "turn_id",
                    "occurred_at",
                    "attributes",
                }
                if event["kind"] in ("tool_call", "tool_result"):
                    assert (
                        0 < len(event["attributes"]["native_call_id"].encode()) <= 256
                    )
                assert self.events.setdefault(key, event) == event
                receipts.append({"event_id": key, "parts": 1})
            return 200, {"events": receipts[::-1]}
        if path == "/v1/internal/ready-view":
            assert method == "GET"
            return 200, dict(
                generation=2,
                nodes=[],
                recent=[],
                through=0,
                admitted_through=len(self.events),
            )
        if path == "/v1/internal/open":
            assert body["cutoff"] is None
            if body["input"]["around"]:
                return 410, {"error": {"code": "retired"}}
            (ref,) = body["input"]["identities"]
            return 200, dict(
                notice="",
                records=[dict(ref, kind="missing", error="retired")],
                cursor=None,
                remaining=0,
                window=None,
            )
        if path == "/v1/internal/search":
            return 200, {"notice": "partial", "records": []}
        if path == "/v1/internal/view":
            return 200, dict(
                notice="",
                nodes=[],
                recent=[],
                through=0,
                admitted_through=body["cutoff"],
                cursor=None,
            )
        if path == "/v1/internal/notes":
            assert method == "POST"
            key = body["submission_id"]
            sha = hashlib.sha256(body["text"].encode()).hexdigest()
            note = self.notes.setdefault(
                key,
                {
                    "receipt": {
                        "store": "memory_log",
                        "id": str(uuid4()),
                        "created_at": datetime.now(UTC).isoformat(),
                        "native_conversation_id": None,
                    },
                    "text_sha256": sha,
                },
            )
            if note["text_sha256"] != sha:
                return 409, {"error": {"code": "submission_conflict"}}
            return 200, note["receipt"]
        assert method == "GET" and path.startswith("/v1/internal/notes/")
        note = self.notes.get(path.rsplit("/", 1)[1])
        return (200, note) if note else (404, {"error": {"code": "not_found"}})


def journal_for(owner, memory):
    catalog = ToolCatalog.compose((memory_family(memory),))
    profile = CapabilityProfile(
        ProfileId("capture-retry"),
        tuple(ToolGrant(identifier, None) for identifier in catalog.tool_ids),
        RunLimits(8, 0, 32_768, 8 * 65_536, 1, 300),
    ).freeze(catalog)
    plan = ToolPlan(profile.id, HostTable()).freeze(catalog, profile)
    definition = NativeDefinition(
        ProviderConfiguration(
            CredentialRef("local_account", "synthetic"),
            "synthetic-model",
            "high",
            "synthetic-catalog",
            "a" * 64,
        ),
        AgentRole("capture-retry", PromptSections(())),
        TextAgentOutput(),
        profile,
        "capture-retry-v1",
    )
    return PostgresNativeJournal(
        owner.database, definition=definition, plan=plan, owner=owner, memory=memory
    )


async def propose(journal, attempt, message_id, binding, arguments, rejection=None):
    proposal = NativeInvocationProposal(
        str(attempt),
        str(uuid4()),
        binding.spec.id,
        freeze_json_value(arguments),
        hashlib.sha256(json.dumps(arguments, sort_keys=True).encode()).hexdigest(),
        journal.plan.plan_revision,
        binding.spec.tool_contract_revision,
        binding.implementation_revision,
        binding.policy_revision,
        (InputId(str(message_id)),),
        None,
        rejection,
    )
    record = await journal.record_invocation(proposal)
    return NativeDispatchLineage(
        str(attempt),
        record.invocation_id,
        record.ordinal,
        journal.owner.permit(str(attempt)),
        proposal.input_ids,
        None,
        "a" * 64,
    )


async def exercise_rejected_zoom(journal, attempt, message_id, archive):
    archive.fault = "drop"
    lineage = await propose(
        journal,
        attempt,
        message_id,
        journal.plan.catalog_view.binding(MEMORY_ZOOM_SPEC.id),
        {"start": 1152921504606846976, "count": 1, "generation": 2},
        NativeRejected("invalid_arguments", "invalid selector"),
    )
    batch = archive.requests[-1][2]
    canonical_json_bytes(batch)
    message, call = batch["events"]
    assert message["event_id"] == f"message:{message_id}"
    assert call["event_id"] == f"invocation:{lineage.invocation_id}:call"
    assert call["kind"] == "memory_reference" and not call["text"]
    assert call["attributes"] == {
        "tool_name": "memory.zoom",
        "references": [],
        "omitted_reference_count": 0,
    }
    await journal.memory.publish()
    view = await journal.memory.turn_view()
    assert view is not None and view.admitted_through == 2
    assert len(archive.requests) == 3  # Both events acknowledged on retry.


async def exercise_notes(owner, memory, archive, message_id):
    database = owner.database
    journal = journal_for(owner, memory)
    plan = journal.plan
    binding = plan.catalog_view.binding(MEMORY_SAVE_NOTE_SPEC.id)
    pending = []
    # The first save never commits. Later attempts must reconcile past its 404.
    for seq, fault in enumerate(("outage", "drop", "stall"), 1):
        attempt = uuid4()
        async with database.begin() as conn:
            await conn.execute(
                insert(native_attempt).values(
                    id=attempt,
                    conversation_id=owner.scope_id,
                    attempt_seq=seq,
                    owner_epoch=str(owner.token),
                    request_fingerprint="a" * 64,
                    request={"schema_version": NATIVE_REQUEST_SCHEMA},
                    armed_at=datetime.now(UTC),
                    memory_admitted=True,
                )
            )
        if seq == 1:
            await exercise_rejected_zoom(journal, attempt, message_id, archive)
        args = SaveNoteInput(text=f"synthetic note {attempt}")
        lineage = await propose(
            journal, attempt, message_id, binding, args.model_dump()
        )
        dispatcher = ReadToolDispatcher(
            host_secrets=(),
            recorder=PostgresReadRecorder(database),
            memory=memory,
            cutoff=0,
        )
        archive.fault = fault
        start = asyncio.get_running_loop().time()
        result = await dispatcher.save_note(
            binding=binding,
            validated_input=args,
            plan=plan,
            budgets=RunBudgetState(plan.profile.run_limits),
            cancellation=CancellationToken(),
            lineage=lineage,
        )
        if fault == "stall":
            assert asyncio.get_running_loop().time() - start >= 9.9
        assert result.result["error"]["code"] == "unavailable"
        committed = str(submission_id(str(lineage.position))) in archive.notes
        assert committed == (fault != "outage")
        await journal.record_reply(lineage.invocation_id, dispatch_reply(result))
        invocation = UUID(lineage.invocation_id)
        position = str(lineage.position)
        progress = select(read_position.c.state).where(
            read_position.c.position == position
        )
        callback = select(
            native_invocation.c.reply_receipt,
            native_invocation.c.read_position,
            native_invocation.c.memory_publish_state,
        ).where(native_invocation.c.id == invocation)
        async with database.begin() as conn:
            assert await conn.scalar(progress) == "dispatched"
            original = (await conn.execute(callback)).one()
            assert original.read_position == position
            assert original.reply_receipt["wire_text"] == result.model_text
            assert original.memory_publish_state == "reply"
            now = datetime.now(UTC)
            final = (
                dict(fenced_at=now)
                if fault != "stall"
                else dict(
                    terminal={},
                    terminal_at=now,
                    product_outcome={"status": "committed"},
                )
            )
            await conn.execute(
                update(native_attempt)
                .where(native_attempt.c.id == attempt)
                .values(**final)
            )
        pending.append((progress, callback, original, committed))
        for phase in ("call", "reply"):
            event = archive.events[f"invocation:{invocation}:{phase}"]
            assert event["kind"] == "memory_reference" and not event["text"]
            assert event["attributes"]["submission_id"] == str(submission_id(position))

    for fault in ("outage", "stall"):
        archive.fault = fault
        before = len(archive.requests)
        start = asyncio.get_running_loop().time()
        await _recover_native_note_saves(owner, memory)
        if fault == "stall":
            assert 9.9 <= asyncio.get_running_loop().time() - start < 11
        assert [method for method, _, _ in archive.requests[before:]] == ["GET"]
        async with database.connect() as conn:
            for progress, *_ in pending:
                assert await conn.scalar(progress) == "dispatched"

    await _recover_native_note_saves(owner, memory)
    async with database.connect() as conn:
        for progress, callback, original, committed in pending:
            assert await conn.scalar(progress) == (
                "completed" if committed else "dispatched"
            )
            assert (await conn.execute(callback)).one() == original


async def check(url: str):
    engine = create_engine(url)
    try:
        with TemporaryDirectory() as directory:
            path = directory + "/sock"
            async with deployment_ownership(engine, memory_admitted=True) as database:
                scope = str(uuid4().int >> 80)
                owner = JarvisOwner(database, scope)
                archive = Archive(database)
                async with (
                    await asyncio.start_unix_server(archive.handle, path),
                    httpx.AsyncClient(
                        transport=httpx.AsyncHTTPTransport(uds=path, trust_env=False),
                        base_url="http://memory.local",
                        timeout=20,
                    ) as client,
                ):
                    memory = MemoryService(
                        client=client,
                        database=database,
                        owner_scope=scope,
                        owner_archive_key=f"discord:1:{scope}",
                    )
                    store = MessageStore(database)
                    identity = uuid4()

                    async def submit():
                        return await store.submit(
                            identity,
                            "synthetic capture request",
                            (),
                            scope=scope,
                            spool=Path(directory),
                        )

                    original = await submit()
                    assert original.inserted and original.message.memory_admitted
                    await exercise_notes(owner, memory, archive, original.message.id)
                    assert not (await submit()).inserted
    finally:
        await engine.dispose()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--disposable-database-url", required=True)
    asyncio.run(check(parser.parse_args().disposable_database_url))
