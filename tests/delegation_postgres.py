"""Run with python -m tests.delegation_postgres URL on a disposable 0044 database."""

import asyncio
import json
import sys
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID, uuid4

from llm_agent_kernel import CancellationToken
from llm_tools import ParsedJson, RunBudgetState, raw_input_digest
from sqlalchemy import select

from jarvis import agent_control
from jarvis.action_contracts import read_contract
from jarvis.actions import ActionStore, delegation_state
from jarvis.activation import action_activation_verdicts
from jarvis.admission import JarvisOwner
from jarvis.agent_control import AgentController
from jarvis.db import (
    action,
    create_engine,
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
)
from jarvis.messages import MessageStore
from jarvis.native_cutover import (
    MaintenanceWork,
    NativeActivationDefect,
    require_native_data,
)
from jarvis.native_journal import PostgresNativeJournal, dispatch_reply
from jarvis.native_protocol import (
    NATIVE_OUTPUT_NAME,
    NATIVE_REQUEST_SCHEMA,
    JarvisNativeMessage,
)
from jarvis.native_runtime import NativeInputs
from jarvis.read_dispatch import ReadToolDispatcher
from jarvis.read_positions import PostgresReadRecorder
from jarvis.write_dispatch import WriteToolDispatcher
from tests.capture_retry import propose
from tests.test_delegation import DONE, REQUEST, START, Hub, assistant, main_plan


