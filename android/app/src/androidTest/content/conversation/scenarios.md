# scenarios: the conversation and the foot

every scenario declares `"now": "2026-11-28T14:30:00Z"` and lists only the
routes it needs; the rest answer from the rig's base. every scenario that
serves messages also serves presence, so `owed`, `chat` and the head agree as
the server's one transaction makes them agree (presence.py:85-207). every
scenario and turn also serves the three todos (the index, each record, each
results list), since rows in every world name them: hours, the apparatus and
`about` then read `renew passport`, never `a todo` over an empty list.

`make.py` writes `scenarios/`; `check.py` checks it. change the generator
and rerun both, never a body by hand.

## owed, as the server can send it

every opening batch carries the waiting inputs after the pending ones
(messages.py:38-43, 687-729), settlement rewrites `native_attempt_id` only on
the inputs its final names (native_journal.py:1861, 2018), and `_OWED`
matches a final to a waiting input's current attempt (home_reads.py:150-165).
so a later final that names a wait takes the label or ends it (0125:92-94),
and one that omits it leaves the earlier final owed beside its own (hours
serves two). here at most one reply is owed, the newest final. an owner-input wait needs a
`needs_input` or `partial` question (terminal.py:202-205), which the server
renders as `{context}`, a blank line, `i need one detail: {question}`
(terminal.py:276-279). every other owed row is a `needs_owner` block
(home_reads.py:166-169), whatever else runs. a reply that asks and was
completed is not owed (0125): `sa-plumber` asks and carries no `¶`.

a live google round always has an owed block beside it. before the round
shows, the server records it as `calendar operation blocked.`, `{revision 1,
reason consent_required, state needs_owner, remedy answer_google}`, created
as the round opens, new and owed (workspace_mcp.py:617-623,
workspace_consent.py:58-69, workspace_blocks.py:92-93, 439-456). presence
lists it as `owner_input` ahead of `google`. a choice moves it to
`checking`, revision + 1, out of owed; deny to `denied`; the expiry to
`consent_expired`, revision + 1, still owed (workspace_consent.py:70-104).
the progress note before a round is commentary, recorded before the tool
call that opens the round (native_journal.py:1421-1447), so it cannot say
google will ask; nothing follows the block while the model waits in that
call. a round asks for one call, and an attempt has at most three rounds
(workspace_mcp.py:51-52): the four december seminars are one weekly event.

## todo results

a final carries a todo only when its question typed the todo's ref, it
answers the todo's wake, or its attempt created the todo
(native_journal.py:1655-1703). here: `sa-photo` (11:20) answers a question
typed with `renew passport`; `fr-referee` (fri 17:55) is the mail attempt
that created `reply to the referee`; `sa-paper1` (13:07) is the attempt that
created `summary of the three papers` at 13:07:12; `sa-paper2` (13:21)
answers `and the second?`, typed with that todo. each label is its final's
first line, cut at 120 characters (native_journal.py:1723-1725), so the
11:20 result's label ends inside its citation's link.

## turns

the rig's `serve` and `after` (Rig.kt) change the server under a test. a
state that a client act commits is reached with `after` on that act's route:
the turn lands as the answer is sent, a held answer included, so no read
reports the act before it commits or misses it after. a server event (a reply
landing, a grant replaced on the laptop) is `serve`, when the test chooses. a
turn's scenario repeats every route the test still needs; a route it drops is
refused if called again, on purpose. a turn whose presence is unchanged
reuses the byte-identical body, since the rig allows one body per etag on a
route across a test.

## the scenarios

