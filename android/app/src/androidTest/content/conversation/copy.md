# copy: the conversation and the foot

rows are `where · words · spoken if different` (spec §8). times are the
shell's named forms and nothing else (`content/shell/copy.md`, times and
dates): `{clock}`, `{at}`, `{stamp}`, `{day head}`, `{elapsed}`. the other
slots: `{N}` a count, `{title}`, `{name}`, `{label}` as each section says.
`—` in words means drawn, not written; an empty spoken cell means the words
are spoken as written. spoken labels join parts with commas, and a visible
`·` is spoken as a comma. "action:" is a click label a screen reader offers
("double-tap to …"). the foot shows the strings marked "Drafts.kt"
verbatim. a draft put's 426 enters the shell's update state (§6).

## stream

| where | words | spoken |
|---|---|---|
| day head | `{day head}`: `saturday 28 november` | heading |
| entry, owner (a turn) | — no stroke: `{clock}` in caps, faded, in the margin at the left text edge on the first baseline; the words in italic hand on the shared axis; a turn with no text starts its things on the time's row | `you, {clock}`, then the text |
| entry, jarvis | — | `jarvis, {clock}`, then the text |
| entry, new | — the filled lozenge | `new, jarvis, {clock}`, then the text |
| entry, owed reply | — rubric `¶` in the gutter | `…, needs a reply` after the time |
| entry, hollow lozenge | — | nothing; the prefix lacks `new` |
| end of the last line | `{clock}`: a reply and a notice only; a turn's clock is in its margin, and a trace draws none | not spoken; the prefix carries it |
| progress note (a trace) | its text, as the server sent it, faded in the row role; no time drawn | `jarvis, {clock}`, then the text |
| failure (a notice, as are control rows and workspace blocks) | its text, as the server sent it, in the row role on a band of stock to the window's edges | `jarvis, {clock}`, then the text |
| citation, bound | the link's label, where the reply's prose puts the link (0124:28): `thursday is free after two (marta’s email · 26 nov).`; the parentheses are the reply's own text | `{label}, source`; action: `open the source` |
| citation, unbound | `{label} (source unavailable)` | `{label}, source unavailable` |
| presented source not cited in the text | `source` · `cited email` / `cited event` | `source, cited email`; action: `open the source` |
| presented source, unavailable | `source` · `unavailable` | |
| wide table | — the table itself is pressable and opens its plate | `table {n}`; action: `open the table` |
| earlier pages | nothing to press: an earlier page loads as the top of the loaded stream comes into view (0125, loading) | |
| earlier page loading | `opening earlier messages`, at the top | |
| earlier page, no answer or a 5xx | `jarvis did not answer`, then the `again` sort | `again`: `try again` |
| earlier page, any other answer | `jarvis sent an answer this phone cannot use`; no `again`: a retry gets the same answer | |
| first load | `opening the conversation` | |
| first load failed | `jarvis did not answer`; no `again`: the head page is polled, and the poll is the retry | |
| first load, an answer the phone cannot use | `jarvis sent an answer this phone cannot use` | |
| a re-read failed, old page kept | `jarvis did not answer · checked {at}` below the last entry, until a read succeeds | |
| empty | `no messages here` | |
| arrivals, live region | — | `{N} new from jarvis`, `{N} new from jarvis, one needs a reply`, `{N} new from jarvis, {M} need a reply` (0125:71) |

`checked {at}` is the device clock at the last read that succeeded, never a
server field such as `as_of`. a refused read (sign-in, 426) shows nothing of
its own: the page reads `signed out` or `update jarvis to continue` (shell
copy), so "any other answer" here and on the plate excludes it.

## apparatus

on stock, draw the name in the row role, a faded dotted leader on the
baseline (1dp dots at 4dp pitch), the kind in caps and the note. every
handle states its kind and has a 48dp target. its spoken label is
`{kind}, {entry}, {note}`; rows that leave the app add
`, opens in the browser` and carry the `exit` mark. code blocks and tables
also sit on stock. a turn's quoted and pasted blocks use ordinary ink.

