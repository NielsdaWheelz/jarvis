import json
import tempfile
import unittest
from base64 import urlsafe_b64encode
from pathlib import Path
from unittest.mock import Mock
from uuid import UUID

from llm_tools.schema import compile_schema, strict_encode

from jarvis.agent_control import AgentController, decode_agent_reply
from jarvis.agent_tools import (
    AgentListInput,
    AgentListResult,
    SessionRef,
    WireInventory,
    agent_family,
)

HOST = "mh-0123456789abcdef0123456789abcdef"


def inventory(*, foreground: bool | None = None) -> dict:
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
        raw_panes = []
        foreground_fields = {}
        if foreground is not None and name == "shell":
            opened = {
                "kind": "terminal",
                "paneId": target["paneId"],
                "generation": target["generation"],
            }
            foreground_fields = (
                {"foreground": "vim"} if foreground else {"foregroundUnknown": True}
            )
            raw_panes = [
                {
                    "paneId": target["paneId"],
                    "generation": target["generation"],
                    "windowId": "@1",
                    "windowIndex": 0,
                    "paneIndex": 0,
                    "cwd": "/home/niels/project",
                    "command": "bash",
                    **foreground_fields,
                }
            ]
        elif foreground is not None and name == "future surface":
            del target["generation"]
            target["root"] = "1234.5678"
            opened = {"kind": "direct", "target": target}
            binding["kind"] = "imported"
            del binding["value"]["generation"]
            binding["value"]["birth"] = target["root"]
            foreground_fields = (
                {"foreground": "codex"} if foreground else {"foregroundUnknown": True}
            )
        ref = {
            **{k: target[k] for k in ("generation", "conversationId") if k in target},
            "machine": HOST,
            **{
                k: target[k]
                for k in ("tmuxId", "identityToken", "paneId", "root")
                if k in target
            },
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
            {k: v for k, v in ref.items() if k not in {"paneId", "generation", "root"}}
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
            **foreground_fields,
            "terminalStatus": {
                "source": "terminal",
                "reason": "recognized",
                "activity": "idle",
                "interaction": "none",
            },
        }
        if raw_panes:
            row["rawPanes"] = raw_panes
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
                        "outstanding": 1,
                    },
                    "pending": [
                        {
                            "name": "not open",
                            "observed_at": "2026-12-07T20:00:00Z",
                            "slot": {"sessionId": str(UUID(int=10)), "revision": 1},
                            "state": {
                                "kind": "choose",
                                "value": {"reason": "select_exact_chat"},
                            },
                        }
                    ],
                    "ok": True,
                    "observedAt": "2026-12-07T20:00:00Z",
                    "recovery": {"state": "tracking"},
                    "profiles": profiles,
                    "sessions": sessions,
                }
            ],
        },
    }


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
        strict_encode(AgentListResult, compile_schema(AgentListResult), result)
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
            {"native": None, "managed": "settings_missing"},
        )
        self.assertEqual(
            peer.profiles[0].model_dump()["unavailable"],
            {"native": None, "managed": None},
        )
        self.assertIs(peer.terminal_unavailable, False)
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

    def test_unknown_provider_with_mismatched_target_is_invalid(self) -> None:
        payload = inventory()
        payload["result"]["peers"][0]["sessions"][2]["open"]["target"]["paneId"] = "%9"
        with self.assertRaisesRegex(ValueError, "session open names another pane"):
            decode_agent_reply(json.dumps(payload).encode(), WireInventory)

    def test_v0415_inventory_reports_owned_and_direct_foreground(self) -> None:
        for known in (True, False):
            with self.subTest(known=known):
                result = decode_agent_reply(
                    json.dumps(inventory(foreground=known)).encode(), WireInventory
                )
                assert isinstance(result, WireInventory)
                terminal, _, _, direct = result.peers[0].sessions or ()
                self.assertEqual(terminal.open_kind, "terminal")
                self.assertEqual(direct.open_kind, "direct")
                (pane,) = terminal.rawPanes
                for view, command in (
                    (terminal, "vim"),
                    (pane, "vim"),
                    (direct, "codex"),
                ):
                    self.assertEqual(view.foreground, command if known else None)
                    self.assertEqual(view.foregroundUnknown, not known)
