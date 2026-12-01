"""Bind a reply to the original Workspace observations and project one selected item."""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Mapping, Sequence
from datetime import UTC, datetime
from typing import TYPE_CHECKING, Any, cast
from uuid import UUID

from llm_tools import canonical_json_bytes
from llm_tools.content import projection_digest
from sqlalchemy import case, func, or_, select
from sqlalchemy.ext.asyncio import AsyncConnection

from jarvis.db import native_attempt, native_invocation, read_position
from jarvis.library_contract import READ_ROUTES
from jarvis.messages import causal_component_ids
from jarvis.workspace_enrollment import WorkspaceEnrollment
from jarvis.workspace_links import workspace_link
from jarvis.workspace_reads import (
    NATIVE_MESSAGE_FORMATS,
    PLAIN_TEXT_PROJECTION,
    Chunk,
    Coverage,
    Envelope,
    EventHit,
    message_projection,
    observed_download,
)

if TYPE_CHECKING:
    from jarvis.native_protocol import NexusSource, Source
    from jarvis.workspace_write_models import FrozenWorkspaceWrite

type Data = dict[str, Any]
type Record = Mapping[str, Any]
MAX_SOURCES = 32
_MAIL_FIELDS = ("from", "to", "cc", "date", "subject", "reply-to")
_SOURCE_TOOLS = (
    "gmail.search",
    "gmail.read_thread",
    "gmail.get_message",
    "calendar.get_event",
    "calendar.list_events",
)


def _utc(value: str) -> str:
    stamp = datetime.fromisoformat(value)
    if stamp.tzinfo is None:
        raise ValueError("missing observation zone")
    return (
        stamp.astimezone(UTC).isoformat(timespec="microseconds").replace("+00:00", "Z")
    )


def _ranges(
    pieces: list[tuple[int, bytes, str]], total: int
) -> list[tuple[int, bytes, str]]:
    """Merge overlapping/adjacent observations without filling an unread byte."""
    result: list[tuple[int, bytes, str]] = []
    for start, data, stamp in sorted(pieces):
        if not 0 <= start <= start + len(data) <= total:
            raise ValueError("range outside projection")
        if result:
            first, previous, prior_stamp = result[-1]
            overlap = first + len(previous) - start
            if overlap >= 0:
                shared = min(len(data), overlap)
                if previous[start - first : start - first + shared] != data[:shared]:
                    raise ValueError("overlap differs")
                result[-1] = (first, previous + data[shared:], max(stamp, prior_stamp))
                continue
        result.append((start, data, stamp))
    return result


def _time(value: Data) -> str:
    return " ".join(
        x
        for x in (value.get("dateTime") or value.get("date"), value.get("timeZone"))
        if x
    )


def _event(
    item: str, row: Record, grant: WorkspaceEnrollment | FrozenWorkspaceWrite
) -> Data:
    args, page = row["arguments"], row["value"]
    if row["tool_id"] not in ("calendar.list_events", "calendar.get_event") or (
        row["tool_id"] == "calendar.get_event" and args.get("event_id") != item
    ):
        raise ValueError("wrong event tool or selector")
    matches = [
        e
        for e in page["items"]
        if e.get("kind") == "event" and e.get("event_id") == item
    ]
    if len(matches) != 1:
        raise ValueError("event not unambiguously observed")
    event = EventHit.model_validate(matches[0]).model_dump(exclude_none=True)
    fields: list[Data] = []
    for key, label in (
        ("summary", "title"),
        ("start", "start"),
        ("end", "end"),
        ("status", "status"),
        ("location", "location"),
        ("description", "description"),
        ("attendees", "attendees"),
        ("recurrence", "recurrence"),
        ("recurring_event_id", "recurring event"),
        ("original_start_time", "original start"),
        ("updated", "updated in calendar"),
    ):
        if key not in event:
            continue
        value = event[key]
        if key in ("start", "end", "original_start_time"):
            value = _time(value)
        elif key == "attendees":
            value = "\n".join(
                ", ".join(
                    str(a[k])
                    for k in ("displayName", "email", "responseStatus")
                    if a.get(k)
                )
                + "".join(
                    f" ({flag})"
                    for k, flag in (
                        ("self", "self"),
                        ("organizer", "organizer"),
                        ("optionalAttendee", "optional"),
                    )
                    if a.get(k)
                )
                for a in value
            )
        elif key == "recurrence":
            value = "\n".join(value)
        fields.append({"label": label, "value": value})
    omissions: list[str] = []
    if page["coverage"]["state"] == "partial":
        omissions.append("calendar returned a partial result")
    return dict(
        state="available",
        kind="event",
        observed_at=_utc(page["observed_at"]),
        coverage=dict(kind="event", omissions=omissions, passage="unrequested"),
        fields=fields,
        segments=[],
        focus=None,
        original_url=workspace_link(
            event.get("link"),
            "calendar",
            item,
            args["calendar_id"],
            account=grant.account,
        ),
    )


