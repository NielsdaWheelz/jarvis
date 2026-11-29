# shapes: where each body came from

paths are under `src/jarvis/` (server) and
`android/app/src/main/java/dev/niels/jarvis/` (parsers). `make.py` writes
every body from one invented day; `check.py` mirrors the parser rules below
and the server's cross-route invariants: owed lists, no owner message after
an owed final (this content's convention), the question form of an owed final, open blocks owed, the chat token,
new ⊆ tracked, the cursor, presence etags recomputed as rfc 8785, one body
per etag across a test's turns, an attempt arming after a read that saw
none, a round opening inside its attempt, the expiry ceiling, single-message
bodies equal to their page items, a live round's block and nothing after it,
an expired block at revision 2 or more and reported no sooner than 120 s on,
a replaced grant's fenced sources, each datetime in its route's form (the
table below), a todo served wherever a row names it, every todo result an
answered final with its todo's ref, its first line as label and an origin,
every weekday right for its date, and no citation glued to its neighbour.
both run with `python3 -I` from this directory; neither is part of the rig.

## encodings

the service has two json encoders, and each fixture follows its route's.

- a handler annotated `-> dict[str, Any]` (or a list of dicts) takes its
  response model from that annotation, so a datetime it returns is written
  by pydantic (fastapi 0.143.0, pydantic 2.12.5): utc as `Z`, microseconds
  dropped when zero, `2026-11-28T14:05:11.284013Z`, `…T16:00:00Z`. a string
  passes through unchanged. witnessed by the hours unit on the worktree's
  pinned versions, and by this unit's earlier probe.
- a string the server formats itself keeps `isoformat()`'s `+00:00`, and so
  does a `JSONResponse`, which never sees a datetime.
- the client reads every instant with `Instant.parse` (ChatShown.kt:43,
  Presence.kt:149, 180, Workspace.kt:66, TodoViewer.kt:280, Home.kt:958),
  which takes both forms: afaict java.time's `ISO_INSTANT` accepts an offset
  since jdk 12, and android 14 and up follows openjdk 17. the released app
  already parses presence's `+00:00` this way; api 33 is unverified.
- postgres jsonb objects (`workspace_block`, `ref`, `present`, `drafts[]`,
  `files[]`) come back shortest key first; fixtures keep insertion order,
  which no parser reads.

| route | handler | field | form |
|---|---|---|---|
| `GET /api/messages[?before=]` | `dict[str, Any]` (home_http.py:292) | `items[].at` | `Z` |
| | a string it builds (home_reads.py:335-337) | the stamp in `next_before` | `+00:00` |
| | `jsonb_build_object` of a timestamptz (home_reads.py:86-90) | `workspace_block.retry_at` | postgres's offset, `+00:00` afaict for a utc session; no fixture sets one |
| `GET /api/messages/{id}` | `dict[str, Any]` (home_http.py:340) | `at` | `Z` |
| `PUT /api/messages/{submission}`, `GET /api/submissions/{id}` | `dict[str, Any]` (home_http.py:200, 224) | `message.at` | `Z` |
| `GET /api/presence` | `JSONResponse` of strings (home_http.py:242-254; presence.py:242-250) | `as_of`, `until`, `work.since` | `+00:00` |
| `GET /api/workspace/approvals` | `list[dict[str, object]]` of strings `display()` formats (home_http.py:239; workspace_mcp.py:470-480) | `expires_at` | `+00:00` |
| `GET /api/messages/{id}/sources/{slot}` | `dict[str, Any]` of `_utc` strings (home_http.py:347; citation_sources.py:38-45) | `observed_at`, `segments[].observed_at` | `Z`, always six fraction digits |
| `GET /api/todos?all=true` | `dict[str, Any]` holding a datetime and a date (home_http.py:408; work.py:164-199) | `as_of`; `today`, `due_date` | `Z`; `YYYY-MM-DD` |
| `GET /api/todos/{id}` | `model_dump(mode="json")` (home_http.py:413-418) | `as_of`, `record.created_at`, `updated_at`, `wake_at` | `Z` |
| `GET /api/todos/{id}/results` | `dict[str, Any]` (home_http.py:420-428; home_reads.py:355-388) | `items[].at`; the stamp in `next_before` | `Z`; `+00:00` |
| presence's `chat` token | hashed, never sent (home_reads.py:258) | the head row's `at` inside the hash | `+00:00` |

## the conversation

| shape | server | parser |
|---|---|---|
| page envelope `{items, next_before, new, new_total, owed, owed_total}`; items ascending, 50 per page, newest page first | home_reads.py:309-352; home_http.py:292-306 | ChatShown.kt:133-154 (new ⊆ tracked items of the page, `new` ≤ `new_total`, `owed` length = `owed_total`, canonical unique ids) |
| cursor `{at.isoformat()}~message~{id}` of the page's oldest item, sent back as `?before=` | home_reads.py:262-267, 335-337 | ChatShown.kt:161 (`Uri.encode`) |
| item keys `id, role, source, at, text, workspace_block, ref, present, sources, artifact_links, drafts, draft_revision_id, draft_revision_error, files, proposals` | home_reads.py:82-148, 338-342, 441-466 | ChatShown.kt:42-49; Home.kt:743-796, 827-867; MessageMarkdown.kt:87-122 |
| `role` owner only with `source` `web`; a block row projects as `assistant` | home_reads.py:83-85; home_http.py:224-233 | HomeApi.kt:174-189 |
| tracked = assistant and not `native_progress` | home_reads.py:76-77 | ChatShown.kt:47 |
| `sources` is a list (possibly empty) on a `native_final`, null elsewhere; entries `{slot, kind, state}` | home_reads.py:95-96, 270-293 | MessageMarkdown.kt:109-119, 301-311 |
| a citation is a markdown link `[{label}](#source-{n})` the model writes beside its claim, as prose: `… after two ([marta’s email · 26 nov](#source-1)).` the client draws the label alone, so a link glued to a full stop reads `marta.marta’s email` | definitions.py:356; 0124:28 | MessageMarkdown.kt:301-305 |
| `drafts[]` `{request_id, create_action_id, subject, editable, send_requested}` | home_reads.py:98-105; native_journal.py:1798-1811 | Home.kt:764-779 |
| `files[]` `{id, name, state, media_type, unavailable, disposition}`; states `staged, filing, uncertain, created, filed, unavailable` | home_reads.py:112-122; db.py:947-966 | Home.kt:755-763; FilePane.kt:67-73 |
| `artifact_links[]` `{kind: view, slug, rev}` | home_reads.py:97; home_refs.py:15-18 | Home.kt:743-747; HomeApi.kt:244-262 |
| `ref` on an owner row `{kind: todo, id}`; on a final that is a todo's result, the same ref, from `home.todo_result` | home_reads.py:91-93; home_refs.py:52-53 | HomeApi.kt:256-265; Home.kt:753-754 |
| a todo result: only an `answered` or `partial` final carries one, never a `needs_input`; results list newest first, and every final carrying the ref is one | terminal.py:84-100; native_journal.py:1641-1700, 1903-1914; home_reads.py:355-388 | TodoViewer.kt:83-86 |
| a result's origin: its request is an ancestor of the attempt's delivered inputs, and either that owner row typed the todo's ref, or it is the todo's `work_wake`, or the attempt's `work.create` of that todo succeeded with the request as origin. a completed request is never redelivered and a web row has no parent, so a later question without the ref cannot carry an earlier todo | native_journal.py:1540-1567, 1655-1703; messages.py:687-729 | |
| a result's `label`: the first non-blank line of the response's own text, stripped, cut to 120 characters, raw markdown included (a long first line can end inside a link) | native_journal.py:1723-1725; home_reads.py:362 | TodoViewer.kt:214-231 |
| a todo is written only inside an attempt, so before that attempt's final; creation sets `created_at` = `updated_at` | work.py:279, 290; home_http.py:532-534 (no todo write) | |
| a progress note is a live attempt's commentary, recorded before the tool call it precedes | native_journal.py:1421-1447 | |
| `workspace_block` `{id, revision, product, operation, reason, state, remedy, retry_at}`; `operation` is google's tool name; `consent_expired` → `needs_owner` / `answer_google`; `label_still_present` → `needs_owner` / `verify`; each transition is revision + 1 | home_reads.py:86-90; workspace_blocks.py:40-63, 87-104, 327-456 | Workspace.kt:153-235 |
| a google round's block: recorded as the round is presented, before it shows, `consent_required` / `needs_owner` / `answer_google`, revision 1, created then; a choice → `checking`, a deny → `denied` / `none`, the expiry or an interruption → `consent_expired`, each revision + 1. so a live round always has an owed block, and an expired one is at least revision 2 and 120 s old | workspace_mcp.py:51, 582-640; tool_composition.py:99-106; workspace_consent.py:58-104; workspace_blocks.py:886-912 | |
| a block row's text: `{product} operation blocked.` for a read or write; `gmail hit a problem checking for new mail.` for the mail source, which records `unlabel_message` when its pending label stays on (event_polling.py:162-176) | workspace_blocks.py:423-428; events.py:594-627 | |
| a block closed by a replaced grant: `superseded`, reason `source_changed`, remedy `none`, revision + 1, from the block runner with no attempt and no new row | workspace_blocks.py:581-603, 936-944 | |
| a replaced grant fences every source recorded under the old one: its slots project `unavailable` on the next read | citation_sources.py:602-609; home_reads.py:270-293, 340-341; home_http.py:283-306 | MessageMarkdown.kt:301-311 |
| a proposal: `action_id, status, decision, owner_message_id, title, detail, status_label, draft_revision_id` for a historical mail send; `title` is `send draft · ` and the subject as gmail has it | home_reads.py:653-671, 795-854 | Home.kt:841-866 |
| a failure's words | native_failure_notice.py:239-262 | |
| owed: every `owner_input` final whose attempt still holds a waiting owner-input request, with no pending owner message newer; then every `needs_owner` block, a live round's among them; newest first. an opening batch carries the waiting inputs, but settlement restamps only those its final names, so an attempt that omits a wait leaves the earlier final owed beside its own. this content owes at most one final, the newest | home_reads.py:150-179; messages.py:38-43, 687-729; native_journal.py:1861, 2018; definitions.py:262-265; 0125:92-94 | ChatShown.kt:138, 357-358 |
| an owed final's text: a `needs_input` renders `{context}\n\ni need one detail: {question}`; a `partial`, `partial result — {limitation}\n\n{text}\n\n{question}` | terminal.py:202-205, 263-279 | |
| `GET /api/messages/{id}` → the page's item itself, or 404 | home_http.py:340-345; home_reads.py:441-466 | Home.kt `MessageDetail` |
| `new` ordered by chat time | home_reads.py:182-198 | |
| `POST /api/shown` `{ids}` → 204; `POST /api/shown/clear` `{through}` → 204 | home_http.py:105-114, 329-338; home_reads.py:214-245 | HomeApi.kt:124-133; ChatShown.kt:103, 427 |

## send and receipt

| shape | server | parser |
|---|---|---|
| `PUT /api/messages/{submission}` → 201 new, 200 replay, body `{id, message}` with `message` the exact-message row | home_http.py:200-222, 319-323 | HomeApi.kt:119-122, 174-189; Drafts.kt:305-326 |
| `GET /api/submissions/{id}` → the same body, or 404 `{"detail": "Not Found"}` | home_http.py:224-237 | HomeApi.kt:105-117; Drafts.kt:356-377 |
| PUT 503 `{"detail": "jarvis is offline"}` when ingress is down; held 50 s in `held-send-and-discard`, past okhttp's 45 s read timeout, so the client meets an io failure and never reads it | home_http.py:212-213; HomeApi.kt:166 | Drafts.kt:293-334 (an `IOException` leaves the draft held) |
| receipt check 503 `{"detail": "unavailable"}` | home_http.py:172-184 | HomeApi.kt:111 (any other status is an io failure) |

## presence

| shape | server | parser |
|---|---|---|
| exactly `as_of, state, until, reason, draining, work, you, queued, workers, owed, chat` | presence.py:242-264; home_http.py:254 | Presence.kt:137-183 |
| `work` `{since, triggers, activity, mode}`, triggers in the order `you, mail, todo, result, recovery`; activity a family or `other` | presence.py:31-48, 247-258 | Presence.kt:144-151 |
| `owed` `{kind: owner_input, href: /m/{id}}` from the same owed query, blocks included under that kind, then `{kind: google, href: null}` while a round is open; so a live round shows twice, its block first | presence.py:201-206; home_reads.py:166-169 | Presence.kt:165-179 |
| `chat` = sha256 of `{newest at isoformat}~{id}~{row count}` | home_reads.py:248-259 | compared for equality only, Presence.kt:377 |
| ETag `"` + sha256 of the rfc 8785 canonical body without `as_of` + `"`; 304 on a match | home_http.py:242-253 | Presence.kt:289-313 |

etags were computed with the pinned `llm_tools.canonical_json_bytes`
(rfc8785), so they equal what the server would send for these bodies.

## google's question

| shape | server | parser |
|---|---|---|
| `GET /api/workspace/approvals` → `[]` or one `{id, product, operation, prompt, choices[{value, label}], expires_at}` | home_http.py:239-240; workspace_mcp.py:470-480, 520-530 | Workspace.kt:55-71 |
| `operation` is google's tool name (`create_event`, `update_event`); product one of `gmail, calendar, drive, docs` | workspace_mcp.py:45, 582-616 | |
| choices drawn from six values and always include `ALLOW_ONCE` and `DENY_ONCE` | workspace_mcp.py:148-156, 430-440 | |
| prompt = google's message, a blank line, google's question | workspace_mcp.py:441-448 | |
| expiry at most 120 s after the round opens | workspace_mcp.py:51, 597-616 | Workspace.kt:67 (an expired round is dropped) |
| a round asks for one tool call, and an attempt has at most three rounds sharing those 120 s; so four seminars are asked as one weekly `create_event` | workspace_mcp.py:51-52, 590-603 | |
| `POST /api/workspace/approvals/{id}` `{choice}` → 204, 409, 410 | home_http.py:92-95, 256-263; workspace_mcp.py:532-559 | Workspace.kt:105-128 |

## sources

| shape | server | parser |
|---|---|---|
| `{state: available, kind: mail, observed_at, coverage{kind, omissions, passage}, fields[{label, value}], segments[{part, digest, observed_at, start, end, text}], focus, original_url}`; byte offsets are utf-8 | citation_sources.py:296-394, 612-659; home_http.py:347-375 | SourcePane.kt:43-119, 121-151 |

## todos (served in every scenario)

every world holds the same three todos, so hours, the apparatus and `about`
name them as the stream does; each world's results route lists that world's
finals that carry the todo.

| shape | server | parser |
|---|---|---|
| `GET /api/todos?all=true` → `{as_of, timezone, today, offset: 0, total, backlog_remaining, items[{id, title, state, due_date, section}]}`; sections `due`, `next_deadline`, else the state | work.py:160-204; home_http.py:408-411 | TodoViewer.kt:52-64, 73-76 |
| `GET /api/todos/{id}` → `{record{id, title, state, due_date, wake_id, wake_at, repeat, wake_until, updated_at, content, created_at}, as_of, timezone}` | work.py:99-115; work_tools.py:146-176; home_http.py:413-418 | TodoViewer.kt:78-81, 272-284 |
| `GET /api/todos/{id}/results` → `{items[{message_id, at, label, file_ref}], next_before}` | home_reads.py:355-388; home_http.py:420-428 | TodoViewer.kt:83-86, 214-231 |

## invented, not derived

these are content inside real shapes; their wording could not be taken from
the server because google or the model writes it.

- google's prompts and choice labels (`Allow once`, `Always allow for this
  calendar`, `Don’t allow`) and their sentence case.
- gmail message bodies, header values, and the hex of each `part` and digest
  in the sources. a `part` keeps the server's form, `mime1.0.{64 hex}`, gmail's
  body selector for a lone text/plain part (workspace_mime.py:84-138); `original_url` is null, which the server sends when google gave
  no link (citation_sources.py:178, 393).
- every message text, subject, file name, todo and drive id.
- the two shared files in `files/`: a drawn head and shoulders, and a
  one-page draft with a gray figure, padded to their stated sizes (a jpeg
  comment segment, pdf content-stream spaces).
