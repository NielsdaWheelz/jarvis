"""Verify Google form continuation through the regular catalog binding."""

from __future__ import annotations

import json
import unittest
from collections.abc import Callable, Mapping
from typing import Any
from uuid import UUID, uuid4

import httpx

from jarvis.workspace_consent import WorkspaceApprovals
from jarvis.workspace_mcp import (
    WorkspaceApprovalCall,
    WorkspaceCredential,
    WorkspaceError,
    WorkspaceMcpClient,
    workspace_attempts,
)

CHOICES = ["ALLOW_ONCE", "ALLOW_TOOL_ALWAYS", "DENY_ONCE"]
QUERY = {"query": "subject:fixture"}
STATE = '{"elicitationId":"fixture","requestBinding":"opaque-binding"}'


def challenge() -> dict[str, Any]:
    return {
        "resultType": "input_required",
        "requestState": STATE,
        "inputRequests": {
            "approval_choice": {
                "method": "elicitation/create",
                "params": {
                    "mode": "form",
                    "message": "Search for the fixture",
                    "requestedSchema": {
                        "type": "object",
                        "required": ["approval_choice"],
                        "properties": {
                            "approval_choice": {
                                "type": "string",
                                "title": "Allow this search?",
                                "enum": CHOICES,
                                "enumNames": [
                                    "Allow once",
                                    "Always allow this tool",
                                    "Deny",
                                ],
                            }
                        },
                    },
                },
            }
        },
    }


class Offers(WorkspaceApprovals):
    def __init__(self) -> None:
        self.calls: list[WorkspaceApprovalCall] = []
        self.approval_ref = uuid4()

    async def offer(self, call: WorkspaceApprovalCall) -> UUID:
        self.calls.append(call)
        return self.approval_ref


