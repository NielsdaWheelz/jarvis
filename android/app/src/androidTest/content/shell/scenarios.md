# scenarios: the shell

every scenario declares `"now": "2026-11-28T14:30:00Z"`. the rig's avd runs
in utc (`android/rig` refuses another zone) and the base's todos zone is
`UTC`, so every time below reads as written. each conversation is whole (at
most 50 rows), so `next_before` is null and no `?before=` route is needed.
routes not listed answer from the rig's base. every id, token, total and
digest is derived by `make.py`, not typed, and `check.py` checks the bodies
as installed against the server's shapes and the client's parsers. from this
directory: `python3 -I make.py scenarios`, then `python3 -I check.py
scenarios`.

## the days

- **answered day**: friday 27 november (a referee report, three papers copied
  to drive, a crashing fit script answered with a wide code block) and
  saturday 28 november (a lisbon flight asked and answered over a table; the
  thursday seminar moved and a note to marta drafted, jarvis's question about
  it answered). 16 rows, nothing new, nothing owed.
- **owed day**: the same friday. on saturday the flight is asked at 09:02 and
  answered at 09:12 with a table and a question; the seminar is asked at
  13:58. the seminar's attempt also takes the still-waiting flight request,
  so its one reply, at 14:05, asks both (`i need one detail: should the note
  go to the whole reading group or only to marta, and which lisbon flight,
  the 07:10 or the 09:40?`). that reply alone is owed, and it is new. the
  09:12 reply still asks, but its wait now belongs to the newer attempt
  (shapes.md, owed). 12 rows.
- **away morning**: the same friday, then eleven replies from silent work
  between 07:30 and 13:02 (mail, todo wakes, results), all new.

a reply that waits on the owner is stored as the server renders it: its
context, a blank line, then `i need one detail: {question}` (terminal.py:276-280).
so the 09:12 flight reply and the 14:05 seminar reply end that way on both
days.

## table

marks are the client's (`PresenceMark`, Presence.kt:84). the spoken column is
this copy's target; where it differs from today's client, copy.md's
"changed" says why.

