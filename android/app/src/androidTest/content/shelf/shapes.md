# shapes: where each body came from

paths are relative to the repo root; `src/jarvis/` is the service and
`a/` is the app's one kotlin package under `android/app/src/main/java/`. every body is written by
`make.py`; its key order follows the service's dict and select order.

## serialization

two writers. a handler annotated `-> dict[str, Any]`, `-> dict[str, object]`
or `-> list[dict[str, object]]` with no `response_model` has fastapi take the
annotation as its response model, so a `datetime` in the dict goes through
pydantic's json mode: utc as `Z`, six fraction digits, none at a whole second
(`…T16:42:19Z`, never `….000000Z`). a string the server builds itself keeps
what built it: `isoformat()` writes `+00:00`. settled by running the
worktree's own fastapi 0.143.0 and pydantic 2.12.5 (`.venv`, offline) on
handlers of each annotation, with drive's `…:19.000Z` and `…:55.204Z` parsed
into `_File.modifiedTime` first: they come out `…:19Z` and `…:55.204000Z`.
uuids are strings.

the rule per route, for every instant a shelf fixture carries. `make.py`'s
`check` refuses any other form.

| route | field | form | why | android reads it with |
| --- | --- | --- | --- | --- |
| `GET /api/presence` | `as_of`, `work.since` (`until` when set) | `…+00:00`, six digits | strings from `isoformat()` (`src/jarvis/presence.py:242-250`) in a `JSONResponse` (`src/jarvis/home_http.py:254`) | `Instant.parse` (`a/Presence.kt:149,180`) |
| `GET /api/presence` | `chat` | a sha256 of `"{at.isoformat()}~{id}~{size}"`, so of `+00:00` | `src/jarvis/home_reads.py:258` | compared, never parsed |
| `GET /api/messages`, `?before=` | `items[].at` | `…Z`, six digits | a timestamptz in a dict, annotated (`src/jarvis/home_http.py:292`) | `Instant.parse` (`a/ChatShown.kt:43`) |
| `GET /api/messages`, `?before=` | `next_before` | `"{at.isoformat()}~message~{id}"`, `+00:00` | built as a string (`src/jarvis/home_reads.py:337`) | opaque; `Uri.encode` into the next query (`a/ChatShown.kt:133-161`) |
| `GET /api/messages/{id}` | `at` | `…Z`, six digits | annotated (`src/jarvis/home_http.py:340`) | `Instant.parse` |
| `GET /api/messages/{id}/sources/{slot}` | `observed_at`, `segments[].observed_at`, each stamp in `observations at …` | `…Z`, six digits always, `.000000` included | strings from `_utc`, `isoformat(timespec="microseconds")` with `Z` put in (`src/jarvis/citation_sources.py:40-46`); the annotated handler passes strings through | `Instant.parse` (`a/SourcePane.kt:78,103`, by `formattedTime`) |
| `GET /api/messages/{id}/sources/{slot}` | an event's `start`, `end`, `original start`, `updated in calendar`; a mail's `date` | google's own strings, verbatim: `"{dateTime or date} {timeZone}"`, `updated` with google's milliseconds, the mail's rfc 5322 date | `src/jarvis/citation_sources.py:69-75,98-110`; `src/jarvis/workspace_reads.py:233-262` | shown by copy.md's parse-or-verbatim rows; no parser today |
| `GET /api/artifacts` | `items[].last_published_at` | `…Z`, six digits (none at a whole second) | the publisher stores `datetime.now(UTC).isoformat().replace("+00:00", "Z")` (`src/jarvis/home_pages.py:324`) and the catalog serves that string; the validator also admits `+00:00` and one to six digits for a catalog edited by hand (`:46-55`), which no fixture uses | `Instant.parse` (`a/Artifacts.kt:36,51`) |
| `GET /api/artifacts/{slug}` | `editions[].published_at` | as above | `model_dump()` of the stored string (`src/jarvis/home_pages.py:155-163`) | `Instant.parse` (`a/Artifacts.kt:80`) |
| `GET /api/drive/files?…` | `items[].modified` | `…Z` with google's milliseconds, `.mmm000`, or none at a whole second | google's `modifiedTime` parsed into a `datetime` (`src/jarvis/home_drive.py:79`), put in an annotated dict (`:92-100`, `:500`) | `Instant.parse` (`a/DriveList.kt:217`, by `formattedTime`) |
| `GET /api/drive/files?…` | `observed_at` | `…Z`, six digits | `datetime.now(UTC)` (`src/jarvis/home_drive.py:368`) | not read today |
| `GET /api/drive/{subject}/{id}` | `modified` | as a listing's | `src/jarvis/home_drive.py:371-412,517` | `Instant.parse` |
| `GET /api/drive/pending` | `[].received_at` | `…Z`, six digits | a timestamptz (`src/jarvis/home_drive.py:475-486`) under `-> list[dict[str, object]]` (`:508`) | `Instant.parse` (`a/DriveList.kt:199`) |
| `GET /api/drive/origin/{id}` | `received_at` | as pending's | `src/jarvis/home_drive.py:511-515` | `Instant.parse` (`a/FilePane.kt:118`) |

