# shapes: the shell's bodies and where they come from

server paths are under `src/jarvis/`, client paths under
`android/app/src/main/java/dev/niels/jarvis/`. every derived value (chat
tokens, totals, the table digest, the control reply's id) is computed by
`make.py` from the rules cited, and `check.py` checks each rule marked so
below against the installed bodies.

## times, per route

two forms reach the app from one server, and each fixture uses the one its
route sends (checked). settled by running fastapi 0.143.0, pydantic 2.12.5
and starlette 1.7.0 from the worktree's `.venv` on three handlers wired as
`home_http.py` wires these: an annotated dict holding a datetime, an
annotated list holding strings, and a `JSONResponse`.

| route | field | form | why |
| --- | --- | --- | --- |
| `GET /api/presence` | `as_of`, `until`, `work.since` | `+00:00` | presence formats each with `isoformat()` itself (presence.py:95, 242-250), and the handler returns a `JSONResponse` (home_http.py:254) |
| `GET /api/messages` | each item's `at` | `Z` | the handler is annotated `-> dict[str, Any]` (home_http.py:292), so fastapi takes it as the response model and pydantic's json mode writes the row's datetime (home_reads.py:85, `_CHAT_TIME`) |
| `GET /api/messages` | `next_before` | `+00:00` | a string built with `isoformat()` (home_reads.py:337); null in every scenario here |
| `GET /api/messages/{id}` | `at` | `Z` | `-> dict[str, Any]` (home_http.py:340) over the same row |
| `GET /api/workspace/approvals` | `expires_at` | `+00:00` | `display()` writes the string itself (workspace_mcp.py:479); the handler's `-> list[dict[str, object]]` (home_http.py:239) passes a string through |
| presence's `chat` token | hashed `at` | `+00:00` | hashed over the row datetime's `isoformat()` (home_reads.py:258), so it is computed from `+00:00` while the same row's `at` is served `Z` |

both forms carry microseconds unless the value has none, which python and
pydantic both then omit; a quota reset is codex's integer `resetsAt` and
never has a fraction (provider_runtime `codex_control.py:1251`, checked).
the client reads every one with `Instant.parse` (ChatShown.kt:43,
Presence.kt:140, 149, 180, Workspace.kt:66). in the android-36.1 sources the
rig's image is built from, `Instant.parse` ends its pattern with
`appendOffsetId()` (`java/time/format/DateTimeFormatterBuilder.java`,
`InstantPrinterParser.parse`), which takes `Z` and `+00:00` alike.

## presence, `GET /api/presence`

- route and envelope: `home_http.py:242-254`. the body is `{"as_of": …,
  **state}`; the `ETag` is a strong quoted sha256 over the state without
  `as_of` (246); a matching `If-None-Match` gets 304 (248-253).
- fields and their order: `presence.py:242-264` (checked). `as_of` is
  `datetime.now(UTC).isoformat()` (95, 242).
- `state` and `until`, `reason`: `presence.py:209-226`. paused beats an
  armed attempt beats pending inputs; standby carries the deferral's
  `reset_at` and reason (222); retrying the earliest `native_retry_after`
  (224). an `unavailable` standby never has a `reset_at`:
  `describe_deferral` clears it for every route but a personal quota
  (`kernel.py:131-148`, checked).
- `draining` is `paused and armed_at is not None` (246), and it is always
  false here (checked). a pause fences the active attempt in its own
  transaction (`messages.py:594-617`), arming refuses while paused under the
  same lock (`native_journal.py:548-554`), and an effect enters presence only
  once approved (`write_dispatch.py:571-573`), which since 0132 nothing
  records (`decided_at` is written only by cancellation: `actions.py:816`,
  `messages.py:385`). so paused means `work: null`.
- `work`: `presence.py:247-258`. `since` is `armed_at`. `triggers` keep only
  `you, mail, todo, result, recovery` in that order (252-255), from
  `_TRIGGERS` (31-38): a `workspace_retry` wake maps to `retry` and is
  dropped, so `triggers: []` is real; nothing maps to `recovery`, so the
  server never sends it (checked). `activity` is the tool family (39-48:
  `docs` → `drive`, unknown → `other`) or a stock call's `shell` or `web`
  (72-77); `mode` is `write` iff the invocation's effect is `Write` (151),
  `read` for stock (153), `write` for an effect (158); both null with no
  activity.
- `you`: `presence.py:228-239`: the newest pending owner web message; its
  state is `working` once delivered, `queued` behind running work, else the
  overall state (`paused`, `standby`, `retrying`, `queued`). `ahead` is its
  index in `pending_input_order` (`messages.py:38-43`, owner first).
- `queued`: `presence.py:241, 260`. `workers`: queued delegations (193-200).
- `owed`: `presence.py:201-206`: `owed_messages`, then `{"kind": "google",
  "href": null}` while a consent round is pending (94, 205-206; checked
  against the scenario's approvals).
- `chat`: `home_reads.py:248-259`: sha256 hex of `"{at}~{id}~{count}"` over
  the newest chat row by `(at, id)` and the count of chat rows; the empty
  conversation hashes the empty string (checked).
- client parser: `Presence.kt:137-182` (exact key set at 138; its closed
  rules are in check.py). a 200 counts only with a quoted `ETag` (313); three
  failures make stale (330).

## owed

- `home_reads.py:150-179`: only `owner_input`. a final is owed when its
  `trace.native_attempt_id` is that of a request waiting on `owner_input`,
  and no owner reply dated after it is still pending; a `needs_owner`
  workspace block is owed. newest first (checked). the `approval` kind is
  declared but no longer produced: the approval branch was removed in
  `82e8bb8` (adr 0132).
- an owed final asks. an `owner_input` wait requires a `needs_input` or
  `partial` response with a question (terminal.py:204-207), and
  `render_terminal` stores `needs_input` as `{context}\n\ni need one detail:
  {question}` (276-280), `partial` as `partial result — {limitation}\n\n{text}`
  then `\n\n{question}` (271-275). the shell's waiting replies are
  `needs_input` with context (checked for the owed one). the client strips
  neither prefix, so a title taken from the first line is the context's
  first line.
- a wait moves when an attempt names it. an attempt opened by a pending
  input also takes every waiting request (`pending_inputs`,
  `messages.py:687-729`: pending first, then waiting, up to 20,
  `settings.py:198`), but settlement stamps only the inputs its final names
  (`native_journal.py:1861, 2018`); one it omits stays waiting under its
  earlier attempt ("omitted requests remain unfinished", `definitions.py:262-265`).
  so two owner-input finals can be owed at once (hours/shapes.md, several
  owed replies; 0125:183). the owed day has one, because the seminar's
  attempt names the flight wait and its 14:05 reply asks both; the
  generator derives owed on that premise.
- 0125:92-94: once the owner replies, jarvis settles the wait or asks again
  in a newer final. the boards' second owed row (`also needs a reply,
  earlier today at 09:12`) is reachable on this server; the shell's content
  does not draw it.

## the message page, `GET /api/messages`

- route: `home_http.py:292-306`, `conversation` at `home_reads.py:309-352`.
- envelope (345-352): `items` oldest first (`page[::-1]`), `next_before` null
  unless a 51st row exists (322, 333-337), `new` (ids of this page with no
  receipt, chat order: `_new_state` 182-198), `new_total` (all new in the
  conversation), `owed` (every owed id, 343), `owed_total` (checked).
- client parser: `ChatShown.kt:133-154`: `new` ⊆ tracked items, ints,
  `owed_total == len(owed)`, canonical lowercase uuids (`Drafts.kt:517-521`).
  tracked is `role == assistant` and not `native_progress`
  (`ChatShown.kt:47`; server `home_reads.py:76-77`).

## the message row (page item and `GET /api/messages/{id}`)

- columns, in order: `home_reads.py:82-148` (`id, role, source, at, text,
  workspace_block, ref, present, sources, artifact_links, drafts,
  draft_revision_id, draft_revision_error, files`), then `sources` replaced
  by its metadata and `proposals` appended (341-342; the same at 461-466
  for the exact read, `home_http.py:340-345`, so the read is the page's row,
  checked).
- `role`: `owner` or `assistant`; a workspace block projects as assistant
  (84). `at` is `created_at`, except `native_control`, which uses
  `processed_at` (71-72), served `Z` (times).
- ids: an owner row is uuid4 (`messages.py:267`). a final is
  `uuid5(attempt, "product-conclusion")` (`native_journal.py:1835`), a
  progress row `uuid5(attempt, provider item id)` (1423), a control reply
  `uuid5(command, "control-conclusion")` (`messages.py:667`); attempts,
  actions and consent rounds are uuid4 (`native_runtime.py:468`,
  `actions.py:377`, `workspace_mcp.py:605`). the generator derives every
  reply from an invented attempt id, so no attempt id appears in a body.
- `sources`: only for `native_final` (95-96), as `{slot, kind, state}` for
  `mail` and `event` slots (`_source_metadata`, 270-293); null for every
  other source. an uncited final has `[]` (`definitions.py:361`).
  citations in text are `[name, date](#source-N)` (`definitions.py:356`;
  client `MessageDocument.kt:18, 60`, `MessageMarkdown.kt:301-310`; checked
  against the slots).
- `artifact_links`, `drafts`, `files` default to `[]` (97, 98-105, 112-122);
  `draft_revision_id` and `draft_revision_error` are null without a todo
  draft (106-111).
- a draft: the stored item `{request_id, create_action_id, subject}`
  (`native_journal.py:1796-1800`) joined with `editable` and
  `send_requested` (`home_reads.py:99-103`). one draft for a web request
  also sets `present` `{request_id, ref: {kind: "draft", request_id,
  create_action_id}}` (`native_journal.py:1810-1820`, `home_refs.py:67-72`).
  client: `Home.kt:764-779`, `Home.kt:743-747`.
- `proposals`: `[]` everywhere. no message here presents one.
- a pause: the owner's row text `pause`, then `native_control` `paused.`
  (`messages.py:654`) with id `uuid5(command, "control-conclusion")` (667)
  and time `max(now, command + 1 µs)` (619-621).

## consent, `GET /api/workspace/approvals`

- route: `home_http.py:239-240, 549` → `WorkspaceApprovals.pending`
  (`workspace_mcp.py:520-530`): at most one round.
- fields: `workspace_mcp.py:470-480`: `id, product, operation, prompt,
  choices [{value, label}], expires_at` (checked). `product` is one of gmail,
  calendar, drive, docs (45); `operation` is the google tool name, e.g.
  `create_event` (74); `prompt` is google's message, a blank line, and its
  question (439-448); values come from a closed set and always include
  `ALLOW_ONCE` and `DENY_ONCE` (148-157, 436); a round lives at most 120 s
  (51, 597, 612).
- the client drops a round whose `expires_at` the device clock has passed
  (`Workspace.kt:66-67`). the rig sets that clock to the scenario's now just
  before each launch (rig `Rig.kt:158-165`), so a round's window is
  `expires_at` less now (checked: 60 to 120 s).
- client parser: `Workspace.kt:55-71`.

## failures

- 503: `home_http.py:184`, `{"detail": "unavailable"}` (checked).
- 426: `home_http.py:151-171`, `{"detail": "reload the jarvis viewer or
  update the android app"}` (checked), for every non-GET `/api/` route,
  `/api/messages`, `/api/home`, `/api/artifacts`, `/api/shown`,
  `/api/shown/clear` and the prefixes `/api/messages/`, `/api/submissions/`,
  `/api/artifacts/`. client: `HomeApi.kt:105-114`.
- the server sends that 426 only when a request's `X-Jarvis-Viewer-Contract`
  is not exactly `one-main-v1` (`home_http.py:167`). the app sends that
  header on every request (`HomeApi.kt:60`), and the rig refuses a gated
  request without it (rig `Fixtures.kt:142-149`). so this server never
  answers the app with a 426; `update-required` stands for a later server
  with a newer contract, which §10 test 20 asks for.

## routes

- the table plate route: `Routes.kt:47-49`; its digest is the sha256 of the
  table's source lines joined by newlines (`MessageDocument.kt:57-65`;
  check.py recomputes it against scenarios.md).

## guessed, not derived

- consent labels and prompt text: google writes them (`enumNames`, the
  form's `message` and `title`, `workspace_mcp.py:428-448`). the shape is the
  server's; the words are invented in sentence case, which google's own
  strings likely use (unverified: no captured round exists in the repo), not
  the night board's lowercase.
- etag labels: the rig serves a bare label quoted (rig `Fixtures.kt:122`)
  and answers 304 to a matching `If-None-Match` on presence alone
  (101-103); the server's real tag is a quoted hash. only equality and
  quoting matter to the client.
- the provider item ids behind progress ids, and whether action ids are
  passed in or drawn (`actions.py:377`): invented; nothing reads them.
- nested key order: jsonb sorts object keys by length; these files keep the
  order of the python that builds them. no parser here depends on order.
