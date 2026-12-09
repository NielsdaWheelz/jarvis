import json
import tempfile
import unittest
from base64 import urlsafe_b64encode
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock
from uuid import UUID

from jarvis.agent_control import (
    AgentController,
    classify_agent_receipt,
    decode_agent_reply,
)
from jarvis.agent_tools import (
    AgentCloseInput,
    AgentListInput,
    AgentTarget,
    AgentWriteTarget,
    ManagedAddress,
    ObservedSession,
    SessionRef,
    WireCloseReport,
    WireInventory,
    agent_family,
)

HOST = "mh-0123456789abcdef0123456789abcdef"


def inventory() -> dict:
    profiles = [
        {"key": "shell", "label": "Shell", "interfaces": ["native"]},
        {
            "key": "codex",
            "label": "Codex",
            "provider": "Codex",
            "interfaces": ["native", "managed", "future-mode"],
        },
        {
            "key": "claude",
            "label": "Claude",
            "provider": "Claude",
            "interfaces": ["managed"],
        },
        {
            "key": "agy",
            "label": "Antigravity",
            "provider": "Antigravity",
            "interfaces": ["native"],
            "unavailable": {
                "managed": "settings_missing",
                "future-mode": "future_reason",
            },
            "nativeAssignment": True,
        },
        {
            "key": "future",
            "label": "Future agent",
            "provider": "Fictional",
            "interfaces": ["native", "managed"],
        },
        {
            "key": "pending",
            "label": "Pending enrollment",
            "provider": "Antigravity",
            "interfaces": [],
        },
    ]
    store = str(UUID(int=1))
    enrolled = "d-" + "a" * 32
    server = "v1-" + "a" * 32 + ".12.34"
    sessions = []
    for name, opened, provider in (
        ("shell", {"kind": "external"}, None),
        ("codex", {"kind": "managed"}, "Codex"),
        ("future", {"kind": "managed"}, "Fictional"),
        (
            "future surface",
            {"kind": "future-surface", "sourceId": "readable-extension"},
            None,
        ),
    ):
        index = len(sessions) + 1
        if opened["kind"] == "managed":
            target = {
                "conversationId": f"5e0e4f92-3d34-43b8-a7a4-a0f25709654{index}",
                "tmuxId": "",
                "identityToken": "",
                "paneId": "",
            }
            opened["target"] = target
            binding = {
                "kind": "managed",
                "value": {
                    "conversation": target["conversationId"],
                    "account": {"kind": "subscriber", "value": {"scope": "b" * 64}},
                    "epoch": str(UUID(int=4)),
                },
            }
        else:
            target = {
                "tmuxId": f"${index}",
                "identityToken": f"{server}.{index}",
                "generation": str(UUID(int=index + 20)),
                "paneId": f"%{index}",
            }
            binding = {
                "kind": "owned",
                "value": {
                    "server": server,
                    "session": target["identityToken"],
                    "pane": target["paneId"],
                    "generation": target["generation"],
                },
            }
        ref = {
            **{k: target[k] for k in ("generation", "conversationId") if k in target},
            "machine": HOST,
            **{k: target[k] for k in ("tmuxId", "identityToken", "paneId")},
        }
        live = {
            "address": {
                "enrollment": enrolled,
                "host": HOST,
                "instance": str(UUID(int=index + 30)),
            },
            "binding": binding,
        }
        encoded = json.dumps(
            {"kind": "live", "value": live}, separators=(",", ":")
        ).encode()
        lifetime = SessionRef.model_validate(
            {k: v for k, v in ref.items() if k not in {"paneId", "generation"}}
        )
        row = {
            "slot": {"sessionId": str(UUID(int=index + 40)), "revision": 8},
            "scope": {"profile": "codex", "provider": "Codex", "account": "b" * 64},
            "surface": "chat" if binding["kind"] == "managed" else "terminal",
            "readiness": "ready",
            "liveTargets": [live],
            "closeRef": f"s2c.{store}.s2."
            + urlsafe_b64encode(encoded).decode().rstrip("="),
            "name": name,
            "nameMode": "automatic",
            "open": opened,
            "activePaneId": target["paneId"],
            "ref": urlsafe_b64encode(json.dumps(ref, separators=(",", ":")).encode())
            .decode()
            .rstrip("="),
            "terminalHandle": lifetime.handle(),
            "attachedClients": 0,
            "terminalStatus": {
                "source": "terminal",
                "reason": "recognized",
                "activity": "idle",
                "interaction": "none",
            },
        }
        if provider is not None:
            row["agent"] = {
                "provider": provider,
                "profile": name,
                "pid": index,
                "startIdentity": "10",
            }
        sessions.append(row)
    return {
        "ok": True,
        "result": {
            "partial": False,
            "peers": [
                {
                    "label": "fixture",
                    "machine": HOST,
                    "lifecycleAuthority": {
                        "host": HOST,
                        "enrollment": enrolled,
                        "storeIncarnation": store,
                        "protocol": "lifecycle/4",
                        "checkout": "checkout/2",
                    },
                    "current": {"epoch": str(UUID(int=2)), "revision": 7},
                    "counts": {
                        "chats": 2,
                        "shells": 0,
                        "terminals": 2,
                        "outstanding": 0,
                    },
                    "ok": True,
                    "observedAt": "2026-12-07T20:00:00Z",
                    "recovery": {"state": "tracking"},
                    "profiles": profiles,
                    "sessions": sessions,
                }
            ],
        },
    }