def project(
    kind: str,
    item: str,
    rows: Sequence[Record],
    grant: WorkspaceEnrollment | FrozenWorkspaceWrite,
    passage: str | None,
) -> Data:
    """Render observed fields and offsets. Refuse inconsistent evidence."""
    if not rows or not item:
        raise ValueError("no observations")
    if kind == "event":
        if len(rows) != 1 or passage is not None:
            raise ValueError("event requires one observation")
        return _event(item, rows[0], grant)
    if kind != "mail":
        raise ValueError("unrecognized source kind")
    preview_fields: dict[str, set[str]] = defaultdict(set)
    header_fields: dict[str, set[str]] = defaultdict(set)
    filenames: list[tuple[str, ...]] = []
    downloads: dict[str, Data] = {}
    groups: dict[
        tuple[str, str | None, str | None, str, int, str | None],
        list[tuple[int, bytes, str]],
    ] = defaultdict(list)
    types: dict[str, str] = {}
    omissions: list[str] = []
    times: list[str] = []
    raw_ranges: list[Data] = []
    url = None
    for row in rows:
        tool, args, page = row["tool_id"], row["arguments"], row["value"]
        at = _utc(page["observed_at"])
        times.append(at)
        coverage = Coverage.model_validate(page["coverage"])
        if coverage.state == "partial":
            omissions.append(
                coverage.reason.replace("_", " ")
                if coverage.reason
                else "partial observation"
            )
        if tool == "gmail.search":
            hits = [
                p
                for t in page["items"]
                if t.get("kind") == "thread"
                for p in t["previews"]
                if p["message_id"] == item
            ]
            if len(hits) != 1:
                raise ValueError("missing or ambiguous preview")
            h = hits[0]
            for label, key in (
                ("from", "sender"),
                ("subject", "subject"),
                ("date", "date"),
            ):
                if h.get(key) is not None:
                    preview_fields[label].add(h[key])
            url = (
                workspace_link(h.get("link"), "gmail", item, account=grant.account)
                or url
            )
        elif tool == "gmail.read_thread":
            if not any(
                m.get("kind") == "message" and m["message_id"] == item
                for m in page["items"]
            ):
                raise ValueError("message not in observed thread page")
            omissions.append("only thread membership was observed")
        elif tool == "gmail.get_message":
            mail = page["mail"]
            if (
                args.get("message_id"),
                mail["message_id"],
                mail["account"],
                mail["draft_id"],
            ) != (item, item, grant.account, None):
                raise ValueError("different message or account")
            url = (
                workspace_link(page.get("link"), "gmail", item, account=grant.account)
                or url
            )
            if args.get("section") == "attachment":
                _, file = observed_download(
                    UUID(str(row["id"])), args, page, account=grant.account
                )
                downloads[file.part_id] = dict(
                    name=file.name,
                    size=file.size,
                    sha256=file.sha256,
                    url=file.download_url,
                )
                continue
            if page.get("envelope") is not None:
                if args.get("section", "text") not in {"text", *NATIVE_MESSAGE_FORMATS}:
                    raise ValueError("different envelope representation")
                envelope = Envelope.model_validate(page["envelope"])
                if envelope.more_attachment_metadata is not None:
                    omissions.append(
                        "only the first eight attachment descriptors were shown"
                    )
                if envelope.attachments:
                    for detail in envelope.attachments:
                        label = detail.name or "unnamed file"
                        if detail.mime:
                            label += f" ({detail.mime})"
                        preview_fields["file metadata"].add(label)
                for label, observed in (
                    ("from", envelope.sender),
                    ("to", envelope.to),
                    ("cc", envelope.cc),
                    ("subject", envelope.subject),
                    ("date", envelope.date),
                ):
                    if observed is not None:
                        preview_fields[label].add(
                            ", ".join(observed)
                            if isinstance(observed, list)
                            else observed
                        )
                if (
                    page.get("chunk") is None
                    and coverage.reason == "plain_text_unavailable"
                    and coverage.state == "partial"
                ):
                    continue
            chunk = Chunk.model_validate(page["chunk"])
            # Absent section selected the MIME manifest in retained v1 originals.
            section = args.get(
                "section",
                "text" if chunk.projection == PLAIN_TEXT_PROJECTION else "message",
            )
            data = chunk.text.encode()
            if (
                chunk.projection != message_projection(section)
                or chunk.offset != args.get("offset", 0)
                or chunk.end_offset != chunk.offset + len(data)
                or args.get("digest") not in (None, chunk.digest)
            ):
                raise ValueError("invalid observed range")
            key = (
                section,
                args.get("part_id"),
                args.get("text_view"),
                chunk.digest,
                chunk.total_bytes,
                coverage.visibility,
            )
            groups[key].append((chunk.offset, data, at))
        else:
            raise ValueError("wrong mail tool")

    bodies: list[
        tuple[
            str,
            str,
            str,
            list[tuple[int, bytes, str]],
            list[tuple[int, bytes, str]],
            bool,
        ]
    ] = []
    for (section, part, view, digest, total, visibility), pieces in groups.items():
        ranges = _ranges(pieces, total)
        complete = len(ranges) == 1 and ranges[0][0] == 0 and len(ranges[0][1]) == total
        if complete:
            source = dict(
                account=grant.account,
                grant_id=str(grant.grant_id),
                message_id=item,
                draft_id=None,
                section=section,
                part_id=part,
                text_view=view,
            )
            if visibility == "v1":
                source["endpoint"] = visibility
            if (
                projection_digest(
                    source,
                    message_projection(section),
                    hashlib.sha256(ranges[0][1]).hexdigest(),
                )
                != digest
            ):
                raise ValueError("complete projection differs from original digest")
        if section == "text" and part is None and view is None:
            bodies.append(
                ("google plain text", "plain", digest, pieces, ranges, complete)
            )
        elif section == "raw" and part is None and view is None:
            for start, data, _ in ranges:
                raw_ranges.append(
                    dict(
                        label=f"MIME base64 [{start}, {start + len(data)}) of {total}",
                        value=data.decode("ascii"),
                    )
                )
        elif section in NATIVE_MESSAGE_FORMATS and part is None and view is None:
            if complete:
                payload = json.loads(ranges[0][1])
                if payload.get("id") != item:
                    raise ValueError("native message selector differs")
            name = NATIVE_MESSAGE_FORMATS[section]
            bodies.append((name, "json", digest, pieces, ranges, complete))
            omissions.append(f"google {name} fields shown as JSON")
        elif section == "message":
            if not complete:
                omissions.append("metadata partial")
                continue
            metadata = json.loads(ranges[0][1])
            if metadata["message_id"] != item or metadata["draft_id"] is not None:
                raise ValueError("metadata selector differs")
            for name in _MAIL_FIELDS:
                values = [
                    h["value"] for h in metadata["headers"] if h["name"].lower() == name
                ]
                if values:
                    header_fields[name].add("\n".join(values))
            filenames.append(
                tuple(
                    p["filename"]
                    for p in metadata["parts"]
                    if p["is_file"] and p.get("filename")
                )
            )
            types.update({p["part_id"]: p["media_type"] for p in metadata["parts"]})
        elif (
            section == "body_part"
            and part
            and view is not None
            and view in ("readable", "decoded")
        ):
            bodies.append((part, view, digest, pieces, ranges, complete))
        else:
            raise ValueError("unknown observed mail section")
    output_fields: list[Data] = []
    for label in _MAIL_FIELDS:
        values = header_fields[label] or preview_fields[label]
        if len(values) == 1:
            output_fields.append(dict(label=label, value=next(iter(values))))
        elif values:
            omissions.append(f"conflicting {label}")
    if len(set(filenames)) > 1:
        omissions.append("conflicting filenames")
    elif filenames:
        output_fields.extend(dict(label="file", value=f) for f in filenames[0])
    output_fields.extend(
        dict(label="file metadata", value=name)
        for name in sorted(preview_fields["file metadata"])
    )
    output_fields.extend(raw_ranges)

    segments: list[Data] = []
    matches: list[Data | None] = []
    needle = passage.encode() if passage else b""
    for part, view, digest, pieces, ranges, complete in bodies:
        if view == "decoded" and any(
            p == part and v == "readable" for p, v, *_ in bodies
        ):
            continue
        if view == "decoded" and types.get(part) in (None, "text/html"):
            omissions.append("decoded source text")
        if not complete:
            omissions.append("some byte ranges were not read")
        # Keep each returned page's time. Trim only overlaps already proved equal.
        through = 0
        for start, data, stamp in sorted(pieces):
            end = start + len(data)
            if end <= through:
                continue
            trim = max(start, through) - start
            data = data[trim:]
            start += trim
            through = end
            segments.append(
                dict(
                    part=part,
                    digest=digest,
                    observed_at=stamp,
                    start=start,
                    end=start + len(data),
                    text=data.decode(),
                )
            )
        for start, data, _ in ranges:
            if needle:
                match = data.find(needle)
                if match >= 0:
                    matches.append(
                        dict(
                            part=part,
                            digest=digest,
                            start=start + match,
                            end=start + match + len(needle),
                        )
                    )
                    if data.find(needle, match + 1) >= 0:
                        matches.append(None)
    empty_body = any(
        complete and not ranges[0][1]
        for _, view, _, _, ranges, complete in bodies
        if view != "json" and ranges
    )
    if not segments:
        omissions.append(
            "observed an empty body" if empty_body else "no message body was read"
        )
    if len(set(times)) > 1:
        omissions.append("observations at " + ", ".join(sorted(set(times))))
    focus = matches[0] if len(matches) == 1 else None
    return dict(
        state="available",
        kind="mail",
        observed_at=max(times),
        coverage=dict(
            kind="excerpt" if segments or empty_body else "preview",
            omissions=list(dict.fromkeys(omissions)),
            passage="matched"
            if focus
            else "missing"
            if passage is not None
            else "unrequested",
        ),
        fields=output_fields,
        downloads=list(downloads.values()),
        segments=segments,
        focus=focus,
        original_url=url,
    )


