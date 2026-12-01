"""Persist exact Google calls until the owner decides and record their outcomes."""

from __future__ import annotations

import io
import json
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import cast
from uuid import UUID, uuid4

from sqlalchemy import Select, insert, select, update
from sqlalchemy.engine import RowMapping
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.db import (
    message,
    native_attempt,
    native_input_delivery,
    native_invocation,
    proven_native_delivery,
    workspace_approval,
)
from jarvis.home_notices import enqueue_notice
from jarvis.messages import append_waking_input, latest_control
from jarvis.ownership import Database, lock_conversation
from jarvis.workspace_mcp import (
    Obj,
    Product,
    WorkspaceApprovalCall,
    WorkspaceApprovalForm,
    WorkspaceApprovalRequired,
    WorkspaceError,
    WorkspaceMcpClient,
    WorkspaceRequest,
)
from jarvis.workspace_permissions import agent_read_only
from jarvis.workspace_waits import release_workspace_approval_wait

_A = workspace_approval.c


class WorkspaceApprovals:
    def __init__(
        self, database: Database, scope: str, current_grant: Callable[[], UUID | None]
    ):
        self._database = database
        self._scope = scope
        self._current_grant = current_grant
        self.notify_work: Callable[[], None] = lambda: None
        self.notify_delivery: Callable[[], None] = lambda: None

    async def offer(self, call: WorkspaceApprovalCall) -> UUID:
        async with self._database.begin() as conn:
            await lock_conversation(conn, self._scope)
            query = self._matching(call.invocation, call.request).where(
                _A.state != "finished"
            )
            approval_ref = await conn.scalar(query.with_only_columns(_A.approval_ref))
            if approval_ref is not None:
                return approval_ref
            invocation = (
                await conn.execute(
                    select(
                        native_invocation.c.request_message_id,
                        native_invocation.c.attempt_id,
                        native_invocation.c.proposal["input_ids"].label("input_ids"),
                    )
                    .join(
                        native_attempt,
                        native_attempt.c.id == native_invocation.c.attempt_id,
                    )
                    .where(
                        native_invocation.c.id == call.invocation,
                        native_attempt.c.conversation_id == self._scope,
                        native_invocation.c.validation == "accepted",
                    )
                )
            ).one_or_none()
            origin = None if invocation is None else invocation.request_message_id
            if invocation is not None and origin is None:
                origin = await conn.scalar(
                    select(message.c.id)
                    .join(
                        native_input_delivery,
                        native_input_delivery.c.message_id == message.c.id,
                    )
                    .where(
                        native_input_delivery.c.attempt_id == invocation.attempt_id,
                        native_input_delivery.c.was_waking.is_(True),
                        proven_native_delivery,
                        message.c.source_conversation_id == self._scope,
                        message.c.id.in_(
                            tuple(UUID(value) for value in invocation.input_ids)
                        ),
                    )
                    .order_by(native_input_delivery.c.ordinal.desc())
                    .limit(1)
                )
                if origin is None:
                    raise WorkspaceError("invocation_unavailable", known_no_effect=True)
            approval_ref = await self._offer(conn, call, origin)
        self.notify_delivery()
        return approval_ref

    async def _offer(
        self,
        conn: AsyncConnection,
        call: WorkspaceApprovalCall,
        origin: UUID | None,
        *,
        approval_ref: UUID | None = None,
    ) -> UUID:
        identifier = uuid4()
        approval_ref = approval_ref or identifier
        now = datetime.now(UTC)
        request = call.request
        await conn.execute(
            insert(workspace_approval).values(
                id=identifier,
                approval_ref=approval_ref,
                scope=self._scope,
                invocation_id=call.invocation,
                origin_id=origin,
                grant_id=request.grant_id,
                product=request.product,
                operation=request.operation,
                account=call.account,
                target_key=request.target_key,
                request={
                    "schema_pin": call.schema_pin,
                    "arguments_json": json.dumps(call.arguments, allow_nan=False),
                    "state_json": json.dumps(call.form.state),
                    "prompt": call.form.prompt,
                    "choices": call.form.choices,
                    "max_response_bytes": call.max_response_bytes,
                    "download_limit": call.download_limit,
                    "pinned": call.pinned,
                },
                state="offered",
                created_at=now,
            )
        )
        await conn.execute(
            insert(message).values(
                id=identifier,
                role="host",
                text=f"google approval for {request.product}.{request.operation}.",
                source="workspace_consent",
                source_conversation_id=self._scope,
                source_message_id=str(identifier),
                created_at=now,
                processed_at=now,
            )
        )
        await enqueue_notice(conn, identifier)
        return approval_ref

    async def pending(self, invocation: UUID | None = None) -> list[Obj]:
        query = (
            select(
                _A.id,
                _A.product,
                _A.operation,
                _A.account,
                _A.created_at,
                _A.request["prompt"].as_string().label("prompt"),
                _A.request["choices"].label("choices"),
            )
            .outerjoin(message, message.c.id == _A.origin_id)
            .where(
                _A.scope == self._scope,
                _A.state == "offered",
                _A.grant_id == self._current_grant(),
                message.c.request_state.is_distinct_from("stopped"),
            )
            .order_by(_A.created_at, _A.id)
        )
        if invocation is not None:
            query = query.where(_A.invocation_id == invocation)
        async with self._database.connect() as conn:
            rows = (await conn.execute(query)).mappings().all()
        return [
            {
                "id": str(row["id"]),
                "product": row["product"],
                "operation": row["operation"],
                "account": row["account"],
                "created_at": row["created_at"].isoformat(),
                "prompt": row["prompt"],
                "choices": [
                    {"value": value, "label": label} for value, label in row["choices"]
                ],
            }
            for row in rows
        ]

    async def respond(self, identifier: UUID, choice: str | None) -> bool:
        async with self._database.begin() as conn:
            await lock_conversation(conn, self._scope)
            row = (
                (
                    await conn.execute(
                        select(workspace_approval)
                        .where(_A.scope == self._scope, _A.id == identifier)
                        .with_for_update()
                    )
                )
                .mappings()
                .one_or_none()
            )
            if (
                row is None
                or row["state"] != "offered"
                or row["grant_id"] != self._current_grant()
                or not await self._origin_current(conn, row)
                or (
                    choice is not None and choice not in dict(row["request"]["choices"])
                )
            ):
                return False
            if choice is None:
                await self._finish(conn, row, {"status": "declined"}, choice=choice)
            else:
                await conn.execute(
                    update(workspace_approval)
                    .where(_A.id == identifier)
                    .values(state="approved", choice=choice)
                )
        self.notify_work()
        return True

    def _matching(
        self, invocation: UUID, request: WorkspaceRequest
    ) -> Select[tuple[object, ...]]:
        return select(workspace_approval).where(
            _A.scope == self._scope,
            _A.invocation_id == invocation,
            _A.grant_id == request.grant_id,
            _A.product == request.product,
            _A.operation == request.operation,
            _A.target_key == request.target_key,
        )

    async def reopen_download(
        self, invocation: UUID, request: WorkspaceRequest
    ) -> Obj | None:
        # The download endpoint supplies the same invocation ID on a retry.
        async with self._database.connect() as conn:
            row = (
                (
                    await conn.execute(
                        self._matching(invocation, request)
                        .with_only_columns(_A.state, _A.result, _A.approval_ref)
                        .where(_A.origin_id.is_(None))
                        .order_by(_A.created_at.desc(), _A.id.desc())
                        .limit(1)
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            return None
        if row["state"] != "finished":
            raise WorkspaceError(
                "approval_pending",
                known_no_effect=True,
                approval_ref=row["approval_ref"],
            )
        result = row["result"]
        if result["status"] != "complete":
            raise WorkspaceError(result.get("code", "denied"), known_no_effect=True)
        return cast(Obj, json.loads(result["response_json"]))

    async def file(self, identifier: UUID) -> bytes | None:
        async with self._database.connect() as conn:
            return await conn.scalar(
                select(_A.binary).where(_A.scope == self._scope, _A.id == identifier)
            )

    async def _origin_current(self, conn: AsyncConnection, row: RowMapping) -> bool:
        origin = row["origin_id"]
        return (
            origin is None
            or await conn.scalar(
                select(message.c.id).where(
                    message.c.id == origin,
                    message.c.source_conversation_id == self._scope,
                    message.c.request_state.is_distinct_from("stopped"),
                )
            )
            is not None
        )

    async def recover(self) -> None:
        """An interrupted provider submission may have executed."""
        async with self._database.begin() as conn:
            await lock_conversation(conn, self._scope)
            rows = (
                (
                    await conn.execute(
                        select(workspace_approval).where(
                            _A.scope == self._scope, _A.state == "sending"
                        )
                    )
                )
                .mappings()
                .all()
            )
            for row in rows:
                await self._finish(
                    conn,
                    row,
                    {
                        "status": "failed",
                        "code": "approval_outcome_unknown",
                        "known_no_effect": False,
                    },
                )

    async def run_one(
        self,
        client: WorkspaceMcpClient,
        recheck: Callable[[WorkspaceApprovalCall, UUID | None], Awaitable[None]],
        observe_draft: Callable[[WorkspaceApprovalCall, Obj], Awaitable[Obj]],
    ) -> bool:
        async with self._database.connect() as conn:
            row = (
                (
                    await conn.execute(
                        select(workspace_approval)
                        .where(_A.scope == self._scope, _A.state == "approved")
                        .order_by(_A.created_at, _A.id)
                        .limit(1)
                    )
                )
                .mappings()
                .one_or_none()
            )
        if row is None:
            return False

        saved = row["request"]
        call = WorkspaceApprovalCall(
            request=WorkspaceRequest(
                cast(Product, row["product"]),
                row["operation"],
                row["grant_id"],
                row["target_key"],
            ),
            invocation=row["invocation_id"],
            account=row["account"],
            schema_pin=saved["schema_pin"],
            arguments=json.loads(saved["arguments_json"]),
            form=WorkspaceApprovalForm(
                saved["prompt"],
                tuple((value, label) for value, label in saved["choices"]),
                json.loads(saved["state_json"]),
            ),
            max_response_bytes=saved["max_response_bytes"],
            download_limit=saved["download_limit"],
            pinned=saved["pinned"],
        )

        async def enter() -> None:
            await recheck(call, row["origin_id"])
            async with self._database.begin() as conn:
                await lock_conversation(conn, self._scope)
                if not await self._origin_current(conn, row):
                    raise WorkspaceError("cancelled", known_no_effect=True)
                if await conn.scalar(latest_control(self._scope)) == "pause":
                    raise WorkspaceError("approval_paused", known_no_effect=True)
                entered = await conn.scalar(
                    update(workspace_approval)
                    .where(_A.id == row["id"], _A.state == "approved")
                    .values(state="sending")
                    .returning(_A.id)
                )
                if entered is None:
                    raise WorkspaceError("approval_claimed", known_no_effect=True)

        replacement = None
        binary = None
        response = None
        try:
            with io.BytesIO() as file:
                response = await client.continue_approval(
                    call,
                    row["choice"],
                    enter,
                    output=file if call.download_limit is not None else None,
                )
                if call.download_limit is not None:
                    binary = file.getvalue()
            outcome: Obj = {
                "status": "complete",
                "response_json": json.dumps(response, allow_nan=False),
            }
        except WorkspaceApprovalRequired as exc:
            replacement = exc.call
            outcome = {"status": "replaced"}
        except WorkspaceError as exc:
            if exc.kind in {"approval_claimed", "approval_paused"}:
                return False
            if exc.kind == "denied" and exc.known_no_effect:
                outcome = {"status": "declined"}
            elif (
                call.form.state is not None
                and row["choice"] != "DENY_ONCE"
                and exc.kind == "invalid_arguments"
                and exc.known_no_effect
                and exc.origin in {"jsonrpc", "tool_result"}
            ):
                replacement = replace(
                    call,
                    form=WorkspaceApprovalForm(
                        "google rejected the stored approval. retry this exact "
                        "request? google may run it or ask for a new approval.\n\n"
                        + call.form.prompt,
                        (("retry", "retry this request"),),
                        None,
                    ),
                )
                outcome = {"status": "replaced"}
            else:
                outcome = {
                    "status": "failed",
                    "code": exc.kind,
                    "known_no_effect": exc.known_no_effect,
                }
        async with self._database.begin() as conn:
            await lock_conversation(conn, self._scope)
            state = await conn.scalar(
                select(_A.state).where(_A.id == row["id"]).with_for_update()
            )
            if state not in {"approved", "sending"}:
                return False
            await self._finish(conn, row, outcome, binary=binary)
            if replacement is not None:
                await self._offer(
                    conn,
                    replacement,
                    row["origin_id"],
                    approval_ref=row["approval_ref"],
                )
        if response is not None and (call.request.product, call.request.operation) == (
            "gmail",
            "create_draft",
        ):
            try:
                observed = await observe_draft(call, response)
            except WorkspaceError as exc:
                observed = {"draft_readback_error": exc.kind}
            if observed:
                async with self._database.begin() as conn:
                    await conn.execute(
                        update(workspace_approval)
                        .where(_A.id == row["id"])
                        .values(result=outcome | observed)
                    )
        self.notify_delivery()
        return True

    async def _finish(
        self,
        conn: AsyncConnection,
        row: RowMapping,
        outcome: Obj,
        *,
        choice: str | None = None,
        binary: bytes | None = None,
    ) -> None:
        now = datetime.now(UTC)
        finished = await conn.scalar(
            update(workspace_approval)
            .where(_A.id == row["id"], _A.state != "finished")
            .values(
                state="finished",
                finished_at=now,
                result=outcome,
                request=None,
                binary=binary,
                choice=row["choice"] if choice is None else choice,
            )
            .returning(_A.id)
        )
        if finished is None:
            return
        origin = row["origin_id"]
        status = outcome["status"]
        if origin is None or status == "replaced":
            return
        if outcome.get("known_no_effect") is True and not await self._origin_current(
            conn, row
        ):
            return
        product = row["product"]
        operation = row["operation"]
        fact = {
            "approval_id": str(row["id"]),
            "approval_ref": str(row["approval_ref"]),
            "invocation_id": str(row["invocation_id"]),
            "product": product,
            "operation": operation,
            "effect": "read" if agent_read_only(product, operation) else "write",
            "status": status,
        }
        if "code" in outcome:
            fact.update(
                code=outcome["code"], known_no_effect=outcome.get("known_no_effect")
            )
        if status == "complete":
            fact["result_part"] = "workspace_approval_result"
            invocation = (
                await conn.execute(
                    select(
                        native_invocation.c.action_id, native_invocation.c.tool_id
                    ).where(native_invocation.c.id == row["invocation_id"])
                )
            ).one_or_none()
            if invocation is not None:
                if invocation.action_id is not None:
                    fact["action_id"] = str(invocation.action_id)
                elif invocation.tool_id != "workspace.read":
                    fact["reopen_original_tool"] = invocation.tool_id
            if binary is not None:
                fact["file_path"] = f"/api/workspace/approvals/{row['id']}/file"
        event = await append_waking_input(
            conn,
            role="host",
            text=json.dumps(fact, ensure_ascii=False, separators=(",", ":")),
            source="workspace_approval",
            source_conversation_id=self._scope,
            source_message_id=str(row["id"]),
            created_at=now,
            parent_request_id=origin,
        )
        await release_workspace_approval_wait(
            conn, self._scope, origin, row["approval_ref"], event.message.id, now
        )