| where | words | spoken |
|---|---|---|
| reference | `about` · `{label}` | |
| file | `file` · `{name}` or `unnamed file` · note | |
| file note | `originStatus`'s short words (Plates.kt, spec §6; shelf/copy.md, origin status), for every upload wherever it shows: `only on jarvis`, `in drive, unverified`, `drive may have it`, `in drive`, `deleted`, `unavailable` | |
| delivered original | `file` · `original file`, note `page {n}` when present | |
| delivered drive file | `file` · `drive file`, note `page {n}` when present | |
| draft, editable | `draft` · `{subject}`, `(no subject)`, or `{subject} · {n}` when subjects repeat | `draft, {subject}, opens in the browser` |
| draft, send requested | `email` · `review email` | `email, review email, opens in the browser` |
| draft, not editable | `revision` · `{subject}` | `revision, {subject}, opens in the browser` |
| saved revision | `revision` · `draft revision`, note `failed integrity checks` when so | |
| delivered edition | `work` · `{slug, dashes as spaces} · edition {hash}` (HomeApi.kt `labelAmong`, untouched). `{hash}` and an edition's name are stated once, in shelf/copy.md forms: a chat link stores no title (0123:173), so the row names the work by its slug and pin; the plate it raises shows the catalog's `{title}`, and is announced by the row's name until its read answers (shell copy, plates) | |
| delivered todo | `todo` · `{todo title}` when hours has it, else `a todo` | |
| a title that has a link: a todo (`about` or `todo`), a file, an edition, a file's page | the title; a long-press copies its link (§3, links) | long-click label `copy link` |

## proposal (historical rows only)

since 0132, proposals are historical. draw title · leader · status, with
the detail below. only the owner's recorded decision uses hand. the
revision, status and detail use their ordinary roles. proposals never
appear in owed.

| where | words | spoken |
|---|---|---|
| title | the server's `title`, literal: `send draft · Re: seminar room` | |
| detail | the server's `detail`, literal, one line per `\n` | |
| revision row | `revision` · `draft revision` | `revision, draft revision, opens in the browser` |
| decision row, when recorded | `you` · `approved` / `denied`, in hand, linking to the owner's reply | `you, approved`; action: `go to your reply` |
| status | the server's `status_label`; without one, the status with `_` as a space | |

## dated workspace notice

adr 0134 closes the old workspace operation in place. its date is the
stored row's date and its clock ends the notice. show the projection
verbatim for history, even when it records an uncertain effect.

| where | words | spoken |
|---|---|---|
| operation heading | `{product} · {operation, _ as space}`: `calendar · update event` | `calendar, update event` |
| recorded outcome | the server's `workspace_block.history`, in faded row type: `google requested approval. that request is closed`; `the intended state was visible. the original change was unconfirmed` | |

the notice is read-only. it has no owed mark, control, expiry countdown or
retry schedule.

## native agy status and permission

the v2 conversation reads the current request from the head page. these
rows show only on the uncovered conversation. the queue words are
read-only. options keep their literal labels and send their ids only on an
explicit press.

| where | words | spoken |
|---|---|---|
| head page, `agy_queued` | `queued for agy` | |
| active native permission | the server's action and its target, when supplied | |
| offered option | the server's label, literal | the label |
| while sending | the same labels, disabled | |
| the answer could not be sent | `could not send your choice` | |
| the answer was accepted or the request has closed (200 or 409) | the request clears | |

## tail

| where | words | spoken |
|---|---|---|
| time slot | blank, then `{elapsed}` from 20 s; frozen and dimmed when stale | `jarvis, {words}, {elapsed}` |
| received | `received` | |
| received behind other work | `received · after current work` | |
| owner work, no tool | `thinking` | |
| owner work, gmail | `reading mail` / `writing mail` | |
| owner work, calendar | `checking the calendar` / `updating the calendar` | |
| owner work, drive or docs | `reading drive` / `writing to drive` | |
| owner work, maps | `checking maps` | |
| owner work, memory | `searching memory` / `taking a note` | |
| owner work, web | `reading the web` | |
| owner work, todos | `checking todos` / `updating todos` | |
| owner work, worker | `working with a worker` | |
| owner work, receipt | `rereading a source` | |
| owner work, shell | `running a command` | |
| owner work, anything else, or an approved write before entry | `working` | |
| standby, quota | `out of quota · reset reported {at}`, or `out of quota` | |
| standby, other | `can't reach the model`; the server never sends its next try (shell copy, unreachable) | |
| retrying | `next try {at}` | |
| paused | `paused` (`pausing` is unreachable on this server: shell copy) | |
| paired reads failing | `last heard {at}` under the tail | |