async def _originals(
    db: AsyncConnection,
    scope: str,
    grant: WorkspaceEnrollment | FrozenWorkspaceWrite,
    ids: set[UUID],
) -> dict[str, Record]:
    from jarvis.workspace_history import original_workspace_reads

    n, p = native_invocation.c, read_position.c
    revision = n.frozen_contract["implementation_revision"].as_string()
    query = (
        original_workspace_reads(str(grant.grant_id))
        .join(native_attempt, native_attempt.c.id == n.attempt_id)
        .where(
            native_attempt.c.conversation_id == scope,
            n.id.in_(ids),
            n.tool_id.in_(_SOURCE_TOOLS),
            or_(
                revision.in_(
                    [
                        "jarvis-" + func.replace(n.tool_id, ".", "-") + suffix
                        for suffix in ("-workspace-v1", "-workspace-v2")
                    ]
                ),
                (n.tool_id == "gmail.get_message")
                & (revision == "jarvis-gmail-get_message-workspace-v3"),
            ),
            p.result["type"].as_string() == "Success",
        )
    )
    rows = (await db.execute(query)).mappings()
    return {str(r["id"]): dict(r) for r in rows}


async def _deliveries(
    db: AsyncConnection, attempt: UUID, ids: set[UUID]
) -> list[Record]:
    n, p = native_invocation.c, read_position.c
    originals = ["native-invocation:" + str(i) for i in ids]
    # Most callbacks identify the original directly. A receipt.read result at its
    # own position can instead prove the exact pages reopened on this attempt.
    query = (
        select(
            n.tool_id,
            n.proposal["input_ids"].label("inputs"),
            n.proposal["arguments"].label("args"),
            n.read_position,
            case((n.tool_id == "receipt.read", p.result["value"])).label("value"),
        )
        .select_from(native_invocation)
        .join(read_position, n.read_position == p.position)
        .where(
            n.attempt_id == attempt,
            n.validation == "accepted",
            n.reply_recorded_at.is_not(None),
            n.reply_receipt["type"].as_string() == "tool_result_ref",
            n.reply_receipt["success"].as_boolean().is_(True),
            n.reply_receipt["result_ref"].as_string() == p.position,
            p.state == "completed",
            p.result["type"].as_string() == "Success",
            p.contract["tool_id"].as_string() == n.tool_id,
            or_(
                n.read_position.in_(originals),
                (
                    (n.tool_id == "receipt.read")
                    & (
                        n.frozen_contract["implementation_revision"]
                        .as_string()
                        .in_(("jarvis-receipt-read-v3", "jarvis-receipt-read-v4"))
                    )
                    & (
                        n.proposal["arguments"]["selection"]["part"].as_string()
                        == "result"
                    )
                    & (
                        n.proposal["arguments"]["selection"]["kind"].as_string()
                        == "open"
                    )
                    & (
                        n.proposal["arguments"]["selection"]["invocation_id"]
                        .as_string()
                        .in_([str(i) for i in ids])
                    )
                ),
            ),
        )
    )
    return [dict(row) for row in (await db.execute(query)).mappings()]


