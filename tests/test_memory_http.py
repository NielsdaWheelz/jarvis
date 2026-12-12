"""Verify memory guidance over the authenticated MCP endpoint."""

import unittest
from hashlib import sha256
from typing import Any
from unittest.mock import Mock

from fastapi.testclient import TestClient
from universal_memory.policy import NOTICE

from jarvis.memory_config import MemoryConfig, MemoryLane, Processors
from jarvis.memory_http import create_memory_app
from jarvis.memory_service import MemoryService


class MemoryMCPGuidanceTests(unittest.TestCase):
    def setUp(self) -> None:
        bearer = "jmem_" + "0" * 64
        origin = "http://localhost:8080"
        config = MemoryConfig(
            recipients=("macbook:codex-personal",),
            processors=Processors(openai_embedding_project=None, codex_account=None),
            lanes=(
                MemoryLane(
                    machine="macbook",
                    account="codex-personal",
                    provider="codex",
                    connect=True,
                    client_bearer_sha256=sha256(bearer.encode()).hexdigest(),
                ),
            ),
            capture_bearer_sha256={},
            origins=(origin,),
        )
        self.client = self.enterContext(
            TestClient(
                create_memory_app(Mock(spec=MemoryService), config),
                base_url=origin,
                headers={
                    "Authorization": f"Bearer {bearer}",
                    "Accept": "application/json, text/event-stream",
                },
            )
        )

    def rpc(
        self,
        method: str,
        params: dict[str, Any],
        *,
        headers: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        response = self.client.post(
            "/v1/mcp/",
            json={"jsonrpc": "2.0", "id": 1, "method": method, "params": params},
            headers=headers,
        )
        self.assertEqual(response.status_code, 200, response.text)
        payload = response.json()
        self.assertIn("result", payload, payload)
        return payload["result"]

    def initialize(self) -> dict[str, Any]:
        return self.rpc(
            "initialize",
            {
                "protocolVersion": "2025-11-25",
                "capabilities": {},
                "clientInfo": {"name": "test", "version": "1"},
            },
        )

    def test_initialize_advertises_bounded_instructions(self) -> None:
        instructions = self.initialize()["instructions"]
        self.assertTrue(instructions.strip())
        first_line = instructions.splitlines()[0]
        for term in ("memory_view", "provenance", "archived text"):
            self.assertIn(term, first_line)
        self.assertLessEqual(len(first_line), 200)
        self.assertLessEqual(len(instructions), 3500)

    def test_discover_advertises_the_same_instructions(self) -> None:
        version = "2026-07-28"
        result = self.rpc(
            "server/discover",
            {
                "_meta": {
                    "io.modelcontextprotocol/protocolVersion": version,
                    "io.modelcontextprotocol/clientCapabilities": {},
                }
            },
            headers={"MCP-Protocol-Version": version, "MCP-Method": "server/discover"},
        )
        self.assertEqual(result["instructions"], self.initialize()["instructions"])

    def test_tools_list_includes_view_and_save_operating_rules(self) -> None:
        result = self.rpc("tools/list", {})
        descriptions = {tool["name"]: tool["description"] for tool in result["tools"]}
        view = descriptions["memory_view"].lower()
        for rule in (
            "returned cursor unchanged",
            "until it is null",
            "every cursor page of one snapshot",
            "stale_view means discard its pages and start a new view",
            "ready coverage does not prove capture is caught up",
        ):
            self.assertIn(rule, view)
        save = descriptions["memory_save_note"]
        for rule in (
            "concise durable conclusions",
            "omit transcript copies, re-saved recall, secrets and hidden reasoning",
            "report success only after a valid receipt",
            "a missing receipt does not prove absence",
            "one submission_id per new note",
            "same submission_id and identical arguments",
            "including native_conversation_id, on every retry",
            "duplicate",
            NOTICE,
        ):
            self.assertIn(rule, save)