| scenario | turns to | what it shows | test |
|---|---|---|---|
| `board-main` | | friday's open google block above saturday; the owner's 13:58 question; `new since 13:58`; the 14:05 reply (bound citation, draft row) and the 14:11 reply new; the 14:11 reply owed, in the server's question form; the docket on the friday block; head `¶`; the conversation sort `2` | Main board |
| `board-writing` | | the 11:19/11:20 passport exchange; three todos to bind `§ renew passport`; the shared photo; the owner's words with the keyboard up | Writing board |
| `board-night` | `-shown` | the owner's 14:29 request, jarvis's progress note, the round's block (`calendar · create event`), new and owed; google's round (one weekly event, three choices, `expires 14:31`); the tail `updating the calendar`; head `¶`; captured dark once the block is reported | Night board |
| `board-play` | | the owner's 14:28 request, the 14:29 reply new with a draft row, a progress note, the round's block new and owed, google's round waiting (`update event`), the tail; head `¶`; the conversation sort `2` | Play board, first state |
| `notice-opens-newest` | `-followed`, `-shown` | four new replies (12:05, 12:47, 13:31, 14:12), short enough to share the screen | 4, what posts |
| `notice-opens-tall-newest` | | `clear-and-undo`'s three new replies, each taller than the stream; the notice names the newest, 14:06 | 4, the scroll |
| `sampling-waits-for-the-page` | `-shown` | one new reply with a bound citation, its source for the plate | 5 |
| `notice-held-while-reading` | `-shown`, `-landed` | a reply that landed just before launch; a second that lands while the owner is on hours | 6 |
| `send-crosses-at-receipt` | `-sent` | a send whose PUT is held 2 s; then the owner's row and `received` | 7 |
| `held-send-and-discard` | | a PUT held past the client's timeout, a failed then a 404 receipt check, discard | 8 |
| `about-binds-a-todo` | | `board-main`'s rows with nothing new, three todos with details and results | 9 |
| `docket-cycles-owed` | | the owed 14:11 reply on screen; two owed blocks above it (saturday's gmail label, friday's google question); the plumber's reply asks and is not owed; the 13:07 reply, a result of `summary of the three papers` | 10 |
| `google-asks-on-every-leaf` | `-shown`, `-answered` | `board-night`'s content; after `Allow once`, the round gone and its block `checking` | 11 |
| `presence-rereads-older-page` | `-superseded` | 71 rows over thursday to saturday in two pages; friday's google block on page two, and by id while it is owed, since its title can be read before page two loads; then closed when the grant is replaced on the laptop, which also makes the head page's three sources unavailable; presence answers a new 200 with the chat token unchanged | 12, presence half |
| `tail-says-owner-work` | | the owner's request pending; presence moves received, reading mail, updating the calendar | 14, tail half |
| `clear-and-undo` | `-cleared` | three new replies, each taller than the screen, so none is shown before the press | 15 |
| `full-foot` | `-shown` | `board-main`'s rows (the docket), then mail work's round and its block, the newest row, new and the third owed (the consent line), todos for `§`, a six-line draft, two shared files | 17 |
| `placement-arrival-send` | `-shown`, `-arrived`, `-sent`, `-settled` | a boundary before a reply far taller than the screen; another as tall lands below it; then a send | 19 |

a turn is named `<scenario>-<state>`; the rig loads it as
`conversation/<scenario>-<state>`.

## sequences

reads come every three seconds while resumed (presence, then the head page,
Presence.kt `poll`). a reply that fits posts `/api/shown` about 1.5 s after
it comes into view (rig README, measured): a 1 s dwell, then ShownReports'
batching.

- 4 `notice-opens-newest`: before launch, `after("POST /api/shown",
  "conversation/notice-opens-newest-followed")`; launch with the notice's
  link `/m/945ed8f4-de0e-5af8-984a-f4d1a78265bb`, or launch on hours
  (`/todos`), deliver the newest's notice (posted: hours is not the
  conversation) and send its `contentIntent`, the warm tap. the first report
  carries that id alone. then `after("POST /api/shown",
  "conversation/notice-opens-newest-shown")`, drag, and the second report
  carries the other three.
- 4 `notice-opens-tall-newest`: launch with the notice's link
  `/m/77e8817c-de2c-5414-b870-da5d6da45b29`, or launch on hours and send the
  posted notice's `contentIntent`, the warm tap. the boundary's placement shows
  the 13:40 reply, the bottom only the 14:06 reply's end, so its first line on
  screen is the scroll, and it holds across the next head read. no turn: a
  reply taller than the stream is not reported until its end has been on
  screen.
