"""Check the opt-in attachment scope against a local, synthetic enrollment."""

import asyncio
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import AsyncMock, patch
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

from jarvis.connectors import GoogleTokenManager
from jarvis.workspace_enrollment import (
    ENROLLMENT_SCOPES,
    VerifiedTokens,
    enroll_workspace,
)
from jarvis.workspace_mcp import (
    DRIVE_SCOPE,
    GMAIL_ATTACHMENT_READ_SCOPE,
    WorkspaceError,
)


class AttachmentEnrollment(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self) -> None:
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.state = Path(temp.name) / "google.json"
        self.refresh_scopes = ENROLLMENT_SCOPES

        def refresh(request: httpx.Request) -> httpx.Response:
            self.assertEqual(request.url.host, "oauth2.googleapis.com")
            return httpx.Response(
                200,
                json={
                    "access_token": "refreshed",
                    "expires_in": 3600,
                    "token_type": "bearer",
                    "scope": " ".join(self.refresh_scopes),
                },
            )

        self.http = httpx.AsyncClient(transport=httpx.MockTransport(refresh))
        self.addAsyncCleanup(self.http.aclose)
        self.manager = GoogleTokenManager(
            state_path=self.state,
            client=self.http,
            client_id="fixture-client",
            client_secret="fixture-secret",
            active_key_version="v1",
            single_secret="c3ludGhldGlj",
            project_id="fixture-project",
        )
        self.manager.__dict__["_installation"] = "fixture-installation"
        self.tokens = VerifiedTokens(
            "fixture@example.test",
            "fixture-subject",
            ENROLLMENT_SCOPES | {DRIVE_SCOPE},
            "fixture-bearer",
            "fixture-refresh",
            3600,
        )
        self.exchange = AsyncMock(return_value=self.tokens)
        mocked = patch("jarvis.connectors.exchange_workspace_code", self.exchange)
        mocked.start()
        self.addCleanup(mocked.stop)
        self.prior = await self.manager.complete_enrollment(
            code="code",
            redirect_uri="http://127.0.0.1/",
            verifier="fixture",
            nonce="fixture",
            expected_email=self.tokens.account,
            pending_label_id="fixture-label",
            incremental_drive=True,
        )

    async def test_owner_can_extend_existing_client_without_export(self) -> None:
        scopes = self.prior.scopes | {GMAIL_ATTACHMENT_READ_SCOPE}
        self.exchange.return_value = replace(self.tokens, scopes=scopes)
        prompt: list[str] = []
        callbacks: list[asyncio.Task[None]] = []

        def show(url: str) -> None:
            params = parse_qs(urlsplit(url).query)
            self.assertEqual(params["client_id"], ["fixture-client"])
            self.assertEqual(frozenset(params["scope"][0].split()), scopes)

            async def return_code() -> None:
                redirect = urlsplit(params["redirect_uri"][0])
                self.assertEqual(redirect.hostname, "127.0.0.1")
                reader, writer = await asyncio.open_connection(
                    "127.0.0.1", redirect.port
                )
                query = urlencode({"state": params["state"][0], "code": "fixture-code"})
                writer.write(
                    f"GET /?{query} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode()
                )
                await writer.drain()
                self.assertTrue((await reader.read()).startswith(b"HTTP/1.1 200"))
                writer.close()
                await writer.wait_closed()

            callbacks.append(asyncio.create_task(return_code()))

        def confirm(text: str) -> bool:
            prompt.append(text)
            return True

        actual = await enroll_workspace(
            self.manager,
            None,
            expected_email=self.prior.account,
            pending_label_id=None,
            gmail_attachments=True,
            confirm=confirm,
            show_url=show,
        )
        await asyncio.gather(*callbacks)
        self.assertIn("entire mailbox", prompt[0])
        self.assertEqual(actual, replace(self.prior, scopes=scopes))
        self.assertEqual(self.manager.enrollment(), actual)
        self.assertNotIn(b"fixture-bearer", self.state.read_bytes())
        # Loss of the optional Google permission leaves the original enrollment usable.
        self.refresh_scopes = self.prior.scopes
        credential = await self.manager.credential(actual.grant_id, None)
        refreshed = await self.manager.credential(
            actual.grant_id, credential.access_token
        )
        self.assertEqual(refreshed.scopes, self.prior.scopes)
        self.assertEqual(self.manager.enrollment(), self.prior)
        # A later refresh cannot silently re-enable broader Gmail access.
        self.refresh_scopes = scopes
        with self.assertRaises(WorkspaceError) as rejected:
            await self.manager.credential(actual.grant_id, refreshed.access_token)
        self.assertEqual(rejected.exception.kind, "grant_unavailable")
        self.assertIsNone(self.manager.enrollment())

    async def test_partial_changed_and_unsolicited_grants_leave_prior_state(
        self,
    ) -> None:
        original = self.state.read_bytes()
        attachment = {GMAIL_ATTACHMENT_READ_SCOPE}
        for issued, opted_in, kind in (
            (self.tokens, True, "scope_missing"),
            (
                replace(self.tokens, scopes=ENROLLMENT_SCOPES | attachment),
                True,
                "oauth_enrollment_scopes_changed",
            ),
            (
                replace(
                    self.tokens, scopes=self.prior.scopes | attachment, subject="other"
                ),
                True,
                "oauth_enrollment_identity_changed",
            ),
            (
                replace(self.tokens, scopes=self.prior.scopes | attachment),
                False,
                "oauth_token_scope_invalid",
            ),
        ):
            self.exchange.return_value = issued
            with self.assertRaises(WorkspaceError) as caught:
                await self.manager.complete_enrollment(
                    code="code",
                    redirect_uri="http://127.0.0.1/",
                    verifier="fixture",
                    nonce="fixture",
                    expected_email=self.prior.account,
                    pending_label_id=None,
                    gmail_attachments=opted_in,
                    extending_grant=self.prior if opted_in else None,
                )
            self.assertEqual(caught.exception.kind, kind)
            self.assertEqual(self.state.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
