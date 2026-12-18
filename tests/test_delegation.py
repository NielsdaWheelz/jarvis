"""Exercise the scoped Connect JSON client against an ordered Unix-socket ledger."""

import asyncio
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import uuid4

from llm_agent_kernel import CancellationToken, ProviderConfiguration
from llm_tools import ReplayPolicy, ToolEffect
from provider_runtime.agent_runtime import CredentialRef

from jarvis import agent_control
from jarvis.action_contracts import ExecutionContract
from jarvis.agent_control import AgentController
from jarvis.agent_tools import (
    AGENT_DELEGATE_ID,
    AGENT_LIST_ID,
    AgentDelegateInput,
    AgentListInput,
    JobOutcome,
)
from jarvis.definitions import build_definitions, load_session_manifest
from jarvis.read_positions import FRESH_READ_IDS
from jarvis.settings import Settings
from jarvis.tool_composition import build_tool_composition

HOST = "cf136c54-e35b-4584-98e4-1515f1ff1199"
REQUEST = AgentDelegateInput(
    host_id=HOST, profile_key="work", cwd="~/project", brief="check the build"
)
DONE = {"turnLifecycle": {}}
START = {"turnLifecycle": {"started": True}}
OPENED = {"interactionOpened": {"providerRequestId": "a"}}
WITHDRAWN = {
    "interactionResolved": {
        "providerRequestId": "a",
        "disposition": "INTERACTION_DISPOSITION_CANCELLED",
    }
}


def assistant(text):
    return {"message": {"role": "MESSAGE_ROLE_ASSISTANT", "text": text}}


class Hub:
    def __init__(self):
        self.calls = []
        self.session = dict(sessionId=str(uuid4()), phase="SESSION_PHASE_IDLE")
        self.events = []
        self.fail_offset = None
        self.on_close = []
        self.lookup = asyncio.Event()
        self.lookup_release = asyncio.Event()
        self.lookup_release.set()
        self.polled = asyncio.Event()
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.release.set()

    async def serve(self, reader, writer):
        try:
            header = (await reader.readuntil(b"\r\n\r\n")).decode().splitlines()
            request, path, _ = header[0].split()
            assert request == "POST" and path.startswith("/skid.v1.SkidService/")
            headers = dict(line.lower().split(": ", 1) for line in header[1:] if line)
            assert headers["content-type"] == "application/json"
            body = json.loads(await reader.readexactly(int(headers["content-length"])))
            method = path.rsplit("/", 1)[1]
            self.calls.append((method, body))
            status = 200
            match method:
                case "GetSnapshot":
                    assert body == {}
                    profile = dict(key="work", provider="PROVIDER_CLAUDE")
                    reply = dict(
                        hosts=[dict(hostId=HOST, online=True, profiles=[profile])]
                    )
                case "GetSession":
                    self.lookup.set()
                    await self.lookup_release.wait()
                    if not self.started.is_set():
                        status, reply = 404, dict(code="not_found")
                    else:
                        self.polled.set()
                        assert body == {
                            "clientLaunchKey": self.session["clientLaunchKey"]
                        }
                        reply = dict(session=self.session)
                case "StartSession":
                    assert not self.started.is_set()
                    self.session["clientLaunchKey"] = body["clientLaunchKey"]
                    self.started.set()
                    await self.release.wait()
                    reply = dict(session=self.session)
                case "GetEvents":
                    assert body["sessionId"] == self.session["sessionId"]
                    # Real sequences are global int64s, neither contiguous nor floats.
                    cursor = body["afterSeq"]
                    assert isinstance(cursor, str)
                    base = 2**54
                    offset = int(cursor) - base if cursor != "0" else 0
                    rows = self.events[offset : offset + 128]
                    reply = dict(
                        events=[
                            dict(row, seq=str(base + i))
                            for i, row in enumerate(rows, offset + 1)
                        ]
                    )
                    if offset + len(rows) < len(self.events):
                        reply["hasMore"] = True
                    if offset == self.fail_offset:
                        status, reply = 503, dict(code="unavailable")
                case "CloseSession":
                    assert body == {"sessionId": self.session["sessionId"]}
                    self.events.extend(self.on_close)
                    self.on_close.clear()
                    self.session.update(
                        phase="SESSION_PHASE_ENDED", pendingInteractions=[]
                    )
                    reply = {}
                case "CancelTurn":
                    reply = {}
                case _:
                    raise AssertionError(method)
            data = json.dumps(reply).encode()
            writer.write(
                f"HTTP/1.1 {status} response\r\nContent-Type: application/json\r\n"
                f"Content-Length: {len(data)}\r\nConnection: close\r\n\r\n".encode()
                + data
            )
            await writer.drain()
        except ConnectionResetError:
            # The crash test disconnects before the detached launch returns.
            assert method == "StartSession"
        finally:
            writer.close()