- 5 `sampling-waits-for-the-page`: one launch per condition, since a cold
  start on the conversation records the reply within about 2 s. each
  registers `after("POST /api/shown",
  "conversation/sampling-waits-for-the-page-shown")` before `start`.
  - hours: `start(link = "/todos")`; once the journal shows `GET
    /api/messages` answered, 3 s with no report; leaf with the conversation
    sort; one report, `5698d8cf-…` alone, about a second after the pager
    settles. the animator runs at 5, so the settle lies well past the tap
    and a report timed from the tap shows.
  - plate: `start(link =
    "/m/5698d8cf-f850-509b-b0e3-48303cfa7d74/source/1")`, which opens
    `[Home, Message(reply), Source]` (0124:65); 3 s under the plate with no
    report; back; one report after a settled second.
  - swipe: `start(link = "/todos")`; drag the pager part way toward the
    conversation and hold it 3 s: no report; release; one report after a
    settled second.
- 6 `notice-held-while-reading`: before launch, `after("POST /api/shown",
  "conversation/notice-held-while-reading-shown")`. launch on the
  conversation; deliver r1's notice (`PhoneNotices.receive`) as soon as r1
  has composed, before its one-second dwell ends, so the hold is the
  foreground rule's and not the sweep's: it is not posted. r1's report then
  turns the server. leaf to hours,
  `serve("conversation/notice-held-while-reading-landed")`, deliver r2's
  notice: it is posted, and r2 stays new, so the sweep keeps it.
- 7 `send-crosses-at-receipt`: `after("PUT /api/messages/*",
  "conversation/send-crosses-at-receipt-sent")`, then send `typed.txt`. for
  2 s every read is the old page; the turn lands as the 201 is sent.
- 8 `held-send-and-discard`: one scenario. the PUT holds 50 s, past okhttp's
  45 s read timeout (HomeApi.kt:166), so the client meets a true io failure at
  45 s; the answer it never reads is the service's own `jarvis is offline`,
  so nothing committed and every receipt check is truthfully missing. `remove`
  (`stop waiting`) shows from 10 s into the send; the test leaves it. after the
  timeout the draft is held: the first receipt check answers 503 after 1.5 s
  (`send` stays disabled), the next 404 (`send` enables). then `remove`, keep,
  `remove`, discard. the test takes about a minute.
- 11 `google-asks-on-every-leaf`: before launch, `after("POST /api/shown",
  "conversation/google-asks-on-every-leaf-shown")`. launch on the
  conversation and wait until the journal shows that report carrying the
  block `3da08999-…`; only then `after("POST
  /api/workspace/approvals/badcddd1-5f99-5df9-b9ad-e94c12adbcbe",
  "conversation/google-asks-on-every-leaf-answered")`, so the turns land in
  that order. walk the leaves; back collapses the panel with no post; choose
  `Allow once`, which posts `ALLOW_ONCE`. the turn removes the round and both
  presence entries and leaves the block `checking` at revision 2. the turn is
  `Allow once`'s: `Don’t allow` would leave the block `denied`.
