# copy: the conversation and the foot

rows are `where · words · spoken if different` (spec §8). times are the
shell's named forms and nothing else (`content/shell/copy.md`, times and
dates): `{clock}`, `{at}`, `{stamp}`, `{day head}`, `{elapsed}`. the other
slots: `{N}` a count, `{title}`, `{name}`, `{label}` as each section says.
`—` in words means drawn, not written; an empty spoken cell means the words
are spoken as written. spoken labels join parts with commas, and a visible
`·` is spoken as a comma. "action:" is a click label a screen reader offers
("double-tap to …"). rows marked "Drafts.kt" are strings that file
produces; it is untouched (§6), so the foot shows them verbatim.

## stream

| where | words | spoken |
|---|---|---|
| day head | `{day head}`: `saturday 28 november` | heading |
| entry, owner | — the stroke | `you, {clock}`, then the text |
| entry, jarvis | — | `jarvis, {clock}`, then the text |
| entry, new | — the filled lozenge | `new, jarvis, {clock}`, then the text |
| entry, owed (a reply or a block) | — rubric `¶` in the gutter | `…, needs a reply` after the time |
| entry, hollow lozenge | — | nothing; the prefix lacks `new` |
| end of the last line | `{clock}` | not spoken; the prefix carries it |
| progress note | its text, as the server sent it | `jarvis, {clock}`, then the text |
| failure | its text, as the server sent it | `jarvis, {clock}`, then the text |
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

a kind is printed once for consecutive rows. there are no verbs. a row's
spoken label is `{kind}, {entry}, {note}`; rows that leave the app add
`, opens in the browser` and carry the `exit` mark.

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

no proposal is owed since 0132: nothing writes `proposal_ids` now, so a
proposal row never carries `¶`.

| where | words | spoken |
|---|---|---|
| title | the server's `title`, literal: `send draft · Re: seminar room` | |
| detail | the server's `detail`, literal, one line per `\n` | |
| revision row | `revision` · `draft revision` | `revision, draft revision, opens in the browser` |
| decision row | `you` · `approved` / `denied`, linking to the owner's reply | `you, approved`; action: `go to your reply` |
| status | the server's `status_label`; without one, the status with `_` as a space | |

## workspace block

block words carry no final stop, so a docket row that quotes them ends the
same way every time; stops inside them stay. the needs-you words below are
what an owed block's docket row quotes.