async def check(conn, hub):
    @asynccontextmanager
    async def transaction():
        async with conn.begin_nested():
            yield conn

    database = SimpleNamespace(begin=transaction, connect=transaction)
    owner = JarvisOwner(database, "1")
    actions = ActionStore(database)
    agents = AgentController(actions=actions, source_conversation_id="1")
    plan = main_plan(owner, agents)
    origin, attempt = uuid4(), uuid4()
    now = datetime.now(UTC)
    await conn.execute(
        message.insert().values(
            id=origin,
            role="owner",
            text="test",
            source="web",
            source_conversation_id="1",
            request_state="pending",
        )
    )
    await conn.execute(
        native_attempt.insert().values(
            id=attempt,
            conversation_id="1",
            owner_epoch=str(owner.token),
            attempt_seq=1,
            request_fingerprint="a" * 64,
            armed_at=now,
            request={
                "schema_version": NATIVE_REQUEST_SCHEMA,
                "output": {
                    "name": NATIVE_OUTPUT_NAME,
                    "schema": JarvisNativeMessage.model_json_schema(),
                },
            },
        )
    )
    await conn.execute(
        native_input_delivery.insert().values(
            attempt_id=attempt,
            message_id=origin,
            ordinal=1,
            delivery_id="input",
            mode="initial",
            state="sent",
            was_waking=True,
        )
    )
    cancellation = CancellationToken()
    memory = AsyncMock()
    journal = PostgresNativeJournal(
        database, definition=Mock(), plan=plan, owner=owner, memory=memory
    )
    dispatcher = WriteToolDispatcher(
        checkpoint=NativeInputs(
            owner=owner, store=Mock(), memory_cutoff=None, cancellation=cancellation
        ),
        owner_token=owner.token,
        actions=actions,
        workspace_writes=Mock(),
        workspace_grant=Mock(),
        attachments=AsyncMock(),
        mail_files=Mock(),
        read=ReadToolDispatcher(
            host_secrets=(),
            recorder=PostgresReadRecorder(database),
            memory=memory,
            cutoff=None,
        ),
        presence=Mock(),
        source_conversation_id="1",
        host_secrets=(),
        dispatch_lane=asyncio.Lock(),
    )

    async def dispatch(tool, *, cancelled=False, **arguments):
        binding = plan.catalog_view.binding(tool)
        value = binding.spec.input_type.model_validate(arguments)
        lineage = await propose(
            journal, attempt, origin, binding, value.model_dump(mode="json")
        )
        result = await dispatcher.dispatch(
            binding=binding,
            validated_input=value,
            plan=plan,
            lineage=replace(lineage, through_checkpoint=str(origin)),
            budgets=RunBudgetState(plan.profile.run_limits),
            cancellation=cancellation,
        )
        await journal.record_reply(lineage.invocation_id, dispatch_reply(result))
        if cancelled:
            assert result.result == {
                "type": "Failure",
                "error": {"type": "HostRejected", "code": "action_was_cancelled"},
            }
            stopped = await actions.get(UUID(result.host_ref))
            assert stopped.status == "cancelled" and stopped.attempts == 0
            assert len(stopped.payload["brief"].encode()) == 270_000
            (receipt,) = await actions.publish_outcomes(
                action_ids=(stopped.id,), source_conversation_id="1"
            )
            wake = await conn.scalar(
                select(message.c.text).where(message.c.id == receipt.message_id)
            )
            assert receipt.inserted and len(wake.encode()) < 1024
            assert json.loads(wake)["result"] == stopped.result
            return
        assert result.result["type"] == "Success", result
        return result.result["value"]

    hosts = (await dispatch("agent.list"))["hosts"]
    assert hosts[0]["host_id"] == REQUEST.host_id
    assert hosts[0]["profiles"][0]["profile_key"] == REQUEST.profile_key
    args = dict(
        request_ref=str(origin),
        existing_action_ref=None,
        arguments=REQUEST.model_dump(),
    )

    async def control(kind):
        await MessageStore(database).submit(
            uuid4(), kind, (), control=kind, scope="1", spool=Path(".")
        )

    # Pause after insertion, or after the executor's initial read but before
    # the recorder locks the row. Neither path may enter a cancelled action.
    cancel_args = dict(args, arguments=dict(args["arguments"], brief="x" * 270_000))
    for method in ("insert", "get"):
        original = getattr(actions, method)

        async def pause_after(*a, original=original, **kw):
            stored = await original(*a, **kw)
            if stored.status == "queued":
                await control("pause")
            return stored

        async with conn.begin_nested() as savepoint:
            with patch.object(actions, method, pause_after):
                await dispatch("agent.delegate", cancelled=True, **cancel_args)
            assert not await actions.active_delegations(source_conversation_id="1")
            await savepoint.rollback()

    with patch.object(agents.delegations, "notify_changed") as notify:
        job = UUID((await dispatch("agent.delegate", **args))["job_id"])
        notify.assert_called_once_with()
    ((queued, stopped),) = await actions.active_delegations(source_conversation_id="1")
    assert not stopped and queued.id == job
    assert queued.current_execution_contract.agent_placement == REQUEST.placement
    assert delegation_state(queued).outcome is None
    assert "agent_target" not in queued.execution_contract.as_json()

    big = "x" * (16 * 1024**2 + 1)
    hub.events = (
        [START]
        + [{"usageUpdated": {}}] * 128
        + [
            assistant("ok\0done"),
            assistant(big),
            DONE,
            {"error": {}},
        ]
    )

    async def run():
        shutdown = CancellationToken()
        await asyncio.wait_for(
            agents.delegations.run(
                shutdown,
                paused=AsyncMock(return_value=False),
                plan=plan,
                on_event=shutdown.cancel,
            ),
            timeout=30,
        )

    async with conn.begin_nested() as savepoint:
        await conn.execute(
            message.update()
            .where(message.c.id == origin)
            .values(request_state="stopped", processed_at=now)
        )
        await run()
        assert (
            delegation_state(await actions.get(job)).outcome.reason == "owner_stopped"
        )
        assert not hub.started.is_set()
        await savepoint.rollback()

    # A quick resume restores the origin to pending before the lookup returns.
    # No observer notification is needed for the launch check to see the pause.
    async with conn.begin_nested() as savepoint:
        hub.lookup.clear()
        hub.lookup_release.clear()
        pending = asyncio.create_task(run())
        await asyncio.wait_for(hub.lookup.wait(), 2)
        await control("pause")
        await control("resume")
        hub.lookup_release.set()
        await pending
        assert not hub.started.is_set()
        assert (
            delegation_state(await actions.get(job)).outcome.reason == "owner_stopped"
        )
        await savepoint.rollback()

    # The close can commit even when the wake rolls back the Jarvis transaction.
    with patch(
        "jarvis.actions.append_waking_input", side_effect=RuntimeError("lost wake")
    ):
        try:
            await run()
        except* RuntimeError as exc:
            assert str(exc.exceptions[0]) == "lost wake"
    assert hub.calls[-1][0] == "CloseSession"
    assert hub.session["clientLaunchKey"] == str(job)
    assert (await actions.get(job)).status == "queued"
    await run()
    finished = await actions.get(job)
    assert finished.status == "succeeded"
    assert set(finished.result) == {"registration_receipt", "outcome"}
    assert delegation_state(finished).outcome.answer == "ok�done" + big
    assert not await actions.active_delegations(source_conversation_id="1")
    assert not await actions.unreported_terminal(source_conversation_id="1")
    (wake,) = (
        await conn.scalars(select(message.c.text).where(message.c.source == "action"))
    ).all()
    assert "ok�done" in wake and "answer_shortened" in wake

    async def findings():
        return await action_activation_verdicts(
            actions,
            plan,
            source_conversation_id="1",
            cleared_old_mail=frozenset(),
            authority=None,
            work=MaintenanceWork(None, (), False, (), ()),
        )

    async def read(**selection):
        page = await dispatch(
            "receipt.read",
            request_ref=str(origin),
            selection=dict(selection, offset=0, max_bytes=4096, expected_digest=None),
        )
        return page["text"]

    old_args = dict(args, arguments={})
    contract = dict(
        queued.execution_contract.as_json(),
        input_digest=raw_input_digest(ParsedJson(old_args)),
        agent_target=None,
    )
    del contract["agent_placement"]
    binding = plan.catalog_view.binding("work.create")
    work_args = dict(args, arguments={"title": "test", "content": "body"})
    work = dict(
        contract,
        tool_contract_revision=binding.spec.tool_contract_revision,
        implementation_revision=binding.implementation_revision,
        policy_revision=binding.policy_revision,
        input_digest=raw_input_digest(ParsedJson(work_args)),
    )
    assert "agent_target" not in read_contract(work, "work.create").as_json()
    assert work["agent_target"] is None
    try:
        read_contract(dict(work, agent_target={}), "work.create")
    except ValueError:
        pass
    else:
        raise AssertionError("non-null worker target accepted on a work action")
    for revision, verdict in (("old", "binding"), (plan.plan_revision, "compatible")):
        async with conn.begin_nested() as savepoint:
            await conn.execute(
                action.insert().values(
                    id=uuid4(),
                    tool_name="work.create",
                    status="queued",
                    origin_message_id=origin,
                    arguments=work_args,
                    execution_contract=dict(work, plan_revision=revision),
                )
            )
            assert (await findings())[0].verdict == verdict
            await savepoint.rollback()

    for tool, revision in (
        ("agent.text", 14),
        ("agent.delegate", 18),
        ("agent.start", 19),
    ):
        async with conn.begin_nested() as savepoint:
            await conn.execute(
                action.insert().values(
                    id=uuid4(),
                    tool_name=tool,
                    status="queued",
                    origin_message_id=origin,
                    arguments=old_args,
                    execution_contract=dict(
                        contract,
                        implementation_revision=f"jarvis-agent-control-v{revision}",
                    ),
                )
            )
            try:
                await require_native_data(database, conversation_id="1")
            except NativeActivationDefect as exc:
                assert "retired action" in str(exc)
            else:
                raise AssertionError(tool)
            await savepoint.rollback()

    success = {"type": "Success", "value": {"recorded": True}}
    old_job = uuid4()
    for tool, revision, status, result in (
        (
            "agent.delegate",
            "jarvis-agent-control-v18",
            "succeeded",
            {
                "registration_receipt": {"job_id": str(old_job), "state": "accepted"},
                "machine": "old-host",
                "terminal": {"handle": "t-0123456789abcdef"},
                "ack_pending": False,
                "outcome": {"state": "answered", "answer": "retained"},
            },
        ),
        (
            "agent.start",
            "jarvis-agent-control-v19",
            "succeeded",
            {
                "tool_result": success,
                "control": {"type": "agent_control_v5"},
            },
        ),
        (
            "agent.start",
            "jarvis-agent-control-v19",
            "uncertain",
            {
                "type": "agent_uncertainty_v1",
                "evidence_code": "unknown",
                "recorded_at": now.isoformat(),
                "control": {
                    "type": "agent_control_v5",
                    "observed": {"code": "lost", "dispatch": "unknown"},
                },
            },
        ),
        ("work.create", "jarvis-work-create-v4", "succeeded", success),
    ):
        key = old_job if tool == "agent.delegate" else uuid4()
        invocation = uuid4()
        frozen = dict(contract, implementation_revision=revision)
        if tool == "agent.start":
            frozen.update(
                agent_target={"legacy": True},
                replay_policy="BilledOnce",
                max_attempts=1,
            )
        await conn.execute(
            action.insert().values(
                id=key,
                tool_name=tool,
                status=status,
                result=result,
                completed_at=now,
                origin_message_id=origin,
                arguments=old_args,
                execution_contract=frozen,
            )
        )
        if key == old_job:
            assert (await findings())[0].verdict == "retired_pending_events"
        ordinal = 1 + max(await conn.scalars(select(native_invocation.c.ordinal)))
        await conn.execute(
            native_invocation.insert().values(
                id=invocation,
                attempt_id=attempt,
                ordinal=ordinal,
                native_call_id=str(invocation),
                request_message_id=origin,
                tool_id=tool,
                proposal_digest="a" * 64,
                proposal={"arguments": old_args, "input_ids": [str(origin)]},
                frozen_contract={"effect": "Write"},
                validation="accepted",
                action_id=key,
                reply_recorded_at=now,
                reply_receipt={"type": "tool_result_ref"},
            )
        )
        public = json.loads(
            await read(kind="open", invocation_id=str(invocation), part="result")
        )
        if key == old_job:
            assert public["value"]["answer"] == "retained"
            assert public["value"]["terminal"]["machine"] == "old-host"
            assert await read(kind="worker_answer", job_id=str(key)) == "retained"
        elif status == "uncertain":
            assert public["error"]["observed"] == {
                "code": "lost",
                "dispatch": "unknown",
            }
        else:
            assert public == success
    await require_native_data(database, conversation_id="1")
    assert all(item.verdict == "compatible" for item in await findings())
    await dispatcher.close()


async def main(url):
    engine = create_engine(url)
    try:
        with TemporaryDirectory(dir="/tmp") as root:
            path = str(Path(root) / "sock")
            hub = Hub()
            async with (
                await asyncio.start_unix_server(hub.serve, path),
                engine.connect() as conn,
            ):
                await conn.begin()
                with patch.object(agent_control, "SKID_SOCKET", path):
                    await check(conn, hub)
    finally:
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main(sys.argv[1]))
