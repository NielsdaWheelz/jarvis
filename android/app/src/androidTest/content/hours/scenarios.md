# hours scenarios

one invented saturday, 28 november 2026, 14:30 utc. the owner zone is
`Europe/London`, which is gmt in november, so owner-local and device dates
agree. every scenario lists only its own routes; the rest answer from the
rig's base. a scenario that serves a todo's results also serves the
conversation and presence that hold them: every result is a final of the
chat (`home_reads.py:73-76, 355-388`). bodies come from `make.py`, so ids
and texts agree across scenarios; `check.py` checks them against the server's
rules, the rig's (one body per route and etag across these scenarios and the
base), and the owed titles below. from this directory: `python3 -I make.py
scenarios`, then `python3 -I check.py scenarios ../rig/scenarios/base`, which
prints `ok`. change the generator, never the json. `etag` is bare; the rig
serves it quoted (rig/README.md).

| scenario | what it shows | serves |
|---|---|---|
| `hours-board` | the board's leaf: two owed replies (14:05, 09:12), three todos, `renew passport` unfolded with its check and one result. presence is quiet work from a todo, so the head shows owed (0126 precedence). two new replies for the conversation sort | Hours.dc.html |
| `owed-follows` | the same two owed replies over fifteen todos, so hours scrolls. both owed messages are in the first chat page | 3 |
| `about-binds` | five todos; `renew passport` and `reply to the referee` each with a record and a result. the conversation opens at its boundary (14:05), so the 09:12 owed reply is above it and the docket exists | 9 |
| `hours-polls` | the day's conversation and its two owed replies, six todos and an unfolded `renew passport`. a mail starts quiet work that marks the passport blocked and moves its check | 12, hours half |
| `home-line` | a published home, `the-week-ahead`, with the catalog and its work; no todos, so `no active todos` shows too | 16, home line |
| `alerts-unclaimed` | this phone not enrolled, the slot empty | 21, first case |
| `alerts-elsewhere` | the slot held by another installation | 21, second case |
| `todo-unfolded-survives` | the day's conversation with the expense claim's history; fifteen todos; `expense claim for the october conference` mid-list with long notes, a weekly check and two results, one with a drive file | 18, unfolded todo |
| `hours-dense-day` | twenty-two todos in all six sections (long titles; overdue, blocked and doing-now due work; a date next year); six owed rows: replies in all three rendered forms, one from yesterday, a gmail workspace block, and one from 22 oct on the conversation's second page; a daily briefing with 54 results, so its results and the conversation each take two pages; a long home slug; alerts held elsewhere | 17 |

## sequences

| scenario | route | sequence | for |
|---|---|---|---|
| `hours-polls` | `GET /api/presence` | `presence-1` (idle), `presence-2` (working: `from mail · updating todos`), then `presence-1` again, repeating | the attempt that changes the passport. it ends silent, which writes no chat row (`native_journal.py:2063`), so the chat token, the owed list and the idle state hold. the same state is the same etag, and the rig lets an etag name one body, so the last read is `presence-1`'s bytes, its `as_of` of 14:30:00.08 included |
| `hours-polls` | `GET /api/todos?all=true` | `todos-1` once, then `todos-2` repeating | `renew passport` goes from next up to blocked: its row end changes from `today` to `today · blocked`; the total stays six |
| `hours-polls` | `GET /api/todos/{renew passport}` | `todo-passport-1` once, then `todo-passport-2` repeating | the check moves from `next check 16:00` to `next check 15:30` under a new `wake_id`, and the notes gain a sentence |

every other route is one entry. one answer is held: the dense day's
`GET /api/messages/{22 oct reply}`, 1500 ms. a test that needs a failing read,
another hold or a third state adds it in its own copy: none of the hours
tests here needs one.

## how a test reaches each state