- 12 `presence-rereads-older-page`: wait until both pages are read and a
  presence 304 has passed; `serve("conversation/presence-rereads-older-page-superseded")`.
  the next presence read is a 200 with the same `chat`: the owed list lost the
  block, the newest row and the count did not move (home_reads.py:248-259, the
  defect of `chat-token-row-changes.md`). assert a GET of the older page after
  that 200, and the block's words move from `google’s question expired before
  you answered` to `the workspace connection changed. start a fresh request`.
  the server closes a replaced grant's blocks in its block runner
  (workspace_blocks.py:581-603, 936-944): no attempt arms, no row is added.
  the same replacement fences the head page's three sources (5698d8cf,
  1ccea449, c16d4021), which then read `{label} (source unavailable)`
  (citation_sources.py:602-609). the head page is re-read on every poll
  anyway, so the test's discriminating assertion is the older page's block.
- 14 `tail-says-owner-work`: presence `received, mail, mail, calendar`, by
  count; no turn, since nothing the client does moves it. read 1 is
  `received`; the attempt arms after it (14:30:01.9), so read 2 is `reading
  mail`; read 3 is a 304; read 4 is `updating the calendar`. the elapsed time
  stays under 20 s, so the tail's time slot stays blank. the test leafs to
  hours between reads 2 and 4 and finds the mark without words there.
- 15 `clear-and-undo`: `after("POST /api/shown/clear",
  "conversation/clear-and-undo-cleared")`. clear, undo, clear; five seconds
  later the commit posts `{"through": "77e8817c-de2c-5414-b870-da5d6da45b29"}`
  and the next read is cleared.
- 17 `full-foot`: each configuration is its own launch, each with
  `after("POST /api/shown", "conversation/full-foot-shown")` before `start`:
  the round's block is the newest row and is reported once the conversation
  shows it. bind `§ renew passport` on hours, share both files, type
  `typed.txt`. the docket shows only with the keyboard down, so measure the
  foot both ways: keyboard up (field, slips, `§`, the consent line) and down
  (with the index and the docket).
- 19 `placement-arrival-send`: before launch, `after("POST /api/shown",
  "conversation/placement-arrival-send-shown")`. the tall reply opens at the
  boundary's inset with its end off screen (clause 1). wait a second, drag to
  the bottom: the view is pinned, the reply's end dwells, its report turns the
  server. then `serve("conversation/placement-arrival-send-arrived")`: the next
  read brings the arrival, itself taller than the stream; pinned and
  attending, the view follows to the arrival's top less the inset, which is
  not the bottom (clause 2); assert it before touching the field.
  `after("PUT /api/messages/*", "conversation/placement-arrival-send-sent")`,
  then focus the field and type `typed.txt` (it sits in `-arrived`, beside
  the receipt). the keyboard's rise must not move the view (§11: no
  height-triggered jumps; today's Home.kt:394 jumps to the bottom), so
  assert, just before `send`, that the arrival's top is still at the inset
  and its end off screen: otherwise clause 3 proves nothing and the
  arrival's report posts early, with no turn to carry it. send: the view
  goes to the bottom (clause 3). then `after("POST /api/shown",
  "conversation/placement-arrival-send-settled")` for the arrival's report.

"taller than the screen" and "taller than the stream" assume the pixel_6
profile of `android/rig` at font scale 1.0: about 24 body lines of stream.
`seminar-done` and `pull-arrives` run to more than 34 lines each before any
spacing, the `clear-and-undo` replies to more than 30. at 1.3 and 2.0 they
only grow.

## the clock

the rig sets the device clock to `now` at every launch (Rig.kt `start`, `cmd
alarm set-time`). a google round expires at most 120 s after it opens
(workspace_mcp.py:51), and the content never stretches that. so a test must
reach its round within: 118 s of launch for `board-night` and test 11
(expires 14:31:58.4), 116 s for `board-play` (14:31:56.9), 107 s for
`full-foot` (14:31:47.6). each of test 17's configurations needs its own
launch.

## what tests type and share

- each `typed.txt` holds the exact words, newlines included, beside the
  receipt that echoes them. `scenario.json` does not reference it.
- shared files live in `files/` (assets at `conversation/files/`): 
  `passport-photo.jpg`, 840 000 bytes, 1200 × 1600, which android's short size
  writes `840 kb`; `referee-report-draft.pdf`, 212 000 bytes, one page,
  `212 kb`. both invented: a drawn head and shoulders, a two-paragraph draft.
  how they reach `ShareActivity` as content the app can read is the rig's.

## ids tests name

| what | id |
|---|---|
| 14:12 reply, the newest in `notice-opens-newest` | `945ed8f4-de0e-5af8-984a-f4d1a78265bb` |
| 12:05, 12:47 and 13:31 replies there | `146ee37c-31f2-5a42-9d6e-5d352abae75b`, `c4bdb3aa-ca28-5d85-a8de-502ab697fccb`, `4f6e7eeb-8af2-53b3-8434-96145c774320` |
| 14:06 reply, the newest in `notice-opens-tall-newest` | `77e8817c-de2c-5414-b870-da5d6da45b29` |
| r1 and r2 in `notice-held-while-reading` | `36e25a22-bf67-5b6d-b426-a90a44e990f3`, `d9ba5b31-ab2c-5447-a5e5-a580c4ef9027` |
| 11:20 reply with source 1 | `5698d8cf-f850-509b-b0e3-48303cfa7d74` |
| 14:05 reply: the seminar, a draft row, source 1 | `c16d4021-5fb6-5536-ad05-784c6c442e46` |
| 14:11 reply, the owed final | `da9b5286-06f1-5874-9d60-5c12cedeafa7` |
| friday's google block, owed (closed in `-superseded`) | `e49a6460-3165-5f39-aa43-44356dcec979` |
| a live round's block: night and test 11 / play / full foot | `3da08999-169a-5be9-ace6-79479806d52d` / `7054ebd9-a573-5a1a-98cf-dc9465cf9866` / `d9c04b0f-5d57-5055-b08d-8edc0c1d74b7` |
| the head page's sourced replies, fenced in `-superseded` | `5698d8cf-f850-509b-b0e3-48303cfa7d74`, `1ccea449-95d7-5bc6-b459-c9d45e87a968`, `c16d4021-5fb6-5536-ad05-784c6c442e46` |
| saturday's gmail label block, owed (`docket-cycles-owed`) | `06399933-67bc-53d0-9b7e-2ff259936226` |
| the plumber's reply, which asks and is not owed | `73cbbaf5-f2dc-5aa4-85ae-f0335f296bbd` |
| `through` for `clear-and-undo` (newest tracked, 14:06) | `77e8817c-de2c-5414-b870-da5d6da45b29` |
| tall reply / arrival in `placement-arrival-send` | `b7774950-0a5d-59b0-8ec0-3ed35ec6946b` / `0696ad4d-1f16-5ce8-ab45-6d3cd68a8fda` |
| the owner's sent row: test 7 / test 19 (the submission id is the client's) | `5b4cee78-0c54-5124-9cde-c0b902fd1ace` / `1b286b6d-e84c-5043-90b8-5fa2f740eac2` |
| google rounds: night and test 11 / play / full foot | `badcddd1-5f99-5df9-b9ad-e94c12adbcbe` / `1b51b2a9-2114-5bbf-a05d-f37dee305666` / `428241f3-c36f-5594-a390-d55d437a12be` |
| todos: renew passport, reply to the referee, summary of the three papers | `ecb53fad-4170-5164-bdac-b2cf8d3cf5fe`, `4ac8c5ca-46ee-52e2-b2d9-dd79f00269b6`, `8d3be741-3e25-5be4-80a0-46f31a35f770` |

## reaching the board states

a mark is drawn only once a reply has been new for 1.5 s, and only a drawn
mark leaves a hollow one (0125, standing). a reply that fits is recorded
shown after a second on screen. so a capture that starts on the conversation
shows no lozenge at all: the board states start on hours, where the head page
is read and learned but nothing is sampled.

- `board-main`: `start(link = "/todos")`; wait until the journal shows `GET
  /api/messages` answered, then 1.5 s; leaf with the conversation sort. both
  replies compose with their marks set and filled. capture after the pager
  settles and before a second has passed (the dwell then records them, and
  they dry over 700 ms).
- `board-writing`: `start(link = "/t/ecb53fad-4170-5164-bdac-b2cf8d3cf5fe")`
  (hours, renew passport unfolded and in view, its one result labelled with
  the 11:20 reply's first line, cut at 120); `about`; share the photo (it
  lands on the conversation with the keyboard up); type `typed.txt`. by then
  the reply's mark was drawn and has dried: hollow, as the board draws it.
- `board-night`: dark; `after("POST /api/shown",
  "conversation/board-night-shown")`; `start(link = "/todos")`; wait until
  the journal shows `GET /api/messages` answered, then 1.5 s; leaf to the
  conversation. the block's mark draws filled, its report turns the server,
  and it dries over 700 ms to the hollow mark the board draws beside
  jarvis's line. then open `¶ google is waiting` and capture, within 118 s
  of launch.
- `board-play`: `start(link = "/todos")`; wait until the journal shows `GET
  /api/messages` answered, then 1.5 s; leaf to the conversation; capture
  within a second of settling, consent line closed, within 116 s of launch.

## where the text overrules a board

- main:
  - the board's docket owes `which flight, 07:10 or 09:40?` (09:12) under two
    later replies. the server could, had both later attempts left that wait
    alone, but its title would be the reply's first line (R1), not its
    question; this content owes no flight. the docket shows friday's open
    block: `¶ calendar · update event: google’s question expired before you
    answered`
  - the board's `¶ send the note to marta?` card is an approval card,
    historical since 0132. the 14:05 reply ends with the room and keeps its
    draft row; the owed question is the 14:11 reply's, in the server's form
    (`i need one detail: …`), with `¶` in its gutter.
  - the 14:11 reply drops the board's `i put it on today’s list and pulled
    the three papers it cites`: the referee todo is due monday and last
    changed on friday, so no wake put it on today's list.
  - the head shows `¶` and `waiting on you` (owed outranks work, 0126); there
    is no tail: the board's `writing the summary` is content, not a 0126
    category, and no owner request is pending.
  - a citation is prose beside its claim (0124:28), and the client draws its
    label alone: `thursday is free after two (marta’s email · 26 nov).` the
    board's `*` sat after `…a note to marta.`; the link moves to the claim
    its source's passage supports (`Room 204 is free from two until five`).
- writing: no `received` ring (it needs a pending owner request); the slip
  shows the photo's thumbnail, as Drafts.kt decodes images, not a `jpg` cell;
  the slip's name keeps its extension. the reply ends `…on a plain white
  ground (the passport office’s email · 24 nov).` where the board drew `*`.
  the 11:19 question and the 11:20 reply each carry an `about · renew
  passport` row: the question's typed ref, and the reply's as a result of
  that todo (home_reads.py:91-93).
- night: times are 14:29, not 21:14; jarvis's line is a progress note with no
  lozenge, since a final cannot land while google's question is open; below
  it sits the round's own block, `calendar · create event` and `google needs
  a choice before this can continue`, with `¶` in its gutter and the hollow
  mark the board gives jarvis's line; the tail says `updating the calendar`
  (owed is not a tail state); google's choices include `Don’t allow`; no
  `cancel request`, no ticks. google's prompt asks for one weekly event, not
  four: one call, one round.
- play: the second jarvis line is a progress note for the same reason, and
  the round's block follows it with the second lozenge, so the sort shows
  `2`, as the board does; times are 14:28 to 14:29.
- every consent board: the board's jarvis line comes after google asks and
  says google wants leave. on the server the commentary is recorded before
  the call that opens the round, so it says only what jarvis is doing:
  `adding them as one weekly event.`, `now moving the event itself.`

## what this content relies on in the rig

read from `src/androidTest/java/dev/niels/jarvis/rig/Fixtures.kt` and
`Rig.kt` as committed in cb299b4 (304 on presence alone included); if they
change, these files follow.

1. `on` is `METHOD path`, method one of GET, HEAD, POST, PUT. the query is
   compared raw, as the app sends it, so the older-page route carries the
   cursor as `Uri.encode` writes it: `:` as `%3A`, `+` as `%2B`. `*` is one
   path segment, for ids the client makes.
2. each request consumes one `then` entry; the last repeats. `serve` and a
   turn start a scenario's routes from their first answer.
3. `etag` is the bare tag; the rig quotes it and, on presence alone,
   answers 304 when `If-None-Match` carries it, as the service does
   (home_http.py:246-253). only a 200 carries an etag, and one etag names
   one body on a route across a test's scenarios. only presence carries one
   here.
4. `body` names a file beside `scenario.json`; a 204 carries none. statuses
   are 200 to 299 or 400 to 599, never 401 or 403. `holdMillis` is a whole
   number; a held answer is the server taking its time, and a turn on it
   lands as it is sent.
5. POST bodies reach the journal: `{"ids": [...]}` to `/api/shown`,
   `{"through": "<id>"}` to `/api/shown/clear`, `{"choice": "ALLOW_ONCE"}` to
   a round.
6. the base answers presence, the head page, both shown routes, approvals
   (`[]`), the phone slot, todos (none), home, artifacts and drive. a
   scenario lists a base route only where a test asserts it or its answer
   differs; the todos always differ.