owner-work words appear in the tail and nowhere else on any leaf.

## boundary

| where | words | spoken |
|---|---|---|
| caption | `new since {at}` (the preceding message's time: the caption can sit under a later day head than that message), or `new messages` with none before it | separator, `new since {at}` |
| `clear` | — | `clear {N} new replies`; `clear 1 new reply` |
| caption after clear, 5 s | `{N} cleared` | |
| `undo` | — | `undo the clear` |
| caption after the commit | `new since {at}`, faded; no sort | |
| clear failed | status words `could not save shown messages` | |

## message plate

a message is named by its speaker and `{at}`; the plate has no day head, so
its entry's time is `{at}` too.

| where | words | spoken |
|---|---|---|
| the plate rises | | announced as a pane, `message, {speaker}, {at}`: `message, jarvis, 27 november 09:12` (months spoken in full); before its read, from a notice or a link, `message` alone (shell copy, plates) |
| first load | `opening this message` | |
| gone (404) | `this message is no longer available`; no `checked`, no `again` | |
| no answer or a 5xx | `jarvis did not answer`, with ` · checked {at}` when old content is kept, then the `again` sort | `again`: `try again` |
| any other answer | `jarvis sent an answer this phone cannot use`, with ` · checked {at}` when old content is kept; no `again` | |
| the entry | as in the stream, bracketed, its time `{at}` | as in the stream, with `{at}` |
| above the plate | — pressable | `close message`; no action label |

## foot

### index

the shown leaf's sort is drawn in ink with its stems; the others in faded
hairline. on the conversation leaf a tap on its sort does the act its custom
action names.

| where | words | spoken |
|---|---|---|
| `hours` | — | `hours`; selected when it is the page |
| `conversation`, nothing new | — hollow lozenge | `conversation`; custom action on the conversation: `latest` |
| `conversation`, new | — filled lozenge and `{N}` | `conversation, {N} new`; custom action on the conversation: `next new reply` |
| `shelf` | — | `shelf` |

### composer

| where | words | spoken |
|---|---|---|
| field | typed words on the shared axis in italic hand; faded placeholder `to jarvis` | `to jarvis` |
| field, in flight | the words in faded ink, read only; after 400 ms `sending…` | state `sending` |
| field, held | the words in italic hand, read only | state `not confirmed` |
| `add` | — | `add files` |
| copying | `adding files` | |
| `send` | — | `send`; disabled with nothing to send or while files are read |
| `send`, held | — | `send again`; enabled only after a receipt check says missing |
| `remove`, in flight from 10 s | — | `stop waiting` |
| held, checking | `checking whether your message arrived…` | |
| held, check failed | `could not check whether your message arrived` | |
| held, no receipt | `no receipt yet. retry is safe: it cannot arrive twice.` (Drafts.kt `ReceiptUnknown`) | |
| `remove`, held | — | `discard these words` |
| the question | `discard these words?` and `a send that did arrive stays in the conversation.` | |
| answers | `keep` · `discard`, each resting on a hairline that thickens to a stem under the finger; no change of ink | |
| refused 400 | `use the private home address to send.` (Drafts.kt) | |
| refused 413, or too large before sending | `message or files are too large.` (Drafts.kt) | |
| refused 422 | `check the message, files and reference.` (Drafts.kt) | |
| refused 426 | the shell’s `update jarvis to continue`; the draft, files, reference and receipt state stay visible with the same identity | no control in the page or foot |
| conflict 409 | `a different message already used this send. it is in the conversation.` (Drafts.kt) | |
| sign-in lost while held | `sign in to check whether your message arrived` (Drafts.kt) | |
| a reference or share while locked | `settle the earlier message first.` (Drafts.kt `SettleEarlier`) | |
| draft unreadable | `could not read the draft on this phone` (Drafts.kt) | |
| draft unopenable | `could not open the draft on this phone` (Drafts.kt) | |
| save failed | `could not save these words` (Drafts.kt) | |
| reference save failed | `could not save this reference` (Drafts.kt) | |
| files save failed | `could not save these files. check free space and try again.` (Drafts.kt) | |
| too many files | `at most ten files. remove a file first.` (Drafts.kt) | |
| too large | `message and files exceed 90 mib` (Drafts.kt) | |
| a picked file failed | `could not copy {name}. add it again.` (Drafts.kt) | |
| remove failed | `could not remove this file` (Drafts.kt) | |
| discard failed | `could not discard these words` (Drafts.kt) | |
| share empty | `this share is empty` (Drafts.kt) | |
| share unsupported | `this share is unavailable` (Drafts.kt) | |

the held states' words are the foot's own, chosen from Drafts.kt's
`ReceiptCheck` (`Checking`, `Unavailable`, `Missing`); only `ReceiptUnknown`
is Drafts.kt's text. on update required the whole foot is read-only and
inert. send, retry and ctrl-enter submit nothing. a failed reread keeps that
state. an authorized successful reread restores interaction. signed out
keeps the local draft and the shell’s sign-in route. an accepted ordinary
send can record a wholly visible eligible reply as shown before its
one-second dwell. the draft flushes that receipt before its put (§5.3).
the send adds no status words for that receipt.

### slips and the reference

| where | words | spoken |
|---|---|---|
| file slip | thumbnail, or the extension's first five letters; `{name}`; `{size}`, android's short size, lowercase: `840 kb` | `{name}, {size}` |
| a shared file that failed | `could not copy. re-share or remove.` in place of the size (Drafts.kt) | `{name}, could not copy. re-share or remove.` |
| `remove` on a slip | — | `remove {name}` |
| reference row | `§ {title}`: a todo's title, a work's title, a file's name, `page {n} of {name}`; until known, `a todo`, `proposal`, `original file`, `drive file`, `{slug, dashes as spaces} · edition {hash}` (shelf/copy.md forms). the one statement of what is bound: `about` itself shows no bound state | `about {title}` |
| `remove` on the reference | — | `stop writing about {title}` |
| a second reference over words | `move these words from {old} to {new}?` | |
| its answers | `move` · `keep`, on hairlines as the composer's answers | |

### docket

one title rule serves the docket and hours' owed rows (spec §3, R1), and
this is its one statement. a reply's title is its first line as plain text:
markdown marks dropped, every link's text kept, a citation's label among them.
use `a reply` until its message is read. on the docket a title is one line,
ellipsized at its end; hours gives it two. dated blocks stay in the stream.

the title's read, and its one failure rule. a title not in `history.rows`
comes from one `GET /api/messages/{id}`, cached by id and shared by every
surface that shows the row: hours' owed rows, the docket, the work plate's
message line (spec §3). it is not polled. while it is unread or has failed,
the title is `a reply`. a failure's words are the shell's rows: no answer or
a 5xx, `jarvis did not answer`, then `again`; any other answer, or one that
does not parse, `jarvis sent an answer this phone cannot use`, no `again`; a
404, the message plate's `this message is no longer available`, no `again`.
a surface with room shows the words after `a reply`: hours on the row's
second line, the work plate on its message line, each with its own `again`.
where a 404's words show, the row is no longer pressable: the plate it would
open says only that. the docket shows no words and keeps `¶ a reply` and its
tap: it is one line in the foot with no sort of its own (§3, foot 4), and the
tap opens the message, as a plate when it is not loaded (spec §5.2), whose
own read shows the words and `again`.

| where | words | spoken |
|---|---|---|
| row, an owed reply | `¶ {its first line}`: `¶ the referee report is due monday, and nothing is written yet.` | `needs a reply, {stamp}: {title}`; action: `go to it` |
| row, an owed row not yet read | `¶ a reply` until its message is read (`GET /api/messages/{id}`), then as above; a failed or 404 read keeps `a reply` (the title's read, above) | `needs a reply`; action: `go to it` |
| row, several off screen | the next one a tap reaches, newest first | `needs a reply, {i} of {N}, {stamp}: {title}` |

### owner control

integration puts the control in the field's reserved leading gutter, with
a 48dp hit box centred at x=24dp in the common layout. it is reachable on
every leaf, including with the keyboard up. a plate covers the foot. the
control is separate from sending the draft. only pressing the target
submits. a retry keeps its original id and intent after activity recreation.

| where | words | spoken |
|---|---|---|
| fresh presence, unpaused | — pause sort | `pause` |
| fresh presence, paused | — resume sort | `resume` |
| receipt unavailable, including after recreation | — `again` | `retry pause` or `retry resume`, for the pending intent |
| in flight | — pending control, disabled; `sending pause…` or `sending resume…` | the control's label; disabled |
| unknown or stale presence, with no pending intent | — reserved gutter; no action | |
| ambiguous receipt status | `pause receipt unavailable.` or `resume receipt unavailable.` | |
| definitive refusal (409 or 422; also pre-ingress 400 or 413 on the original request) | `pause was refused.` or `resume was refused.` | |
| a retry hits pre-ingress 400 or 413 after an ambiguous submission | the same receipt-unavailable status; the pending control keeps its original id and intent | |
| accepted receipt or same-id replay | `pause received.` or `resume received.`; presence reports the resulting state on its next read | |

status words carry no action. fresh presence, recreation, back and plate
dismissal send nothing. the draft, reference, slips and send receipt are
independent.

### status words

| where | words | spoken |
|---|---|---|
| a shown report or clear failed | `could not save shown messages` | |
| a hand-off outside failed | `could not open {where}`, the shell's form: `could not open gmail`, `could not open the browser` | |

## changed

1. `retry` (word) is the held `send`, spoken `send again`. the held words
   stay Drafts.kt's `no receipt yet. retry is safe: it cannot arrive twice.`:
   `retry` there is a verb in prose that names no sort.
2. `discard` (word) is the held `remove`, spoken `discard these words`. the
   question keeps 0127's second sentence: 0127 records that the question must
   say a send that did arrive stays.
3. `stop waiting`, `attach`, `send` and `×` are sorts now: spoken `stop
   waiting`, `add files` (the picker takes several), `send`, `remove {name}`
   and `stop writing about {title}` (was `remove reference`).
4. the slip `about · {label}` is `§ {title}`, as the spec and the boards
   have it. an unknown todo is `a todo`, here and in the apparatus, so
   neither reads `todo · todo`.
5. the reference question `change the reference to {label}?` with `keep
   draft` / `use this item` became `move these words from {old} to {new}?`
   with `move` / `keep`.
6. the ledge is gone: `{N} new above`, `{N} new below`, `{N} new, above and
   below` move to the conversation sort's `{N}` and its spoken label
   (0125:55-63 as amended); `1 needs a reply` / `{N} need a reply` became
   the docket, which names the question instead of counting.
7. `{N} cleared · undo` (a word button in the ledge) is the boundary's
   caption `{N} cleared` and the `undo` sort, spoken `undo the clear`. the
   boundary's `clear` word is the `clear` sort. never `seen` (0125:41).
8. the stamp row (`you` / `jarvis`, `needs a reply` in rubric small caps,
   the time) is gone. speaker, `new`, time and `needs a reply` are the
   spoken prefix; the time ends the last line of a reply or a notice, a
   turn's stands in its margin (ruling 13), a trace draws none; owed is the
   `¶` in the gutter.
   `needs a reply` is 0125's standing wording for an owed reply in the entry,
   the live region and the docket.
9. the hollow lozenge is not spoken. the sorts board calls it `seen`; that
   name is for designers and never reaches the owner.
10. the 2026-11-28 redesign first moved 0118's google dialog to the foot.
    the owner retired the entire round on 2026-11-29, after adr 0134 landed.
11. the lead had proposed the `again` sort for block remedies on
    2026-11-28. the 2026-11-29 ruling supersedes it. old blocks keep the
    server's dated history; the only typed pause and resume live in the foot.
12. `open cited email` / `open cited event` (word buttons) are an apparatus
    row `source · cited email`; 0127's apparatus has no verbs.
13. the toasts `browser unavailable` and `could not open this draft in a
    browser` are the foot's status `could not open {where}`, the shell's
    one hand-off form. no toast (§3).
14. a held draft whose receipt check failed showed `no receipt yet. retry is
    safe…` while `send` stayed disabled; that claimed a lookup had answered.
    it now reads `could not check whether your message arrived`
    (`ReceiptUnknown` keeps the missing case).
15. `sending…` stays: words in flight are faded ink (§3, not the earlier
    58%, which failed contrast), and faded ink alone is an alpha (§4).
16. failed reads take the shell's rows: `could not refresh` and `could not
    read the conversation` are `jarvis did not answer`; `could not read
    earlier messages` and `could not read this message · checked {HH:mm}`
    are `jarvis did not answer` (· `checked {at}`), with `again` spoken `try
    again`, offered only after no answer or a 5xx; `opening conversation` is
    `opening the conversation`. the message plate's `sign in to open this
    reply`, `message` heading and `all conversation` are deleted, and its
    `close` with the action `back to the conversation` is `close message`
    with none (test 1 finds no node that says back). the word control for
    earlier pages is gone: they load as the top comes into view.
17. `couldn’t` is `could not` in every string this unit writes, the record's
    form in 0127; 0126's `can't reach the model` and every Drafts.kt string
    stay verbatim.
18. the file notes `filed`, `only on jarvis · checking the drive copy`,
    `local copy · drive may have received a file` and `file unavailable` are
    `originStatus`'s short words, which the shelf owns (Plates.kt, spec §6):
    one function names an upload's state wherever it shows. `deleted` now
    keys on `historical_deleted` (db.py:961-962), not on a disposition the
    projection never emits.
19. spoken labels join with commas, not ` · `, which a screen reader may
    read aloud as a symbol.
20. adr 0134's history copy supersedes the former round and remedy wording.
21. the foot's `could not check whether your message arrived` loses its
    final stop. Drafts.kt's words keep theirs; dated block history is kept
    as projected by the server.
22. every `HH:mm` is one of the shell's forms: `{clock}` under a day head
    (stamps), `{at}` for `new since` and for an instant a claim rests on (`next
    try`, `reset reported`, `last heard`, `checked`, a message
    plate's entry), `{stamp}` on the docket, which has no day head above it.
23. the index's actions `go to the latest` / `go to the next new reply` are
    `latest` / `next new reply`.
24. the delivered edition's kind `artifact` (0127:221) is `work`: spec §3
    names the plate a work and the shell announces it `work, {title}`, so the
    row and the plate it raises use one word (the lead's ruling).

## added by the tests

ReadingTest (§10 tests 4, 5 and 19) measures placement and the pager's rest
against the stream itself.

| where | words | spoken |
|---|---|---|
| stream | — the entries' nearest vertically scrolling ancestor, one node while the conversation is the page. its visible bounds are the stream's viewport; its scroll range is at its end (at its start, laid out in reverse) exactly when the stream is at its bottom; its whole width lies in the window only while the pager rests on the conversation | a list's position, as android speaks it |

what FootTest observes that the rows above leave open (spec §10, 7 and 10).
the builders build to these; the lead may rule otherwise.

| where | words | spoken |
|---|---|---|
| the owner's row at a receipt (the crossing, spec §3) | — its place is in the stream: its distance below the entry above it. first drawn further below, toward the field, it moves up once to that place within 300 ms. the move is a placement offset or a layer translation, so the row's bounds travel with what is drawn and a screen reader's outline follows the row; never a translation inside the draw alone, which leaves the bounds at rest. the stream scrolling or the keyboard rising moves the entry above with the row, and is not the crossing. at animator scale 0 the row is at its place from its first frame | as in the stream: `you, {clock}`, then the text |
| docket, tap after tap | taps cycle, newest first: a row a tap reached is not named again until every other owed row has been reached by a tap or is on screen | |

rows a test needed that the copy above does not give. the builders build to
them.

| where | words | spoken |
|---|---|---|
| entry, bracketed: the message an appended follow lands on (spec §5.2, route `Message`: "scrolled to and bracketed"), from an owed row or a result on hours, a notice or a deep link. a link on the conversation to a loaded row only scrolls (§5.2) and brackets nothing | — the bracket beside it | as in the stream; state `selected`, set on the one node that holds the entry's words, while the bracket shows and only then. this row does not say how long it shows; the test looks only right after the follow. no other entry is selected while it is. the message plate's bracketed entry takes the same state (AcrossTest, test 3) |