| where | words | spoken |
|---|---|---|
| heading | `{product} · {operation, _ as space}`: `calendar · update event` | |
| resolved | `google verified the change` (reason `target_observed`), else `resolved` | |
| checking | `checking with google` | |
| waiting, another round open | `another google question is open. this will try again after it closes` | |
| waiting, with a time | `next try {at}` | |
| waiting, no time | `next try when google is available` | |
| superseded, `consent_expired` | `google’s question expired` | |
| superseded, `source_changed` | `the workspace connection changed. start a fresh request` | |
| superseded, `uncertain` | `the original change is still unconfirmed` | |
| superseded, `target_observed` | `the intended state is visible now. the original change is still unconfirmed` | |
| superseded, `target_differs` | `the current state differs. the original change is still unconfirmed` | |
| superseded, other | `this request is no longer current` | |
| denied, `denied` | `request denied` | |
| denied, `policy_block` | `google blocked this under its policy` | |
| denied, `screened` or `withheld` | `some content was withheld` | |
| denied, `partial` | `some results were unavailable` | |
| denied, `not_found` | `google could not confirm that this item is available` | |
| denied, `exhausted` | `could not complete this after trying again` | |
| denied, other | `this operation is unavailable` | |
| needs you, answer google, expired (`consent_expired`) | `google’s question expired before you answered` | |
| needs you, answer google, round open (`consent_required`) | `google needs a choice before this can continue` | |
| needs you, reconnect | `{product} is not connected to jarvis` | |
| needs you, verify, label left | `jarvis’s label is still on the message. take it off in gmail` | |
| needs you, verify | `the original change still needs checking` | |
| the remedy sort | — `again` (§8: try again; here, a blocked google step), except on a `consent_required` block | answer google: `ask google again`; reconnect: `check the connection`; verify: `check the result` |
| a `consent_required` block that needs you | no sort: that state lasts only while google's round is live, the foot's `¶ google is waiting` holds the choices, and a resume would answer 409 (workspace_blocks.py:538-541). after a choice the block reads `checking with google`; after deny, `request denied`; after the expiry, as expired above | |
| after the sort: 202 | `checking with google` | |
| after the sort: 409, reconnect | `{product} is still not connected to jarvis`: a resume with no grant answers 409 (workspace_blocks.py:529-531) | |
| after the sort: 409, other | `this request has changed`: the block moved on or its revision is old (workspace_blocks.py:526-527) | |
| after the sort: 410 | `this request is no longer current` | |
| after the sort: 426 | `update jarvis to continue` | |
| after the sort: other | `could not confirm this request` | |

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
| field | placeholder `to jarvis` | `to jarvis` |
| field, in flight | the words in faded ink, read only; after 400 ms `sending…` | state `sending` |
| field, held | the words in full ink, read only | state `not confirmed` |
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
| refused 426 | `update jarvis to continue` (HomeApi.kt `UpdateViewerMessage`) | |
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
is Drafts.kt's text.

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
a workspace block's is `{product} · {operation, _ as space}: {its needs-you
words}`. `a reply` until its message is read. on the docket a title is one
line, ellipsized at its end; hours gives it two.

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
| row, an owed block | `¶ {product} · {operation, _ as space}: {its needs-you words}`: `¶ calendar · update event: google’s question expired before you answered` | `needs a reply, {stamp}: {title}`; action: `go to it` |
| row, a live round's block | none: while the consent line shows, the round's own `consent_required` block is not an owed row, here or on hours; the line is the round (spec §3, foot 4), and while it shows an owed row whose message is not yet read is not drawn. when the line goes, the block is listed only while it still needs you: expired, `¶ calendar · create event: google’s question expired before you answered` | |
| row, an owed row not yet read | `¶ a reply` until its message is read (`GET /api/messages/{id}`), then as above; a failed or 404 read keeps `a reply` (the title's read, above) | `needs a reply`; action: `go to it` |
| row, several off screen | the next one a tap reaches, newest first | `needs a reply, {i} of {N}, {stamp}: {title}` |

### consent

the round always has a block in the stream beside it (`calendar · create
event`, `google needs a choice before this can continue`, `¶` in its
gutter, no sort). the line is where the choice is made; the block is its
record, no row of the docket or of hours while the line shows (docket), and
moves on when the round ends.

| where | words | spoken |
|---|---|---|
| line | `¶ google is waiting` | `google is waiting`; state `collapsed`; action: `show google’s question` |
| line, open | `¶ google is waiting` | state `expanded`; action: `hide google’s question` |
| heading | `{product} · {operation, _ as space}`: `calendar · create event` | |
| expiry | `expires {at}` | |
| prompt | google's text, literal, newlines kept | |
| a choice | google's label, literal: `Allow once`, `Don’t allow`, resting on a hairline that thickens to a stem under the finger | the label; action: `answer google` |
| posting | `recording your choice…` | |
| 204 | `choice recorded`, until the next read finds no round | |
| 409 | `this question was already answered or replaced` | |
| 410, or expired before posting | `google’s question expired` | |
| other | `your choice is unconfirmed` | |

### status words

| where | words | spoken |
|---|---|---|
| a shown report or clear failed | `could not save shown messages` | |
| a hand-off outside failed | `could not open {where}`, the shell's form: `could not open gmail`, `could not open the browser` | |

## changed

1. `retry` (word) is the held `send`, spoken `send again`. the held words
   stay Drafts.kt's `no receipt yet. retry is safe: it cannot arrive twice.`:
   Drafts.kt is untouched (§6), and `retry` there is a verb in prose that
   names no sort.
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
   spoken prefix; the time ends the last line; owed is the `¶` in the gutter.
   `needs a reply` is 0125's standing word for every owed row, block or
   reply, in the entry, the live region and the docket.
9. the hollow lozenge is not spoken. the sorts board calls it `seen`; that
   name is for designers and never reaches the owner.
10. the google dialog's title `google needs your choice` is the line `¶
    google is waiting`; `expires at HH:mm:ss z` is `expires {at}`;
    `create_event` is shown as `create event`; `cancel request` and
    `cancellation recorded` are deleted, since deny is one of google's own
    choices (ruling 12, 0118 as amended).
11. workspace blocks: the 12-hour `retrying 3:05 pm` is `next try {at}`,
    matching 0126's `next try`; `retrying when google is available` is `next
    try when google is available`; `update the android app to continue` is
    `update jarvis to continue` (the spec deletes the second wording);
    `couldn’t complete this after retrying` is `could not complete this after
    trying again`; the word buttons `resume {product}`, `check connection`,
    `verify result` become one sort, §8's `again`, so `google’s choice expired.
    resume to ask again`, `reconnect {product} to jarvis, then retry` and
    `remove jarvis’s pending label from the affected message in gmail, then
    verify` (Workspace.kt:193-198) say the fact first and name no control:
    `google’s question expired before you answered`, `{product} is not
    connected to jarvis`, `jarvis’s label is still on the message. take it
    off in gmail`; `the original result still needs verification` is `the
    original change still needs checking`; a `consent_required` block loses
    its `resume {product}` button, since only the live round answers it;
    `answer google’s open request if shown` (the 409) is gone, since no
    reachable resume meets a live round, and a 409 reads `{product} is still
    not connected to jarvis` on a reconnect block, else `this request has
    changed`; the remedy's `sign in to continue` goes, since sign-in starts
    by itself (ruling 12).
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
20. `another google choice is open. this will retry after it closes` is
    `another google question is open. this will try again after it closes`,
    and the expired block's `google’s request expired` is `google’s question
    expired`: one noun for google's round everywhere.
21. block words lose their final stop, as every other interface line this
    unit writes has none; a docket row quoting them then ends the same way
    each time. the foot's `could not check whether your message arrived`
    loses its stop for the same reason. Drafts.kt's words keep theirs.
22. every `HH:mm` is one of the shell's forms: `{clock}` under a day head
    (stamps), `{at}` for `new since` and for an instant a claim rests on (`next
    try`, `reset reported`, `expires`, `last heard`, `checked`, a message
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
