"""Read an exact memory record and its retained event at their archive origin."""

import json
from html import escape
from typing import Literal
from uuid import UUID

from fastapi.responses import HTMLResponse

from jarvis.memory_contract import MemoryError, OpenInput, Record
from jarvis.memory_service import MemoryService

type Store = Literal["source_record", "memory_log", "record"]


def _record(record: Record) -> str:
    attrs = record.attributes
    labels: list[object] = [
        record.role,
        record.kind.replace("_", " "),
        record.provider,
        record.host,
        record.profile,
        record.native_id,
    ]
    if isinstance(submission := attrs.get("agent_submission"), dict):
        labels.extend(
            submission.get(key)
            for key in (
                "machine",
                "account",
                "client",
                "owner_user_id",
                "principal",
                "label",
                "native_conversation_id",
            )
        )
    if isinstance(delivery := attrs.get("delivery"), dict):
        labels.append(delivery.get("sender_id"))
    origin = attrs.get("inherited_origin")
    if isinstance(origin, dict):
        origin = json.dumps(origin, ensure_ascii=False)
    if isinstance(origin, str):
        labels.append(f"inherited from {origin}")
    if attrs.get("synthesis") is not None:
        labels.append("archive synthesis")
    if record.occurred_at:
        labels.append(f"occurred {record.occurred_at}")
    labels.append(f"received {record.received_at}")
    if record.part_count > 1:
        labels.append(f"part {record.part + 1} of {record.part_count}")
    if count := attrs.get("secret_omissions"):
        labels.append(f"{count} secret values omitted")
    if count := attrs.get("omitted_characters"):
        labels.append(f"{count} characters omitted")
    if isinstance(output := attrs.get("source_output"), dict):
        if (state := output.get("state")) and state != "reported":
            labels.append(f"source output {state}")
        if output.get("omitted_characters") is not None:
            labels.append(f"{output['omitted_characters']} characters omitted")
    if (availability := attrs.get("text_availability")) and availability != "full":
        labels.append(f"attachment text {availability}")
    if record.kind in {"gap", "revision"} and (reason := attrs.get("reason")):
        labels.append(f"source {reason}")
    if record.kind == "context":
        labels.append("reference only · original body omitted")
    if record.kind == "memory_reference":
        labels.append("only archive references retained")
        if count := attrs.get("omitted_reference_count"):
            labels.append(f"{count} references omitted")
    byline = " · ".join(label for label in labels if isinstance(label, str) and label)
    return (
        f'<article><p class="memory-byline">{escape(byline)}</p>'
        f"<pre>{escape(record.text)}</pre></article>"
    )


async def memory_page(
    memory: MemoryService | None,
    store: Store,
    identifier: UUID,
    *,
    event: bool,
    offset: int = 0,
    csp: str,
) -> HTMLResponse:
    href = f"/memory/{store}/{identifier}"
    try:
        if memory is None:
            raise MemoryError("unavailable")
        page = await memory.open(
            OpenInput(event=str(identifier), offset=offset)
            if event
            else OpenInput(ids=(str(identifier),), offset=offset)
        )
        title, status = ("retained event" if event else "memory record"), 200
        body = "".join(_record(record) for record in page.records)
        if event:
            body = f'<p><a href="{href}">cited record</a></p>' + body
            if page.next_offset is not None:
                body += (
                    f'<p><a href="{href}?event=true&amp;offset={page.next_offset}">'
                    "next parts</a></p>"
                )
        elif page.records[0].part_count > 1:
            body += f'<p><a href="{href}?event=true">open retained event</a></p>'
    except MemoryError as exc:
        title, body = "memory record unavailable", ""
        status = {"not_found": 404, "invalid_input": 422, "timeout": 504}.get(
            exc.code, 503
        )
    return HTMLResponse(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{title}</title><link rel="stylesheet" href="/static/home/memory.css">'
        f"<main><h1>{title}</h1>{body}</main></html>",
        status_code=status,
        headers={"Content-Security-Policy": csp},
    )