def _observed(
    ids: list[str],
    request: str,
    component: set[str],
    named: set[str],
    stopped: set[str],
    callbacks: Sequence[Record],
    records: Mapping[str, Record],
) -> bool:
    eligible: set[str] = set()
    pages: dict[str, list[Data]] = defaultdict(list)
    for delivery in callbacks:
        inputs = set(delivery["inputs"])
        if (
            inputs.intersection(stopped)
            or not inputs.intersection(component)
            or not (inputs - component) <= named
        ):
            continue
        if delivery["tool_id"] == "receipt.read":
            args = delivery["args"]
            if args.get("request_ref") != request:
                continue
            value = delivery["value"]
            if (
                value.get("kind") == "open"
                and value.get("part") == "result"
                and value.get("invocation_id") == args["selection"].get("invocation_id")
            ):
                pages[value["invocation_id"]].append(value)
        else:
            key = delivery["read_position"].removeprefix("native-invocation:")
            if key in records and records[key]["tool_id"] == delivery["tool_id"]:
                eligible.add(key)
    for identifier in set(ids) - eligible:
        if identifier not in pages or identifier not in records:
            return False
        data = canonical_json_bytes(
            {"type": "Success", "value": records[identifier]["value"]}
        )
        digest = projection_digest(
            {"invocation_id": identifier}, "result", hashlib.sha256(data).hexdigest()
        )
        covered = 0
        for page in sorted(pages[identifier], key=lambda pg: pg["offset"]):
            start, end = page["offset"], page["end"]
            if not (
                page["digest"] == digest
                and page["total_bytes"] == len(data)
                and 0 <= start <= covered
                and start <= end <= len(data)
                and data[start:end] == page["text"].encode()
            ):
                return False
            covered = max(covered, end)
        if covered != len(data):
            return False
    return True


