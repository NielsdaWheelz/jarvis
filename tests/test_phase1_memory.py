"""Phase 1 transport, provenance, activation and compaction regressions."""

import asyncio
import json
import signal
import ssl
import unittest
from collections.abc import Sequence
from contextlib import asynccontextmanager, nullcontext
from datetime import UTC, datetime, timedelta
from pathlib import Path
from socket import socket
from tempfile import TemporaryDirectory
from unittest.mock import DEFAULT, AsyncMock, Mock, call, patch
from uuid import uuid4

import httpx
import uvicorn
from cryptography import x509
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.serialization import (
    Encoding,
    NoEncryption,
    PrivateFormat,
)
from fastapi import FastAPI
from llm_agent_kernel import (
    CancellationToken,
    OneShotCompleted,
    OneShotStopKind,
    OneShotStopped,
    ProviderConfiguration,
)
from llm_tools import ParsedJson, ToolCatalog, raw_input_digest
from provider_runtime.agent_runtime import (
    AgentRuntimeDefect,
    AgentRuntimeError,
    CredentialRef,
)
from provider_runtime.agent_runtime.codex_app_server import CodexAppServerResponseError
from pydantic import SecretStr
from sqlalchemy import create_engine, select
from starlette.routing import Route
from universal_memory import CompactionBatch, CompactionTask, MemoryStore, Node
from universal_memory.policy import NODE_HARD_BYTES
from universal_memory.schema import memory_log, memory_state

from jarvis import memory_server
from jarvis.activation import (
    MaintenanceAuthority,
    action_activation_verdicts,
    quiet_source_start,
)
from jarvis.admission import JarvisOwner
from jarvis.agent_tools import AGENT_DELEGATE_ID, agent_family
from jarvis.db import action, message
from jarvis.definitions import build_compactor
from jarvis.kernel import RouteSelector, SelectedRoute
from jarvis.memory_http import (
    _MCP_INSTRUCTIONS,  # pyright: ignore[reportPrivateUsage]
    _TailscaleMCP,  # pyright: ignore[reportPrivateUsage]
    create_tailscale_app,
)
from jarvis.memory_service import MemoryService
from jarvis.memory_workers import MemoryWorker
from jarvis.native_cutover import MaintenanceWork, OwnerControl
from jarvis.ownership import DeploymentOwnershipDefect
from jarvis.settings import MemoryServerSettings

SETTINGS = MemoryServerSettings(
    database_url=SecretStr("postgresql://unused"),
    memory_config_path=Path("deploy/memory-config.example.json").resolve(),
    memory_tailscale_socket_path=Path("/nonexistent/tailscaled.sock"),
)
HOST = "https://dev-server.tail6340bd.ts.net:8445"
PATH = "/v1/mcp/agy-personal"
PEER = {
    "Node": {"StableID": "n42"},
    "UserProfile": {"LoginName": "NielsdaWheelz@github"},
}


class MemoryTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        # Execute the real SQLAlchemy statements against just the referenced columns.
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        self.sql = self.enterContext(engine.begin())
        conn = Mock(
            execute=AsyncMock(wraps=self.sql.execute),
            scalar=AsyncMock(wraps=self.sql.scalar),
        )
        self.database = Mock()
        self.database.begin.return_value = self.database.connect.return_value = (
            nullcontext(conn)
        )
        self.memory = MemoryService(
            library=MemoryStore(Mock()),
            database=self.database,
            owner_available=AsyncMock(return_value=True),
            admitted_lanes=frozenset(),
        )

    @asynccontextmanager
    async def client(self, ip: str = "100.64.0.1"):
        app = create_tailscale_app(self.memory, SETTINGS)
        async with (
            app.router.lifespan_context(app),
            httpx.AsyncClient(
                transport=httpx.ASGITransport(app=app, client=(ip, 5555)),
                base_url=HOST,
                headers={"Accept": "application/json, text/event-stream"},
            ) as client,
        ):
            yield client

    async def test_whois_precedes_label_and_ignores_forwarded_addresses(self):
        async with self.client() as client:
            self.assertEqual((await client.post(PATH)).status_code, 503)
            whois = self.enterContext(
                patch.object(httpx.AsyncHTTPTransport, "handle_async_request")
            )
            for header in ("Origin", "Sec-Fetch-Site"):
                self.assertEqual(
                    (await client.post(PATH, headers={header: ""})).status_code, 403
                )
            for path in (PATH + "/", "/v1/memory/ingest", "/v1/mcp"):
                self.assertEqual((await client.post(path)).status_code, 404)
            whois.assert_not_awaited()
            for content in (b"{", b"", b"\xff"):
                with self.subTest(content=content):
                    whois.return_value = httpx.Response(200, content=content)
                    self.assertEqual((await client.post(PATH)).status_code, 503)
            bad = "/v1/mcp/bad..label"
            for status, body, expected in (
                (500, {}, 503),
                (401, {}, 403),
                (200, PEER | {"UserProfile": {"LoginName": "other"}}, 403),
                (200, PEER | {"Node": {"StableID": "n42", "Tags": ["tag:host"]}}, 403),
                (200, PEER | {"Node": {"StableID": ""}}, 403),
                (200, PEER, 400),
            ):
                whois.return_value = httpx.Response(status, json=body)
                response = await client.post(
                    bad, headers={"X-Forwarded-For": "100.64.0.2"}
                )
                self.assertEqual(response.status_code, expected)
            request = whois.await_args_list[-1].args[0]
            self.assertEqual(request.method, "GET")
            self.assertEqual(request.headers["host"], "local-tailscaled.sock")
            self.assertEqual(
                request.url.raw_path, b"/localapi/v0/whois?addr=100.64.0.1%3A5555"
            )
            r = await client.post(PATH, headers={"Host": "localhost:8445"}, json={})
            self.assertEqual(r.status_code, 421)

    async def test_mcp_tools_and_note_replay(self):
        sql = self.sql.exec_driver_sql
        sql(f"create table memory_state ({','.join(memory_state.c.keys())})")
        sql("insert into memory_state (id,leaf_count) values(1,0)")
        sql("create table memory_leaf(position, note_id unique)")
        sql(
            "create table memory_log(id primary key, text, agent_submission, "
            "created_at default CURRENT_TIMESTAMP)"
        )

        whois = self.enterContext(
            patch.object(
                httpx.AsyncHTTPTransport,
                "handle_async_request",
                return_value=httpx.Response(200, json=PEER),
            )
        )
        async with self.client("fd7a::1") as client:

            async def rpc(method: str, params: dict[str, object]):
                body = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
                response = await client.post(PATH, json=body)
                self.assertEqual(response.status_code, 200, response.text)
                result = response.json()["result"]
                self.assertNotIn("structuredContent", result)
                return result

            init = await rpc(
                "initialize",
                {
                    "protocolVersion": "2025-11-25",
                    "capabilities": {},
                    "clientInfo": {"name": "test", "version": "1"},
                },
            )
            self.assertEqual(init["instructions"], _MCP_INSTRUCTIONS)
            self.assertEqual(
                whois.await_args_list[-1].args[0].url.params["addr"], "[fd7a::1]:5555"
            )
            tools = await rpc("tools/list", {})
            self.assertCountEqual(
                [tool["name"] for tool in tools["tools"]],
                [
                    "memory_" + name
                    for name in ("view", "search", "open", "zoom", "date", "save_note")
                ],
            )
            args = {
                "text": "first",
                "submission_id": str(uuid4()),
                "native_conversation_id": "thread",
            }
            params: dict[str, object] = {"name": "memory_save_note", "arguments": args}
            malformed = args | {"native_conversation_id": 9007199254740992}
            failure = await rpc("tools/call", params | {"arguments": malformed})
            self.assertTrue(failure["isError"])
            self.assertEqual(
                json.loads(failure["content"][0]["text"])["code"], "invalid_input"
            )
            receipt = await rpc("tools/call", params)
            self.assertFalse(receipt.get("isError"), receipt)
            self.assertEqual(await rpc("tools/call", params), receipt)
            args["text"] = "changed"
            failure = await rpc("tools/call", params)
            self.assertTrue(failure["isError"])
            self.assertEqual(
                json.loads(failure["content"][0]["text"])["code"], "submission_conflict"
            )
        self.assertEqual(
            self.sql.execute(select(memory_log.c.agent_submission)).scalar_one(),
            {
                "kind": "tailscale",
                "principal": "ts-node:n42",
                "label": "agy-personal",
                "submission_id": args["submission_id"],
                "native_conversation_id": "thread",
            },
        )

    async def test_terminal_delegation_needs_current_plan_until_acknowledged(self):
        for table in (message, action):
            self.sql.exec_driver_sql(
                f"create table {table.name} ({','.join(table.c.keys())})"
            )
        origin = uuid4()
        self.sql.execute(message.insert().values(id=origin, source_conversation_id="1"))
        self.sql.execute(
            action.insert().values(
                id=uuid4(),
                origin_message_id=origin,
                tool_name=AGENT_DELEGATE_ID,
                status="succeeded",
                result={"ack_pending": True},
            )
        )
        catalog = ToolCatalog.compose((agent_family(Mock()),))
        binding = catalog.binding(AGENT_DELEGATE_ID)
        args = {
            "request_ref": str(origin),
            "existing_action_ref": None,
            "arguments": {"brief": "test", "mode": "direct", "after": str(uuid4())},
        }
        contract = Mock(
            plan_revision="old",
            implementation_revision=binding.implementation_revision,
            tool_contract_revision=binding.spec.tool_contract_revision,
            policy_revision=binding.policy_revision,
            replay_policy=binding.replay_policy,
            input_digest=raw_input_digest(ParsedJson(args)),
        )
        stored = Mock(
            tool_name=AGENT_DELEGATE_ID,
            arguments=args,
            workspace_effect=None,
            execution_contract=contract,
            current_execution_contract=contract,
        )
        actions = Mock(
            engine=self.database,
            get=AsyncMock(return_value=stored),
            unreported_terminal=AsyncMock(return_value=[]),
        )

        work = MaintenanceWork(
            OwnerControl(uuid4(), "resume", 1, ()), (), False, (), ()
        )
        authority = MaintenanceAuthority(authority_changes=frozenset())

        async def findings(revision: str):
            return await action_activation_verdicts(
                actions,
                Mock(catalog_view=catalog, plan_revision=revision),
                source_conversation_id="1",
                cleared_old_mail=frozenset(),
                authority=authority,
                work=work,
            )

        (current,) = await findings("old")
        (changed,) = await findings("new")
        self.assertEqual(current.verdict, "compatible")
        self.assertEqual(changed.verdict, "binding")

        waiting = uuid4()
        self.sql.execute(
            message.insert().values(
                id=waiting,
                source_conversation_id="1",
                request_state="waiting",
                wait_reason="approval",
            )
        )
        self.sql.execute(
            action.insert().values(
                id=uuid4(),
                origin_message_id=waiting,
                tool_name=AGENT_DELEGATE_ID,
                status="awaiting_approval",
            )
        )
        self.assertFalse(await quiet_source_start(self.database, work, authority, "1"))
        self.assertEqual(
            {item.status: item.source_start_safe for item in await findings("new")},
            {"succeeded": False, "awaiting_approval": False},
        )
        self.sql.execute(
            action.update()
            .where(action.c.origin_message_id == origin)
            .values(result={"ack_pending": False})
        )
        self.assertTrue(await quiet_source_start(self.database, work, authority, "1"))
        (approval,) = await findings("new")
        self.assertEqual(approval.status, "awaiting_approval")
        self.assertTrue(approval.source_start_safe)


