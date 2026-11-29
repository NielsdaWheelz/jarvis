# where each shape came from

paths are under `src/jarvis/` (server) and
`android/app/src/main/java/dev/niels/jarvis/` (client). the server shape is
the authority; the client lines say what the app already checks.

## encodings

two rules decide a datetime's form. a `datetime` that a handler annotated
`-> dict[str, Any]` returns is written by pydantic's json mode, utc as `Z`
(`…T14:30:00.412907Z`, `…T16:00:00Z` with no fraction): fastapi takes the
response model from the annotation (`add_api_route` with no
`response_model`). a string the server built, or a `JSONResponse` of such
strings, keeps `isoformat()`'s `+00:00`. run on the worktree's fastapi
0.143.0, pydantic 2.12.5, starlette 1.7.0: an annotated handler returning a
datetime, a nested one and a whole second gave `Z`; a `JSONResponse` of
`isoformat()` gave `+00:00`. uuids are strings, dates `YYYY-MM-DD`.

| route | field | form | why |
|---|---|---|---|
| `GET /api/presence` | `as_of`, `until`, `work.since` | `+00:00` | `presence.py:242-250` formats them; `home_http.py:254` sends a `JSONResponse` |
| `GET /api/messages[?before=…]`, `GET /api/messages/{id}` | an item's `at` | `Z` | a timestamptz from the row (`home_reads.py:71-72, 85`) in an annotated handler (`home_http.py:292, 340`) |
| the same | `next_before` | `+00:00` | built as a string (`home_reads.py:337`) |
| the same | `workspace_block.retry_at` | postgres's json text of a timestamptz, which carries the session's offset | built in sql by `jsonb_build_object` (`home_reads.py:86-90`); null for a block that needs the owner (`workspace_blocks.py:88-103`), so never served here |
| `GET /api/todos?all=true` | `as_of` | `Z` | a datetime (`work.py:164, 197`) in an annotated handler (`home_http.py:408`) |
| `GET /api/todos/{id}` | `as_of`, `record.wake_at`, `updated_at`, `created_at` | `Z` | `model_dump(mode="json")` of `AwareDatetime` fields (`home_http.py:418`, `work_tools.py:71, 146-175`) |
| `GET /api/todos/{id}/results[?before=…]` | an item's `at` | `Z` | `m.created_at` (`home_reads.py:363`) in an annotated handler (`home_http.py:420`) |
| the same | `next_before` | `+00:00` | built as a string (`home_reads.py:387`) |
| `GET /api/artifacts`, `GET /api/artifacts/{slug}` | `last_published_at`, `published_at` | the catalog's own string, verbatim: `Z` or `+00:00`, both accepted (`home_pages.py:48-56, 72, 145-148, 162`). the fixtures write the publisher's form, six digits and `Z` | the publisher writes `datetime.now(UTC).isoformat()` with `Z` for `+00:00`, so microseconds (`home_pages.py:324`); a catalog written by hand may arrive in either form |
| `GET /api/home`, `…/discussion`, `GET /api/push/phone` | none | | |
| the chat token | its hash input | `+00:00` | `head.at.isoformat()` (`home_reads.py:258`), so it is computed from `+00:00` while the same row's `at` is served `Z` |

the client reads every instant with `Instant.parse`, the `ISO_INSTANT`
parser, whose offset part is `appendOffsetId()` in android's own source
(`sdk/sources/android-36.1/java/time/format/DateTimeFormatterBuilder.java:3556-3570`),
so it reads `Z` and `+00:00` alike. presence (`Presence.kt:149, 180`) and
messages (`ChatShown.kt:43`) already rely on it. a cursor is never parsed: it
goes back as sent, through `Uri.encode`.