def _fingerprint(rows: Sequence[Record]) -> str:
    return hashlib.sha256(
        canonical_json_bytes([[r["tool_id"], r["arguments"], r["value"]] for r in rows])
    ).hexdigest()


async def _workspace_sources(
    db: AsyncConnection,
    scope: str,
    attempt: UUID,
    named: set[UUID],
    stopped: set[UUID],
    sources: Sequence[Source],
    grant: WorkspaceEnrollment | None,
) -> list[Data]:
    sources = sources[:MAX_SOURCES]
    slots: list[Data] = [dict(state="unavailable", kind=s.kind) for s in sources]
    if not sources or grant is None:
        return slots
    eligible = named - stopped
    candidates = [
        (i, s)
        for i, s in enumerate(sources)
        if UUID(s.request_id) in eligible
        and 1 <= len(s.reads) <= 8
        and len(set(s.reads)) == len(s.reads)
        and (s.passage is None or len(s.passage.encode()) <= 512)
    ]
    ids = {UUID(r) for _, s in candidates for r in s.reads}
    if not ids:
        return slots
    records = await _originals(db, scope, grant, ids)
    callbacks = await _deliveries(db, attempt, ids)
    components: dict[str, set[str]] = {}
    # Delivery is request-scoped and the fingerprint depends on read order.
    verified_digests: dict[tuple[str, tuple[str, ...]], str] = {}
    for i, s in candidates:
        if s.request_id not in components:
            components[s.request_id] = set(
                map(str, await causal_component_ids(db, (UUID(s.request_id),)))
            )
        try:
            key = s.request_id, tuple(s.reads)
            digest = verified_digests.get(key)
            if digest is None and not _observed(
                s.reads,
                s.request_id,
                components[s.request_id],
                set(map(str, eligible)),
                set(map(str, stopped)),
                callbacks,
                records,
            ):
                continue
            rows = [records[r] for r in s.reads]
            detail = project(s.kind, s.item, rows, grant, s.passage)
            if digest is None:
                digest = _fingerprint(rows)
                verified_digests[key] = digest
            slots[i] = dict(
                state="available",
                kind=s.kind,
                grant_id=str(grant.grant_id),
                subject=grant.subject,
                item=s.item,
                reads=s.reads,
                focus=detail["focus"],
                passage=detail["coverage"]["passage"],
                evidence_digest=digest,
            )
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return slots