def main_plan(owner, agents):
    env = dict(
        line.split("=", 1)
        for line in Path(".env.example").read_text().splitlines()
        if line.startswith("JARVIS_")
    )
    settings = Settings.from_env(
        dict(env, JARVIS_AGENT_CLI_PATH="obsolete", JARVIS_AGENT_STATE_DIRECTORY="old")
    )
    assert settings == Settings.from_env(env)
    composition = build_tool_composition(
        owner=owner,
        settings=settings,
        actions=Mock(),
        agents=agents,
        tokens=Mock(enrollment=Mock(return_value=None)),
        google_api_http=Mock(),
        nexus_http=Mock(),
        workspace_access=Mock(),
        maps_http=Mock(),
        brave_http=Mock(),
        memory=Mock(),
        attachments=Mock(),
        work=Mock(),
        events=Mock(),
    )
    main = load_session_manifest().main
    return build_definitions(
        catalog=composition.catalog,
        main_provider=ProviderConfiguration(
            CredentialRef("local_account", "personal"),
            main.model,
            main.effort,
            "test",
            "a" * 64,
        ),
        owner_timezone=settings.owner_timezone,
    ).plan


class DelegationTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.hub = Hub()
        root = self.enterContext(TemporaryDirectory(dir="/tmp"))
        path = str(Path(root) / "sock")
        await self.enterAsyncContext(
            await asyncio.start_unix_server(self.hub.serve, path)
        )
        self.enterContext(patch.object(agent_control, "SKID_SOCKET", path))
        self.actions = AsyncMock()
        self.actions.delegation_can_launch.return_value = True
        self.controller = AgentController(
            actions=self.actions, source_conversation_id="1"
        )
        self.job = SimpleNamespace(id=uuid4(), payload=REQUEST.model_dump())

    async def observe(self, stop=None):
        return await asyncio.wait_for(
            self.controller.delegations._observe(self.job, stop or CancellationToken()),
            timeout=5,
        )

    async def test_discover_place_and_freeze_first_root_turn(self):
        plan = main_plan(Mock(), self.controller)
        catalog = plan.catalog_view
        self.assertEqual(
            {g.id for g in plan.profile.ordered_grants if g.id.startswith("agent.")},
            {AGENT_LIST_ID, AGENT_DELEGATE_ID},
        )
        self.assertIn(AGENT_LIST_ID, FRESH_READ_IDS)
        self.assertNotIn("agent_target", ExecutionContract.model_fields)
        for tool, effect in (
            (AGENT_LIST_ID, ToolEffect.Read),
            (AGENT_DELEGATE_ID, ToolEffect.Write),
        ):
            binding = catalog.binding(tool)
            self.assertEqual(binding.spec.effect, effect)
            self.assertEqual(binding.replay_policy, ReplayPolicy.ReDispatchable)
        for tool in ("workspace.write", "gmail.create_draft"):
            self.assertEqual(
                catalog.binding(tool).replay_policy, ReplayPolicy.BilledOnce
            )
        result = await self.controller.list(AgentListInput(), Mock())
        (host,) = result.value.hosts
        self.assertEqual((host.host_id, host.profiles[0].profile_key), (HOST, "work"))
        self.hub.events = [
            START,
            assistant("hello"),
            dict(assistant("child"), scopeId="child"),
            dict(DONE, scopeId="child"),
            {"scopeId": "child", "error": {}},
            {"message": {"role": "MESSAGE_ROLE_THOUGHT", "text": "private"}},
            *([{"usageUpdated": {}}] * 124),
            dict(assistant("again"), scopeId=""),
            {"turnLifecycle": {"started": False}},
            {"error": {"message": "late"}},
            assistant("later"),
            *([{"usageUpdated": {}}] * 128),
        ]
        # A third page exists but always fails. Completion is on page two.
        self.hub.fail_offset = 256
        expected = JobOutcome(state="answered", answer="helloagain")
        self.assertEqual(await self.observe(), expected)
        self.assertEqual(
            self.hub.calls[2],
            (
                "StartSession",
                {
                    "hostId": HOST,
                    "profileKey": "work",
                    "cwd": REQUEST.cwd,
                    "initialPrompt": REQUEST.brief,
                    "clientLaunchKey": str(self.job.id),
                    "model": "",
                    "effort": "",
                },
            ),
        )
        self.assertEqual(
            [c for c, _ in self.hub.calls[3:]], ["GetEvents"] * 2 + ["CloseSession"]
        )
        self.hub.calls.clear()
        self.assertEqual(await self.observe(), expected)
        self.assertEqual(
            [c for c, _ in self.hub.calls],
            ["GetSession", "GetEvents", "GetEvents", "CloseSession"],
        )

    async def test_failed_turns(self):
        for events in (
            [
                dict(error={}, turnId=""),
                dict(START, turnId="t"),
                dict(DONE, turnId="t"),
            ],
            [START, assistant("partial"), {"error": {"message": "aborted"}}, DONE],
        ):
            with self.subTest(events=events):
                self.hub.events = events
                self.assertEqual(
                    await self.observe(),
                    JobOutcome(state="failed", reason="turn_failed"),
                )
                self.assertEqual(self.hub.calls[-1][0], "CloseSession")

    async def test_offline_worker_cannot_complete_after_close_fence(self):
        self.hub.started.set()
        self.hub.session["clientLaunchKey"] = str(self.job.id)
        self.hub.events = [
            START,
            assistant("partial"),
            dict(interactionOpened={"providerRequestId": "child"}, scopeId="child"),
            OPENED,
            WITHDRAWN,
            {"sessionExited": {"reason": "worker disconnected"}},
        ]
        for phase in ("CLOSING", "ENDED", "FAILED"):
            with self.subTest(phase=phase):
                self.hub.session["phase"] = "SESSION_PHASE_" + phase
                self.hub.calls.clear()
                self.assertEqual(
                    await self.observe(),
                    JobOutcome(state="interrupted", reason="session_ended"),
                )
                self.assertEqual(
                    [c for c, _ in self.hub.calls], ["GetSession", "GetEvents"]
                )

    async def test_pending_interaction_close_fence(self):
        for blocking in (True, False):
            for completes in (False, True):
                with self.subTest(blocking=blocking, completes=completes):
                    phase = "AWAITING_INTERACTION" if blocking else "WORKING"
                    interaction = dict(providerRequestId="a", isBlocking=blocking)
                    self.hub.session.update(
                        phase="SESSION_PHASE_" + phase,
                        pendingInteractions=[interaction],
                    )
                    self.hub.events = [
                        START,
                        assistant("ok"),
                        {"interactionOpened": interaction},
                    ]
                    self.hub.on_close = [{"usageUpdated": {}}] * 129
                    if completes:
                        self.hub.on_close.extend(
                            [
                                WITHDRAWN,
                                assistant("\x00done"),
                                DONE,
                            ]
                        )
                    result = await self.observe()
                    self.assertEqual(
                        [c for c, _ in self.hub.calls[-3:]],
                        ["CloseSession", "GetEvents", "GetEvents"],
                    )
                    if completes:
                        self.assertEqual(
                            result, JobOutcome(state="answered", answer="ok�done")
                        )
                    else:
                        self.assertEqual(
                            result,
                            JobOutcome(
                                state="failed", reason="interaction_unsupported"
                            ),
                        )
                    # Crash before finish_delegation, after the hub cleared pending.
                    self.assertEqual(self.hub.session["phase"], "SESSION_PHASE_ENDED")
                    self.assertEqual(self.hub.session["pendingInteractions"], [])
                    self.assertEqual(await self.observe(), result)

    async def test_only_matching_interaction_is_resolved(self):
        self.hub.started.set()
        self.hub.session["clientLaunchKey"] = str(self.job.id)
        self.hub.events = [
            START,
            OPENED,
            {"interactionOpened": {"providerRequestId": "b"}},
            WITHDRAWN,
        ]
        for phase in ("CLOSING", "ENDED", "FAILED"):
            with self.subTest(phase=phase):
                self.hub.session["phase"] = "SESSION_PHASE_" + phase
                self.assertEqual(
                    await self.observe(),
                    JobOutcome(state="failed", reason="interaction_unsupported"),
                )

    async def test_stop_committed_during_lookup_prevents_launch(self):
        self.hub.lookup_release.clear()
        waiting = asyncio.create_task(self.observe())
        await asyncio.wait_for(self.hub.lookup.wait(), 2)
        self.actions.delegation_can_launch.return_value = False
        self.hub.lookup_release.set()
        self.assertEqual(
            await waiting, JobOutcome(state="interrupted", reason="owner_stopped")
        )
        self.assertEqual([c for c, _ in self.hub.calls], ["GetSession"])

    async def test_pause_and_resume_during_existing_session_lookup(self):
        self.hub.started.set()
        self.hub.session.update(
            clientLaunchKey=str(self.job.id),
            phase="SESSION_PHASE_WORKING",
            activeTurnId="active",
        )
        self.hub.lookup_release.clear()
        waiting = asyncio.create_task(self.observe())
        await asyncio.wait_for(self.hub.lookup.wait(), 2)
        # Pause and resume coalesce. Only the durable check sees the pause.
        self.actions.delegation_can_launch.return_value = False
        self.hub.lookup_release.set()
        self.assertEqual(
            await waiting, JobOutcome(state="interrupted", reason="owner_stopped")
        )
        self.assertEqual(
            [c for c, _ in self.hub.calls],
            ["GetSession", "GetEvents", "CancelTurn", "CloseSession", "GetEvents"],
        )
        self.assertEqual(self.hub.calls[2][1]["turnId"], "active")

    async def test_lost_launch_response_offline_recovery(self):
        self.hub.release.clear()
        interrupted = asyncio.create_task(self.observe())
        await asyncio.wait_for(self.hub.started.wait(), 2)
        interrupted.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await interrupted
        self.hub.release.set()
        self.hub.session["phase"] = "SESSION_PHASE_FAILED"
        self.hub.events = [START] * 129 + [assistant("committed"), DONE]
        self.assertEqual((await self.observe()).answer, "committed")
        self.assertEqual(
            [c for c, _ in self.hub.calls],
            [
                "GetSession",
                "StartSession",
                "GetSession",
                "GetEvents",
                "GetEvents",
                "CloseSession",
            ],
        )

    async def test_idle_without_completion_and_owner_stop(self):
        self.hub.session["activeTurnId"] = "active"
        stop = CancellationToken()
        waiting = asyncio.create_task(self.observe(stop))
        await asyncio.wait_for(self.hub.polled.wait(), 3)
        self.assertFalse(waiting.done())
        stop.cancel()
        self.assertEqual((await waiting).state, "interrupted")
        self.assertIn(
            (
                "CancelTurn",
                dict(sessionId=self.hub.session["sessionId"], turnId="active"),
            ),
            self.hub.calls,
        )
        self.assertEqual(self.hub.calls[-2][0], "CloseSession")