| scenario | what it shows | serves | head: mark · legend · spoken | index |
| --- | --- | --- | --- | --- |
| `cold-start` | answered day, idle | test 1 | `NONE` · none · `jarvis` | `hours` · `conversation` · `shelf` |
| `leaves-and-back` | owed day; hours has one owed row | test 2 | `OWED` ¶ · `waiting on you` · `jarvis is waiting on you` | `conversation, 1 new`, then `conversation` once 14:05 is sampled (new counts, below) |
| `stale-presence` | quiet mail work, three failed reads, recovery | test 13 | see sequences | `conversation` |
| `presence-idle` | idle, a full body | test 14 | `NONE` · none · `jarvis` | `conversation` |
| `presence-received` | answered day and a send at 14:29:51 not yet taken up | test 14 | `RECEIVED` ring · none · `jarvis has received your message`; tail `received` | `conversation` |
| `presence-owner-working` | a send at 14:29:12; jarvis reading mail for it since 14:29:17 | test 14 | `OWNER` point · none · `jarvis is reading mail for you`; tail `reading mail`, elapsed `0:41` at the first read (`since` against `as_of`, Presence.kt:334), then counting | `conversation` |
| `presence-owner-thinking` | a send at 14:29:48; armed at 14:29:49, no tool yet | test 14 | `OWNER` · none · `jarvis is thinking about your message`; tail `thinking` | `conversation` |
| `presence-owner-other` | a send at 14:29:20; a stock tool that is neither a command nor a web search | test 14 | `OWNER` · none · `jarvis is working on your message`; tail `working` | `conversation` |
| `presence-quiet-mail` | a mail wake, reading mail | test 14 | `QUIET` point · `from mail · reading mail` · `from mail, jarvis is reading mail` | `conversation` |
| `presence-quiet-thinking` | a mail wake, no tool yet | test 14 | `QUIET` · `from mail · thinking` · `from mail, jarvis is thinking` | `conversation` |
| `presence-quiet-todo` | a todo wake, updating todos | test 14 | `QUIET` · `from your todos · updating todos` · `from your todos, jarvis is updating todos` | `conversation` |
| `presence-quiet-result` | an action result, writing to drive | test 14 | `QUIET` · `a result came back · writing to drive` · `after a result came back, jarvis is writing to drive` | `conversation` |
| `presence-quiet-untriggered` | a workspace retry wake (no trigger reaches the client), checking the calendar | test 14 | `QUIET` · `checking the calendar` · `jarvis is checking the calendar, unprompted` | `conversation` |
| `presence-workers` | idle, two workers running | test 14 | `QUIET` · `2 workers running` · `jarvis has 2 workers running` | `conversation` |
| `presence-one-worker` | idle, one worker running | test 14 | `QUIET` · `1 worker running` · `jarvis has 1 worker running` | `conversation` |
| `presence-owed` | owed day | test 14 | `OWED` · `waiting on you` · `jarvis is waiting on you` | as `leaves-and-back` |
| `presence-owed-google` | a send at 14:29:40 waiting on google's consent to create the three other december seminars as one weekly event (the night board's state); the round's block, recorded as the round opened, is new and owed beside presence's `google` | test 14 | `OWED` · `waiting on you` · `jarvis is waiting on you`; tail `updating the calendar` | `conversation, 1 new`, then `conversation` once the block is sampled |
| `presence-standby-quota` | a send at 14:27:40 held for quota until tuesday 1 december, 09:00 | test 14 | `REST` ring · `out of quota · reset reported 1 dec 09:00` · `jarvis is out of quota, reset reported 1 december 09:00`; the tail has the same words | `conversation` |
| `presence-standby-quota-unknown` | a mail input held for quota, no reset known | test 14 | `REST` · `out of quota` · `jarvis is out of quota` | `conversation` |
| `presence-standby-unavailable` | a mail input held, model unreachable | test 14 | `REST` · `can't reach the model` · `jarvis can't reach the model` | `conversation` |
| `presence-retrying` | a send at 14:26:02 waiting to retry at 14:41:07 | test 14 | `REST` · `next try 14:41` · `jarvis is retrying, next try 14:41`; tail the same | `conversation` |
| `presence-paused` | the owner sent `pause` at 14:21; `paused.` | test 14 | `REST` · `paused` · `jarvis is paused` | `conversation` |
| `dense-head-index` | away morning; the quota ran out after 13:02 and a mail input waits for monday's reset. start it with `link = "/todos"` | test 17 | `REST` · `out of quota · reset reported 30 nov 09:00` (42 characters, the longest legend this server gives, tied by `a result came back · updating the calendar`) · `jarvis is out of quota, reset reported 30 november 09:00` | `conversation, 11 new`, drawn `11`, held while hours is the page |
| `recreation` | owed day, and a table plate on the 09:12 reply | test 18 | as `leaves-and-back` | hidden under the plate (§3); after it, as `leaves-and-back` |
| `signed-out` | no session | test 20 | `NONE`, wordmark faded · `not heard yet` · `jarvis, not heard yet` | page `signed out`, `exit` spoken `sign in` |
| `update-required` | every gated request the app makes answers 426 | test 20 | `NONE` · none · `jarvis` | page `update jarvis to continue`, nothing pressable |

test 14's head half needs every scenario named `presence-*` plus
`stale-presence`. the received, owner-working, owner-thinking, owner-other,
owed-google, standby-quota and retrying scenarios also carry a tail, for the
conversation half of test 14. `pausing` has no scenario: this server cannot
produce it (copy.md, unreachable).

if the owner adopts the weekday form of `{at}` (copy.md, open), the longest
legend becomes `out of quota · reset reported wednesday 09:00` (45), and
`dense-head-index` should move its reset to wednesday 2 december.