GOOD = {"fiveHour": {"usedPercent": 59}, "sevenDay": {"usedPercent": 0}}


class CompactionTests(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        cls.provider = ProviderConfiguration(
            CredentialRef("local_account", "personal"),
            "gpt-6.1-terra",
            "medium",
            "test",
            "a" * 64,
        )
        cls.definitions, cls.plan = build_compactor(
            catalog=ToolCatalog.compose(()), provider=cls.provider, owner_timezone="UTC"
        )
        cls.task = CompactionTask(start=0, count=1, source="source")

    async def compact(
        self,
        usage: Sequence[object],
        outcomes: Sequence[OneShotCompleted | OneShotStopped],
        copies: tuple[Node, ...] = (),
    ):
        runtime = Mock()
        runtime.codex.usage = AsyncMock(side_effect=usage)
        routes = RouteSelector(runtime, Mock())
        routes.choose_route = AsyncMock(
            return_value=SelectedRoute("personal", self.provider)
        )
        conn = AsyncMock()
        db = Mock()
        db.begin.return_value = db.connect.return_value = nullcontext(conn)
        library = Mock(spec=MemoryStore)
        batch = CompactionBatch(tasks=(self.task,), copies=copies, context="context")
        library.next_compaction.return_value = batch
        worker = MemoryWorker(
            definitions=self.definitions,
            plan=self.plan,
            owner=JarvisOwner(db, "1"),
            provider=Mock(),
            memory=Mock(library=library),
            routes=routes,
        )
        with (
            patch("jarvis.memory_workers.COMPACTION_RETRY_SECONDS", 0),
            patch("jarvis.memory_workers.run_one_shot", side_effect=outcomes) as run,
        ):
            progressed = await worker.compact_one(CancellationToken())
        library.next_compaction.assert_awaited_once_with()
        self.assertEqual(
            runtime.codex.usage.await_args_list, [call("personal")] * len(usage)
        )
        self.assertEqual(run.await_count, len(outcomes))
        return progressed, library, conn

    async def test_floor_before_initial_and_every_retry(self):
        for unavailable in (
            OSError(),
            AgentRuntimeDefect("usage", code="unavailable"),
            AgentRuntimeError("usage", code="unavailable"),
            CodexAppServerResponseError("account/rateLimits/read", -32603, "failed"),
            {},
            {"fiveHour": GOOD["fiveHour"]},
            {"sevenDay": GOOD["sevenDay"]},
            GOOD | {"fiveHour": None},
            GOOD | {"sevenDay": {}},
            GOOD | {"fiveHour": {"usedPercent": True}},
            GOOD | {"sevenDay": {"usedPercent": -1}},
            GOOD | {"fiveHour": {"usedPercent": 60}},
            GOOD | {"sevenDay": {"usedPercent": 99}},
        ):
            for outcomes in (
                [],
                [OneShotStopped(Mock(), OneShotStopKind.protocol_error)],
                [OneShotStopped(Mock(), OneShotStopKind.provider_error)],
                [OneShotCompleted(Mock(), {"a": "x" * (NODE_HARD_BYTES + 1)})],
            ):
                with self.subTest(usage=unavailable, outcomes=outcomes):
                    usage = [GOOD] * len(outcomes) + [unavailable]
                    progressed, library, _ = await self.compact(usage, outcomes)
                    self.assertFalse(progressed)
                    library.park_compaction.assert_not_awaited()
                    library.complete_compaction.assert_not_awaited()

    async def test_copies_survive_deferral_and_only_inference_failure_parks(self):
        copy = Node(start=1, count=1, text="copy")
        progressed, lib, conn = await self.compact([{}], [], (copy,))
        self.assertTrue(progressed)
        lib.park_compaction.assert_not_awaited()
        lib.complete_compaction.assert_awaited_once_with(
            conn, lib.next_compaction.return_value, ()
        )
        progressed, lib, conn = await self.compact(
            [GOOD], [OneShotCompleted(Mock(), {"a": "ok"})]
        )
        self.assertTrue(progressed)
        lib.complete_compaction.assert_awaited_once()
        progressed, lib, conn = await self.compact(
            [GOOD], [OneShotStopped(Mock(), OneShotStopKind.budget_exhausted)]
        )
        self.assertFalse(progressed)
        lib.park_compaction.assert_awaited_once_with(conn, self.task)


def write_certificate(path: Path, serial: int) -> None:
    key = ec.generate_private_key(ec.SECP256R1())
    name = x509.Name([x509.NameAttribute(x509.NameOID.COMMON_NAME, "localhost")])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(name)
        .issuer_name(name)
        .public_key(key.public_key())
        .serial_number(serial)
        .not_valid_before(now)
        .not_valid_after(now + timedelta(days=1))
        .sign(key, hashes.SHA256())
    )
    path.write_bytes(
        key.private_bytes(Encoding.PEM, PrivateFormat.PKCS8, NoEncryption())
        + cert.public_bytes(Encoding.PEM)
    )


