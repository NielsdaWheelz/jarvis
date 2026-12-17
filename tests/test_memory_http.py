"""Exercise the production client and owner journal over HTTP on Unix sockets."""

import asyncio
import fcntl
import json
import os
import socket
import stat
import unittest
from contextlib import asynccontextmanager, nullcontext
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory, TemporaryFile
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import NAMESPACE_URL, uuid4, uuid5

import anyio
import httpx
from llm_agent_kernel import (
    AgentRole,
    CancellationToken,
    InputId,
    NativeDefinition,
    NativeRequestFit,
    NoNewInput,
    ProviderConfiguration,
    ProviderSessionLease,
)
from llm_tools import (
    CapabilityProfile,
    Native,
    ProfileId,
    PromptSections,
    ReplayPolicy,
    RunBudgetState,
    ToolCatalog,
    ToolPlan,
    render_prompt,
)
from provider_runtime.agent_runtime import (
    AgentAttempt,
    AgentCloseResult,
    AgentSubmissionRejected,
    AgentToolUse,
    AgentTurn,
    CredentialRef,
    StockToolObservation,
    TextAgentOutput,
    freeze_json_value,
)
from sqlalchemy import create_engine, select

from jarvis.admission import JarvisOwner
from jarvis.antigravity_personal import ChatTurn
from jarvis.cli import _busy_lock, _memory_service
from jarvis.db import (
    agy_chat_turn,
    agy_session_binding,
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
    read_position,
)
from jarvis.definitions import MAIN_TOOL_LIMITS, RoleDefinitions, load_session_manifest
from jarvis.home_memory import memory_page
from jarvis.kernel import DeferredRoute, SelectedRoute, resolve_paid_provider
from jarvis.memory_contract import (
    MEMORY_SAVE_NOTE_SPEC,
    MEMORY_SEARCH_SPEC,
    MEMORY_VIEW_SPEC,
    MemoryError,
    OpenPage,
    ReadyView,
    SaveNoteInput,
    SearchInput,
    ViewInput,
    render_ready_view,
)
from jarvis.memory_publication import BODY_BYTES, EVENT_BYTES, encoded_size
from jarvis.native_journal import dispatch_reply
from jarvis.native_runtime import NativeRunner, opening_memory_prefix
from jarvis.native_settlement import ProductSettlement
from jarvis.ownership import OwnedDatabase
from jarvis.read_dispatch import ReadToolDispatcher
from jarvis.read_positions import PostgresReadRecorder
from jarvis.service import JarvisService
from jarvis.stock_observations import StockObservationWriter, stock_observation_events
from jarvis.tool_results import completed_tool_result
from tests.capture_retry import Archive, exercise_notes, journal_for, propose


