"""Exercise the exact Gmail attachment resource with an enrolled fixture grant."""

import asyncio
import base64
import unittest
from unittest.mock import AsyncMock, patch
from uuid import uuid4

import httpx

from jarvis.workspace_mcp import (
    GMAIL_ATTACHMENT_READ_SCOPE,
    WorkspaceCredential,
    WorkspaceError,
    WorkspaceMcpClient,
    workspace_attempts,
)

ACCOUNT = "fixture@example.test"
DATA = bytes(range(256)) * 513
BODY = {"size": len(DATA), "data": base64.urlsafe_b64encode(DATA).decode().rstrip("=")}
BASE = "/gmail/v1/users/me/messages/native"


def message(body):
    return {
        "id": "native",
        "payload": {
            "parts": [
                {"partId": "0", "body": {"data": "WA", "size": 1}},
                {"partId": "1", "parts": [{"partId": "1.0", "body": body}]},
            ]
        },
    }


class GmailRest(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.grant = uuid4()
        self.responses = []
        self.requests = []
        self.credential = AsyncMock(
            return_value=WorkspaceCredential(
                "fixture-token", frozenset({GMAIL_ATTACHMENT_READ_SCOPE}), None, ACCOUNT
            )
        )
        self.fence = AsyncMock()
        self.debit = AsyncMock()
        self.arrived = asyncio.Event()
        self.hold = False

        async def provider(request):
            self.assertEqual(
                (request.method, request.url.host), ("GET", "gmail.googleapis.com")
            )
            self.requests.append(request)
            self.arrived.set()
            if self.hold:
                await asyncio.Event().wait()
            next_reply = self.responses.pop(0)
            if isinstance(next_reply, Exception):
                raise next_reply
            return next_reply

        http = httpx.AsyncClient(transport=httpx.MockTransport(provider))
        self.addAsyncCleanup(http.aclose)
        self.client = WorkspaceMcpClient(
            http, credential=self.credential, debit=self.debit
        )

    async def read(self, *, message_id="native", part_id="1.0"):
        return await self.client.gmail_attachment(
            message_id,
            part_id,
            account=ACCOUNT,
            grant_id=self.grant,
            before_send=self.fence,
        )

    def manifest(self, body):
        self.responses.append(httpx.Response(200, json=message(body)))

    async def test_manifest_selects_exact_external_file_without_requesting_sibling_data(
        self,
    ):
        self.manifest({"size": len(DATA), "attachmentId": "opaque+id="})
        self.responses.append(httpx.Response(200, json=BODY))
        with workspace_attempts(2) as meter:
            self.assertEqual(await self.read(), DATA)
        self.assertEqual(meter.attempts, 2)
        manifest, external = self.requests
        self.assertEqual(manifest.url.path, BASE)
        self.assertEqual(manifest.url.params["format"], "full")
        self.assertNotIn("data", manifest.url.params["fields"])
        self.assertIn("attachmentId,size", manifest.url.params["fields"])
        self.assertEqual(
            external.url.raw_path.partition(b"?")[0],
            (BASE + "/attachments/opaque%2Bid%3D").encode(),
        )
        self.assertEqual(external.headers["Authorization"], "Bearer fixture-token")
        self.assertEqual(self.credential.await_count, 2)
        self.debit.assert_not_awaited()
        self.assertEqual(self.fence.await_count, 2)

    async def test_inline_file_and_empty_file(self):
        for payload, expected in ((BODY, DATA), ({"size": 0}, b"")):
            with self.subTest(size=len(expected)):
                self.requests.clear()
                self.manifest({"size": len(expected)})
                self.manifest(payload)
                self.assertEqual(await self.read(), expected)
                manifest, inline = self.requests
                self.assertEqual((manifest.url.path, inline.url.path), (BASE, BASE))
                self.assertNotIn("data", manifest.url.params["fields"])
                mask = inline.url.params["fields"]
                self.assertEqual(mask.count("data"), 1)
                self.assertIn("parts(parts(partId,body(attachmentId,size,data)", mask)

    async def test_changed_or_malformed_manifest_stops_before_file_get(self):
        duplicate = message(BODY)
        duplicate["payload"]["parts"].append({"partId": "1.0", "body": BODY})
        for payload, error in (
            ({**message(BODY), "id": "else"}, "source_changed"),
            ({"id": "native", "payload": {"parts": []}}, "source_changed"),
            (duplicate, "invalid_response"),
            (message({"size": 2**30, "attachmentId": "one"}), "too_large"),
            (message({"size": 1, "attachmentId": "x/y"}), "invalid_arguments"),
        ):
            with self.subTest(error=error):
                self.requests.clear()
                self.responses.append(httpx.Response(200, json=payload))
                with self.assertRaisesRegex(WorkspaceError, error):
                    await self.read()
                self.assertEqual([r.url.path for r in self.requests], [BASE])
        self.manifest({"size": len(DATA)})
        self.manifest({"size": len(DATA), "attachmentId": "changed"})
        with self.assertRaisesRegex(WorkspaceError, "source_changed"):
            await self.read()
        self.assertEqual(self.requests[-1].url.path, BASE)

    async def test_corrupt_or_changed_external_bytes(self):
        for expected, payload, error in (
            (len(DATA), {**BODY, "attachmentId": "other"}, "source_changed"),
            (3, BODY, "source_changed"),
            (2, {"size": 2, "data": "WA"}, "invalid_response"),
            (1, {"size": 1, "data": "!"}, "invalid_response"),
        ):
            with self.subTest(error=error):
                self.manifest({"size": expected, "attachmentId": "one"})
                self.responses.append(httpx.Response(200, json=payload))
                with self.assertRaisesRegex(WorkspaceError, error) as failure:
                    await self.read()
                self.assertEqual(
                    failure.exception.diagnostics()["operation"],
                    "messages.attachments.get",
                )
        with patch("jarvis.workspace_mcp.ATTACHMENT_MAX_BYTES", 3):
            self.manifest({"attachmentId": "one"})
            self.responses.append(httpx.Response(200, json={"data": BODY["data"]}))
            with self.assertRaisesRegex(WorkspaceError, "too_large"):
                await self.read()

    async def test_rest_failures_keep_the_safe_operation_and_status(self):
        for reply, kind, origin, status in (
            (httpx.ConnectTimeout("fixture"), "temporary", "transport", None),
            (
                httpx.Response(
                    200, content=b"bad", headers={"Content-Type": "application/json"}
                ),
                "invalid_response",
                "http",
                200,
            ),
            (
                httpx.Response(
                    403,
                    json={
                        "error": {
                            "errors": [
                                {
                                    "domain": "usageLimits",
                                    "reason": "userRateLimitExceeded",
                                }
                            ]
                        }
                    },
                ),
                "rate_limited",
                "http",
                403,
            ),
            (
                httpx.Response(302, headers={"location": "https://fixture.invalid"}),
                "unknown",
                "http",
                302,
            ),
        ):
            with self.subTest(status=status):
                self.manifest({"size": 1, "attachmentId": "one"})
                self.responses.append(reply)
                with self.assertRaisesRegex(WorkspaceError, kind) as failure:
                    await self.read()
                facts = failure.exception.diagnostics()
                self.assertEqual(facts["origin"], origin)
                self.assertEqual(facts.get("http_status"), status)
                self.assertEqual(facts["representation"], "attachment_rest")
                self.assertEqual(facts["operation"], "messages.attachments.get")

    async def test_bad_identity_scope_or_path_never_leaves_jarvis(self):
        for kwargs in (
            {"message_id": ".."},
            {"message_id": "../other"},
            {"part_id": "1#2"},
        ):
            with self.assertRaisesRegex(WorkspaceError, "invalid_arguments"):
                await self.read(**kwargs)
        self.credential.return_value = WorkspaceCredential(
            "x", frozenset(), None, ACCOUNT
        )
        with self.assertRaisesRegex(WorkspaceError, "scope_missing"):
            await self.read()
        self.credential.return_value = WorkspaceCredential(
            "x", frozenset({GMAIL_ATTACHMENT_READ_SCOPE}), None, "other@example.test"
        )
        with self.assertRaisesRegex(WorkspaceError, "grant_unavailable"):
            await self.read()
        self.assertEqual(self.requests, [])

    async def test_each_get_is_fenced_and_denial_stops(self):
        self.manifest({"attachmentId": "one", "size": len(DATA)})
        self.responses.extend([httpx.Response(401), httpx.Response(200, json=BODY)])
        self.assertEqual(await self.read(), DATA)
        self.assertEqual(
            self.credential.await_args_list[-1].args, (self.grant, "fixture-token")
        )
        self.assertEqual(self.fence.await_count, 3)
        self.requests.clear()
        self.responses.append(
            httpx.Response(
                403,
                json={
                    "error": {
                        "message": "private provider prose",
                        "details": [{"reason": "AdminPolicyBlock"}],
                    }
                },
            )
        )
        with self.assertRaisesRegex(WorkspaceError, "policy_block") as failure:
            await self.read()
        self.assertNotIn("private", str(failure.exception.diagnostics()))
        self.assertEqual([r.url.path for r in self.requests], [BASE])
        self.requests.clear()
        self.manifest({"attachmentId": "one", "size": 1})
        self.fence.side_effect = [None, WorkspaceError("grant_unavailable")]
        with self.assertRaisesRegex(WorkspaceError, "grant_unavailable"):
            await self.read()
        self.assertEqual([r.url.path for r in self.requests], [BASE])

    async def test_revoking_the_grant_cancels_an_in_flight_get(self):
        self.hold = True
        read = asyncio.create_task(self.read())
        await asyncio.wait_for(self.arrived.wait(), 2)
        self.client.invalidate(self.grant)
        with self.assertRaisesRegex(WorkspaceError, "grant_unavailable"):
            await asyncio.wait_for(read, 2)


if __name__ == "__main__":
    unittest.main()