class TransportTest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        self.requests: list[dict[str, Any]] = []
        self.paths: list[str] = []
        self.debits: list[str] = []
        self.grant = uuid4()
        self.revoked = False
        self.current = True
        self.reply: Callable[[dict[str, Any]], dict[str, Any]] = (
            lambda p: {"resultType": "complete", "structuredContent": {"threads": []}}
            if "inputResponses" in p
            else challenge()
        )

        def provider(request: httpx.Request) -> httpx.Response:
            body = json.loads(request.content)
            self.requests.append(body)
            self.paths.append(request.url.path)
            if body["method"] == "tools/list":
                result: dict[str, Any] = {
                    "resultType": "complete",
                    "tools": [
                        {
                            "name": "search_threads",
                            "annotations": {"readOnlyHint": True},
                            "inputSchema": {"properties": {"query": {}}},
                        },
                        {
                            "name": "get_message",
                            "annotations": {"readOnlyHint": True},
                            "inputSchema": {
                                "properties": {"messageFormat": {}, "messageId": {}}
                            },
                        },
                        {
                            "name": "label_message",
                            "annotations": {"readOnlyHint": False},
                            "inputSchema": {"properties": {}},
                        },
                        {
                            "name": "create_event",
                            "annotations": {"readOnlyHint": False},
                            "inputSchema": {"properties": {"attendeeEmails": {}}},
                        },
                    ],
                }
            else:
                result = self.reply(body["params"])
            return httpx.Response(
                200, json={"jsonrpc": "2.0", "id": body["id"], "result": result}
            )

        async def credential(grant: UUID, rejected: str | None) -> WorkspaceCredential:
            self.assertEqual(grant, self.grant)
            if self.revoked:
                raise WorkspaceError("grant_unavailable")
            return WorkspaceCredential(
                "fixture-bearer",
                frozenset(
                    {
                        "https://www.googleapis.com/auth/gmail.messages.readonly",
                        "https://www.googleapis.com/auth/calendar.events",
                    }
                ),
                None,
                "fixture@example.test",
            )

        async def debit(grant: UUID, tool: str) -> None:
            self.assertEqual(grant, self.grant)
            self.debits.append(tool)

        self.offers = Offers()
        self.http = httpx.AsyncClient(transport=httpx.MockTransport(provider))
        self.addAsyncCleanup(self.http.aclose)
        self.client = WorkspaceMcpClient(
            self.http, credential=credential, debit=debit, approvals=self.offers
        )

    async def fence(self) -> None:
        if not self.current:
            raise WorkspaceError("workspace_read_not_authorized")

    async def run_call(
        self, name: str = "search_threads", *, write: bool = False
    ) -> dict[str, object]:
        with workspace_attempts(8):
            return await self.client.call_catalogued(
                "gmail",
                name,
                {} if write else QUERY,
                grant_id=self.grant,
                invocation_id=str(uuid4()),
                before_send=self.fence,
                write=write,
                max_response_bytes=8192,
            )

    async def offer(
        self, name: str = "search_threads", *, write: bool = False
    ) -> WorkspaceApprovalCall:
        with self.assertRaises(WorkspaceError) as failure:
            await self.run_call(name, write=write)
        self.assertEqual(failure.exception.kind, "approval_pending")
        self.assertEqual(failure.exception.approval_ref, self.offers.approval_ref)
        self.assertTrue(failure.exception.known_no_effect)
        (call,) = self.offers.calls
        self.assertEqual(call.account, "fixture@example.test")
        self.assertEqual(call.form.state, STATE)
        self.assertEqual([value for value, _ in call.form.choices], CHOICES)
        self.assertEqual(self.paths, ["/mcp/v1"] * 2)
        return call

    async def test_selected_scope_and_identical_bound_arguments(self) -> None:
        call = await self.offer()
        with self.assertRaises(ValueError):
            await self.client.continue_approval(
                call, "ALLOW_RESOURCE_ALWAYS", self.fence
            )
        self.assertEqual(len(self.requests), 2)
        self.assertEqual(
            await self.client.continue_approval(call, "ALLOW_TOOL_ALWAYS", self.fence),
            {"threads": []},
        )
        self.assertEqual(self.paths, ["/mcp/v1"] * 4)
        for request in self.requests:
            self.assertEqual(
                request["params"]["_meta"][
                    "io.modelcontextprotocol/clientCapabilities"
                ],
                {"elicitation": {"form": {}}},
            )
        initial, continuation = (
            r["params"] for r in self.requests if r["method"] == "tools/call"
        )
        self.assertEqual(initial["arguments"], QUERY)
        self.assertEqual(continuation["arguments"], initial["arguments"])
        self.assertEqual(continuation["name"], initial["name"])
        self.assertEqual(continuation["requestState"], STATE)
        self.assertEqual(
            continuation["inputResponses"]["approval_choice"],
            {"action": "accept", "content": {"approval_choice": "ALLOW_TOOL_ALWAYS"}},
        )
        self.assertEqual(self.debits, ["search_threads", "search_threads"])

    async def test_revoked_grant_cannot_continue(self) -> None:
        call = await self.offer()
        self.revoked = True
        self.client.invalidate(self.grant)
        with self.assertRaises(WorkspaceError) as failure:
            await self.client.continue_approval(call, "ALLOW_ONCE", self.fence)
        self.assertEqual(failure.exception.kind, "grant_unavailable")
        self.assertTrue(failure.exception.known_no_effect)
        self.assertEqual(self.paths, ["/mcp/v1"] * 2)

    async def test_stale_invocation_cannot_continue(self) -> None:
        call = await self.offer()
        self.current = False
        with self.assertRaises(WorkspaceError) as failure:
            await self.client.continue_approval(call, "ALLOW_ONCE", self.fence)
        self.assertEqual(failure.exception.kind, "workspace_read_not_authorized")
        self.assertTrue(failure.exception.known_no_effect)
        self.assertEqual(
            [r["method"] for r in self.requests],
            ["tools/list", "tools/call", "tools/list"],
        )

    async def test_deny_echoes_google_selected_scope(self) -> None:
        self.reply = (
            lambda p: {
                "resultType": "complete",
                "isError": True,
                "content": [
                    {
                        "type": "text",
                        "text": (
                            "Action canceled. The user declined the "
                            "confirmation request."
                        ),
                    }
                ],
            }
            if "inputResponses" in p
            else challenge()
        )
        call = await self.offer()
        with self.assertRaises(WorkspaceError) as failure:
            await self.client.continue_approval(call, "DENY_ONCE", self.fence)
        self.assertEqual(failure.exception.kind, "denied")
        self.assertEqual(
            self.requests[-1]["params"]["inputResponses"]["approval_choice"]["content"],
            {"approval_choice": "DENY_ONCE"},
        )

    async def test_ambiguous_write_is_never_replayed(self) -> None:
        self.reply = (
            lambda p: {"resultType": "complete", "isError": True, "content": []}
            if "inputResponses" in p
            else challenge()
        )
        call = await self.offer("label_message", write=True)
        with self.assertRaises(WorkspaceError) as failure:
            await self.client.continue_approval(call, "ALLOW_ONCE", self.fence)
        self.assertEqual(failure.exception.kind, "uncertain")
        self.assertFalse(failure.exception.known_no_effect)
        self.assertEqual(len(self.requests), 4)
        with self.assertRaises(WorkspaceError) as blocked:
            await self.run_call("send_message", write=True)
        self.assertEqual(blocked.exception.kind, "owner_action_required")
        self.assertEqual(len(self.requests), 4)

    async def test_google_approval_cannot_authorize_shared_calendar_changes(
        self,
    ) -> None:
        self.reply = lambda _: {
            "resultType": "complete",
            "structuredContent": {"id": "fixture"},
        }

        async def current() -> None:
            self.assertTrue(self.current)

        async def call(name: str, args: Mapping[str, object]) -> dict[str, object]:
            return await self.client.call_catalogued(
                "calendar",
                name,
                args,
                grant_id=self.grant,
                invocation_id=str(uuid4()),
                before_send=current,
                write=True,
                max_response_bytes=4096,
            )

        for name, arguments, kind in (
            (
                "create_event",
                {"attendeeEmails": ["guest@example.test"]},
                "event_has_other_participants",
            ),
            ("update_event", {}, "participant_condition_unavailable"),
            ("delete_event", {}, "participant_condition_unavailable"),
        ):
            with self.assertRaises(WorkspaceError) as blocked:
                await call(name, arguments)
            self.assertEqual(blocked.exception.kind, kind)
        self.assertFalse(any(r["method"] == "tools/call" for r in self.requests))
        self.assertEqual(await call("create_event", {}), {"id": "fixture"})
        self.assertEqual(sum(r["method"] == "tools/call" for r in self.requests), 1)
        self.assertEqual(self.offers.calls, [])

    async def test_granted_search_needs_one_submission_and_preserves_omissions(
        self,
    ) -> None:
        hits: dict[str, object] = {
            "threads": [],
            "nextPageToken": "next",
            "omittedContent": {
                "omittedReasonCounts": [
                    {"reason": "DATA_PROTECTION_POLICY", "omittedCount": 2}
                ]
            },
        }
        self.reply = lambda _: {"resultType": "complete", "structuredContent": hits}
        self.assertEqual(await self.run_call(), hits)
        self.assertEqual(self.paths, ["/mcp/v1"] * 2)
        self.assertEqual(self.debits, ["search_threads"])
        self.assertEqual(self.offers.calls, [])

    async def test_malformed_provider_form_never_becomes_a_prompt(self) -> None:
        form = challenge()
        form["inputRequests"]["other_field"] = {}
        self.reply = lambda _: form
        with self.assertRaises(WorkspaceError) as failure:
            await self.run_call()
        self.assertEqual(failure.exception.kind, "unsupported_approval_form")
        self.assertTrue(failure.exception.known_no_effect)
        self.assertEqual(self.debits, ["search_threads"])
        self.assertEqual(self.offers.calls, [])

    async def test_raw_failure_requires_exact_operation_format_and_reported_text(
        self,
    ) -> None:
        literal = (
            "RAW format is not supported for messages with attachments "
            "or non-body parts."
        )
        private = "private subject: " + literal
        raw = {"type": "text", "text": literal}
        other = {"type": "text", "text": private}
        for fmt, content, detail, kind in (
            ("RAW", [raw], None, "raw_parts_unavailable"),
            ("RAW", [], {"message": literal, "code": 400}, "raw_parts_unavailable"),
            ("RAW", [other, raw], None, "raw_parts_unavailable"),
            (
                "RAW",
                [other, raw],
                {"code": 400, "status": "INVALID_ARGUMENT"},
                "raw_parts_unavailable",
            ),
            ("RAW", [raw], {"status": "UNAVAILABLE"}, "temporary"),
            ("RAW", [raw], {"code": 403}, "forbidden"),
            (
                "RAW",
                [raw],
                {"details": [{"reason": "AdminPolicyBlock"}]},
                "policy_block",
            ),
            ("RAW", [raw], {"data": {"reason": "PERMISSION_DENIED"}}, "unknown"),
            ("RAW", [raw], {"message": private}, "unknown"),
            ("RAW", [other], None, "unknown"),
            ("RAW", [{"type": "resource", "text": literal}], None, "unknown"),
            ("PLAIN_TEXT", [other, raw], None, "unknown"),
        ):
            result: dict[str, object] = {
                "resultType": "complete",
                "isError": True,
                "content": content,
            }
            if detail is not None:
                result["_meta"] = {"google.com/error": detail}
            self.reply = lambda _, result=result: result

            async def admitted() -> None:
                return None

            with self.assertRaises(WorkspaceError) as error:
                await self.client.call_catalogued(
                    "gmail",
                    "get_message",
                    {"messageId": "fixture", "messageFormat": fmt},
                    before_send=admitted,
                    grant_id=self.grant,
                    invocation_id=str(uuid4()),
                    write=False,
                    max_response_bytes=8192,
                )
            self.assertEqual(error.exception.kind, kind)
            self.assertNotIn(literal, str(error.exception.diagnostics()))
            self.assertNotIn("private subject", str(error.exception.diagnostics()))
            if detail == {"data": {"reason": "PERMISSION_DENIED"}}:
                self.assertEqual(error.exception.provider_reason, "PERMISSION_DENIED")

    async def test_self_mode_keeps_unattended_surface(self) -> None:
        self.client.approvals = None
        with self.assertRaises(WorkspaceError) as failure:
            await self.run_call()
        self.assertEqual(failure.exception.kind, "unattended_unavailable")
        self.assertEqual(self.paths, ["/mcp/v1self"] * 2)
        self.assertEqual(self.offers.calls, [])
        self.assertEqual(
            self.requests[-1]["params"]["_meta"][
                "io.modelcontextprotocol/clientCapabilities"
            ],
            {},
        )


if __name__ == "__main__":
    unittest.main()