def source_is_available(slot: object, grant: WorkspaceEnrollment | None) -> bool:
    if grant is None or not isinstance(slot, dict):
        return False
    entry = cast(Data, slot)
    return entry.get("state") == "available" and (
        entry.get("grant_id"),
        entry.get("subject"),
    ) == (str(grant.grant_id), grant.subject)


async def read_source(
    connection: AsyncConnection,
    scope: str,
    slot: object,
    grant: WorkspaceEnrollment | None,
) -> Data:
    unavailable = {"state": "unavailable"}
    if grant is None or not source_is_available(slot, grant):
        return unavailable
    return await read_original_source(connection, scope, cast(Data, slot), grant)


async def read_original_source(
    connection: AsyncConnection,
    scope: str,
    slot: Data,
    grant: WorkspaceEnrollment | FrozenWorkspaceWrite,
) -> Data:
    """Verify one stored source against original reads in its recorded scope."""
    unavailable = {"state": "unavailable"}
    try:
        reads = slot["reads"]
        if not isinstance(reads, list):
            return unavailable
        ids = cast(list[Any], reads)
        if (
            not 1 <= len(ids) <= 8
            or not all(isinstance(r, str) for r in ids)
            or len(set(ids)) != len(ids)
        ):
            return unavailable
        originals = await _originals(connection, scope, grant, {UUID(r) for r in ids})
        rows = [originals[r] for r in ids]
        if _fingerprint(rows) != slot["evidence_digest"]:
            return unavailable
        detail = project(slot["kind"], slot["item"], rows, grant, None)
        focus = slot["focus"]
        status = slot["passage"]
        if status not in {"unrequested", "matched", "missing"} or (
            status == "matched"
        ) != (focus is not None):
            return unavailable
        if focus is not None:
            if not isinstance(focus, dict) or focus.keys() != {
                "part",
                "digest",
                "start",
                "end",
            }:
                return unavailable
            focus = cast(Data, focus)
            begin, end = focus["start"], focus["end"]
            through = begin
            if type(begin) is not int or type(end) is not int or begin >= end:
                return unavailable
            for seg in detail["segments"]:
                if seg["part"] != focus["part"] or seg["digest"] != focus["digest"]:
                    continue
                if seg["start"] <= through < seg["end"]:
                    text = seg["text"].encode()
                    first = through - seg["start"]
                    through = min(seg["end"], end)
                    selected = text[first : through - seg["start"]].decode()
                    # Browser and Android string offsets both count UTF-16 code units.
                    start = len(text[:first].decode().encode("utf-16-le")) // 2
                    seg["highlight"] = [
                        start,
                        start + len(selected.encode("utf-16-le")) // 2,
                    ]
                if through == end:
                    break
            if through != end:
                return unavailable
        detail["focus"] = focus
        detail["coverage"]["passage"] = status
        return detail
    except (KeyError, IndexError, TypeError, ValueError):
        return unavailable


