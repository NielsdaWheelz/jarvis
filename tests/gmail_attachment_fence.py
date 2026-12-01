"""Exercise the native host's exact scope for a selected Gmail attachment."""

import unittest
from dataclasses import replace
from itertools import cycle
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

from llm_agent_kernel import InputId, NativeDispatchLineage

from jarvis.admission import JarvisOwner
from jarvis.workspace_enrollment import ENROLLMENT_SCOPES, WorkspaceEnrollment
from jarvis.workspace_host import WorkspaceHost
from jarvis.workspace_mcp import GMAIL_ATTACHMENT_READ_SCOPE, WorkspaceError
from jarvis.workspace_reads import Message

TOOL = "gmail.get_message"
MESSAGE = "fixture-message"
WIRE = {"messageId": MESSAGE, "partId": "0.1"}


class GmailAttachmentFenceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        owner = JarvisOwner(MagicMock(), "owner")
        input_id, invocation_id = uuid4(), uuid4()
        self.delivery = SimpleNamespace(id=input_id, live=True, source="web")
        connection = AsyncMock()
        connection.scalar.side_effect = cycle((invocation_id, "resume"))
        result = MagicMock()
        result.all.return_value = [self.delivery]
        connection.execute.return_value = result
        owner.database.begin.return_value.__aenter__.return_value = connection
        self.lineage = NativeDispatchLineage(
            str(uuid4()),
            str(invocation_id),
            1,
            owner.permit("read"),
            (InputId(str(input_id)),),
            None,
            "fixture",
        )
        self.grant = WorkspaceEnrollment(
            uuid4(),
            "project",
            "owner@example.test",
            "subject",
            None,
            ENROLLMENT_SCOPES | {GMAIL_ATTACHMENT_READ_SCOPE},
        )
        self.host = WorkspaceHost(
            owner, enrollment=lambda: self.grant, foreground_endpoint="v1"
        )
        self.args = Message(
            message_id=MESSAGE, section="attachment", part_id="0.1"
        ).model_dump(mode="json")

    async def test_selected_part_and_receipt_require_exact_wire_target(self) -> None:
        for selected in ("0.1", "gmail1.0.1." + "a" * 64):
            with self.subTest(selected=selected):
                args = self.args | {"part_id": selected}
                access = await self.host.read_access(self.lineage, TOOL, args)
                metadata = {"messageId": MESSAGE, "messageFormat": "PLAIN_TEXT"}
                await access.before_send(TOOL, args, "gmail", "get_message", metadata)
                await access.before_send(TOOL, args, "gmail", "get_attachment", WIRE)
                for target in (
                    WIRE | {"messageId": "other"},
                    WIRE | {"partId": "0.2"},
                    WIRE | {"attachmentId": "caller-supplied"},
                ):
                    with (
                        self.subTest(target=target),
                        self.assertRaisesRegex(
                            WorkspaceError, "workspace_read_outside_invocation"
                        ),
                    ):
                        await access.before_send(
                            TOOL, args, "gmail", "get_attachment", target
                        )

    async def test_plain_message_legacy_receipt_and_nonforeground_remain_outside(
        self,
    ) -> None:
        grant = self.grant
        for endpoint, scoped, section, part, expected_format in (
            ("v1", True, "text", None, "PLAIN_TEXT"),
            ("v1", True, "attachment", "mime1.0.1." + "1" * 64, "RAW"),
            ("v1", False, "attachment", "0.1", "RAW"),
            ("v1self", True, "attachment", "0.1", "RAW"),
        ):
            with self.subTest(
                endpoint=endpoint, scoped=scoped, section=section, part=part
            ):
                self.grant = (
                    grant if scoped else replace(grant, scopes=ENROLLMENT_SCOPES)
                )
                host = WorkspaceHost(
                    self.host.owner,
                    enrollment=lambda: self.grant,
                    foreground_endpoint=endpoint,
                )
                args = self.args | {"section": section, "part_id": part}
                access = await host.read_access(self.lineage, TOOL, args)
                metadata = {"messageId": MESSAGE, "messageFormat": expected_format}
                await access.before_send(TOOL, args, "gmail", "get_message", metadata)
                with self.assertRaisesRegex(
                    WorkspaceError, "workspace_read_outside_invocation"
                ):
                    await access.before_send(
                        TOOL, args, "gmail", "get_attachment", WIRE
                    )

    async def test_native_catalog_and_stale_invocations_cannot_dispatch(self) -> None:
        args = {
            "product": "gmail",
            "name": "get_message",
            "arguments_json": '{"messageId":"fixture-message"}',
        }
        catalog = await self.host.read_access(self.lineage, "workspace.read", args)
        with self.assertRaisesRegex(
            WorkspaceError, "workspace_read_outside_invocation"
        ):
            await catalog.before_send(
                "workspace.read", args, "gmail", "get_attachment", WIRE
            )

        access = await self.host.read_access(self.lineage, TOOL, self.args)
        self.delivery.live = False
        with self.assertRaisesRegex(WorkspaceError, "workspace_read_not_authorized"):
            await access.before_send(TOOL, self.args, "gmail", "get_attachment", WIRE)
        self.delivery.live = True
        self.grant = replace(self.grant, grant_id=uuid4())
        with self.assertRaisesRegex(WorkspaceError, "grant_unavailable"):
            await access.before_send(TOOL, self.args, "gmail", "get_attachment", WIRE)


if __name__ == "__main__":
    unittest.main()
