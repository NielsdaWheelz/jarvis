"""Run with the Go memory checkout next to Jarvis."""

import asyncio
import hashlib
import json
import os
import sqlite3
import subprocess
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID, uuid4

import httpx
from llm_agent_kernel import CancellationToken
from llm_tools import (
    ExecutionContext,
    InvocationPosition,
    ParsedJson,
    Principal,
    RunBudgetState,
    Scope,
    ToolExecutor,
    TransientPositionRecorder,
    render_prompt,
)
from llm_tools.schema import strict_encode

from jarvis.home_memory import memory_page
from jarvis.memory_contract import (
    MemoryError,
    OpenInput,
    SearchInput,
    ViewInput,
    ZoomInput,
)
from jarvis.memory_publication import publication_event
from jarvis.memory_service import MemoryService
from jarvis.memory_tools import (
    MEMORY_OPEN_SPEC,
    MEMORY_SAVE_NOTE_SPEC,
    MEMORY_SEARCH_SPEC,
    MEMORY_VIEW_SPEC,
    MEMORY_ZOOM_SPEC,
)
from jarvis.native_runtime import opening_memory_prefix
from jarvis.tool_results import NoTelemetry, completed_tool_result
from tests.capture_retry import journal_for
from tests.test_memory_http import JournalTestCase


