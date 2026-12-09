import hashlib
import json
import unittest
from pathlib import Path

from pydantic import ValidationError

from jarvis.agent_control import AgentController, decode_agent_reply
from jarvis.agent_tools import (
    ManagedManifest,
    ManagedSubject,
    WireOrchestrationResult,
    WireOrchestrationWait,
)


def _controller(store):
    return AgentController(
        cli_path=Path("/skid"),
        state_directory=Path("/skid-config"),
        actions=store,
        source_conversation_id="test",
        attachments=None,
    )


class ManagedBoundary(unittest.TestCase):
    def test_scoped_result_and_exact_bytes(self):
        address = {
            "enrollment": "d-" + "a" * 32,
            "host": "mh-" + "b" * 32,
            "conversation": {
                "provider": "Codex",
                "account": "a" * 64,
                "thread": "00000000-0000-0000-0000-000000000111",
            },
        }
        subject = {
            "kind": "input",
            "conversation": address,
            "key": {
                "storeIncarnation": "00000000-0000-0000-0000-000000000222",
                "id": "00000000-0000-0000-0000-000000000333",
            },
        }
        self.assertEqual(
            ManagedSubject.model_validate(subject).ref().split("/")[0], "in"
        )
        body = " \r\n漢字\n"
        binding = {
            "conversation": address,
            "writerEpoch": "00000000-0000-0000-0000-000000000444",
            "acceptedItem": "input-1",
            "receivingTurn": "run-2",
        }
        manifest = {
            "subject": subject,
            "input": subject,
            "digest": "a" * 64,
            "binding": binding,
            "result": {
                "state": "answered",
                "actualRoot": "run-2",
                "length": len(body.encode()),
                "sha256": hashlib.sha256(body.encode()).hexdigest(),
            },
        }

        def unpack(value, cls):
            return decode_agent_reply(
                json.dumps({"ok": True, "result": value}).encode(), cls
            )

        for error in (
            {"code": "unavailable", "dispatch": "unknown"},
            {
                "code": "refused",
                "dispatch": "not_sent",
                "actionId": subject["key"]["id"],
            },
        ):
            with self.assertRaises(ValueError):
                decode_agent_reply(
                    json.dumps({"ok": False, "error": error}).encode(),
                    WireOrchestrationWait,
                )
        self.assertEqual(
            unpack(
                {"manifest": manifest, "answer": body}, WireOrchestrationResult
            ).answer,
            body,
        )
        with self.assertRaises(ValidationError):
            unpack(
                {"manifest": manifest, "answer": body.rstrip()}, WireOrchestrationResult
            )
        with self.assertRaises(ValidationError):
            ManagedManifest.model_validate(
                {**manifest, "binding": {**binding, "receivingTurn": "another"}}
            )
        with self.assertRaises(ValidationError):
            unpack(
                {
                    "kind": "done",
                    "subject": subject,
                    "outcome": {"kind": "answered", "reason": "pretend"},
                },
                WireOrchestrationWait,
            )