- `hours-board`: cold start (conversation), the hours sort, unfold `renew
  passport`, press its `about`. compare beside the board in light and dark.
  expected differences from the board: the head reads `¶ waiting on you`, not
  `writing the summary` (0126 precedence; owner work has no head words); the
  owed titles are the first lines below, not the board's `send the note to
  marta?` and `which flight, 07:10 or 09:40?` (no reply the server renders
  opens with its question); the heading is `due`, not `due today`, and the
  monday row sits under `next deadline`; the check reads `next check 16:00`;
  the `§` of the bound todo shows no pressed state, and the foot's `§ renew
  passport` is the one statement of the binding (spec §3, reference); the
  colophon is `checked 14:30`, the device clock at the index read (the rig
  starts it at now), with no alert line, since this phone is enrolled;
  `about` is spoken `write to jarvis about renew passport`.
- `owed-follows`: the hours sort, scroll hours a little, tap the 09:12 row
  (above the boundary, so the conversation must move to it), back, compare
  the offset; then a manual leaf change and back.
- `about-binds`: unfold `renew passport`, `about`: the foot reads `§ renew
  passport`; leaf to the conversation: the docket reads `¶ two morning flights
  reach friday's review in time and cost the same.`, spoken `needs a reply,
  09:12: two morning flights reach friday's review in time and cost the
  same.`; tap it; back to hours, unfold `reply to the referee` (`next check
  29 nov 18:00`); type `can the booth do it before 16:00?`, then `about` on
  `reply to the referee`: the question.
- `hours-polls`: the hours sort, unfold `renew passport`, wait two reads
  (`today · blocked`, `next check 15:30`, the notes' new sentence), leaf to
  the conversation, wait, and count the journal. presence runs its own 3 s
  clock, which the rig cannot align with the todo reads, so the working read
  and the todo change land near each other, not at one instant.
- `todo-unfolded-survives`: the hours sort, scroll until `expense claim for
  the october conference` is mid-screen, unfold it (`next check 30 nov
  09:00`), recreate.
- `alerts-unclaimed`: `rig.start` as usual (the permission granted): the
  journal holds `GET /api/push/phone` before any tap; hours shows no alert
  line and no setup control. firebase is absent, so enrolment fails before
  any `PUT` and waits for the next resume. the denial needs
  `rig.start(…, notifications = false)`: android's prompt (stubbed, answered
  as a denial) is intended once; hours then reads `alerts are off for this
  phone`; a pause and resume records no second prompt.
- `alerts-elsewhere`: the hours sort; `alerts go to another phone`; unfold;
  no `PUT /api/push/phone` before `move`; `keep` folds it again. the debug
  build has no firebase, so `move` fails before its `PUT` and ends at `could
  not move alerts`.
- `hours-dense-day`: the hours sort at each font scale and scheme. the 22 oct
  row reads `a reply`, spoken `needs a reply`, for 1.5 s, then its title: its
  message is in no loaded page, so hours reads it by id. tapping it raises the
  message plate over the conversation (spec §5.2), announced `message,
  jarvis, 22 october 18:47`; the area above it is spoken `close message`.
  unfold `expense claim for the october conference`, `write to the council …`
  (empty notes, no results), `send the morning briefing at 07:00` (`next
  check 29 nov 07:00`; scroll to its 50th result: the second page loads) and
  `alerts go to another phone`; scroll the whole leaf.

## owed titles in these scenarios

one rule serves the docket and hours (spec §3, foot 4): a reply's first
line as plain text, a block's `{product} · {operation}: {its words}`. a row
reads `{title} · {stamp}` and is spoken `needs a reply, {stamp}: {title}`.
`check.py` computes each served owed row's title and requires this table to
list exactly those.

| stamp | form | title |
|---|---|---|
| `14:05` | `needs_input`, no context; every scenario with owed rows | `i need one detail: which seminar, the reading group or the methods seminar?` |
| `13:20` | `needs_input`, context opening with bold, its citations in the next paragraph; dense day | `two plumbers can come before the 10th: orchard lane plumbing on wednesday 2 december in the morning, £85 call-out, and kilnworth heating on monday 7 december in the afternoon, £70 call-out but £20 more per hour after the first.` |
| `11:42` | workspace block, gmail, `verify`, `label_still_present`; dense day | `gmail · unlabel message: jarvis’s label is still on the message. take it off in gmail` |
| `09:12` | `needs_input`, context with a table; every scenario with owed rows | `two morning flights reach friday's review in time and cost the same.` |
| `27 nov` | `partial`; dense day | `partial result — the october gas bill is not in your mail yet` |
| `22 oct` | `needs_input`, short context, second page; dense day | `two tuners nearby take january bookings: one on weekday evenings, one on saturday mornings.` |

the block's text, `gmail hit a problem checking for new mail.`, is its entry
in the stream, not its title.

## what the conversations leave thin

every conversation here is complete (its last page has no cursor), yet many
todos predate it. a todo is made only inside an attempt (the http api has no
todo write, `home_http.py:532-534`), so those were made from mail or a wake
whose attempt ended silent and wrote no chat row. that is legal, not likely.
the dense day's daily briefing, which only an owner's request explains, has
that request (5 oct) and its reply.