class GoMemoryTests(JournalTestCase):
    def setUp(self):
        super().setUp()
        repo = Path(__file__).resolve().parents[2] / "memory"
        root = Path(self.enterContext(TemporaryDirectory(dir="/tmp")))
        self.root = root
        # serve hardcodes both paths. Overlay only those literals at build time.
        replacements = {}
        for source, path in (
            (repo / "cmd/memory/main.go", "/var/lib/memory"),
            (repo / "internal/httpapi/serve.go", "/run/memory"),
        ):
            local = root / source.name
            text = source.read_text()
            self.assertIn(path, text)
            local.write_text(text.replace(path, str(root)))
            replacements[str(source)] = str(local)
        overlay = root / "overlay.json"
        overlay.write_text(json.dumps({"Replace": replacements}))
        binary = root / "memory"
        subprocess.run(
            [
                "go",
                "build",
                "-mod=readonly",
                "-buildvcs=false",
                f"-overlay={overlay}",
                "-o",
                binary,
                "./cmd/memory",
            ],
            cwd=repo,
            check=True,
        )
        for name in ("jarvis", "nexus-read", "nexus-ingest", "skid-ingest"):
            (root / name).mkdir()
            os.chown(root / name, -1, os.getegid())
            (root / name).chmod(0o2750)
        self.server = self.enterContext(
            subprocess.Popen(
                [binary, "serve"], env={"MEMORY_NEXUS_OWNER_USER_ID": str(uuid4())}
            )
        )
        self.addCleanup(self.server.terminate)

    async def asyncSetUp(self):
        sock = self.root / "jarvis/sock"
        async with asyncio.timeout(5):
            while not sock.exists():
                self.assertIsNone(self.server.poll())
                await asyncio.sleep(0.01)
        self.client = await self.enterAsyncContext(
            httpx.AsyncClient(
                transport=httpx.AsyncHTTPTransport(uds=str(sock)),
                base_url="http://memory.local",
            )
        )
        self.memory = MemoryService(
            client=self.client,
            database=self.db,
            owner_scope="1",
            owner_archive_key="test",
        )

    async def test_search_jcs_failure_is_declared(self):
        sql = "SELECT 9223372036854775807 AS big, 1e16 AS bigf"
        query = SearchInput(sql=sql)
        raw = await self.memory.read(query)
        self.assertEqual(raw.rows, ((9223372036854775807, 10**16),))
        await self.assert_jcs_failure(MEMORY_SEARCH_SPEC.id, query)

    async def test_open_jcs_failure_is_declared(self):
        event = dict(
            event_id="big",
            role="owner",
            kind="text",
            text="test",
            attributes={"n": 1e16},
        )
        await self.memory.ingest([event])
        view = await self.memory.turn_view()
        query = OpenInput(event=view.recent_exchanges[0].anchor.event_ref)
        raw = await self.memory.read(query)
        self.assertEqual(raw.records[0].attributes["n"], 10**16)
        await self.assert_jcs_failure(MEMORY_OPEN_SPEC.id, query)

    async def assert_jcs_failure(self, tool, query):
        plan = journal_for(self.owner, self.memory).plan
        result = await ToolExecutor.execute(
            plan.catalog_view.binding(tool),
            ParsedJson(query.model_dump(mode="json")),
            ExecutionContext(
                plan=plan,
                grant=plan.grant(tool),
                catalog_view=plan.catalog_view,
                position=InvocationPosition("big-numbers"),
                recorder=TransientPositionRecorder(),
                effect_id=None,
                budgets=RunBudgetState(plan.profile.run_limits),
                principal=Principal("jarvis-owner"),
                scope=Scope("automatic-read"),
                cancellation=CancellationToken(),
                telemetry=NoTelemetry(),
            ),
        )
        self.assertEqual(
            result,
            {
                "type": "Failure",
                "error": {"type": "MemoryFailure", "code": "invalid_input"},
            },
        )

    async def test_partial_source_attributes(self):
        attrs = [
            dict(
                source_output={"omitted_characters": 42},
                agent_submission=1,
                delivery="invalid",
                inherited_origin={"provider": "<legacy>"},
            ),
            dict(
                source_output="invalid",
                agent_submission={"account": 42},
                delivery={"sender_id": 42},
                inherited_origin="<legacy>",
            ),
        ]
        await self.memory.ingest(
            [
                dict(
                    event_id=str(i),
                    role="tool",
                    kind="tool_result",
                    text="result",
                    attributes=dict(item, reason="unrelated"),
                )
                for i, item in enumerate(attrs)
            ]
        )
        rows = await self.memory.read(
            SearchInput(sql="SELECT id FROM record ORDER BY sequence")
        )
        self.assertEqual(len(rows.rows), 2)
        for i, (identifier,) in enumerate(rows.rows):
            page = await memory_page(
                self.memory, "record", UUID(identifier), event=False, csp=""
            )
            self.assertIn(b"inherited from", page.body)
            self.assertIn(b"&lt;legacy&gt;", page.body)
            self.assertNotIn(b"unrelated", page.body)
            if i == 0:
                self.assertIn(b"42 characters omitted", page.body)

    async def test_go_memory(self):
        memory = self.memory
        timestamp = "2025-01-02T03:04:05.123456789Z"
        event = dict(
            event_id="one",
            role="owner",
            kind="text",
            text="orchard <tree> " + "x" * 64000,
            occurred_at=timestamp,
            attributes={"secret_omissions": 2},
        )
        await memory.ingest([event])
        view = await memory.turn_view()
        self.assertEqual(view.coverage.unepisoded_records, 9)
        ref = view.recent_exchanges[0].anchor.event_ref
        sql = (
            "SELECT r.id AS record_id FROM record_fts JOIN record r "
            "ON r.rowid = record_fts.rowid "
            "WHERE record_fts MATCH 'orchard' ORDER BY rank LIMIT 10"
        )
        search = await memory.read(SearchInput(sql=sql))
        self.assertEqual(search.rows, ((ref,),))
        opened = await memory.read(OpenInput(ids=(ref,)))
        record = opened.records[0]
        self.assertTrue(record.native_digest.startswith("p2:"))
        self.assertEqual(record.occurred_at, timestamp)
        window = await memory.read(OpenInput(around=ref))
        self.assertEqual(window.window.anchor.event_ref, ref)

        # The server exposes no compaction route. Seed one completed episode.
        topic = str(uuid4())
        with closing(sqlite3.connect(self.root / "memory.db")) as db, db:
            db.execute(
                "INSERT INTO episode VALUES(1,?,0,8,'apple trees',?)",
                (record.conversation_id, record.received_at),
            )
            db.execute("UPDATE conversation SET episoded_through=8")
            db.execute(
                "INSERT INTO topic(id,title,summary) VALUES(?,'fruit','trees')",
                (topic,),
            )
            db.execute(
                "INSERT INTO topic_episode(topic_id,episode_id) VALUES(?,1)", (topic,)
            )
        view = await memory.read(ViewInput())
        self.assertEqual(view.topics[0].topic_id, topic)
        zoom = await memory.read(ZoomInput(topic_id=topic))
        episode = zoom.episodes[0].episode_id
        events = await memory.read(ZoomInput(episode_id=episode))
        self.assertEqual(events.events[0].event_ref, ref)
        whole = await memory.read(OpenInput(episode_id=episode))
        self.assertGreater(whole.next_offset, 0)
        with self.assertRaisesRegex(MemoryError, "invalid_input"):
            await memory.read(OpenInput(event=ref, around=ref))
        requests = []

        async def observe(request):
            requests.append((request.url.path, json.loads(request.content)))

        self.client.event_hooks["request"].append(observe)
        prefix = render_prompt(await opening_memory_prefix(memory))
        self.assertEqual(requests, [("/v1/view", {})])
        for value in ("fruit", "orchard", "unepisoded_records", ref):
            self.assertIn(value, prefix)
        cited = UUID(whole.records[1].id)
        page = await memory_page(memory, "source_record", cited, event=False, csp="")
        self.assertIn(b"part 2 of 9", page.body)
        self.assertIn(b"2 secret values omitted", page.body)
        self.assertIn(timestamp.encode(), page.body)
        requests.clear()
        page = await memory_page(memory, "record", cited, event=True, csp="")
        self.assertEqual(requests, [("/v1/open", {"event": str(cited), "offset": 0})])
        self.assertIn(b"&lt;tree&gt;", page.body)
        self.assertIn(f"&amp;offset={whole.next_offset}".encode(), page.body)
        page = await memory_page(
            memory, "record", cited, event=True, offset=whole.next_offset, csp=""
        )
        self.assertIn(b"part 9 of 9", page.body)
        self.assertNotIn(b"next parts", page.body)
        self.client.event_hooks["request"].clear()

        position = f"native-invocation:{uuid4()}"
        self.assertIsNone(await memory.lookup_main_note(position, remaining=2))
        receipt = await memory.save_main_note("fruit", position)
        self.assertEqual(
            await memory.lookup_main_note(position, remaining=2),
            (receipt, hashlib.sha256(b"fruit").hexdigest()),
        )
        with self.assertRaisesRegex(MemoryError, "source_conflict"):
            await memory.save_main_note("other", position)
        note = await memory_page(
            memory, "memory_log", UUID(receipt.id), event=False, csp=""
        )
        self.assertIn(b"fruit", note.body)
        self.assertIn(b"devbox", note.body)

        bare = await memory.read(SearchInput(sql="SELECT id FROM topic"))
        self.assertEqual(bare.rows, ((topic,),))
        typed = await memory.read(
            SearchInput(
                sql=(
                    "SELECT r.id AS record_id, t.topic_id, t.episode_id, "
                    "r.id AS event_ref "
                    "FROM record r CROSS JOIN topic_episode t WHERE r.sequence=0 "
                    "AND r.kind='text'"
                )
            )
        )
        # Follow the encoded tool results back through journal publication.
        for spec, result, expected in (
            (MEMORY_VIEW_SPEC, view, [{"topic_id": topic}, {"event_ref": ref}]),
            (MEMORY_ZOOM_SPEC, zoom, [{"episode_id": episode}]),
            (MEMORY_ZOOM_SPEC, events, [{"event_ref": ref}]),
            (MEMORY_SEARCH_SPEC, search, [{"id": ref}]),
            (MEMORY_SEARCH_SPEC, bare, []),
            (
                MEMORY_SEARCH_SPEC,
                typed,
                [
                    {"id": ref},
                    {"topic_id": topic},
                    {"episode_id": episode},
                    {"event_ref": ref},
                ],
            ),
            (MEMORY_OPEN_SPEC, opened, [{"id": ref}]),
            (MEMORY_OPEN_SPEC, window, [{"event_ref": ref}]),
            (MEMORY_SAVE_NOTE_SPEC, receipt, [{"id": receipt.id}]),
        ):
            value = strict_encode(spec.success_type, spec.success_schema, result)
            reply = completed_tool_result({"type": "Success", "value": value})
            row = dict(
                kind="reply",
                tool_id=spec.id,
                validation="accepted",
                id=uuid4(),
                attempt_id=uuid4(),
                reply_recorded_at=datetime.now(UTC),
                reply_receipt={"success": True, "wire_text": reply.model_text},
            )
            projected = publication_event(row)
            self.assertEqual(projected["attributes"]["references"], expected)
            self.assertEqual(projected["text"], "")

        call = publication_event(
            dict(
                kind="call",
                tool_id="memory.open",
                validation="accepted",
                id=uuid4(),
                attempt_id=uuid4(),
                proposal={"arguments": {"event": ref}},
            )
        )
        await memory.ingest([call])
        hits = await memory.read(
            SearchInput(sql="SELECT id FROM record WHERE kind='memory_reference'")
        )
        stored = await memory.read(OpenInput(ids=(hits.rows[0][0],)))
        self.assertEqual(
            stored.records[0].attributes["references"], [{"event_ref": ref}]
        )
        self.assertEqual(stored.records[0].text, "")