class CustodyJourney(unittest.IsolatedAsyncioTestCase):
    async def test_observe_keeps_the_recorded_answer_and_attachments(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from uuid import uuid4

        from jarvis.agent_tools import (
            AGENT_MANAGED_REVISION,
            AgentActionEvidence,
            AgentAnswerInput,
            AgentManagedResult,
            AgentObserveInput,
            AgentTarget,
            AgentWriteTarget,
            LifecycleAuthority,
            ManagedTarget,
            SessionRef,
            WireAnswerReceipt,
        )

        job, epoch, question = uuid4(), uuid4(), uuid4()
        host = "mh-" + "b" * 32
        session = SessionRef(
            machine=host, conversationId=uuid4(), tmuxId="", identityToken=""
        )
        actor = ManagedTarget.model_validate(
            {
                "session": session,
                "paneId": "",
                "profile": "codex",
                "foreground": {"provider": "Codex", "pid": 12, "startIdentity": "1"},
                "account": "a" * 64,
                "thread": str(session.conversationId),
            }
        )
        target = AgentTarget(machine="desktop", handle=session.handle())
        captured = AgentWriteTarget(
            target=target,
            ref=actor.ref,
            managed_actor=actor,
            managed_epoch=epoch,
            managed_request_id="callback",
            lifecycle=LifecycleAuthority(
                protocol="lifecycle/4",
                host=host,
                enrollment="d-" + "a" * 32,
                storeIncarnation=str(uuid4()),
            ),
        )
        request = AgentAnswerInput(
            target=target,
            epoch=epoch,
            interactionId=question,
            answer="yes",
            attachments=(uuid4(), uuid4()),
        )
        receipt = WireAnswerReceipt.model_validate(
            {
                "actionId": job,
                "interactionId": question,
                "epoch": epoch,
                "state": "recorded",
                "nativeId": "callback",
                "attachments": [
                    {
                        "kind": "file",
                        "mediaType": "text/plain",
                        "name": name,
                        "length": 1,
                        "sha256": "c" * 64,
                    }
                    for name in ("second.txt", "first.txt")
                ],
            }
        )
        prior = AgentManagedResult(
            actionId=job,
            target=target,
            interactionId=question,
            state="recorded",
            nativeId=receipt.nativeId,
            attachments=receipt.attachments,
        )
        store = SimpleNamespace(
            get=AsyncMock(
                return_value=SimpleNamespace(
                    attempts=1,
                    tool_name="agent.answer",
                    agent_target=captured,
                    execution_contract=SimpleNamespace(
                        implementation_revision=AGENT_MANAGED_REVISION
                    ),
                    payload=request.model_dump(mode="json"),
                    status="succeeded",
                    result={
                        "tool_result": {
                            "type": "Success",
                            "value": prior.model_dump(mode="json"),
                        },
                        "control": AgentActionEvidence(observed=receipt).model_dump(
                            mode="json", exclude_none=True
                        ),
                    },
                )
            )
        )
        controller = _controller(store)
        with patch.object(controller, "call") as call:
            observed = await controller.observe(AgentObserveInput(actionId=job))
        self.assertEqual(observed.value, prior)
        self.assertEqual(observed.actual_attempts, 1)
        call.assert_not_awaited()

    async def test_lost_ack_reobserves_same_manifest_after_commit(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        from uuid import UUID

        from llm_agent_kernel import CancellationToken

        from jarvis.agent_tools import AgentPlacement, JobOutcome, WireOrchestrationAck

        address = {
            "enrollment": "d-" + "a" * 32,
            "host": "mh-" + "b" * 32,
            "conversation": {
                "provider": "Codex",
                "account": "a" * 64,
                "thread": "00000000-0000-0000-0000-000000000111",
            },
        }
        key = {
            "storeIncarnation": "00000000-0000-0000-0000-000000000222",
            "id": "00000000-0000-0000-0000-000000000333",
        }
        subject = ManagedSubject.model_validate(
            {"kind": "input", "conversation": address, "key": key}
        )
        body = "  reply \r\n"
        manifest = ManagedManifest.model_validate(
            {
                "subject": subject,
                "input": subject,
                "binding": {
                    "writerEpoch": key["id"],
                    "conversation": address,
                    "acceptedItem": "accepted",
                    "receivingTurn": "turn",
                },
                "digest": "c" * 64,
                "result": {
                    "state": "answered",
                    "actualRoot": "turn",
                    "length": len(body.encode()),
                    "sha256": hashlib.sha256(body.encode()).hexdigest(),
                },
            }
        )
        result = WireOrchestrationResult(manifest=manifest, answer=body)
        done = WireOrchestrationWait.model_validate(
            {
                "kind": "done",
                "subject": subject,
                "outcome": {"kind": "answered", "resultRef": subject},
            }
        )
        placement = AgentPlacement.model_validate(
            {
                "machine": "desktop",
                "machine_id": address["host"],
                "lifecycle": {
                    "protocol": "lifecycle/4",
                    "host": address["host"],
                    "enrollment": address["enrollment"],
                    "storeIncarnation": key["storeIncarnation"],
                },
            }
        )
        stored = SimpleNamespace(
            id=UUID(key["id"]),
            agent_placement=placement,
            payload={
                "machine": "desktop",
                "profile": "codex",
                "scratch": True,
                "brief": "work",
                "mode": "queue",
            },
        )
        journal = SimpleNamespace(
            submission="confirmed",
            outcome=None,
            managed=SimpleNamespace(subject=subject, manifest=None),
            native_result=None,
            ack_pending=False,
        )
        log = []

        class Store:
            async def finish_delegation(inner, job_id, observed, **kw):
                self.assertEqual(job_id, stored.id)
                self.assertEqual(observed, result)
                journal.outcome, journal.managed.manifest, journal.ack_pending = (
                    JobOutcome(state="answered", answer=observed.answer),
                    observed.manifest,
                    True,
                )
                log.append("commit_answer_and_wake")
                return journal

            async def acknowledge_delegation(inner, job_id):
                self.assertEqual(job_id, stored.id)
                journal.ack_pending = False
                log.append("record_ack")

        token = CancellationToken()

        async def call(argv, model, **options):
            self.assertEqual(argv[1], subject.ref())
            log.append(argv[0])
            if argv[0] == "wait":
                return done
            if argv[0] == "result":
                return result
            self.assertEqual(
                json.loads(options["text"]),
                manifest.model_dump(mode="json", exclude_none=True),
            )
            if log.count("ack") == 1:
                token.cancel()
                return None
            return WireOrchestrationAck(kind="acknowledged", subject=subject)

        controller = _controller(Store())
        runner = controller.delegations
        with (
            patch.object(controller, "call", side_effect=call),
            patch("jarvis.actions.delegation_state", return_value=journal),
        ):
            await runner._observe(stored, token, lambda: None)
            self.assertTrue(journal.ack_pending)
            await runner._observe(stored, CancellationToken(), lambda: None)
        self.assertEqual(
            log,
            ["wait", "result", "commit_answer_and_wake", "ack", "ack", "record_ack"],
        )

    async def test_withdrawn_queue_input_finishes_without_a_result_request(self):
        from types import SimpleNamespace
        from unittest.mock import AsyncMock, patch
        from uuid import uuid4

        from llm_agent_kernel import CancellationToken

        from jarvis.agent_tools import JobOutcome

        job = uuid4()
        address = {
            "enrollment": "d-" + "a" * 32,
            "host": "mh-" + "b" * 32,
            "conversation": {
                "provider": "Codex",
                "account": "a" * 64,
                "thread": str(uuid4()),
            },
        }
        subject = ManagedSubject.model_validate(
            {
                "kind": "input",
                "conversation": address,
                "key": {"storeIncarnation": str(uuid4()), "id": str(job)},
            }
        )
        receipt = WireOrchestrationWait.model_validate(
            {
                "kind": "done",
                "subject": subject,
                "outcome": {"kind": "interrupted", "reason": "withdrawn"},
            }
        )
        store = AsyncMock()
        store.finish_delegation.return_value = SimpleNamespace(ack_pending=False)
        controller = _controller(store)
        local = SimpleNamespace(
            id=job,
            agent_placement=SimpleNamespace(native_account=None, lifecycle=object()),
            payload={
                "machine": "fixture",
                "profile": "work",
                "scratch": True,
                "brief": "test",
                "mode": "queue",
            },
        )
        journal = SimpleNamespace(
            submission="addressed",
            outcome=None,
            managed=SimpleNamespace(subject=subject),
        )
        with (
            patch.object(controller, "call", return_value=receipt) as call,
            patch("jarvis.actions.delegation_state", return_value=journal),
        ):
            await controller.delegations._observe(
                local, CancellationToken(), lambda: None
            )
        self.assertEqual([args.args[0][0] for args in call.await_args_list], ["wait"])
        store.finish_delegation.assert_awaited_once_with(
            job,
            JobOutcome(state="interrupted", reason="withdrawn"),
            source_conversation_id="test",
        )