async def bind_sources(
    db: AsyncConnection,
    scope: str,
    attempt: UUID,
    named: set[UUID],
    stopped: set[UUID],
    sources: Sequence[Source | NexusSource],
    grant: WorkspaceEnrollment | None,
    *,
    nexus_account: str | None = None,
) -> list[Data]:
    """Indexes belong to the published collection. A failed bind keeps its slot."""
    from jarvis.native_protocol import NexusSource, Source

    sources = sources[:MAX_SOURCES]
    workspace = await _workspace_sources(
        db,
        scope,
        attempt,
        named,
        stopped,
        [s for s in sources if isinstance(s, Source)],
        grant,
    )
    prior = iter(workspace)
    slots = [
        next(prior)
        if isinstance(s, Source)
        else {"kind": "nexus", "state": "unavailable"}
        for s in sources
    ]
    requested = [
        (i, s)
        for i, s in enumerate(sources)
        if isinstance(s, NexusSource) and UUID(s.request_id) in named - stopped
    ]
    if not requested or nexus_account is None:
        return slots
    ids = {UUID(s.read_invocation_id) for _, s in requested}
    n, p = native_invocation.c, read_position.c
    records = (
        await db.execute(
            select(
                n.id,
                n.tool_id,
                n.proposal["arguments"].label("arguments"),
                p.result["value"].label("value"),
            )
            .select_from(native_invocation)
            .join(native_attempt, native_attempt.c.id == n.attempt_id)
            .join(read_position, n.read_position == p.position)
            .where(
                native_attempt.c.conversation_id == scope,
                n.attempt_id == attempt,
                n.id.in_(ids),
                n.tool_id.in_(tuple(READ_ROUTES)),
                n.validation == "accepted",
                n.frozen_contract["implementation_revision"].as_string()
                == "jarvis-" + n.tool_id + "-v1",
                p.contract["tool_id"].as_string() == n.tool_id,
                p.state == "completed",
                p.result["type"].as_string() == "Success",
            )
        )
    ).mappings()
    observed = {str(r["id"]): dict(r) for r in records}
    deliveries = await _deliveries(db, attempt, ids)
    permitted = set(map(str, named - stopped))
    ended = set(map(str, stopped))
    components: dict[str, set[str]] = {}
    for i, s in requested:
        if s.request_id not in components:
            components[s.request_id] = set(
                map(str, await causal_component_ids(db, (UUID(s.request_id),)))
            )
        if not _observed(
            [s.read_invocation_id],
            s.request_id,
            components[s.request_id],
            permitted,
            ended,
            deliveries,
            observed,
        ):
            continue
        result = observed[s.read_invocation_id]["value"]
        try:
            if (
                result["account_id"] != nexus_account
                or result["read_invocation_id"] != s.read_invocation_id
            ):
                continue
            observation = result["observations"][s.result_index]
            target = json.loads(observation["target"])
            if (
                not isinstance(target, dict)
                or str(UUID(result["grant_id"])) != result["grant_id"]
            ):
                continue
            slots[i] = {
                "kind": "nexus",
                "state": "available",
                "account_id": nexus_account,
                "grant_id_at_observation": result["grant_id"],
                "read_invocation_id": s.read_invocation_id,
                "result_index": s.result_index,
                "ref": observation["ref"],
                "target": target,
                "title": observation["title"],
                "location_label": observation.get("location_label"),
                "filing_media_ref": observation.get("filing_media_ref"),
                "observation_digest": hashlib.sha256(
                    canonical_json_bytes(observation)
                ).hexdigest(),
            }
        except (KeyError, IndexError, TypeError, ValueError):
            continue
    return slots