class ForegroundTurnTests(unittest.IsolatedAsyncioTestCase):
    def native_runner(self, fd, provider, personal):
        catalog = ToolCatalog.compose(())
        profile = CapabilityProfile(ProfileId("main"), (), MAIN_TOOL_LIMITS).freeze(
            catalog
        )
        main = NativeDefinition(
            personal,
            AgentRole("main", PromptSections(())),
            TextAgentOutput(),
            profile,
            "test",
        )
        plan = ToolPlan(profile.id, Native()).freeze(catalog, profile)
        owner = JarvisOwner(None, "1")
        owner.require_current = AsyncMock()
        memory = AsyncMock()
        memory.turn_view.return_value = None

        # Stub the database boundaries so the kernel reaches the provider's submit.
        event = SimpleNamespace(input_id=InputId(str(uuid4())))
        opening = event, PromptSections(()), NativeRequestFit(1, 1)
        journal = AsyncMock()
        journal.recover.return_value = None
        journal.close_neon.return_value = None
        self.enterContext(
            patch.multiple(
                "jarvis.native_runtime",
                fit_native_input=AsyncMock(return_value=opening),
                PostgresNativeJournal=Mock(return_value=journal),
                _settle_failed_opening=AsyncMock(return_value=ProductSettlement()),
            )
        )
        self.enterContext(
            patch("jarvis.native_runtime.NativeInputs.poll", return_value=NoNewInput())
        )
        return NativeRunner(
            store=Mock(paused=AsyncMock(return_value=False)),
            opening_reads=Mock(begin=lambda: nullcontext(AsyncMock())),
            busy_fd=fd,
            owner=owner,
            kernel_runtime=SimpleNamespace(provider=provider),
            route_selector=Mock(),
            definitions=RoleDefinitions(main, plan),
            memory=memory,
            dispatcher_factory=Mock(),
            actions=None,
            presence=Mock(),
        )

    async def test_compaction_yields_even_on_immediate_failure(self):
        parent = Path(self.enterContext(TemporaryDirectory()))
        parent.chmod(0o2750)
        mask = os.umask(0o077)
        try:
            fd = self.enterContext(_busy_lock(parent))
        finally:
            os.umask(mask)
        self.assertEqual(stat.S_IMODE(os.fstat(fd).st_mode), 0o640)
        self.assertEqual(os.fstat(fd).st_gid, parent.stat().st_gid)
        reader = self.enterContext((parent / "busy.lock").open("rb"))

        def probe(mode):
            fcntl.flock(reader, mode | fcntl.LOCK_NB)
            fcntl.flock(reader, fcntl.LOCK_UN)

        def check_busy(route):
            self.assertEqual(os.pread(reader.fileno(), 2, 0), b"1")
            if route == "personal":
                self.assertGreater(os.fstat(fd).st_mtime_ns, 0)
                with self.assertRaises(BlockingIOError):
                    probe(fcntl.LOCK_SH)
            else:
                self.assertEqual(os.fstat(fd).st_mtime_ns, 0)
                probe(fcntl.LOCK_EX)

        def codex(route, role, kind):
            return ProviderConfiguration(
                CredentialRef(kind, route), role.model, role.effort, "test", "a" * 64
            )

        manifest = load_session_manifest()
        personal = codex("personal", manifest.main, "local_account")
        neon = codex("google_neon", manifest.google_neon, "host_managed")
        runtime = Mock(antigravity_ready=AsyncMock(return_value=True))
        agy = await resolve_paid_provider(runtime, "agy_neon")
        provider = Mock(discard=AsyncMock())
        runner = self.native_runner(fd, provider, personal)

        async def dispatch(binding, *, fail_open=False):
            route = binding.auth.profile_key

            async def acquire(definition, plan, permit, previous):
                check_busy(route)
                if fail_open:
                    raise ConnectionRefusedError
                ref = SimpleNamespace(
                    profile_key=route,
                    backend=binding.backend,
                    transport=binding.transport,
                )
                return ProviderSessionLease(
                    Mock(ref=ref),
                    parent,
                    definition.session_fingerprint(plan),
                    False,
                    permit.owner_token,
                )

            turn = Mock(spec=AgentTurn, submission=None, terminal=None)
            turn.close.return_value = AgentCloseResult(True, ())

            def prepare(*args, attempt_id, **kwargs):
                turn.attempt = AgentAttempt(attempt_id, "a" * 64)
                return turn

            async def submit():
                check_busy(route)
                turn.submission = AgentSubmissionRejected(
                    turn.attempt, "input_too_large", -32602, 2, 1
                )
                return turn.submission

            turn.submit.side_effect = submit
            provider.acquire_native = AsyncMock(side_effect=acquire)
            provider.prepare_native_turn = prepare

            # Backdate the inode without clearing the previous turn's byte.
            os.utime(fd, (0, 0))
            result = await runner._run_selected(
                Mock(), SelectedRoute(route, binding), CancellationToken()
            )
            provider.acquire_native.assert_awaited_once()
            probe(fcntl.LOCK_EX)
            self.assertEqual(os.pread(fd, 2, 0), b"1")
            if fail_open:
                self.assertIsInstance(result, DeferredRoute)
            else:
                turn.submit.assert_awaited_once()
                self.assertEqual(result.status, "blocked")
            if route != "personal":
                self.assertEqual(os.fstat(fd).st_mtime_ns, 0)

        await dispatch(personal, fail_open=True)
        await dispatch(personal)
        await dispatch(neon)
        await dispatch(agy)


class MemoryTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        self.sql = self.enterContext(engine.connect())
        self.sql.exec_driver_sql("PRAGMA foreign_keys = ON")
        for name, count in (("pg_advisory_xact_lock", 1), ("hashtextextended", 2)):
            self.sql.connection.create_function(name, count, lambda *_: 0)
        defaults = {"memory_published": "0", "memory_publish_state": "'pending'"}
        for table in (
            message,
            native_attempt,
            native_invocation,
            read_position,
            agy_chat_turn,
            agy_session_binding,
            native_input_delivery,
        ):
            fields = [
                f"{c} default {defaults[c]}" if c in defaults else c
                for c in table.c.keys()
            ]
            if table is read_position:
                fields.append("primary key(position)")
            if table is native_invocation:
                fields.append(
                    "foreign key(read_position) references read_position(position)"
                )
            self.sql.exec_driver_sql(f"create table {table.name} ({','.join(fields)})")

        @asynccontextmanager
        async def transaction():
            with self.sql.begin():
                yield

        self.sql.commit()
        self.db = OwnedDatabase(
            SimpleNamespace(
                closed=False,
                invalidated=False,
                begin=transaction,
                execute=AsyncMock(wraps=self.sql.execute),
                scalar=AsyncMock(wraps=self.sql.scalar),
                scalars=AsyncMock(wraps=self.sql.scalars),
            )
        )
        self.owner = JarvisOwner(self.db, "1")
        self.archive = Archive(self.db)
        self.handlers = []

        async def connect(path):
            self.assertEqual(path, "/run/memory/jarvis/sock")
            local, peer = socket.socketpair()
            reader, writer = await asyncio.open_connection(sock=peer)
            self.handlers.append(
                asyncio.create_task(self.archive.handle(reader, writer))
            )
            return await anyio.abc.UNIXSocketStream.from_socket(local)

        self.enterContext(patch("anyio.connect_unix", connect))
        self.addAsyncCleanup(self.drain_handlers)
        self.memory = await self.enterAsyncContext(
            _memory_service(
                SimpleNamespace(owner_scope="1", owner_archive_key="discord:1:1"),
                self.db,
            )
        )
        self.pool = self.memory._client._transport._pool
        self.pool._max_connections = 1
        self.message = uuid4()
        with self.sql.begin():
            self.sql.execute(
                message.insert().values(
                    id=self.message,
                    role="owner",
                    request_state="pending",
                    source_conversation_id="1",
                    text="hello",
                    created_at=datetime.now(UTC),
                    trace={},
                    memory_admitted=True,
                )
            )

    async def drain_handlers(self):
        await asyncio.gather(*self.handlers)

    async def test_publication_receipts_and_outage(self):
        for fault in ("outage", "drop", "wrong", "zero", "duplicate"):
            self.archive.fault = fault
            await self.memory.publish()
            with self.sql.begin():
                self.assertFalse(self.sql.scalar(select(message.c.memory_published)))
        cutoff, _ = await opening_memory_prefix(self.memory)
        self.assertEqual(cutoff, 1)
        self.assertEqual(self.archive.requests[-2][1], "/v1/ingest")
        self.assertEqual(self.archive.requests[-2][2]["stream"], "discord:1:1")
        self.assertEqual(
            self.archive.events[f"message:{self.message}"]["text"], "hello"
        )
        self.archive.fault = "outage"
        cutoff, _ = await opening_memory_prefix(self.memory)
        self.assertIsNone(cutoff)
        self.assertEqual(self.archive.requests[-1][1], "/v1/internal/ready-view")

    async def test_retired_citation(self):
        for event in (False, True):
            page = await memory_page(
                self.memory, "source_record", uuid4(), event=event, cursor=None, csp=""
            )
            self.assertEqual(page.status_code, 409)
            self.assertIn(b"retired", page.body)

    async def test_reconcile_dropped_and_timed_out_notes(self):
        await exercise_notes(self.owner, self.memory, self.archive, self.message)
        self.assertEqual(self.pool.connections, [])

    async def arm_personal(self):
        with self.sql.begin():
            self.sql.execute(
                agy_chat_turn.insert().values(
                    app_turn_id=self.message, state="prepared"
                )
            )
        journal = journal_for(self.owner, self.memory)
        runner = Mock(owner=self.owner)
        runner.owner_attached.return_value = True
        turn = ChatTurn(
            runner,
            SimpleNamespace(id=self.message, source_message_id="1"),
            "a" * 64,
            SimpleNamespace(enrollment="personal", workspace="/"),
            journal,
            SimpleNamespace(cancellation=CancellationToken()),
        )
        await turn.arm("personal")
        with self.sql.begin():
            self.assertTrue(self.sql.scalar(select(native_attempt.c.memory_admitted)))
        return journal, turn.attempt_id

    async def test_order_late_reply_and_exclusions(self):
        _, attempt = await self.arm_personal()
        first, second = uuid4(), uuid4()
        reply = {"wire_text": "cited material"}
        now = datetime.now(UTC)
        with self.sql.begin():
            self.sql.execute(
                message.insert().values(
                    id=uuid4(),
                    source_conversation_id="1",
                    memory_admitted=False,
                )
            )
            for ordinal, key, tool in (
                (2, second, "receipt.read"),
                (1, first, "nexus.filing.context"),
            ):
                self.sql.execute(
                    native_invocation.insert().values(
                        attempt_id=attempt,
                        id=key,
                        ordinal=ordinal,
                        tool_id=tool,
                        proposal={"arguments": {"text": "must not echo"}},
                        reply_receipt=reply if key == first else None,
                        reply_recorded_at=now if key == first else None,
                    )
                )
        await self.memory.publish()
        self.assertEqual(
            list(self.archive.events),
            [
                f"message:{self.message}",
                f"invocation:{first}:call",
                f"invocation:{second}:call",
                f"invocation:{first}:reply",
            ],
        )
        with self.sql.begin():
            self.sql.execute(
                native_invocation.update()
                .where(native_invocation.c.id == second)
                .values(reply_receipt=reply, reply_recorded_at=now)
            )
        await self.memory.publish()
        events = self.archive.requests[-1][2]["events"]
        self.assertEqual(
            [event["event_id"] for event in events], [f"invocation:{second}:reply"]
        )
        for event in list(self.archive.events.values())[1:]:
            self.assertEqual((event["kind"], event["text"]), ("memory_reference", ""))

    async def test_long_rpc_id_and_large_integers_survive_publication(self):
        _, attempt = await self.arm_personal()
        invocation = uuid4()
        rpc = json.dumps(["b" * 24, "r" * 226], separators=(",", ":"))
        self.assertGreater(len(rpc.encode()), 256)
        payload = {"id": 1152921504606846976}
        with self.sql.begin():
            self.sql.execute(
                native_invocation.insert().values(
                    attempt_id=attempt,
                    id=invocation,
                    ordinal=1,
                    native_call_id=rpc,
                    tool_id="web.read",
                    proposal={"arguments": payload},
                    validation="rejected",
                    reply_receipt={"wire_text": "invalid arguments"},
                    reply_recorded_at=datetime.now(UTC),
                )
            )
        await self.memory.publish()
        call = self.archive.events[f"invocation:{invocation}:call"]
        reply = self.archive.events[f"invocation:{invocation}:reply"]
        for event in (call, reply):
            self.assertEqual(event["attributes"]["native_call_id"], str(invocation))
        self.assertEqual(json.loads(call["text"])["arguments"], payload)

        provider_id = "c" * 257
        started = AgentToolUse(
            provider_id,
            "commandExecution",
            "started",
            freeze_json_value(payload),
            stock=StockToolObservation(),
        )
        completed = AgentToolUse(
            provider_id,
            "commandExecution",
            "completed",
            succeeded=True,
            stock=StockToolObservation(reports=(("peer", "done"),)),
        )
        await self.memory.ingest(
            stock_observation_events(attempt, started)
            + stock_observation_events(attempt, completed)
        )
        call, result, report = self.archive.requests[-1][2]["events"]
        self.assertEqual(json.loads(call["text"]), payload)
        expected = str(
            uuid5(NAMESPACE_URL, f"urn:jarvis:stock-call:{attempt}:{provider_id}")
        )
        for event in (call, result):
            self.assertEqual(event["attributes"]["native_call_id"], expected)
        self.assertNotEqual(call["event_id"], result["event_id"])
        for event in (call, result, report):
            self.assertLessEqual(len(event["event_id"].encode()), 256)
        delivery = report["attributes"]["delivery"]
        self.assertEqual(delivery["call_id"], expected)
        self.assertEqual(delivery["carrier_event_id"], result["event_id"])

    async def test_expanded_rejected_proposal_does_not_block_publication(self):
        _, attempt = await self.arm_personal()
        invocation = uuid4()
        with self.sql.begin():
            self.sql.execute(
                native_invocation.insert().values(
                    attempt_id=attempt,
                    id=invocation,
                    ordinal=1,
                    tool_id="web.search",
                    # PostgreSQL JSONB expands 1e300 into a 301-digit integer.
                    proposal={"arguments": {"query": [10**300] * 28_000}},
                    validation="rejected",
                )
            )
        await self.memory.publish()
        owner, call = self.archive.requests[-1][2]["events"]
        self.assertEqual(owner["text"], "hello")
        self.assertEqual(call["event_id"], f"invocation:{invocation}:call")
        self.assertTrue(call["text"].endswith("[truncated]"))
        self.assertLessEqual(encoded_size(call), EVENT_BYTES)
        with self.sql.begin():
            self.assertTrue(self.sql.scalar(select(message.c.memory_published)))
            self.assertEqual(
                self.sql.scalar(select(native_invocation.c.memory_publish_state)),
                "call",
            )

    async def memory_call(self, journal, attempt, spec, value):
        plan = journal.plan
        binding = plan.catalog_view.binding(spec.id)
        lineage = await propose(
            journal, attempt, self.message, binding, value.model_dump(mode="json")
        )
        self.assertIn(f"invocation:{lineage.invocation_id}:call", self.archive.events)

        async def invoke(cutoff=0, *, budgets=None):
            dispatcher = ReadToolDispatcher(
                host_secrets=(),
                recorder=PostgresReadRecorder(self.db),
                memory=self.memory,
                cutoff=cutoff,
            )
            dispatch = (
                dispatcher.save_note
                if spec is MEMORY_SAVE_NOTE_SPEC
                else dispatcher.dispatch
            )
            return await dispatch(
                binding=binding,
                validated_input=value,
                plan=plan,
                cancellation=CancellationToken(),
                lineage=lineage,
                budgets=budgets or RunBudgetState(plan.profile.run_limits),
            )

        return lineage, invoke

    async def test_search_read_error_is_a_declared_failure(self):
        journal, attempt = await self.arm_personal()
        args = journal, attempt, MEMORY_SEARCH_SPEC, SearchInput(query="peer")
        with patch("tests.capture_retry.uuid4", return_value=uuid4()):
            lineage, search = await self.memory_call(*args)
            replay, _ = await self.memory_call(*args)
        self.assertEqual(replay.invocation_id, lineage.invocation_id)

        async def fail_read(response):
            raise httpx.ReadError("lost after dispatch", request=response.request)

        self.memory._client.event_hooks["response"].append(fail_read)
        failed = await search(42)
        self.assertEqual(failed.result["error"]["code"], "unavailable")
        self.assertEqual(self.archive.requests[-1][2]["cutoff"], 42)
        await journal.record_reply(
            lineage.invocation_id,
            dispatch_reply(completed_tool_result(failed.result)),
        )
        with self.sql.begin():
            state, settlement = self.sql.execute(
                select(read_position.c.state, read_position.c.settlement)
            ).one()
            self.assertEqual(state, "completed")
            self.assertEqual(settlement["actual_attempts"], 0)

    def fence_and_retry(self, attempt):
        retry = uuid4()
        with self.sql.begin():
            self.sql.execute(
                native_attempt.update()
                .where(native_attempt.c.id == attempt)
                .values(fenced_at=datetime.now(UTC))
            )
            self.sql.execute(
                native_attempt.insert().values(
                    id=retry,
                    conversation_id=self.owner.scope_id,
                    attempt_seq=2,
                    owner_epoch=str(self.owner.token),
                    memory_admitted=True,
                )
            )
        return retry

    async def test_cancelled_search_redispatches_despite_historical_paid_read(self):
        journal, attempt = await self.arm_personal()
        query = SearchInput(query="peer")
        binding = journal.plan.catalog_view.binding(MEMORY_SEARCH_SPEC.id)
        self.assertIs(binding.replay_policy, ReplayPolicy.ReDispatchable)
        self.assertEqual(binding.spec.limits.max_attempts, 0)
        # An unresolved paid search from the previous plan.
        old = uuid4()
        position = f"native-invocation:{old}"
        with self.sql.begin():
            self.sql.execute(
                read_position.insert().values(
                    position=position,
                    state="uncertain",
                    contract={"replay_policy": ReplayPolicy.BilledOnce.value},
                )
            )
            self.sql.execute(
                native_invocation.insert().values(
                    id=old,
                    attempt_id=attempt,
                    tool_id=binding.spec.id,
                    validation="accepted",
                    read_position=position,
                    frozen_contract={"plan_revision": "old"},
                    proposal={
                        "arguments": query.model_dump(mode="json"),
                        "input_ids": [str(self.message)],
                    },
                )
            )
        lineage, search = await self.memory_call(
            journal, self.fence_and_retry(attempt), MEMORY_SEARCH_SPEC, query
        )
        received = asyncio.Event()

        async def hold_reply(response):
            received.set()
            await asyncio.Future()

        hooks = self.memory._client.event_hooks["response"]
        hooks.append(hold_reply)
        task = asyncio.create_task(search(42))
        await asyncio.wait_for(received.wait(), 2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        hooks.remove(hold_reply)
        state = select(read_position.c.state).where(
            read_position.c.position == lineage.position
        )
        with self.sql.begin():
            self.assertEqual(self.sql.scalar(state), "dispatched")
        self.assertEqual((await search(42)).result["type"], "Success")
        with self.sql.begin():
            self.assertEqual(self.sql.scalar(state), "completed")

    async def test_fenced_view_cannot_bypass_an_unavailable_opening(self):
        journal, attempt = await self.arm_personal()
        lineage, view = await self.memory_call(
            journal, attempt, MEMORY_VIEW_SPEC, ViewInput()
        )
        original = await view(42)
        self.assertEqual(original.result["value"]["admitted_through"], 42)
        await journal.record_reply(lineage.invocation_id, dispatch_reply(original))
        retry = self.fence_and_retry(attempt)
        self.archive.fault = "outage"
        cutoff, prefix = await opening_memory_prefix(self.memory)
        self.assertIn("memory-unavailable", render_prompt(prefix))
        _, new_view = await self.memory_call(
            journal, retry, MEMORY_VIEW_SPEC, ViewInput()
        )
        before = len(self.archive.requests)
        self.assertEqual((await view(cutoff)).result, original.result)
        self.assertEqual(
            (await new_view(cutoff)).result["error"]["code"], "unavailable"
        )
        self.assertEqual(len(self.archive.requests), before)

    async def test_note_timeout_before_position_creation_journals_without_link(self):
        journal, attempt = await self.arm_personal()
        lineage, save = await self.memory_call(
            journal, attempt, MEMORY_SAVE_NOTE_SPEC, SaveNoteInput(text="blocked")
        )
        async with self.db.begin():
            result = await save()
        self.assertEqual(result.result["error"]["code"], "unavailable")
        await journal.record_reply(lineage.invocation_id, dispatch_reply(result))
        with self.sql.begin():
            position, receipt = self.sql.execute(
                select(
                    native_invocation.c.read_position, native_invocation.c.reply_receipt
                )
            ).one()
            self.assertIsNone(position)
            self.assertEqual(receipt["result"], result.result)

    async def test_note_deadline_expires_during_reservation(self):
        journal, attempt = await self.arm_personal()
        _, save = await self.memory_call(
            journal, attempt, MEMORY_SAVE_NOTE_SPEC, SaveNoteInput(text="late")
        )
        budgets = RunBudgetState(journal.plan.profile.run_limits)
        reserve = budgets.reserve

        async def slow_reserve(position, reservation):
            accepted = await reserve(position, reservation)
            await asyncio.sleep(0.15)
            return accepted

        with (
            patch.object(budgets, "reserve", slow_reserve),
            patch.object(
                self.memory._client, "request", wraps=self.memory._client.request
            ) as request,
            patch("jarvis.read_dispatch.MEMORY_SAVE_NOTE_SPEC") as spec,
        ):
            spec.limits.deadline_seconds = 0.1
            result = await save(budgets=budgets)
        request.assert_not_awaited()
        self.assertEqual(result.result["error"]["code"], "unavailable")
        self.assertEqual(budgets.actual_calls, 1)
        self.assertEqual(budgets._totals.in_flight, 0)
        with self.sql.begin():
            self.assertEqual(self.sql.scalar(select(read_position.c.state)), "prepared")

        # The retry settles the original position's charge exactly once.
        self.assertEqual((await save(budgets=budgets)).result["type"], "Success")
        self.assertEqual(budgets.actual_calls, 1)
        self.assertEqual(budgets.reserved_output_bytes, 0)

    async def test_only_confirmed_absence_permits_live_note_retry(self):
        journal, attempt = await self.arm_personal()
        _, save = await self.memory_call(
            journal, attempt, MEMORY_SAVE_NOTE_SPEC, SaveNoteInput(text="retry")
        )
        for _ in range(2):
            self.archive.fault = "outage"
            self.assertEqual((await save()).result["error"]["code"], "unavailable")
        self.assertEqual((await save()).result["type"], "Success")
        posts = [
            body
            for _, path, body in self.archive.requests
            if path == "/v1/internal/notes"
        ]
        self.assertEqual(len(posts), 2)
        self.assertEqual(posts[0], posts[1])

    async def test_timed_out_retry_releases_the_only_connection(self):
        journal, attempt = await self.arm_personal()
        _, save = await self.memory_call(
            journal, attempt, MEMORY_SAVE_NOTE_SPEC, SaveNoteInput(text="retry")
        )
        self.archive.fault = "outage"
        self.assertEqual((await save()).result["error"]["code"], "unavailable")

        async def delay_missing(response):
            if response.status_code == 404:
                await asyncio.sleep(0.2)
                self.archive.fault = "stall"

        self.memory._client.event_hooks["response"].append(delay_missing)
        clock = asyncio.get_running_loop().time
        with patch("jarvis.read_dispatch.MEMORY_SAVE_NOTE_SPEC") as spec:
            spec.limits.deadline_seconds = 0.5
            start = clock()
            self.assertEqual((await save()).result["error"]["code"], "unavailable")
            self.assertAlmostEqual(clock() - start, 0.5, delta=0.15)
        self.assertEqual(self.archive.requests[-1][0], "POST")
        self.assertEqual(self.pool.connections, [])
        view = await self.memory.read(ViewInput(), cutoff=42)
        self.assertEqual(view.admitted_through, 42)

    async def test_note_retry_shares_deadline_across_lookup_headers_and_body(self):
        journal, attempt = await self.arm_personal()
        _, save = await self.memory_call(
            journal, attempt, MEMORY_SAVE_NOTE_SPEC, SaveNoteInput(text="retry")
        )
        self.archive.fault = "outage"
        self.assertEqual((await save()).result["error"]["code"], "unavailable")
        headers = []

        async def delay_lookup(response):
            headers.append(response.status_code)
            if response.status_code == 404:
                await asyncio.sleep(0.6)
                # Headers and body each take 0.3s, individually below the 0.4s left.
                self.archive.fault = "slow_reply"

        self.memory._client.event_hooks["response"].append(delay_lookup)
        clock = asyncio.get_running_loop().time
        with patch("jarvis.read_dispatch.MEMORY_SAVE_NOTE_SPEC") as spec:
            spec.limits.deadline_seconds = 1.0
            start = clock()
            result = await save()
            self.assertAlmostEqual(clock() - start, 1.0, delta=0.1)
        self.assertEqual(headers, [404, 200])
        self.assertEqual(result.result["error"]["code"], "unavailable")
        self.assertEqual(self.pool.connections, [])
        self.assertEqual((await save()).result["type"], "Success")
        self.assertEqual(self.archive.requests[-1][0], "GET")

    def recovery_runner(self):
        return NativeRunner(
            owner=self.owner,
            memory=self.memory,
            store=None,
            opening_reads=None,
            busy_fd=self.enterContext(TemporaryFile()).fileno(),
            kernel_runtime=None,
            route_selector=None,
            definitions=None,
            dispatcher_factory=None,
            actions=None,
            presence=None,
        )

    async def pending_notes_with_fourth_committed(self):
        journal, attempt = await self.arm_personal()
        notes = {}
        for i in range(4):
            lineage, save = await self.memory_call(
                journal, attempt, MEMORY_SAVE_NOTE_SPEC, SaveNoteInput(text=str(i))
            )
            notes[lineage.position] = str(i)
            self.archive.fault = "outage"
            await journal.record_reply(
                lineage.invocation_id, dispatch_reply(await save())
            )
        positions = sorted(notes)
        await self.memory.save_main_note(notes[positions[3]], positions[3])
        self.fence_and_retry(attempt)
        return positions

    async def test_note_recovery_resumes_after_slow_misses_and_wraps(self):
        positions = await self.pending_notes_with_fourth_committed()
        runner = self.recovery_runner()
        timeouts = []

        async def delay_lookup(response):
            timeouts.append(response.request.extensions["timeout"]["read"])
            await asyncio.sleep(0.32)

        hooks = self.memory._client.event_hooks["response"]
        hooks.append(delay_lookup)
        clock = asyncio.get_running_loop().time
        with patch("jarvis.native_runtime.MEMORY_SAVE_NOTE_SPEC") as spec:
            spec.limits.deadline_seconds = 0.5
            start = clock()
            await runner.recover_memory()
            self.assertAlmostEqual(clock() - start, 0.5, delta=0.2)
            self.assertEqual(len(timeouts), 2)
            self.assertLess(timeouts[-1], timeouts[0])
            self.assertEqual(runner._note_recovery_cursor, positions[0])
            for _ in range(3):
                await runner.recover_memory()
        with self.sql.begin():
            states = self.sql.scalars(
                select(read_position.c.state).order_by(read_position.c.position)
            ).all()
        self.assertEqual(states, ["dispatched"] * 3 + ["completed"])
        self.assertEqual(len(timeouts), 8)
        hooks.remove(delay_lookup)
        self.archive.fault = "outage"
        await runner.recover_memory()
        self.assertEqual(runner._note_recovery_cursor, positions[0])
        await runner.recover_memory()
        self.assertIsNone(runner._note_recovery_cursor)

    async def test_note_recovery_retries_interrupted_commit_first(self):
        positions = await self.pending_notes_with_fourth_committed()
        runner = self.recovery_runner()

        async def delay_lookup(response):
            await asyncio.sleep(0.14 if response.status_code == 404 else 0.2)

        self.memory._client.event_hooks["response"].append(delay_lookup)
        with patch("jarvis.native_runtime.MEMORY_SAVE_NOTE_SPEC") as spec:
            spec.limits.deadline_seconds = 0.52
            await runner.recover_memory()
            self.assertEqual(runner._note_recovery_cursor, positions[2])
            await runner.recover_memory()
        fourth = select(read_position.c.state).where(
            read_position.c.position == positions[3]
        )
        with self.sql.begin():
            self.assertEqual(self.sql.scalar(fourth), "completed")

    async def test_stalled_note_lookup_spends_one_deadline_and_stays_dispatched(self):
        journal, attempt = await self.arm_personal()
        lineage, save = await self.memory_call(
            journal, attempt, MEMORY_SAVE_NOTE_SPEC, SaveNoteInput(text="original")
        )
        self.archive.fault = "outage"
        self.assertEqual((await save()).result["error"]["code"], "unavailable")
        await self.memory.save_main_note("changed", str(lineage.position))
        self.archive.fault = "stall"
        clock = asyncio.get_running_loop().time
        start = clock()
        self.assertEqual((await save()).result["error"]["code"], "unavailable")
        self.assertAlmostEqual(clock() - start, 10, delta=1)
        self.assertEqual(self.archive.requests[-1][0], "GET")
        with self.sql.begin():
            self.assertEqual(
                self.sql.scalar(select(read_position.c.state)), "dispatched"
            )
        with self.assertRaisesRegex(MemoryError, "submission_conflict"):
            await save()
        with self.assertRaisesRegex(MemoryError, "submission_conflict"):
            await self.memory.save_main_note("original", str(lineage.position))

    async def test_oversized_stock_observation_preserves_neighbors(self):
        _, attempt = await self.arm_personal()
        writer = StockObservationWriter(self.memory, attempt)
        for key, payload in (("a", "before"), ("b", "x" * EVENT_BYTES), ("c", "after")):
            writer.offer(
                AgentToolUse(
                    key, "read", "started", payload, stock=StockToolObservation()
                )
            )
        await writer.close(asyncio.get_running_loop().time() + 2, incomplete=False)
        self.assertTrue(writer._lost)
        self.assertEqual(
            [json.loads(event["text"]) for event in self.archive.events.values()],
            ["before", "after"],
        )

    async def test_stock_batch_counts_envelope_and_comma(self):
        _, attempt = await self.arm_personal()
        writer = StockObservationWriter(self.memory, attempt)

        def observation(key, length):
            return AgentToolUse(
                key, "read", "started", "x" * length, stock=StockToolObservation()
            )

        (empty,) = stock_observation_events(attempt, observation("a", 0))
        capacity = EVENT_BYTES - encoded_size(empty)
        writer.offer(observation("a", capacity))
        self.assertFalse(writer._lost)
        writer.offer(observation("b", capacity - 2))
        self.assertTrue(writer._lost)
        writer.offer(observation("c", capacity - self.memory.batch_overhead - 1))
        await writer.close(asyncio.get_running_loop().time() + 5, incomplete=False)
        batch = self.archive.requests[-1][2]
        self.assertEqual(encoded_size(batch), BODY_BYTES)
        self.assertEqual(len(self.archive.events), 2)

    async def test_paused_wake_retries_stock_gap(self):
        _, attempt = await self.arm_personal()
        with self.sql.begin():
            self.sql.execute(
                native_attempt.update().values(
                    stock_observations_pending=True, fenced_at=datetime.now(UTC)
                )
            )
        writer = StockObservationWriter(self.memory, attempt)
        writer.offer(
            AgentToolUse("call", "read", "started", stock=StockToolObservation())
        )
        self.archive.fault = "drop"
        await writer.close(asyncio.get_running_loop().time() + 2, incomplete=False)
        self.assertTrue(next(iter(self.archive.events)).startswith(f"stock:{attempt}:"))
        self.archive.fault = "zero"
        await self.memory.recover_stock_observations()
        with self.sql.begin():
            self.assertTrue(
                self.sql.scalar(select(native_attempt.c.stock_observations_pending))
            )
        service = JarvisService(
            settings=None,
            database=self.db,
            paused=SimpleNamespace(is_paused=AsyncMock(return_value=True)),
            delivery=None,
            phone=None,
            runner=self.recovery_runner(),
            action_plan=None,
            action_recovery=SimpleNamespace(
                home_retry_at=None, recover=AsyncMock(return_value=0)
            ),
            delegations=None,
            dispatch_lane=asyncio.Lock(),
            work_timer=None,
            event_poller=None,
            attachments=None,
            presence=None,
            workspace=SimpleNamespace(enrollment=None),
        )
        service._startup_ready = True
        await service._drain()
        with self.sql.begin():
            self.assertFalse(
                self.sql.scalar(select(native_attempt.c.stock_observations_pending))
            )
        self.assertEqual(self.archive.events[f"stock:{attempt}:gap"]["kind"], "gap")

    def test_open_provenance_and_ready_view(self):
        uid = str(uuid4())
        ref = dict(store="source_record", id=uid, kind="record")
        source = dict(provider="future", machine="host", account="profile")
        record = dict(
            ref,
            role="user",
            kind="attachment",
            text="abc",
            provenance=source,
            attributes=dict(
                reference="file",
                media_type="text/plain",
                text_availability="full",
                secret_omissions=0,
                byte_size=3,
                sha256="1" * 64,
            ),
        )
        origins = [
            dict(agent_submission=dict(value, submission_id=uid))
            for value in (
                dict(kind="native", **source),
                dict(kind="nexus", client="nexus-owner", owner_user_id=uid),
                dict(kind="tailscale", principal="node", label="test"),
            )
        ]
        origins.append(dict(synthesis=dict(seed_start=0, seed_end=1, references=[ref])))
        notes = [
            dict(
                store="memory_log",
                id=uid,
                kind="note",
                role="agent",
                text="test",
                provenance=origin,
            )
            for origin in origins
        ]
        page = OpenPage.model_validate_json(
            json.dumps(
                dict(
                    notice="",
                    records=[record, *notes],
                    window=None,
                    cursor=None,
                    remaining=0,
                )
            )
        )
        self.assertEqual(page.records[0].attributes.byte_size, 3)
        excerpt = dict(
            source,
            role="user",
            event=dict(conversation_id=uid, native_event_id="1"),
            first_position=0,
            part_count=1,
            omitted_bytes=0,
            occurred_at=None,
            received_at="2026-01-01T00:00:00Z",
            fragments=[dict(ref=ref, part=0, byte_offset=0, text="hello")],
        )
        view = ReadyView.model_validate_json(
            json.dumps(
                dict(
                    nodes=[],
                    through=0,
                    admitted_through=1,
                    recent=[
                        dict(
                            owner=[excerpt],
                            preceding=None,
                            following=None,
                            omitted_owner_events=0,
                        )
                    ],
                )
            )
        )
        self.assertIn("terminal user-role", render_ready_view(view))
