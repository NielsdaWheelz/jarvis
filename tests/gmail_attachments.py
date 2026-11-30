"""Exercise Gmail file reads, private owner downloads and explicit chat uploads."""

import base64
import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from email.message import EmailMessage
from email.policy import SMTP
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch
from uuid import uuid4

import httpx
from llm_tools import canonical_json_bytes
from sqlalchemy import create_engine

from jarvis.attachments import AttachmentStore, register_ingress
from jarvis.citation_sources import project
from jarvis.home_http import create_home_app
from jarvis.home_pages import HOME_ORIGIN
from jarvis.workspace_enrollment import WorkspaceEnrollment
from jarvis.workspace_mcp import WorkspaceError
from jarvis.workspace_reads import (
    Message,
    Page,
    Search,
    Token,
    WorkspaceReadAccess,
    WorkspaceReads,
    workspace_cursor_scope,
)

CONTENT = bytes(range(256)) * 513 + b"\x00\r\n\xff"
NAME = "rapport été <1>.bin"


def raw(payload):
    message = EmailMessage(policy=SMTP)
    message.set_content("body")
    message.add_attachment(
        payload, maintype="application", subtype="octet-stream", filename=NAME
    )
    return base64.urlsafe_b64encode(message.as_bytes()).decode()


class GmailFiles(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.scratch = root / "attempt"
        self.spool = root / "uploads"
        self.scratch.mkdir()
        self.db = MagicMock()
        self.connection = AsyncMock()
        self.db.connect.return_value.__aenter__.return_value = self.connection
        self.store = AttachmentStore(
            self.db, "owner", spool_directory=self.spool, scratch_directory=self.scratch
        )
        self.invocation = uuid4()
        self.grant = WorkspaceEnrollment(
            uuid4(), "project", "fixture@example.test", "subject", None, frozenset()
        )
        self.enrollment = self.grant
        self.raw_message = raw(CONTENT)
        self.error = None
        self.provider = MagicMock(foreground_endpoint="v1")

        async def provider(product, tool, args, *, before_send, **kwargs):
            await before_send()
            self.assertEqual((product, tool), ("gmail", "get_message"))
            self.assertEqual(kwargs["grant_id"], self.grant.grant_id)
            self.assertEqual(args["messageId"], "fixture")
            if args["messageFormat"] == "PLAIN_TEXT":
                return {
                    "id": "fixture",
                    "plaintextBody": "body",
                    "attachments": [
                        {
                            "partId": "1",
                            "filename": NAME,
                            "mimeType": "application/octet-stream",
                        }
                    ],
                }
            self.assertEqual(args["messageFormat"], "RAW")
            if self.error:
                raise WorkspaceError(self.error)
            return {"id": "fixture", "raw": self.raw_message}

        self.provider.call = AsyncMock(side_effect=provider)
        self.attachment_granted = False
        self.reads = WorkspaceReads(
            self.provider,
            grant_id=self.grant.grant_id,
            account=self.grant.account,
            access=lambda: WorkspaceReadAccess(str(self.invocation), AsyncMock()),
            drive_materialize=self.store.materialize,
            has_attachment_scope=lambda: self.attachment_granted,
        )
        self.submit = AsyncMock()
        app = create_home_app(
            database=self.db,
            scope="owner",
            owner_timezone="UTC",
            work=MagicMock(),
            attachments=self.store,
            submit=self.submit,
            pages=root,
            phone=MagicMock(),
            presence=MagicMock(),
            gmail_reads=self.reads,
            source_enrollment=lambda: self.enrollment,
        )
        self.http = httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url=HOME_ORIGIN
        )
        self.addAsyncCleanup(self.http.aclose)

    async def test_inline_page_sizes_leave_attachment_whole(self):
        for limit in (8192, 1):
            with self.subTest(limit=limit):
                selection = Message(
                    message_id="fixture", section="attachment", part_id="1", limit=limit
                )
                page = await self.reads.read("gmail.get_message", selection)
                self.assertEqual(Path(page.attachment.path).read_bytes(), CONTENT)
                self.assertEqual(page.attachment.size, len(CONTENT))

    async def test_provider_bytes_and_explicit_owner_download(self):
        page = await self.reads.read("gmail.get_message", Message(message_id="fixture"))
        self.assertEqual(page.envelope.attachment_count, 1)
        info = page.envelope.attachments[0]
        self.assertEqual((info.name, info.mime), (NAME, "application/octet-stream"))
        self.assertEqual(page.mail.file_selectors, [])
        self.assertIsNone(page.attachment)
        args = Message(message_id="fixture", section="attachment", part_id=info.part_id)
        result = await self.reads.read("gmail.get_message", args)
        file = result.attachment
        self.assertEqual(Path(file.path).read_bytes(), CONTENT)
        self.assertEqual(file.sha256, hashlib.sha256(CONTENT).hexdigest())
        self.assertEqual(file.size, len(CONTENT))
        self.assertEqual(result.mail.file_selectors, [file.part_id])
        self.assertEqual(result.coverage.visibility, "v1")
        receipt = {
            "id": self.invocation,
            "tool_id": "gmail.get_message",
            "arguments": args.model_dump(),
            "value": result.model_dump(mode="json"),
        }
        row = MagicMock()
        row.mappings.return_value.one_or_none.return_value = receipt
        self.connection.execute.return_value = row
        citation = project("mail", "fixture", [receipt], self.grant, None)
        self.assertEqual(citation["downloads"][0]["url"], file.download_url)
        await self.store.reset_scratch()
        self.assertFalse(Path(file.path).exists())
        self.provider.call.reset_mock()
        page = await self.http.get(file.download_url)
        self.assertEqual(page.status_code, 200)
        self.assertIn("rapport été &lt;1&gt;.bin", page.text)
        self.assertNotIn(file.path, page.text)
        self.assertIn('method="post"', page.text)
        self.assertEqual(page.headers["referrer-policy"], "no-referrer")
        self.assertIn("/static/home/gmail-download.js", page.text)
        self.assertEqual(
            (
                await self.http.post(file.download_url, headers={"origin": "null"})
            ).status_code,
            400,
        )
        self.assertEqual((await self.http.post(file.download_url)).status_code, 400)
        self.assertEqual(
            (
                await self.http.post(file.download_url, headers={"origin": HOME_ORIGIN})
            ).status_code,
            422,
        )
        self.provider.call.assert_not_called()
        attempt = uuid4()
        submit = {"Origin": HOME_ORIGIN, "X-Jarvis-Invocation": str(attempt)}
        response = await self.http.post(file.download_url, headers=submit)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.content, CONTENT)
        self.assertEqual(
            self.provider.call.call_args.kwargs["invocation_id"], str(attempt)
        )
        self.assertIn("attachment;", response.headers["content-disposition"])
        self.assertEqual(response.headers["content-length"], str(len(CONTENT)))
        self.enrollment = replace(self.grant, grant_id=uuid4())
        self.provider.call.reset_mock()
        self.assertEqual(
            (await self.http.post(file.download_url, headers=submit)).status_code, 404
        )
        self.provider.call.assert_not_called()
        self.enrollment = self.grant
        self.raw_message = raw(b"changed")
        self.assertEqual(
            (await self.http.post(file.download_url, headers=submit)).status_code, 409
        )
        self.error = "policy_block"
        self.assertEqual(
            (await self.http.post(file.download_url, headers=submit)).status_code, 403
        )
        self.error = "raw_parts_unavailable"
        refused = await self.http.post(file.download_url, headers=submit)
        self.assertEqual(refused.status_code, 422)
        self.assertIn("attach your copy", refused.text)
        with self.assertRaisesRegex(WorkspaceError, "raw_parts_unavailable"):
            await self.reads.read("gmail.get_message", args)
        self.assertEqual(list(self.scratch.iterdir()), [])

    async def test_direct_attachment_reopens_from_gmail(self):
        self.attachment_granted = True
        args = Message(message_id="fixture", section="attachment", part_id="1")
        wire = {
            "id": "fixture",
            "attachments": [
                *[{"partId": str(n)} for n in range(2, 11)],
                {
                    "partId": "1",
                    "id": "current-handle",
                    "filename": NAME,
                    "mimeType": "application/octet-stream",
                },
            ],
        }
        self.provider.call = AsyncMock(return_value=wire)
        fence = AsyncMock()
        self.reads.access = lambda: WorkspaceReadAccess(str(self.invocation), fence)
        content = CONTENT

        async def fetch(message_id, part_id, *, grant_id, account, before_send):
            await before_send()
            self.assertEqual(
                (message_id, part_id, grant_id, account),
                (
                    "fixture",
                    "1",
                    self.grant.grant_id,
                    self.grant.account,
                ),
            )
            return content

        self.provider.gmail_attachment = AsyncMock(side_effect=fetch)
        result = await self.reads.read("gmail.get_message", args)
        observed = result.attachment
        self.assertEqual(observed.source, "gmail_attachment_api")
        self.assertEqual(observed.sha256, hashlib.sha256(CONTENT).hexdigest())
        self.assertEqual(Path(observed.path).read_bytes(), CONTENT)
        self.assertEqual(result.mail.file_selectors, [observed.part_id])
        fence.assert_awaited_with(
            "gmail.get_message",
            args.model_dump(mode="json"),
            "gmail",
            "get_attachment",
            {"messageId": "fixture", "partId": "1"},
        )
        self.assertEqual(
            self.provider.call.call_args.args[2]["messageFormat"], "PLAIN_TEXT"
        )
        row = MagicMock()
        row.mappings.return_value.one_or_none.return_value = {
            "id": self.invocation,
            "tool_id": "gmail.get_message",
            "arguments": args.model_dump(),
            "value": result.model_dump(mode="json"),
        }
        self.connection.execute.return_value = row
        await self.store.reset_scratch()
        wire["attachments"][-1]["id"] = "fresh-handle"
        headers = {"Origin": HOME_ORIGIN, "X-Jarvis-Invocation": str(uuid4())}
        response = await self.http.post(observed.download_url, headers=headers)
        self.assertEqual((response.status_code, response.content), (200, CONTENT))
        self.attachment_granted = False
        self.provider.gmail_attachment.reset_mock()
        self.assertEqual(
            (await self.http.post(observed.download_url, headers=headers)).status_code,
            403,
        )
        self.provider.gmail_attachment.assert_not_called()
        self.attachment_granted = True
        content = b"replacement"
        self.assertEqual(
            (await self.http.post(observed.download_url, headers=headers)).status_code,
            409,
        )
        self.provider.call.side_effect = WorkspaceError("policy_block")
        self.provider.gmail_attachment.reset_mock()
        self.assertEqual(
            (await self.http.post(observed.download_url, headers=headers)).status_code,
            403,
        )
        self.provider.gmail_attachment.assert_not_called()

    async def test_missing_or_ambiguous_part_stops_before_fetch(self):
        self.attachment_granted = True
        args = Message(message_id="fixture", section="attachment", part_id="1")
        for rows in ([], [{"id": "1"}], [{"partId": "1"}, {"partId": "1"}]):
            with self.subTest(rows=rows):
                self.provider.call = AsyncMock(
                    return_value={"id": "fixture", "attachments": rows}
                )
                with self.assertRaisesRegex(WorkspaceError, "source_changed"):
                    await self.reads.read("gmail.get_message", args)
                self.provider.gmail_attachment.assert_not_called()
        self.provider.call = AsyncMock(side_effect=WorkspaceError("denied"))
        with self.assertRaisesRegex(WorkspaceError, "denied"):
            await self.reads.read("gmail.get_message", args)
        self.provider.gmail_attachment.assert_not_called()

    async def test_mime_receipt_keeps_working_after_enrollment(self):
        args = Message(message_id="fixture", section="attachment", part_id="1")
        old = await self.reads.read("gmail.get_message", args)
        self.attachment_granted = True
        result = await self.reads.read(
            "gmail.get_message",
            args.model_copy(update={"part_id": old.attachment.part_id}),
        )
        self.assertEqual(
            (result.attachment.source, result.attachment.sha256),
            ("workspace_raw", old.attachment.sha256),
        )
        self.provider.gmail_attachment.assert_not_called()

    async def test_metadata_continuation_and_historical_cursors(self):
        names = [
            {
                "filename": f"report-{i}.bin",
                "partId": str(i),
                "mimeType": "application/octet-stream",
            }
            for i in range(10)
        ]
        self.provider.call.side_effect = None
        self.provider.call.return_value = {
            "id": "fixture",
            "plaintextBody": "available",
            "attachments": names,
        }
        plain = await self.reads.read(
            "gmail.get_message", Message(message_id="fixture")
        )
        self.assertEqual(plain.envelope.attachment_count, 10)
        self.assertEqual(len(plain.envelope.attachments), 8)
        self.assertEqual(plain.envelope.more_attachment_metadata, "full_content")
        args = Message(
            message_id="fixture",
            section=plain.envelope.more_attachment_metadata,
            limit=180,
        )
        parts = []
        while True:
            page = await self.reads.read("gmail.get_message", args)
            parts.append(page.chunk.text)
            if page.next is None:
                break
            args = args.model_copy(
                update={"offset": page.next.offset, "digest": page.next.digest}
            )
        self.assertEqual(json.loads("".join(parts))["attachments"], names)
        self.provider.foreground_endpoint = "v1self"
        with self.assertRaisesRegex(WorkspaceError, "source_changed"):
            await self.reads.read("gmail.get_message", args)
        self.provider.call.return_value = {
            "threads": [],
            "nextPageToken": "page-2",
            "omittedContent": {
                "omittedReasonCounts": [
                    {"reason": "DATA_PROTECTION_POLICY", "omittedCount": 2}
                ]
            },
        }
        old = await self.reads.read("gmail.search", Search(query="fixture"))
        retained = Page.model_validate_json(old.model_dump_json())
        old_scope = hashlib.sha256(
            canonical_json_bytes(
                [
                    self.grant.account,
                    str(self.grant.grant_id),
                    "gmail.search",
                    {"query": "fixture", "limit": 20},
                ]
            )
        ).hexdigest()
        self.assertEqual(Token.open(retained.next.cursor, old_scope).scope, old_scope)
        self.assertEqual(
            workspace_cursor_scope(
                self.grant.account,
                self.grant.grant_id,
                "gmail.search",
                Search(query="fixture").model_dump(),
            ),
            old_scope,
        )
        self.assertEqual(retained.coverage.visibility, "v1self")
        self.assertEqual(retained.coverage.omitted_lower_bound, 2)
        self.provider.foreground_endpoint = "v1"
        self.provider.call.reset_mock()
        with self.assertRaisesRegex(WorkspaceError, "invalid_cursor"):
            await self.reads.read(
                "gmail.search", Search(query="fixture", cursor=old.next.cursor)
            )
        self.provider.call.assert_not_called()
        current = await self.reads.read("gmail.search", Search(query="fixture"))
        self.assertEqual(current.coverage.visibility, "v1")
        self.assertEqual(
            current.coverage.page_omissions, retained.coverage.page_omissions
        )
        self.assertNotEqual(current.next.cursor, old.next.cursor)

    async def test_visible_part_links_only_its_filed_owner_copy(self):
        reads = WorkspaceReads(
            self.provider,
            account=self.grant.account,
            grant_id=self.grant.grant_id,
            subject=self.grant.subject,
            access=self.reads.access,
            saved_gmail_files=self.store.saved_gmail_files,
        )
        engine = create_engine("sqlite://")
        self.addCleanup(engine.dispose)
        parts = [{"filename": NAME, "partId": str(n)} for n in range(1, 12)]
        parts[7] = {"filename": NAME, "id": "8"}  # opaque attachment id, no part id
        self.provider.call = AsyncMock(
            return_value={
                "id": "fixture",
                "plaintextBody": "body",
                "attachments": parts,
            }
        )
        digest = hashlib.sha256(CONTENT).hexdigest()
        with engine.connect() as sql:
            sql.exec_driver_sql(
                "CREATE TABLE message (id TEXT, source_conversation_id TEXT)"
            )
            sql.exec_driver_sql(
                "CREATE TABLE attachment (id TEXT, origin_message_id TEXT, "
                "source JSON, state TEXT, drive_subject TEXT, drive_file_id TEXT, "
                "size_bytes INTEGER, sha256 TEXT)"
            )
            sql.exec_driver_sql(
                "INSERT INTO message VALUES ('mine', 'owner'), ('theirs', 'other')"
            )
            ids = {}
            for n in range(1, 11):
                ids[n] = uuid4()
                source = {
                    "kind": "gmail",
                    "account": self.grant.account,
                    "message_id": "fixture",
                    "part_id": str(n),
                }
                if n == 4:
                    source["account"] = "other@example.test"
                if n == 5:
                    source["message_id"] = "other"
                if n == 7:
                    source = {"kind": "web", "slot": 0, "submission_id": str(uuid4())}
                sql.exec_driver_sql(
                    "INSERT INTO attachment VALUES (?,?,?,?,?,?,?,?)",
                    (
                        ids[n].hex,
                        "theirs" if n == 3 else "mine",
                        json.dumps(source),
                        "filed" if n != 2 else "unavailable",
                        self.grant.subject if n != 6 else "other",
                        f"drive-{n}",
                        len(CONTENT),
                        digest,
                    ),
                )
            self.connection.execute.side_effect = sql.execute
            result = await reads.read(
                "gmail.get_message", Message(message_id="fixture")
            )
            observed = {
                row.part_id: row.owner_saved_drive_copy
                for row in result.envelope.attachments
            }
            self.assertEqual({pid for pid, copy in observed.items() if copy}, {"1"})
            self.assertEqual(observed["1"].link, f"{HOME_ORIGIN}/f/{ids[1]}")
            self.assertEqual(
                (
                    observed["1"].drive_file_id,
                    observed["1"].retained_size,
                    observed["1"].retained_sha256,
                ),
                ("drive-1", len(CONTENT), digest),
            )
            self.assertEqual(len(observed), 8)
            legacy = result.model_dump(mode="json")
            for descriptor in legacy["envelope"]["attachments"]:
                del descriptor["owner_saved_drive_copy"]
            restored = Page.model_validate_json(json.dumps(legacy))
            self.assertTrue(
                all(
                    item.owner_saved_drive_copy is None
                    for item in restored.envelope.attachments
                )
            )
            self.assertIsNone(result.attachment)
            self.assertEqual(result.mail.file_selectors, [])
            self.assertEqual(result.envelope.more_attachment_metadata, "full_content")
            self.provider.call.assert_awaited_once()
            self.assertEqual(
                self.provider.call.call_args.args[:2], ("gmail", "get_message")
            )
            self.connection.execute.reset_mock()
            self.provider.call.side_effect = WorkspaceError("policy_block")
            with self.assertRaisesRegex(WorkspaceError, "policy_block"):
                await reads.read("gmail.get_message", Message(message_id="fixture"))
            self.provider.call.side_effect = WorkspaceError("raw_parts_unavailable")
            with self.assertRaisesRegex(WorkspaceError, "raw_parts_unavailable"):
                await reads.read(
                    "gmail.get_message",
                    Message(message_id="fixture", section="attachment", part_id="1"),
                )
            self.connection.execute.assert_not_called()

    async def test_owner_upload_and_normal_open(self):
        submission = uuid4()
        self.connection.scalar.return_value = 0

        async def submit(identifier, text, ref, uploads, **kwargs):
            await register_ingress(
                self.connection, identifier, uploads, spool=self.spool
            )
            return identifier, True

        self.submit.side_effect = submit
        with patch("jarvis.home_http.visible_message", AsyncMock(return_value={})):
            response = await self.http.put(
                f"/api/messages/{submission}",
                headers={
                    "origin": HOME_ORIGIN,
                    "x-jarvis-viewer-contract": "one-main-v2",
                },
                data={"message": json.dumps({"text": "read my copy"})},
                files={"file": (NAME, CONTENT, "application/octet-stream")},
            )
        self.assertEqual(response.status_code, 201)
        stored = self.connection.execute.call_args.args[1][0]
        self.assertEqual(
            stored["source"],
            {"kind": "web", "submission_id": str(submission), "slot": 0},
        )
        self.assertEqual(stored["sha256"], hashlib.sha256(CONTENT).hexdigest())
        row = MagicMock()
        row.mappings.return_value.one_or_none.return_value = {
            **stored,
            "filing_action_id": None,
            "drive_subject": None,
            "drive_file_id": None,
            "disposition": None,
        }
        self.connection.execute.return_value = row
        actual = (await self.store.open(stored["id"])).value
        self.assertEqual(Path(actual["value"]["local_path"]).read_bytes(), CONTENT)
        self.assertEqual(actual["value"]["sha256"], stored["sha256"])
        download = await self.http.get(f"/api/drive/origin/{stored['id']}/content")
        self.assertEqual(download.content, CONTENT)
        self.provider.call.assert_not_called()


if __name__ == "__main__":
    unittest.main()