## sequences

`then` is consumed in order and its last entry repeats. every route here
has one entry, so it repeats from the first read, except:

- `stale-presence`, `GET /api/presence`: 200 (quiet mail, etag `quiet-mail`),
  503, 503, 503, then a 200 held 1500 ms, repeating. after the first read the
  head reads `from mail · reading mail`. after the second 503 it still does
  (two failures are not stale). after the third: no mark, the wordmark faded,
  `last heard {at}`, spoken `jarvis, last heard {at}`, where `{at}` is the
  device clock at the last success, the first read (Presence.kt:346). the rig
  sets the device clock to the scenario's now just before each launch
  (Rig.kt:158-165), and the first read lands about 2 s later, so it reads
  `14:30`; a test that takes it from the device clock at that read is exact
  however slow the launch. the fifth entry, the held one, is served as a 304,
  because the client still holds `"quiet-mail"` (the rig's match,
  Fixtures.kt:101-103); it is held 1500 ms, under the client's 2500 ms
  timeout (Presence.kt:81), so the stale state stays on screen for about
  4.5 s. a 304 is a success (Presence.kt:312) and restores the first state.
  the client counts a beat on every success (348): assert the restored mark
  and legend, not the absence of a beat.

## what a test must know

- **one scenario per test**: start each presence scenario on its own; never
  chain them with `serve` or `after`. they reuse ids at different times (the
  owner row `9d461576-…` is sent at six moments, 14:26:02 to 14:29:51, across
  six scenarios), so a chained history would merge rows by id into one the
  server cannot produce.
- **times** in the bodies take the form each route sends (shapes.md, times):
  `Z` in the message page and the message read, `+00:00` in presence and the
  consent round. the client reads both with `Instant.parse`.
- **etags**: scripted labels are bare; the rig serves them quoted
  (Fixtures.kt:122) and answers 304 to a matching `If-None-Match` on presence
  alone (101-103). so every repeated presence read is a 304, and the client's
  304 path runs in every scenario. a recreated activity builds a fresh
  `Presence` with no tag (MainActivity.kt:84), so its first read is a 200. an
  etag names one body on its route across every scenario a test serves
  (Fixtures.kt:55-56, 179-181); check.py holds that across the whole unit.
- **`signed-out` has no routes**: start it with `session = false` (rig
  README). with no bearer `HomeApi` throws before any request (HomeApi.kt:65),
  so the journal stays empty throughout. the login starts, automatic and by
  `exit`, are intents: assert them with `intended(...)`, not the journal.
