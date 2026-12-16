"""Read an exact memory record and its retained event at their archive origin."""

from html import escape
from urllib.parse import urlencode
from uuid import UUID

from fastapi.responses import HTMLResponse

from jarvis.memory_contract import (
    MemoryError,
    Missing,
    OpenInput,
    OpenPage,
    Record,
    RecordReference,
    Store,
)
from jarvis.memory_service import MemoryService


def _record(record: Record) -> str:
    provenance = record.provenance
    byline = " · ".join(
        value
        for value in (
            record.role,
            record.kind.replace("_", " "),
            provenance.provider,
            provenance.account,
        )
        if value
    )
    if provenance.occurred_at is not None:
        byline += " · " + provenance.occurred_at.isoformat(sep=" ", timespec="seconds")
    elif provenance.created_at is not None:
        byline += " · created " + provenance.created_at.isoformat(
            sep=" ", timespec="seconds"
        )
    elif provenance.received_at is not None:
        byline += " · received " + provenance.received_at.isoformat(
            sep=" ", timespec="seconds"
        )
    if provenance.synthesis is not None:
        byline += " · archive synthesis"
    if record.part is not None and record.part_count is not None:
        byline += f" · part {record.part + 1} of {record.part_count}"

    omissions: list[str] = []
    if record.clipped:
        omissions.append("display clipped")
    attributes = record.attributes
    secret_omissions = getattr(attributes, "secret_omissions", 0)
    if secret_omissions:
        omissions.append(f"{secret_omissions} secret values omitted")
    match record.kind:
        case "context":
            omissions.append("reference only · original body omitted")
        case "tool_call" | "tool_result":
            if record.attributes.omitted_characters:
                omissions.append(
                    f"{record.attributes.omitted_characters} characters omitted"
                )
            if record.kind == "tool_result" and record.attributes.source_output:
                output = record.attributes.source_output
                if output.state != "reported":
                    reason = f"source output {output.state}"
                    if output.omitted_characters is not None:
                        reason += f" · {output.omitted_characters} characters omitted"
                    omissions.append(reason)
        case "attachment":
            if record.attributes.text_availability != "full":
                omissions.append(
                    f"attachment text {record.attributes.text_availability}"
                )
        case "gap":
            omissions.append(f"source {record.attributes.reason}")
        case "memory_reference":
            omissions.append("only archive references retained")
            if record.attributes.omitted_reference_count:
                omissions.append(
                    f"{record.attributes.omitted_reference_count} references omitted"
                )
        case _:
            pass
    notice = (
        f'<p class="memory-byline">{escape(" · ".join(omissions))}</p>'
        if omissions
        else ""
    )
    return (
        f'<article><p class="memory-byline">{escape(byline)}</p>'
        f"{notice}<pre>{escape(record.text)}</pre></article>"
    )


async def _open(
    memory: MemoryService, ref: RecordReference, event: bool, cursor: str | None
) -> OpenPage:
    if not event:
        if cursor is not None:
            raise MemoryError("invalid_input")
        return await memory.open(OpenInput(identities=(ref,)), cutoff=None)

    if ref.store != "source_record":
        raise MemoryError("not_found")
    window = (await memory.open(OpenInput(around=ref), cutoff=None)).window
    if window is not None:
        for row in window.records:
            if row.ref == ref and row.full_event is not None:
                return await memory.open(
                    OpenInput(event=row.full_event, cursor=cursor), cutoff=None
                )
    raise MemoryError("not_found")


async def memory_page(
    memory: MemoryService | None,
    store: Store,
    identifier: UUID,
    *,
    event: bool,
    cursor: str | None,
    csp: str,
) -> HTMLResponse:
    href = f"/memory/{store}/{identifier}"
    title, body, status = "memory record unavailable", "", 404
    try:
        if memory is None:
            raise MemoryError("unavailable")
        ref = RecordReference(store=store, id=identifier)
        page = await _open(memory, ref, event, cursor)
        if any(
            isinstance(row, Missing) and row.error == "retired" for row in page.records
        ):
            raise MemoryError("retired")
        records = [row for row in page.records if not isinstance(row, Missing)]
        if not records or (
            not event and (len(records) != 1 or records[0].reference != ref)
        ):
            raise MemoryError("not_found")
        title, status = ("retained event" if event else "memory record"), 200
        body = "".join(_record(record) for record in records)
        if len(records) != len(page.records):
            body += "<p>some parts are unavailable</p>"
        if event:
            body = f'<p><a href="{href}">cited record</a></p>' + body
            if page.cursor is not None:
                query = escape(urlencode({"event": "true", "cursor": page.cursor}))
                body += f'<p><a href="{href}?{query}">next parts</a></p>'
        elif records[0].event_reference is not None:
            body += f'<p><a href="{href}?event=true">open retained event</a></p>'
    except MemoryError as exc:
        if exc.code == "unavailable":
            status = 503
        elif exc.code == "retired":
            title, status = "memory record retired", 409
        elif exc.code == "stale_view":
            status = 409
        elif exc.code == "invalid_input":
            status = 422
    return HTMLResponse(
        '<!doctype html><html lang="en"><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width, initial-scale=1">'
        f'<title>{title}</title><link rel="stylesheet" href="/static/home/memory.css">'
        f"<main><h1>{title}</h1>{body}</main></html>",
        status_code=status,
        headers={"Content-Security-Policy": csp},
    )
