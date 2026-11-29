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

the server joins unanswered owner-input waits to their native final.
each waiting reply renders the question as `i need one detail: …`.
an unrelated later attempt can leave an earlier wait untouched. the docket
scenario spaces three such replies across the stream. dated workspace
blocks show the history that the server provides.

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
| `board-main` | | the unanswered supervision question above saturday's replies; the owner's 13:58 question; `new since 13:58`; the 14:05 reply (bound citation, draft row) and the 14:11 reply new; the 14:11 reply owed, in the server's question form; the docket on friday's reply; head `¶`; the conversation sort `2` | Main board |
| `board-writing` | | the 11:19/11:20 passport exchange; three todos to bind `§ renew passport`; the shared photo; the owner's words with the keyboard up | Writing board |
| `board-night` | | paused conversation following the request to add the seminars; resume in the foot | night board |
| `board-play` | | seminar moved, draft note for marta, two new replies | play board |
| `notice-opens-newest` | `-followed`, `-shown` | four new replies (12:05, 12:47, 13:31, 14:12), short enough to share the screen | 4, what posts |
| `notice-opens-tall-newest` | | `clear-and-undo`'s three new replies, each taller than the stream; the notice names the newest, 14:06 | 4, the scroll |
| `sampling-waits-for-the-page` | `-shown` | one new reply with a bound citation, its source for the plate | 5 |
| `notice-held-while-reading` | `-shown`, `-landed` | a reply that landed just before launch; a second that lands while the owner is on hours | 6 |
| `send-crosses-at-receipt` | `-sent` | a send whose PUT is held 2 s; then the owner's row and `received` | 7 |
| `held-send-and-discard` | | a PUT held past the client's timeout, a failed then a 404 receipt check, discard | 8 |
| `about-binds-a-todo` | | `board-main`'s rows with nothing new, three todos with details and results | 9 |
| `docket-cycles-owed` | | the referee question is on screen; the plumber and supervision questions are earlier | 10 |
| `presence-rereads-older-page` | `-superseded` | two retained pages; a new worker changes presence while the latest id and row count stay fixed. the older block now carries resolved history. | 12, presence half |
| `tail-says-owner-work` | | the owner's request pending; presence moves received, reading mail, updating the calendar | 14, tail half |
| `clear-and-undo` | `-cleared` | three new replies, each taller than the screen, so none is shown before the press | 15 |
| `full-foot` | `-shown` | two unanswered replies, reference, six-line draft and two shared files | 17 |
| `placement-arrival-send` | `-shown`, `-arrived`, `-sent`, `-settled` | a boundary before a reply far taller than the screen; another as tall lands below it; then a send | 19 |
| `antiphon` | | one message of each class on saturday morning, each its own minute: the owner's 09:10 question, the 09:11 trace, the 09:12 failure notice, his 09:14 retry, the 09:15 reply; his 09:20 turn with two files, the 09:21 reply ending in a code block | 24 |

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
- 11 uses the rig's control scenarios to hold a control receipt and replay its id.
- 12 changes the presence worker count and an older block's recorded history
  while leaving the chat token constant. both retained pages must re-read.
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
  bind renew passport on hours, share both files, and type `typed.txt`.
  measure the foot with the keyboard up, then down with the docket and index.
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

the rig sets the device clock to each scenario's `now` before launch.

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
| friday's dated block, with revised history in `-superseded` | `e49a6460-3165-5f39-aa43-44356dcec979` |
| the head page's sourced replies, fenced in `-superseded` | `5698d8cf-f850-509b-b0e3-48303cfa7d74`, `1ccea449-95d7-5bc6-b459-c9d45e87a968`, `c16d4021-5fb6-5536-ad05-784c6c442e46` |
| saturday's plumber question, owed (`docket-cycles-owed`) | `73cbbaf5-f2dc-5aa4-85ae-f0335f296bbd` |
| the plumber's reply, which asks and is not owed | `73cbbaf5-f2dc-5aa4-85ae-f0335f296bbd` |
| `through` for `clear-and-undo` (newest tracked, 14:06) | `77e8817c-de2c-5414-b870-da5d6da45b29` |
| tall reply / arrival in `placement-arrival-send` | `b7774950-0a5d-59b0-8ec0-3ed35ec6946b` / `0696ad4d-1f16-5ce8-ab45-6d3cd68a8fda` |
| the owner's sent row: test 7 / test 19 (the submission id is the client's) | `5b4cee78-0c54-5124-9cde-c0b902fd1ace` / `1b286b6d-e84c-5043-90b8-5fa2f740eac2` |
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
  the 11:20 reply's first line, cut at 120). learn the head page there for
  1.5 s. press `about`, share the photo and type `typed.txt` on the
  conversation. bring the passport reply into view by its list key with the
  keyboard up, then wait for its shown receipt and the 700 ms drying animation.
- `board-night`: start on hours, wait for the passport title, then leaf to the paused conversation and wait for resume.
- `board-play`: read the head page on hours, then leaf to conversation and
  capture within a second of settling.

## where the text overrules a board

- main:
  - the board's docket owes `which flight, 07:10 or 09:40?` (09:12) under two
    later replies. the server could, had both later attempts left that wait
    alone, but its title would be the reply's first line (R1), not its
    question. here the docket names the supervision reply.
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
- night shows resume on the paused conversation. play shows the confirmed
  move after the draft note for marta.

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
   `{"through": "<id>"}` to `/api/shown/clear`.
6. the base answers presence, the head page, both shown routes (204), the phone slot, todos (none), home, artifacts and drive. a
   scenario lists a base route only where a test asserts it or its answer
   differs; the todos always differ.