def current_inventory() -> dict:
    payload = inventory()
    peer = payload["result"]["peers"][0]
    session = peer["sessions"][1]
    peer["sessions"] = [session]
    op = {
        "storeIncarnation": peer["lifecycleAuthority"]["storeIncarnation"],
        "id": str(UUID(int=6)),
    }
    peer["pending"] = [
        {
            "name": "same title",
            "observed_at": peer["observedAt"],
            "scope": session["scope"],
            "slot": {"sessionId": str(UUID(int=i + 10)), "revision": 1},
            "state": {"kind": kind, "value": v},
        }
        for i, (kind, v) in enumerate(
            (
                ("opening", {"operation": op}),
                ("choose", {"reason": "select_exact_chat"}),
                ("blocked", {"reason": "runtime_unavailable"}),
                ("unverified", {"operation": op, "reason": "waiting_for_writer"}),
            )
        )
    ]
    peer["counts"] = {"chats": 1, "shells": 0, "terminals": 0, "outstanding": 4}
    peer["recovery"] = {
        "state": "recovered",
        "savedAt": peer["observedAt"],
        "resume": {"requestedPanes": 0, "skippedAgentPanes": 3},
    }
    return payload


class SkidInventoryTest(unittest.IsolatedAsyncioTestCase):
    async def test_mixed_inventory_preserves_rows_and_filters_actions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "fixture.json").write_text(json.dumps(inventory()))
            cli = root / "skid"
            cli.write_text('#!/bin/sh\ncat "$(dirname "$0")/fixture.json"\n')
            cli.chmod(0o700)
            controller = AgentController(
                cli_path=cli,
                state_directory=root,
                actions=Mock(),
                source_conversation_id="fixture",
                attachments=Mock(),
            )
            family = agent_family(controller)
            self.assertIn("agent.list", {spec.id for spec in family.declarations})
            result = (await controller.list(AgentListInput())).value
        (peer,) = result.peers
        self.assertEqual(
            {p.key: p.interfaces for p in peer.profiles},
            {
                "shell": ("native",),
                "codex": ("native", "managed"),
                "claude": ("managed",),
                "agy": ("native",),
                "future": (),
                "pending": (),
            },
        )
        self.assertEqual(
            peer.profiles[3].model_dump()["unavailable"],
            {"managed": "settings_missing"},
        )
        self.assertNotIn("unavailable", peer.profiles[0].model_dump())
        self.assertEqual(peer.profiles[4].label, "Future agent")
        self.assertEqual(
            {s.name: s.open for s in peer.sessions},
            {
                "shell": "external",
                "codex": "managed",
                "future": "unsupported",
                "future surface": "unsupported",
            },
        )

    def test_current_distinguishes_recovery_slots_from_live_targets(self) -> None:
        reply = decode_agent_reply(
            json.dumps(current_inventory()).encode(), WireInventory
        )
        (peer,) = reply.peers
        self.assertEqual(
            [s.state.kind for s in peer.pending],
            ["opening", "choose", "blocked", "unverified"],
        )
        self.assertEqual([s.name for s in peer.sessions], ["codex"])
        self.assertEqual(len(peer.sessions[0].liveTargets), 1)

    def test_recovery_rejects_mixed_authority(self) -> None:
        for bad in (
            "pending_target",
            "foreign_close",
            "duplicate_slot",
            "false_count",
            "scoped_open",
        ):
            with self.subTest(bad=bad):
                payload = current_inventory()
                peer = payload["result"]["peers"][0]
                session = peer["sessions"][0]
                if bad == "pending_target":
                    peer["pending"][1]["state"]["value"]["target"] = session[
                        "liveTargets"
                    ][0]
                elif bad == "foreign_close":
                    session["closeRef"] = session["closeRef"].replace(
                        str(UUID(int=1)), str(UUID(int=7)), 1
                    )
                elif bad == "duplicate_slot":
                    peer["pending"][0]["slot"] = session["slot"]
                elif bad == "false_count":
                    peer["counts"]["outstanding"] += 1
                else:
                    peer["pending"][0]["state"]["kind"] = "open"
                with self.assertRaises(ValueError):
                    decode_agent_reply(json.dumps(payload).encode(), WireInventory)

    def test_managed_info_binds_offered_subjects_to_live_actor(self) -> None:
        peer = current_inventory()["result"]["peers"][0]
        row = peer["sessions"][0]
        live = row["liveTargets"][0]
        epoch = live["binding"]["value"]["epoch"]
        thread = row["open"]["target"]["conversationId"]
        address = ManagedAddress.model_validate(
            {
                "host": HOST,
                "enrollment": live["address"]["enrollment"],
                "conversation": {
                    "provider": "Codex",
                    "account": "b" * 64,
                    "thread": thread,
                },
            }
        )
        actor = {
            "session": {
                "machine": HOST,
                "conversationId": thread,
                "tmuxId": "",
                "identityToken": "",
            },
            "paneId": "",
            "foreground": {"provider": "Codex", "pid": 2, "startIdentity": "10"},
            "profile": "codex",
            "account": "b" * 64,
            "thread": thread,
        }
        body = {
            "label": peer["label"],
            "machine": HOST,
            "observedAt": peer["observedAt"],
            "session": row,
            "managed": {
                "epoch": epoch,
                "target": actor,
                "currentRoot": "turn-1",
                "savedRef": address.ref(),
                "runningTurnRef": f"turn/{address.ref()}/{epoch}/dHVybi0x",
                "orchestrationModes": ["independent", "steer"],
            },
        }
        view = ObservedSession.model_validate(body)
        self.assertTrue(view.matches_managed_actor())
        self.assertEqual(view.managed.savedRef, address.ref())
        for field, bad in (
            (
                "savedRef",
                address.model_copy(update={"enrollment": "d-" + "e" * 32}).ref(),
            ),
            ("runningTurnRef", f"turn/{address.ref()}/{epoch}/b3RoZXI"),
        ):
            with self.subTest(field=field), self.assertRaises(ValueError):
                ObservedSession.model_validate(
                    {**body, "managed": {**body["managed"], field: bad}}
                )

    async def test_close_only_sends_original_current_reference(self) -> None:
        peer = current_inventory()["result"]["peers"][0]
        row = peer["sessions"][0]
        target = AgentTarget(machine=peer["label"], handle=row["terminalHandle"])
        value = AgentCloseInput(target=target)
        effect_id = UUID(int=31)
        context = SimpleNamespace(effect_id=effect_id, position=effect_id)
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            cli = root / "skid"
            cli.write_text(
                '#!/bin/sh\ncd "$(dirname "$0")" || exit 1\n'
                'case "$3" in\n'
                "info) cat info.json;;\n"
                'close) printf "%s\\n" "$@" > close.argv; cat close.json;;\n'
                "*) exit 2;;\nesac\n"
            )
            cli.chmod(0o700)
            (root / "info.json").write_text(
                json.dumps(
                    {
                        "ok": True,
                        "result": {
                            "label": peer["label"],
                            "machine": HOST,
                            "observedAt": peer["observedAt"],
                            "session": row,
                        },
                    }
                )
            )
            (root / "close.json").write_text(
                json.dumps(
                    {
                        "ok": True,
                        "operation": peer["lifecycleAuthority"]["storeIncarnation"]
                        + "."
                        + str(effect_id),
                        "result": {
                            "root": row["liveTargets"][0]["address"],
                            "phase": "closed",
                            "effect": {
                                "phase": "closed",
                                "writer": "provider_released",
                                "exitProof": "worker/ended",
                            },
                        },
                        "message": "closed",
                    }
                )
            )
            journal = AsyncMock()
            controller = AgentController(
                cli_path=cli,
                state_directory=root,
                actions=journal,
                source_conversation_id="fixture",
                attachments=Mock(),
            )
            capture = await controller.locate("agent.close", value)
            self.assertEqual(capture.close_ref, row["closeRef"])
            journal.get.return_value = SimpleNamespace(agent_target=capture)
            result = (await controller.close(value, context)).value
            self.assertEqual(result.terminal, "closed")
            self.assertEqual(
                (root / "close.argv").read_text().splitlines(),
                ["--config", str(root), "close", "--ref", row["closeRef"], "--json"],
            )
            journal.stage_agent_control.assert_awaited_once()

    def test_leaf_close_binds_returned_store_and_instance(self) -> None:
        peer = current_inventory()["result"]["peers"][0]
        row = peer["sessions"][0]
        target = row["liveTargets"][0]
        store = peer["lifecycleAuthority"]["storeIncarnation"]
        op = str(UUID(int=30))
        capture = AgentWriteTarget(
            target=AgentTarget(machine=peer["label"], handle=row["terminalHandle"]),
            ref=row["ref"],
            close_ref=row["closeRef"],
        )

        def receipt(ok, result, incarnation=store):
            reply = decode_agent_reply(
                json.dumps(
                    {
                        "ok": ok,
                        "operation": incarnation + "." + op,
                        "result": {"root": target["address"], **result},
                        "message": "close",
                    }
                ).encode(),
                WireCloseReport,
            )
            return reply.receipt(capture, False)

        closed = {
            "phase": "closed",
            "effect": {
                "phase": "closed",
                "writer": "provider_released",
                "exitProof": "worker/process/ended",
            },
        }
        self.assertEqual(receipt(True, closed).terminal, "closed")
        refused = receipt(
            False, {"phase": "refused", "reason": "selected_login_required"}
        )
        self.assertEqual(
            (refused.code, refused.dispatch), ("selected_login_required", "not_sent")
        )
        plan = {
            "id": op,
            "digest": "a" * 64,
            "members": [{"target": target, "incarnation": store}],
        }
        proposal = receipt(False, {"phase": "needs_confirmation", "plan": plan})
        self.assertEqual(proposal.code, "BranchConfirmationRequired")
        with self.assertRaises(ValueError):
            receipt(
                False,
                {
                    "phase": "needs_confirmation",
                    "plan": {**plan, "runAs": {"kind": "selectedLogin", "value": {}}},
                },
            )
        unresolved = receipt(
            False, {"phase": "unresolved", "reason": "dispatch_unconfirmed"}
        )
        self.assertEqual(
            (unresolved.terminal, unresolved.interrupt), ("unknown", "not_sent")
        )
        for result, store_id in (
            (
                {
                    **closed,
                    "root": {**target["address"], "instance": str(UUID(int=55))},
                },
                store,
            ),
            (closed, str(UUID(int=56))),
            (
                {
                    "phase": "closed",
                    "effect": {
                        "phase": "closed",
                        "terminal": "closed",
                        "exitProof": "outer",
                    },
                },
                store,
            ),
            ({**closed, "plan": plan}, store),
        ):
            with (
                self.subTest(result=result, store=store_id),
                self.assertRaises(ValueError),
            ):
                receipt(True, result, store_id)

    def test_observed_outer_close_keeps_terminal_proof_and_unconfirmed_exit(
        self,
    ) -> None:
        peer = inventory()["result"]["peers"][0]
        row = peer["sessions"][0]
        live = row["liveTargets"][0]
        addr = AgentTarget(machine=peer["label"], handle=row["terminalHandle"])
        capture = AgentWriteTarget(
            target=addr, ref=row["ref"], close_ref=row["closeRef"]
        )
        action = UUID(int=77)
        key = f"{peer['lifecycleAuthority']['storeIncarnation']}.{action}"
        effect = {
            "phase": "unresolved",
            "reason": "conversation_exit_unconfirmed",
            "interrupt": "written",
            "terminal": "outer_closed",
            "exitProof": "tmux_session_closed/exact",
        }

        def observe(bits):
            report = decode_agent_reply(
                json.dumps(
                    {
                        "ok": False,
                        "operation": key,
                        "result": {
                            "root": live["address"],
                            "phase": "unresolved",
                            "effect": bits,
                        },
                        "message": "terminal closed · conversation exit unconfirmed",
                    }
                ).encode(),
                WireCloseReport,
            )
            return report.receipt(capture, False)

        observed = observe(effect)
        projected = classify_agent_receipt(
            "close",
            AgentCloseInput(target=addr),
            observed,
            capture=capture,
            action_id=action,
        )
        self.assertEqual(
            (projected.code, projected.dispatch, projected.close.terminal),
            ("conversation_exit_unconfirmed", "sent", "closed"),
        )
        self.assertEqual(observed.operation.key(), key)
        self.assertEqual(observe({**effect, "exitProof": ""}).terminal, "unknown")

    def test_inventory_requires_exactly_one_live_target(self) -> None:
        for n in (0, 2):
            with self.subTest(count=n):
                payload = current_inventory()
                row = payload["result"]["peers"][0]["sessions"][0]
                row["liveTargets"] = row["liveTargets"] * n
                with self.assertRaises(ValueError):
                    decode_agent_reply(json.dumps(payload).encode(), WireInventory)

    def test_unknown_provider_with_mismatched_target_is_invalid(self) -> None:
        payload = inventory()
        payload["result"]["peers"][0]["sessions"][2]["open"]["target"]["paneId"] = "%9"
        with self.assertRaisesRegex(ValueError, "session open names another pane"):
            decode_agent_reply(json.dumps(payload).encode(), WireInventory)