def tailscale_endpoint(server: uvicorn.Server) -> _TailscaleMCP:
    app = server.config.app
    assert isinstance(app, FastAPI)
    (route,) = app.routes
    assert isinstance(route, Route) and isinstance(route.endpoint, _TailscaleMCP)
    return route.endpoint


class ListenerTests(unittest.IsolatedAsyncioTestCase):
    async def serial(self, target: tuple[str, int], name: str) -> int:
        ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        ctx.set_alpn_protocols(["http/1.1"])
        _, writer = await asyncio.open_connection(
            *target, ssl=ctx, server_hostname=name
        )
        try:
            tls = writer.get_extra_info("ssl_object")
            self.assertEqual(tls.selected_alpn_protocol(), "http/1.1")
            return x509.load_der_x509_certificate(tls.getpeercert(True)).serial_number
        finally:
            writer.close()
            await writer.wait_closed()

    @asynccontextmanager
    async def service(self):
        directory = Path(self.enterContext(TemporaryDirectory(dir="."))).resolve()
        self.pem = directory / "cert.pem"
        settings = SETTINGS.model_copy(
            update={
                "memory_http_port": 0,
                "memory_socket_path": directory / "s",
                "memory_tailscale_pem_path": self.pem,
                "memory_tailscale_port": 0,
                "memory_tailscale_ipv4": "127.0.0.1",
                "memory_tailscale_ipv6": "::1",
            }
        )
        revision = Mock(one=lambda: ("0042", "jarvis_memory"))
        connection = Mock(execute=AsyncMock(return_value=revision))
        self.lost = asyncio.Event()

        async def wait_for_loss(shutdown: asyncio.Event):
            await self.lost.wait()
            if not shutdown.is_set():
                raise DeploymentOwnershipDefect("lease lost")

        database = Mock(wait_for_loss=wait_for_loss)
        database.connect.return_value = nullcontext(connection)
        self.loaded = asyncio.Event()
        load = memory_server._load_pem  # pyright: ignore[reportPrivateUsage]

        def observe_load(path: Path):
            self.loaded.set()
            return load(path)

        self.started = asyncio.Queue[uvicorn.Server]()
        startup = uvicorn.Server.startup

        async def observe(listener: uvicorn.Server, sockets: list[socket] | None):
            try:
                await startup(listener, sockets)
            finally:
                self.started.put_nowait(listener)

        with (
            patch.object(
                memory_server,
                "deployment_ownership",
                return_value=nullcontext(database),
            ),
            patch.object(asyncio.get_running_loop(), "add_signal_handler") as signals,
            patch.object(MemoryService, "run_indexer", side_effect=asyncio.Event.wait),
            patch.object(uvicorn.Server, "startup", observe),
            patch.object(memory_server, "TAILSCALE_RETRY_SECONDS", 0.02),
            patch.object(memory_server, "PEM_RELOAD_SECONDS", 0.02),
            patch.object(memory_server, "_load_pem", observe_load),
            self.assertLogs("jarvis.memory_server"),
        ):
            task = asyncio.create_task(
                memory_server.serve_memory(settings, SecretStr("test"))
            )

            def interrupt():
                dict(c.args for c in signals.call_args_list)[signal.SIGINT]()
                self.lost.set()

            self.interrupt = interrupt
            try:
                async with asyncio.timeout(5):
                    legacy = [await self.started.get(), await self.started.get()]
                    await self.loaded.wait()
                    for listener in legacy:
                        self.assertTrue(listener.started and not listener.should_exit)
                yield task
            except TimeoutError:
                if task.done():
                    task.result()
                raise
            finally:
                if not task.done():
                    interrupt()
                    await task

    async def test_isolated_recovery_and_live_rotation(self):
        async with self.service() as task, asyncio.timeout(5):
            write_certificate(self.pem, 1)
            first = await self.started.get()
            first.should_exit = True  # force a retry after manager.run()
            live = await self.started.get()
            self.assertIsNot(first.config.app, live.config.app)
            self.assertFalse(live.config.proxy_headers)
            targets: list[tuple[str, int]] = [
                s.sockets[0].getsockname()[:2] for s in live.servers
            ]
            self.assertEqual([ip for ip, _ in targets], ["127.0.0.1", "::1"])

            names = ("localhost", "")
            for name in names:
                self.assertEqual(await self.serial(targets[0], name), 1)
            self.loaded.clear()
            self.pem.write_bytes(b"broken")
            await self.loaded.wait()
            self.assertEqual(await self.serial(targets[0], ""), 1)
            self.loaded.clear()
            write_certificate(self.pem, 2)
            await self.loaded.wait()
            for name in names:
                self.assertEqual(await self.serial(targets[1], name), 2)
            self.assertTrue(self.started.empty())
            self.assertFalse(task.done())
        self.assertFalse(any(s.is_serving() for s in live.servers))

    async def test_partial_startup_unwinds_before_retry(self):
        loop = asyncio.get_running_loop()
        async with self.service(), asyncio.timeout(5):
            with patch.object(
                loop,
                "create_server",
                wraps=loop.create_server,
                side_effect=[DEFAULT, OSError("IPv6 unavailable")],
            ):
                write_certificate(self.pem, 1)
                partial = await self.started.get()
            self.assertFalse(partial.started)
            (ipv4,) = partial.servers
            endpoint = tailscale_endpoint(partial)
            live = await self.started.get()
            self.assertFalse(ipv4.is_serving())
            self.assertTrue(partial.lifespan.shutdown_event.is_set())
            self.assertFalse(partial.lifespan.error_occurred)
            self.assertTrue(endpoint.whois.is_closed)
            self.assertIsNone(endpoint.manager._task_group)  # pyright: ignore[reportPrivateUsage]
            self.assertTrue(live.started)
            self.assertEqual(len(live.servers), 2)
            self.assertTrue(all(server.is_serving() for server in live.servers))

    @asynccontextmanager
    async def open_stream(self):
        async with self.service() as task, asyncio.timeout(10):
            write_certificate(self.pem, 1)
            live = await self.started.get()
            endpoint = tailscale_endpoint(live)
            port = live.servers[0].sockets[0].getsockname()[1]
            headers = {
                "Host": f"{SETTINGS.memory_tailscale_host}:0",
                "Accept": "text/event-stream",
            }
            self.enterContext(
                patch.object(
                    endpoint.whois, "get", return_value=httpx.Response(200, json=PEER)
                )
            )
            async with (
                httpx.AsyncClient(verify=False, trust_env=False) as client,
                client.stream(
                    "GET", f"https://127.0.0.1:{port}{PATH}", headers=headers
                ) as response,
            ):
                self.assertEqual(response.status_code, 200)
                self.assertIn("text/event-stream", response.headers["content-type"])
                self.assertTrue(live.server_state.tasks)
                with self.assertLogs("uvicorn.error"):
                    yield asyncio.shield(task)
                self.assertFalse(live.server_state.tasks)
                self.assertTrue(endpoint.whois.is_closed)
                self.assertTrue(live.lifespan.shutdown_event.is_set())

    async def test_lease_loss_with_open_event_stream(self):
        async with self.open_stream() as task:
            self.lost.set()
            with self.assertRaises(DeploymentOwnershipDefect):
                await asyncio.wait_for(task, 2)

    async def test_interrupt_with_open_event_stream(self):
        async with self.open_stream() as task:
            self.interrupt()
            await asyncio.wait_for(task, 8)