- **`update-required`** scripts 426 for the gated requests the app can make:
  `GET /api/messages` (presence's loop reads it on any leaf), `GET /api/home`
  (hours), `GET /api/artifacts` (shelf), `POST /api/shown` and `POST
  /api/shown/clear` (the conversation). a test that stays on the conversation
  meets only the first; the rest answer a leaf change. the server also
  gates every other non-GET `/api/` route and `GET /api/messages/*`,
  `/api/submissions/*`, `/api/artifacts/*` (home_http.py:151-171); one of
  those, unscripted, gets the rig's 500 and fails the test by name, not a
  426. presence, consent, phone, todos and drive answer from the base, as
  the server would answer them. this server never sends the app a 426
  (shapes.md, failures): the scenario stands for a newer server.
- **`presence-owed-google` is live for about 113 s after launch**: the rig
  sets the device clock to the scenario's now, 14:30:00, just before each
  launch (Rig.kt:158-165); the round expires at 14:31:53.006771, 120 s after
  it opened, the server's cap (workspace_mcp.py:51, 597-612); and the client
  drops a round once the device clock passes it (Workspace.kt:67). so the
  foot shows the consent line from the first consent read (every 1.5 s) for
  about 113 s, and a test finishes its consent assertions inside that
  window. the head's `¶` comes from presence's owed entries, the round's
  block (`owner_input`, recorded as the round is presented,
  workspace_consent.py:58-69) and `google`. past the window this static
  fixture keeps both, where the server would drop `google` (presence.py:94,
  205-206) and move the block to `consent_expired`, still owed: past it,
  the foot and the block's words disagree with the server. no
  fixture can stretch the round past the cap; check.py holds it between 60
  and 120 s at launch.
- **`recreation`**: the table plate is
  `/m/601f6ea4-c1fa-55e6-aa1b-e01af6bd6c23/table/1/d89045d2f5f156e7c46305b3284594501b9a1fc926efe093fa234e0cef952fed`
  (the flight table in the 09:12 reply; digest per MessageDocument.kt:57-65,
  rechecked by check.py), and `GET /api/messages/601f6ea4-c1fa-55e6-aa1b-e01af6bd6c23`
  serves that reply, which the table plate reads. a deep link to it opens as
  `[Home, Message(reply), it]` (§5.2). the scenario serves the parts of test
  18 that need only the shell: page, trail and the plate on it. the unfolded
  todo (hours) and the plate's pdf page (shelf and plates) need routes this
  scenario does not carry.
- **owed**: one row, `9352532c-c673-5c7c-8849-2e82dda1a41c` (14:05, also
  new), also served at `GET /api/messages/{id}` with the page's row. hours'
  row and the docket title it by its first line as plain text (R1), which
  begins `thursday is free after two. i moved the seminar to 14:30 in room
  204`, and speak it `needs a reply, 14:05: {title}`. a citation's label stays
  in the title as link text (conversation/copy.md, docket).
- **new counts decay**: an index count holds only while nothing samples. on
  the conversation, where cold start lands, a new row is recorded once it has
  been in view for 1 s (ChatShown.kt:461-480), and a recorded row is hidden
  at once, while its post waits a second more (68-77); `newTotal` counts only
  rows not hidden (64-65, 220-223). so the count drops when the row is
  recorded, about a second before the journal shows `/api/shown`, and
  `conversation, 1 new` becomes `conversation` within about 3 s of launch. a
  test that finds that sort by its label accepts both or waits for the plain
  one. `dense-head-index` starts with `link = "/todos"`: Todos is a root, so
  the page is hours (§5.2) and sampling is off (§5.3), while presence's loop
  still reads the page and its count on any leaf (Presence.kt:379-381).
  assert the index there, before any leaf change: on the conversation at 2.0
  afaict two or three rows fit, and `11` falls to one digit. under a plate
  the index is hidden (§3).
- **shown**: the base answers `POST /api/shown` with 204, but the static
  page keeps listing 14:05 as new. the client hides the acknowledged id; the
  server would drop it from `new` on the next read.
- **words in the content**: no message says `back`, `refresh`, `cancel` or
  `seen` as a word (check.py), so a test may look for those words. but two
  strings contain `back`: 0126's legend `a result came back` (in
  `presence-quiet-result`), and `Traceback` in the code block of friday's
  21:33 reply, which all 24 scenarios with a conversation carry, `cold-start`
  among them. a check that no node says back must match whole labels of
  pressable nodes, not substrings of text.
- **the consent round's words** (`presence-owed-google`) are google's,
  shown verbatim. they are invented in sentence case, as google writes
  afaict, in the template the conversation's rounds use: a two-paragraph
  prompt of 195 characters, so a client that lowercases them or a panel
  that fits only a short prompt shows here, inside the window above.
- **borrowed days**: `presence-workers` and `presence-quiet-result` use the
  answered day, which has no reply that started the workers or the action.
  the head names a category, so test 14 does not care; the page explains
  nothing of it.
- **twins**: `cold-start` and `presence-idle` carry the same bodies, as do
  `leaves-and-back`, `presence-owed` and `recreation` (but for recreation's
  table route). each test names its own scenario.