`Instant.parse` reads `Z` with any fraction on every android release, and
reads `+00:00` on the rig's api 36 image afaict: the desktop jdk 21 in
android studio's jbr does, and the handset parses presence's `+00:00`
today. android 13 (api 33, the app's minsdk) is unverified for `+00:00`;
no shelf route sends it.

- titles and descriptions are cut to 160 and 240 characters, the last being
  `…` (`src/jarvis/home_pages.py:234-236,249-250`).
- an `HTTPException` answers `{"detail": "<detail>"}` with its status and
  headers. jarvis's middleware answers `503 {"detail": "unavailable"}` on any
  route when its own store fails (`src/jarvis/home_http.py:173-184`). the
  drive routes carry no viewer-contract check (`src/jarvis/home_http.py:151-171`);
  the messages, artifacts and home routes do.
- a message row's `files[]`, `drafts[]` and `artifact_links[]` are built with
  `jsonb_build_object` or read from jsonb (`src/jarvis/home_reads.py:96-122`),
  and jsonb keeps an object's keys shorter first, then bytewise: `{id, name,
  state, media_type, disposition, unavailable}`, `{subject, editable,
  request_id, send_requested, create_action_id}`, `{rev, kind, slug}`. as the
  hours unit found, no parser depends on key order.

## routes

| route | body | service source | android reader |
| --- | --- | --- | --- |
| `GET /api/presence` | `{as_of, state, until, reason, draining, work, you, queued, workers, owed, chat}`; `owed[]` is `{kind, href}`, kind `owner_input` or `google` (the sql yields no `approval`, `src/jarvis/home_reads.py:150-170`); `chat` is `sha256("{at.isoformat()}~{id}~{size}")` of the newest row, `size` the whole membership's count; `ETag` is a quoted sha256 | `src/jarvis/presence.py:85-264`, `src/jarvis/home_http.py:242-254`, `src/jarvis/home_reads.py:248-259` | `a/Presence.kt:137-182` (exact key set), `:313` (quoted etag) |
| `GET /api/messages`, `?before={cursor}` | `{items, next_before, new, new_total, owed, owed_total}`. items oldest first, the newest 50 before the cursor; `next_before` is `"{at.isoformat()}~message~{id}"` of the page's oldest row, set only when a 51st row exists; `new` is the page's new ids, the totals count the conversation | `src/jarvis/home_reads.py:309-352` | `a/ChatShown.kt:133-161` (`Uri.encode` of the cursor), `:298-309` (a first load pages older only for new rows) |
| message item (both routes) | `{id, role, source, at, text, workspace_block, ref, present, sources, artifact_links, drafts, draft_revision_id, draft_revision_error, files, proposals}` | select `src/jarvis/home_reads.py:82-148`; `sources` `:270-293` (null for non-finals, `[]` for uncited finals); `files[]` `{id, name, state, media_type, disposition, unavailable}`, joined live from the attachment row, `unavailable` being `state = 'unavailable'` `:112-122`; `drafts[]` `{request_id, create_action_id, subject}` from `src/jarvis/native_journal.py:1795-1800` plus `editable`, `send_requested` `:99-103`, in jsonb's order; `artifact_links[]` `{rev, kind: view, slug}` `src/jarvis/native_journal.py:1599`, `src/jarvis/home_refs.py:15-18`; `proposals` `[]` on every row: a final presents one only through its `home.proposal_ids` or an owner row's `approval.respond` (`:503-521`), and nothing writes `proposal_ids` since 0132. a send awaiting the owner is a draft's `send_requested` (0133, `:101-102`), which also leaves `present` null (`src/jarvis/native_journal.py:1810-1812`) | `a/ChatShown.kt:42-49`, `a/Home.kt:743-796` |
| `GET /api/messages/{id}` | one item of the same membership as the pages (an id older than the loaded pages answers); 404 `{"detail": "Not Found"}` when absent | `src/jarvis/home_reads.py:441-466`, `src/jarvis/home_http.py:340-345` | `a/HomeApi.kt:105-114` (404 is null), `a/MessageMarkdown.kt:125-139` (the table plate) |
| `GET /api/messages/{id}/sources/{slot}` | `{state, kind, observed_at, coverage: {kind, omissions, passage}, fields: [{label, value}], segments: [{part, digest, observed_at, start, end, text}], focus: {part, digest, start, end} or null, original_url}`; or `{state: unavailable}`, also when the slot was listed available and its evidence no longer checks; 404 for no slot. offsets are utf-8 bytes, `end` exclusive; digests are 64 hex | `src/jarvis/citation_sources.py:153-394` (mail), `:78-150` (event), `:612-659` (open); `src/jarvis/home_http.py:347-375`; links `src/jarvis/workspace_links.py:10-68` | `a/SourcePane.kt:47-151` |
| `GET /api/artifacts` | `{items: [{slug, current, title, description, edition_count, last_published_at}], timezone}`, newest first, undated last, ties by slug | `src/jarvis/home_pages.py:132-153`, `src/jarvis/home_http.py:473-475` | `a/Artifacts.kt:46-53` (dates in `timezone`) |
| `GET /api/artifacts/{slug}` | `{slug, current, editions: [{rev, title, description, change, published_at}], timezone}`, newest edition first | `src/jarvis/home_pages.py:67-72,155-163`, `src/jarvis/home_http.py:477-482` | `a/Artifacts.kt:73-82` |
| `GET /api/artifacts/{slug}/{rev}/discussion` | `{message_id: uuid or null}` | `src/jarvis/home_http.py:484-490`, `src/jarvis/home_reads.py:469-484` | `a/Artifacts.kt:167-171` |
| `GET /api/drive/files?folder={id or root}`, `?recent=true`, `?q=…`, `&cursor=…` | `{subject, items: [{id, name, mime, parent, modified, url}], next, coverage, observed_at}`, at most 50 items, folders first by natural name for a folder or a find. `folder=root` and `folder={my drive's id}` answer the same items | `src/jarvis/home_drive.py:292-369`; item `:92-100`; url `:102-136` | `a/DriveList.kt:65-97` |
| `GET /api/drive/{subject}/{id}` (and `/root`) | `{id, name, mime, parent, modified, url, version, preview, trail: [{id, name}], trail_partial}`; trail only for folders (or `?trail=true`), my drive excluded; `preview` only for the five preview mimes when drive allows download | `src/jarvis/home_drive.py:371-412` | `a/FilePane.kt:164-199`, `a/DriveList.kt:132-133` |
| `GET /api/drive/{subject}/{id}/content?version={v}` | the bytes; `Content-Type` the mime, `Content-Length`, `Content-Disposition: inline; filename*=utf-8''…`, `Cache-Control: private, no-store, no-transform`. 409 on a changed version, 413 over 100 mib, 415 for a mime outside the set or bytes that are not it, 424 when the grant changed | `src/jarvis/home_drive.py:414-472`, `src/jarvis/home_file_content.py:27-55` | `a/FilePane.kt:179-187,300-315` (type must equal the item's mime; length required) |
| `GET /api/drive/pending` | `[{id, name, mime, size, received_at, state, subject, file_id, disposition}]`, oldest first, states `staged`, `filing`, `uncertain`, `created`, selected by the row's live state, so an upload leaves pending the moment it is `filed` or `unavailable`; `name` may be null; `size` is the spool's byte length, which the content route verifies | `src/jarvis/home_drive.py:475-486,508-509`, `src/jarvis/attachments.py:47,252-259,274-283` | `a/HomeApi.kt:150-159` |
| `GET /api/drive/origin/{id}` | the same object in any state, `filed` and `unavailable` included; 404 `drive_inaccessible` for no row | `src/jarvis/home_drive.py:511-515` | `a/FilePane.kt:97-123` |
| `GET /api/drive/origin/{id}/content` | the bytes, mime sniffed, only for the four pending states; 409 `Filed` for a filed row, 410 `Unavailable` for an unavailable one, 404 for none, each with `X-Jarvis-File-State`; 503 `upload bytes are unavailable` when the spool cannot be read | `src/jarvis/home_http.py:540-542`, `src/jarvis/home_uploads.py:164-188`, `src/jarvis/attachments.py:261-276` | `a/FilePane.kt:126-154` |

a drive item's `url` is google's `webViewLink`, kept when it is an https
drive or docs address for that id, else `drive.google.com/open?id=…`
(`src/jarvis/home_drive.py:102-136`). an uploaded office file's link is taken
to be google's sheets or docs editor in office mode
(`docs.google.com/spreadsheets/d/{id}/edit?usp=drivesdk&ouid=…&rtpof=true&sd=true`);
afaict, not observed.

a `find` is refused 400 `drive_invalid_input` when its words are blank after
stripping, longer than 255 characters, or hold a control character
(`src/jarvis/home_drive.py:303-312`). a content read at a version that is not
the item's current one is refused 409 every time (`:431-432`); a change
during the download is a 409 too (`:449-460`), after which the item names a
new version. only a short transfer (`read != size`) gives a 409 that the same
version can later answer.

drive errors: `424 drive_disconnected`, `404 drive_inaccessible` (google's
404, 410 and a 403 that is not a rate limit or lost scope), `400
drive_invalid_input`, `409 drive_cursor_stale`, `409 drive_version_changed`,
`413 drive_preview_too_large`, `415 drive_preview_unsupported`, `429
drive_rate_limited` with `Retry-After` when google sent one, `502
drive_unavailable` (`src/jarvis/home_drive.py:154-178,210-219,290,425-468`);
`503 unavailable` from the middleware. android reads `detail` and
`Retry-After` (`a/HomeApi.kt:191-196`).

upload states and dispositions: `src/jarvis/db.py:947-966`. `unavailable`
carries `historical_deleted`, `historical_failed`, `abandoned` or
`abandoned_uncertain`; abandoning an `uncertain` row writes
`abandoned_uncertain` (`src/jarvis/attachments.py:565-574`); nothing writes
`deleted`.

## the mail source

a source with header fields and a body is at least two `gmail.get_message`
reads: section `message` gives the headers (`to` comes only from it), section
`body_part` gives the text (`src/jarvis/workspace_reads.py:155-170,1181-1278`).
each read is stamped when it returns (`:667`). `project()` then gives the
segment its read's stamp, sets `observed_at` to the latest, and adds
`observations at {stamp}, {stamp}` to the omissions whenever the stamps
differ (`src/jarvis/citation_sources.py:179-182,349-356,374-380`), which for
two reads is always. a search preview alone gives only from, subject and date,
no segments, and the omission `no message body was read` (`:201-207,372-373`).

a segment's `part` is the observed body selector `mime1.{path}.{64 hex}`: a
lone text/plain body is path `0`, a first alternative `0.0`
(`src/jarvis/workspace_mime.py:84-101,138`). its text is the part as decoded,
line endings as sent: python's parser keeps a body's crlf
(`BytesParser(policy=policy.default)`, probed), and gmail returns rfc 5322
mail with crlf. afaict that is every received mail; a sender's bare-lf body
would arrive as lf.

an event source is one read: `fields` in `_event`'s order, `start`, `end` and
`original start` as `"{dateTime or date} {timeZone}"`, attendees one per line,
no segments, `passage: unrequested`, and a calendar link
`https://calendar.google.com/calendar/event?eid={base64url of "{event id} {calendar}"}`.

## values derived, not copied

- the table plate's digest: sha256 of the table's own source lines joined by
  `\n` (`a/MessageDocument.kt:61-66`). `make.py` computes it; a java
  transcription of that parser, run against commonmark 0.33.0 from the gradle
  cache, gave the same `b6a76f66…06d0` with three rows.
- the source focus: byte offsets of the passage in the segment text, checked
  to decode back to `room 204 is free from two until five`.
- drive cursors: base64url of a `_Cursor` json and a 32-byte tag, unpadded
  (`src/jarvis/home_drive.py:262-265`). android treats them as opaque and
  `Uri.encode` leaves their alphabet alone, so the query is exact.
- the message cursor's query: `Uri.encode` of `next_before`, which encodes
  `:` and `+` and leaves `~`, `.` and `-`; `make.py` quotes it the same way.
- presence etags: sha256 of the state as sorted compact json, written bare;
  the rig adds the quotes. the service hashes `llm_tools.canonical_json_bytes`,
  which may differ byte for byte; no client checks the hash.
- the owner zone the catalog serves: `Europe/London` everywhere but
  `shelf-full`, as the hours unit's fixtures have it; `America/New_York` in
  `shelf-full`. the phone formats in its own zone (copy.md, zones), so there
  a catalog date read in the catalog's zone would show, and fail.

## where the rig cannot match the service

- content answers carry `Content-Type` (from the file's extension) and
  `Content-Length` only. the service also sends `Content-Disposition`,
  `Cache-Control` and `X-Content-Type-Options`; the app reads none of them
  (`a/FilePane.kt:182,301`).
- a 429 cannot carry `Retry-After`, which the app does read
  (`a/HomeApi.kt:194`). the rate limit is exercised only in its form without
  one.
- an origin content error cannot carry `X-Jarvis-File-State`; the app does
  not read it.
- the pdfs are hand-built pdf 1.4 with times-roman unembedded; xref offsets
  checked; macos renders them. `statement.pdf` is locked with the standard
  security handler, revision 2 (40-bit rc4), one password for owner and user:
  macos's pdfkit reports it locked, refuses a wrong password and decrypts the
  text with the right one. the png is 600×400 rgb. none has been opened by
  android's pdf loader or bitmap decoder yet.
- a file shared with the owner and in no folder of theirs is given `parent:
  null`. afaict drive v3 leaves `parents` empty for such a file; not
  observed.
- a 413, 415, 424 or 409 preview is answered without the large or wrong bytes
  that would cause it; the app sees only the status, as from the service.