values read from jsonb come back in jsonb's key order, shortest key first,
then bytewise (sqlalchemy's asyncpg codec decodes jsonb's text with
`json.loads`): a todo `ref` is `{id, kind}`, a result's `file_ref` `{id, kind,
page, subject}`, a `workspace_block` `{id, state, reason, remedy, product,
retry_at, revision, operation}`. a message's `sources` are built in python
(`home_reads.py:270`), so a slot is `{slot, kind, state}`. no parser depends
on key order.

## routes

| route | shape | server | client |
|---|---|---|---|
| `GET /api/presence` | `{as_of, state, until, reason, draining, work, you, queued, workers, owed, chat}`; `work` is null unless an attempt is armed, else `{since, triggers, activity, mode}`, triggers in the order `you, mail, todo, result, recovery` from the attempt's waking inputs (a mail is a host `email_event`), activity the open invocation's family (`work.update` is `work`, mode `write`); `owed` is `[{kind: "owner_input", href: "/m/{id}"}]` newest first, plus `{kind: "google", href: null}` while google waits; `chat` is sha256 of `{at}~{id}~{size}` for the conversation's newest row; header `ETag: "{sha256 of the rfc 8785 bytes of the body without as_of}"`. both are computed here as the server does | `home_http.py:242-254`, `presence.py:31-38`, `presence.py:85-264`, `home_reads.py:150-179` (only `owner_input` rows are produced), `home_reads.py:248-259` | `Presence.kt:137-182` (exact key set, owed kinds), `Presence.kt:311-313` (quoted etag) |
| `GET /api/messages[?before=…]` | `{items (oldest first, ≤50), next_before, new (this page's new ids, chat order), new_total, owed (all owed ids, newest first), owed_total}`; `next_before` is `{at}~message~{id}` of the page's oldest row while older rows remain | `home_http.py:292-306`, `home_reads.py:309-352`, `home_reads.py:182-198` | `ChatShown.kt:133-161` (`new` ⊆ tracked items, counts, the cursor sent through `Uri.encode`) |
| message item, also `GET /api/messages/{id}` | `{id, role, source, at, text, workspace_block, ref, present, sources, artifact_links, drafts, draft_revision_id, draft_revision_error, files, proposals}`. `ref` is the stored ref, else a todo result's `{id, kind: "todo"}`. `present` is null unless a presentation was verified. `sources` is a list on every final with content (`[]` when it cites nothing), `null` otherwise; citations are links to `#source-N` | `home_reads.py:82-148`, `home_reads.py:270-293`, `home_reads.py:441-466`, `home_http.py:340-345`, `native_journal.py:1874-1902`, `terminal.py:55-60` | `ChatShown.kt:42-49`, `MessageDocument.kt:18`, `MessageMarkdown.kt:301-309` |
| an owed workspace block | a host row shown as `role: "assistant"`, `source: "workspace_block"`, `sources`, `ref` and `draft_revision_error` null; `workspace_block` as above with `state: "needs_owner"` and `retry_at` null. a gmail poll that leaves its label on a message is `reason: "label_still_present"`, `remedy: "verify"`, `operation: "unlabel_message"`, text `gmail hit a problem checking for new mail.`. its owed title comes from the block, not the text: `gmail · unlabel message: ` and the conversation's words for verify with that reason (conversation/copy.md, workspace block; the words before the cut are at `Workspace.kt:196-198`) | `home_reads.py:82-90`, `home_reads.py:167-169`, `workspace_blocks.py:87-104`, `workspace_blocks.py:424-445`, `event_polling.py:165-172`, `events.py:605-624` | `Workspace.kt:154-203` (`WorkspaceBlockEntry`) |
| several owed replies | two `owner_input` finals from two attempts are both owed in the ordinary course: an attempt's final restamps only the inputs its `input_outcomes` names (`native_journal.py:1861, 1943, 2018, 2038`), the model is told "omitted requests remain unfinished" (`definitions.py:262-265`), and a final stays owed while its attempt's request waits on the owner and no pending owner message is newer (`home_reads.py:150-169`). 0125's acceptance expects it ("forty new across three days, two owed", 0125:183). every hours scenario with owed rows rests on this | | |
| an owed reply's `text` | what `render_terminal` stored: `needs_input` is `{context}\n\ni need one detail: {question}`, or the last part alone; `partial` is `partial result — {limitation}\n\n{text}\n\n{question}`. an owner_input wait requires one of the two | `terminal.py:197-207`, `terminal.py:263-279`, `native_runtime.py:1155`, `native_journal.py:2064-2069` | none: the client never strips either prefix |
| a silent terminal | no message at all: only a rendered terminal with content inserts a final, so a silent attempt leaves the chat and its token as they were | `terminal.py:287`, `native_journal.py:2063-2075` | |
| `GET /api/todos?all=true` | `{as_of, timezone, today, offset: 0, total, backlog_remaining, items: [{id, title, state, due_date, section}]}`; section `due` (due ≤ today), `next_deadline` (the one nearest future date), else the state; order: section, due date ascending with nulls last, state rank, `updated_at` descending, id | `home_http.py:408-411`, `work.py:160-204` | `TodoViewer.kt:52-64` (zero offset, `total` distinct ids) |
| todo states | active: `doing_now`, `blocked`, `next_up`, `backlog`; **at most three `next_up`**. a todo changes only inside an attempt: the http api has no todo write | `work_tools.py:39-40`, `work.py:345-352`, `home_http.py:532-534` | |
| `GET /api/todos/{id}` | `{record: {id, title, state, due_date, wake_id, wake_at, repeat, wake_until, updated_at, content, created_at}, as_of, timezone}`; `repeat` is null or `{at, zone, type: "daily"\|"weekly"\|"monthly", …}` or `{type: "interval", seconds}`. a wake takes the id of the action that assigns it: at creation that is the create action, whose id is the todo's own; at an update, the update's, which also sets `updated_at`. `publish_due` keeps the id across a repeat's occurrences and never sets `updated_at`. so a record with a wake that was never updated has `wake_id` = `id`, and a moved wake has a new `wake_id`. a calendar repeat resolves in its zone: daily 07:00 `Europe/London` is 06:00z until bst ends on 25 oct 2026 | `home_http.py:413-418`, `work.py:99-115`, `work.py:255-279`, `work.py:287-340`, `work.py:531-542`, `work_tools.py:146-175`, `work_schedule.py:33-78` | `TodoViewer.kt:277-283` |
| `GET /api/todos/{id}/results[?before=…]` | `{items: [{message_id, at, label, file_ref}], next_before}`, newest first, ≤50, the cursor as for messages. the rows are this conversation's finals (and failures) that carry the todo, so each is also a chat row. a final carries a todo only when it answers an owner message about the todo, a wake of the todo, or the request that created it. `label` is the first nonblank line of the response's own text, stripped, ≤120 characters (for a partial, its text field, not the rendered `partial result — …` line); `file_ref` null or `{id, kind: "drive_file", page, subject}`, kept only when its subject is the enrolled drive subject | `home_reads.py:73-76`, `home_reads.py:355-388`, `native_journal.py:1641-1731`, `home_refs.py:39-43` | `TodoViewer.kt:83` (`Uri.encode`), `TodoViewer.kt:214-231` |
| `GET /api/home` | `{view: {kind: "view", slug, rev} \| null}`, rev the work's current | `home_http.py:469-471`, `home_pages.py:120-130` | `HomeApi.kt:135-141` |
| `GET /api/artifacts` | `{items: [{slug, current, title, description, edition_count, last_published_at}], timezone}`, newest publication first; the home must be in the catalog | `home_http.py:473-475`, `home_pages.py:85-96`, `home_pages.py:107-153` | `Artifacts.kt:46-53` |
| `GET /api/artifacts/{slug}` | `{slug, current, editions: [{rev, title, description, change, published_at}] newest first, timezone}` | `home_http.py:477-482`, `home_pages.py:67-72`, `home_pages.py:155-163` | `Artifacts.kt:73-82` |
| `GET /api/artifacts/{slug}/{rev}/discussion` | `{message_id: uuid \| null}` | `home_http.py:484-490`, `home_reads.py:469-484` | `Artifacts.kt:167-171` |
| `GET /api/push/phone` | `{installation_id, address_hash}`, both null when empty, else a uuid and the sha256 hex of the address; header `ETag: "{generation uuid}"` | `home_http.py:430-433`, `phone.py:52-79` | `Push.kt:382-394` (38-character quoted uuid tag) |

the reads hours does not poll can answer: `GET /api/messages/{id}` 200, 404
(`home_http.py:343-344`), 426 without the viewer contract and 503 from the
middleware (`home_http.py:151-184`); `GET /api/todos/{id}/results?before=…`
200, 404 (`:427-428`) and 422 for a cursor it refuses (`:425-426`). no hours
read gets a 400, 413 or 415: those answer writes.

## invented values that follow a server rule

- drive `subject`: the rig base's `109876543210987654321`
  (`rig/scenarios/base/drive.json`), since a result keeps its `file_ref` only
  for the enrolled subject (`native_journal.py:1708`). drive ids match
  `[A-Za-z0-9_-]{1,255}` (`home_refs.py:33`).
- edition `rev`: 40 hex (`home_pages.py:33`); slugs match
  `home_pages.py:32`.
- ids are version-4-shaped uuids derived from names, so they are stable;
  every parser checks only canonical form (`Drafts.kt:517-521`).
- a todo's `updated_at` precedes the final of the turn that changed it,
  since a final ends its turn.
- every result answers an eligible request: `renew passport`'s and the expense
  claim's answer an owner message about the todo; the referee's answers its
  one-off wake at 14:10, whose attempt set the next one; the briefings answer
  the daily wake. wake inputs are host rows, outside the chat.

## the rig's side

- `etag` is bare in `scenario.json`; the rig serves it quoted and answers a
  matching `If-None-Match` with 304 (`rig/README.md`).
- an etag names one body on its route, byte for byte, across every scenario
  a test serves, the base included; `start` throws otherwise
  (`Fixtures.kt:179-182`). the server's etag leaves `as_of` out
  (`home_http.py:246`), so two reads of one presence state are one etag with
  two `as_of`s, which the rig cannot serve: a repeated state repeats its
  first body. `check.py` holds the rule across these scenarios and the base.
- `on` matches the request's query exactly, percent-encoded as sent
  (`Fixtures.kt:215-217`). a cursor route is written as `Uri.encode` sends it:
  `:` as `%3A`, `+` as `%2B`, `~` kept. a builder that encodes the cursor
  otherwise misses the route and the rig answers 500.
- `GET /api/messages/{id}` is served for every owed row: hours may render
  before history loads, and the dense day's 22 oct reply is in no first page.
  that one answer is held 1500 ms, so `a reply` is observable.
