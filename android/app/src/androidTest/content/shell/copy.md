# copy: the shell

rows are `where · words · spoken if different` (spec §8). slots are in braces.
an empty spoken cell means the words are spoken as written. `·` in visible
words is spoken as a comma. months are spoken in full.

## times and dates

the app's one time vocabulary (R2): every unit names one of these seven forms
and writes no pattern of its own. R2 listed five; the lead names `{day head}`
and `{elapsed}` beside them. 24-hour, in the device zone, built from date
parts, never a locale pattern. `{at}`, `{stamp}` and `{due}` use short months,
`jan feb mar apr may jun jul aug sep oct nov dec`; `{day head}` and `{full
when}` use full weekdays and full months, lowercase. the examples take now as
saturday 28 november 2026, 14:30.

| name | rule | examples | for |
| --- | --- | --- | --- |
| `{clock}` | `HH:mm` | `09:12`, `14:05` | a time under its own day head: the conversation's stamps |
| `{at}` | today: `{clock}`. another day: `d mmm {clock}`, with ` yyyy` after the month when the instant is 180 days or more from today. the clock is never dropped | `14:11`, `27 nov 23:58`, `1 dec 09:00`, `30 oct 2025 16:02` | an instant a claim rests on: `checked`, `last heard`, `reset reported`, `next try`, `expires`, `next check`, `check was due`, `as of`, `found at`, `until`, `saved`. the boundary's `new since {at}`, whose preceding row may lie on another day than the head above it. a message's name (R6): a plate's announcement, the work plate's message line (R14) |
| `{stamp}` | today: `{clock}`; another day: `d mmm`, with ` yyyy` in another year | `14:05`, `27 nov`, `3 jan 2025` | a past moment in a list or a plate's caps: owed rows on hours and the docket (`needs a reply, {stamp}: {title}`, R1), results, files, works, editions, `changed`, `received` |
| `{due}` | before today: `d mmm`; `today`; `tomorrow`; a weekday two to six days ahead; else `d mmm`; ` yyyy` in another year | `26 nov`, `today`, `tomorrow`, `monday`, `12 dec`, `15 jan 2027` | a todo's civil date, owner-local |
| `{day head}` | `{weekday} d {month}`, with ` yyyy` in another year | `saturday 28 november`, `thursday 27 november 2025` | the conversation's day heads (0127), hours' masthead (R13) |
| `{full when}` | `{day head}, {clock}` | `thursday 26 november, 16:02` | bylines (sources, files) |
| `{elapsed}` | `m:ss`, tabular, from 20 s | `0:42`, `12:05` | the tail (0126); a duration, not a time |

a bare clock means today, so a reset two days off must not read as one:
`{at}` adds the date and keeps the clock. a weekday stands alone only in
`{due}`, for a date ahead; a past day always carries its date. no
`yesterday`, `am`, `pm` or zone suffix.

`{at}` takes a year only 180 days or more from today, as `ls -l` does. inside
that window `d mmm` can name only one day, and a claim's instant is days from
now, so at new year a calendar year would print `2027` on a reset four days
off. the list forms keep the calendar year: a list can span years.

## head

one read-only heading node; nothing in it is pressable. its spoken label is
the sentence for the state it shows. states are tried in 0126's order:
paused, owed, working for you, out of quota or retrying, working on its own
or workers, received, idle. stale overrides all of them. the client's marks
are `NONE`, `RECEIVED`, `OWNER`, `QUIET`, `OWED`, `REST` (Presence.kt:84); the
paper unit owns their inks.

| where | words | spoken if different |
| --- | --- | --- |
| head, always | `jarvis` | |
| head, idle; before the first presence read; presence unsupported (404) | no mark, no legend | `jarvis` |
| head, received | received ring, no legend | `jarvis has received your message` |
| head, working for you | full point, no legend (the tail says it) | `jarvis is {activity} for you`; with no activity `jarvis is thinking about your message`; with `other` `jarvis is working on your message` |
| head, working on its own, with a trigger | faded point; `{trigger} · {activity}` | `{trigger spoken}, jarvis is {activity}` |
| head, working on its own, no trigger | faded point; `{activity}` | `jarvis is {activity}, unprompted` |
| head, workers only | faded point; `{n} workers running`, `1 worker running` | `jarvis has {n} workers running`, `jarvis has 1 worker running` |
| head, owed | rubric `¶`; `waiting on you` | `jarvis is waiting on you` |
| head, out of quota | resting ring; `out of quota · reset reported {at}` | `jarvis is out of quota, reset reported {at}` |
| head, out of quota, reset unknown | resting ring; `out of quota` | `jarvis is out of quota` |
| head, model unreachable | resting ring; `can't reach the model` | `jarvis can't reach the model` |
| head, retrying | resting ring; `next try {at}` | `jarvis is retrying, next try {at}` |
| head, paused | resting ring; `paused` | `jarvis is paused` |
| head, stale (three failed reads, a 401 or a redirect) | no mark; wordmark at 65%; `last heard {at}` | `jarvis, last heard {at}` |
| head, stale, never heard | no mark; wordmark at 65%; `not heard yet` | `jarvis, not heard yet` |
| announcer, at a receipt (live region, polite, never visible) | | `received.` |
| announcer, entering out of quota, unreachable, retrying, paused | | `out of quota`, `can't reach the model`, `retrying`, `paused` |

nothing else is announced by the head: not activity, beats, elapsed time,
workers or queue counts (0126:149-151). arrivals are the conversation's
announcer (0125). the head reports pause and resume through presence.
the explicit control and its receipt status live in the foot.

`{activity}`, 0126's words, unchanged:

| family · mode | words |
| --- | --- |
| none | `thinking` |
| gmail · read / write | `reading mail` / `writing mail` |
| calendar · read / write | `checking the calendar` / `updating the calendar` |
| drive or docs · read / write | `reading drive` / `writing to drive` |
| maps | `checking maps` |
| memory · read / write | `searching memory` / `taking a note` |
| web | `reading the web` |
| work · read / write | `checking todos` / `updating todos` |
| agent | `working with a worker` |
| receipt | `rereading a source` |
| shell | `running a command` |
| anything else (`other`) | `working` |

`{trigger}`, the work's first trigger (quiet work never has `you`):

| trigger | words | spoken if different |
| --- | --- | --- |
| mail | `from mail` | |
| todo | `from your todos` | |
| result | `a result came back` | `after a result came back` |

the longest legend this server can give is 42 characters: `a result came
back · updating the calendar` (or `· checking the calendar`, `· working with a
worker`), and `out of quota · reset reported 30 nov 09:00`. a reported reset
is codex's own `resetsAt`, in whole seconds (provider_runtime
`codex_control.py:1251`); afaict it is at most a week off, so `{at}` never
gives it a year.

### unreachable on this server

0126 has words for these, and the client draws them, but nothing on the
server produces them. they get no fixture and no row above. the table stays
here; the lead records the dead branches under `docs/issues/`, to cut on
both sides or keep knowingly.

| state | why it cannot occur | dead branches |
| --- | --- | --- |
| paused while work drains, `pausing` | `draining` is paused with an armed attempt or a running effect (presence.py:246). a pause fences the active attempt in its own transaction (messages.py:594-617), and arming refuses under the same lock while paused (native_journal.py:548-554). an effect enters presence only once approved (write_dispatch.py:571); since 0132 nothing records an approval: `decided_at` is written only by cancellation (actions.py:816, messages.py:385) | Presence.kt:121, 155; presence.py:79-83, 154-158, 246 |
| `can't reach the model · next try {at}` | `describe_deferral` sets `reset_at` to none for every unavailable route (kernel.py:144-148) | Presence.kt:124 (the `until` branch) |
| trigger `recovery`, `recovering` | no input maps to it (presence.py:31-38), and the 0029 cut refuses `recovery_catchup` inputs (0029_one_main.py:49-50). 0127 also forbids `recover` in copy | Presence.kt:108; presence.py:253 |

## index

three sorts at the bottom of the foot, hidden while the keyboard is up or a
plate is open. Foot.kt draws them (§6); these are test 1's words. each is
spoken as a tab and is selected while its leaf is the page. the shown leaf's
sort is in ink with its stems; the others are faded hairline (R8).

| where | words | spoken if different |
| --- | --- | --- |
| index, hours | clock sort | `hours` |
| index, conversation, nothing new | hollow lozenge | `conversation` |
| index, conversation, something new | filled lozenge and `{n}` | `conversation, {n} new` |
| index, conversation, while it is the shown leaf | | custom accessibility action `next new reply` while anything is new, else `latest` (R8): a selected tab has no click for a screen reader |
| index, shelf | shelf sort | `shelf` |

nothing is announced when a leaf settles: §3 asks for no announcement, and
the selected sort carries the state.

## the page, when it cannot show the record

| where | words | spoken if different |
| --- | --- | --- |
| page, signed out (sign-in abandoned) | `signed out` | |
| page, signed out, its one sort | `exit` | `sign in` |
| page, update required (any 426, including an ordinary draft put) | `update jarvis to continue`; nothing in the page or foot is pressable | |

signed out keeps the local draft and the sign-in route. update required
keeps the draft, its files, reference and receipt state visible with
their existing identity. the foot is inert. taps and ctrl-enter cannot
send or retry. only a successful authorized reread restores interaction.
a 503 leaves the update words and the foot as they were. the head still
reports its own state.

## first load and failed reads

first load is words, never a spinner. re-reads keep the old content and say
nothing while they run. the failure rows are the shell's in every unit (R15);
each unit gives its own words for a 404. first-load words belong to the unit
that owns the surface (R15); the forms here are offered so they read alike:
`opening …` names the jarvis record that is opening, `asking drive` any read
that drive answers, and neither borrows presence's verbs.

| where | words | spoken if different |
| --- | --- | --- |
| first load, a jarvis list or section (offered) | `opening {what}`, the record with its article: `opening the conversation`, `opening earlier messages`, `opening todos`, `opening results`, `opening earlier results`, `opening works`, `opening the editions` | |
| first load, one jarvis record (offered) | `opening this {kind}`: `opening this message`, `opening this todo`, `opening this source`, `opening this table`, `opening this work`, `opening this upload` | |
| first load, a read drive answers (offered): a listing, a find, its next page, a drive file's or a folder's plate, a preview | `asking drive` | |
| no answer (no connection, a timeout) or a 5xx but drive's 502 (below), nothing shown yet | `jarvis did not answer` | |
| the same, old content kept | `jarvis did not answer · checked {at}` | |
| the same, on a read that is not polled | the row above that applies, then `again` | `again`: `try again` |
| on drive, a 502 `drive_unavailable`: jarvis answered, and google failed or gave it nothing it could use (home_drive.py:178, 242-246, 430, 468) | `google drive did not answer`, with ` · checked {at}` when old content is kept; then `again` | `again`: `try again` |
| an answer this phone cannot use: a 4xx other than 401, 403, 404 and 426 that no more specific row names, or a body its parser refuses. a more specific row wins: drive's own for 400, 409, 413, 415, 424 and 429 (shelf/copy.md, drive problems); Drafts.kt's for a send, its 409 and its refusals 400, 413 and 422 (Drafts.kt:311-322); the foot's typed control has its own receipt words (conversation/copy.md) | `jarvis sent an answer this phone cannot use`, with ` · checked {at}` when old content is kept; never `again` | |
| a 404 (the thing is gone) | the owning unit's words, e.g. `this todo is no longer available` (hours), `source unavailable` (shelf); no `checked`, no `again` | |
| a stale drive cursor | the shelf's words, then `again` | `again`: `start the listing over` |
| on drive, a changed file version (409, a file's stale cursor) or a rate limit (429, it lifts) | the shelf's words, then `again` | `again`: `try again` |
| hours' colophon, the one colophon (spec §3; the shelf has none) | `checked {at}` | |

`again` is offered only where a retry can succeed: no answer, a 5xx, a stale
cursor (R4), and on drive a changed version (409) and a rate limit (429),
which are of the same kind (the lead). a definitive answer shows its words
alone: for a read, a 404's words, the update page for a 426, the
unusable-answer row, or drive's own words for a 400, 413, 415 or 424; for a
send's 400, 413 or 422, Drafts.kt's own words (R11). 401 and 403 reach
none of these rows: a refused read reports to `ChatHistory.rejectAccess`
(§5.4), and the page reads `signed out`.

`checked {at}` is the device clock at the last read that succeeded, the
moment what is on screen was current (R3). it is never a server field such
as `as_of`, and never the failed attempt; the colophon's is the same clock.
with no success there is no time to give and nothing old to keep, so a
failure before the first success carries no `checked`.

a polled read has no control: the poll is the retry.

## plates

| where | words | spoken if different |
| --- | --- | --- |
| a plate rises | | announced as a pane, `{kind}, {name}`, in every unit (R15): `source, re: seminar room`, `file, syllabus, autumn term.pdf`, `folder, teaching`, `work, the seminar, autumn term`, `upload, scan-0412.pdf`, `message, jarvis, 27 november 09:12`; a table has no name and is `table {n}`: `table 1`. a plate rises before its read answers: its name is the one the row that raised it showed, and with none (a citation, a link, a notice) it is announced by its kind alone (`source`, `message`); a name read later is not announced |
| the area above a plate (a tap dismisses) | | `close {kind}` everywhere, the message plate included (R5): `close source`, `close table`, `close file`, `close folder`, `close work`, `close upload`, `close message`; no action label of its own |
| a plate falls | | nothing announced; focus returns to the row that raised it |

a source's name is its title (the mail's subject, the event's title), a
file's its whole name, a message's its speaker and `{at}` (R6). a name is
spoken as written; only the app's own dates and separators are converted.
the dismiss area is pressable, so it needs a spoken label, and §8 has no
sort for it: `close {kind}` is a label, not a sort.

## links and hand-offs

| where | words | spoken if different |
| --- | --- | --- |
| a title that carries a link (todo, edition, file, page) | | long-click action `copy link` |
| after a copy | nothing of ours; android's own clipboard confirmation (api 33 and up) | |
| a hand-off outside fails | foot status: `could not open {where}`, the destination its `exit` names: `could not open gmail`, `could not open calendar`, `could not open drive` (or `docs`, `sheets`, `slides`), `could not open the browser`, `could not open notification settings` | |

the status sits in the foot, away from what was pressed (§3), so it names the
destination; `this` would point at nothing once the owner has moved on.

## login activity

no control: system back leaves, and the page then reads `signed out`. the
first six rows are the activity's own words today, kept.

| where | words | spoken if different |
| --- | --- | --- |
| login, preparing | `connecting to jarvis…` | |
| login, the browser in front | `waiting for your browser…` | |
| login, finishing | `finishing sign-in…` | |
| login, the account refused (`access_denied`) | `this account could not open jarvis` | |
| login, no browser | `a browser is required to sign in` | |
| login, another authorization error | `sign-in could not finish` | |
| login, access failed (Access.kt, untouched, verbatim, R11) | `access setup required`, `access discovery did not match jarvis`, `secure sign-in is unavailable`, `access discovery is invalid`, `jarvis access is unavailable`, `empty access discovery`, `access returned an invalid grant`, `access did not grant this account`, `access returned an incomplete grant`, `access endpoint did not match jarvis`, `this phone could not save access securely` | |
| login, any other failure: no network, a timeout, a refused or untrusted connection | `sign-in could not finish` | |

Access.kt keeps its words (R11) and throws each as a plain `IOException`
(Access.kt:95-296), so the activity tells them from okhttp's by text: it
shows a failure's message only when it is one of these eleven. today any
`IOException`'s message reaches the screen, and a null one reads `jarvis
access is unavailable` (AccessLoginActivity.kt:116, 129); okhttp's messages
from the discovery fetch (Access.kt:155) are capitalized and can name the
issuer's host.

## share activity

a share that succeeds lands on the conversation with the field focused and
shows nothing here. a refusal shows its words and no control: system back
returns to the sharing app.

| where | words | spoken if different |
| --- | --- | --- |
| share sheet target and text-selection item | `jarvis`, the application's label (AndroidManifest.xml:9); ShareActivity declares none (R12) | |
| share, copying | `copying the shared original` | |
| share, refused (Drafts.kt, untouched, verbatim, R11) | `settle the earlier message first.` (Drafts.kt:53), `this share is unavailable` (167), `this share is empty` (175), `could not open the draft on this phone` (185), `at most ten files. remove a file first.` (188), `message and files exceed 90 mib` (213, 236) | |
| share, failed (ShareActivity's own) | `could not save this share` (an `IOException`), `could not read this share` (a `SecurityException`) | |

Drafts.kt keeps every word it has (R11), those that name a sort or a retired
act included: `at most ten files. remove a file first.` (188, here and in the
foot) and, in the foot only, `could not save these files. check free space
and try again.` (152), `could not copy {name}. add it again.` (217), `could
not copy. re-share or remove.` (218, a shared file's slip) and `sign in to
check whether your message arrived` (329).

## changed

- `could not refresh` → `jarvis did not answer`. refresh is retired (§3) and
  test 1 forbids a node saying it; the new words say who did not answer.
- `could not read this response` → `jarvis sent an answer this phone cannot
  use`. it names the source and points at the phone, where the usual cause
  (a stale app) lives.
- ` · last checked Nov 28, 2:11 PM` → ` · checked {at}`. §3's words; 24-hour;
  a date only when it is not today; the device clock at the last success
  (R3).
- `last heard HH:mm`, `reset reported HH:mm`, `next try HH:mm` keep the clock
  and gain a date only when not today (`{at}`).
- `sign in to continue`, `sign in to open this reply`, `sign in to open your
  files.` and the `sign in` word button → one page, `signed out`, with `exit`
  spoken `sign in`. every `signIn` parameter is deleted (§6) and sign-in
  starts by itself (ruling 12).
- `sign in to finish alert setup`, `retry alert setup`, `enable alerts on
  this phone` → gone with `PhoneSetupAction` (§6): setup starts by itself, and
  without a session the page reads `signed out`.
- `retry` and `restart search` word buttons → the `again` sort, spoken `try
  again` and `start the listing over` (ruling 3, §8), and only where a retry
  can succeed (R4).
- the spinner → words (§3, §4). `opening home` and `opening dated result…` go
  with the home pane and the occurrence read (ruling 6, §6).
- `not connected` → `not heard yet`: the mirror of `last heard`, and it
  claims only what the phone knows.
- the quiet mark's sentence `jarvis is {activity} · {trigger}` → `{trigger
  spoken}, jarvis is {activity}`, or `jarvis is {activity}, unprompted`. a
  middle dot is not speech; the trigger, or its absence, says the work is not
  the owner's; and `on its own` beside `working with a worker` contradicted
  itself.
- `jarvis is thinking for you`, `jarvis is working for you` (the composed
  sentence) → `jarvis is thinking about your message`, `jarvis is working on
  your message`. the composition read as a joke.
- `jarvis will try again at HH:mm` → `jarvis is retrying, next try {at}`.
  every resting state now reads state, then detail.
- `jarvis can't reach the model · next try …`, `jarvis is out of quota ·
  reset reported …` → commas: the middle dot was spoken.
- `1 worker is running`, `{n} workers are running` → `jarvis has 1 worker
  running`, `jarvis has {n} workers running`: jarvis is the subject of every
  mark.
- `chat`, `chat · ◇ {n}`, `open chat, {n} new` → the conversation sort, spoken
  `conversation` or `conversation, {n} new` (ruling 1, ruling 3, 0125:55-63 as
  amended).
- `todos`, `artifacts`, `files`, `back`, `refresh` word buttons → the hours,
  conversation and shelf sorts; no node says back or refresh (§3, test 1).
- the wordmark and mark as buttons, and the legend revealed on focus → a
  read-only head (§1b, amending 0126:76, 99, 152, 443). owner-work words
  appear only in the tail.
- the boards' head legend `writing the summary` (hours, shelf) → no legend for
  owner work; and it is content, not one of 0126's words.
- the boards' mark label `jarvis is working` → the full sentence, `jarvis is
  {activity} for you` (0126:152).
- the boards' `jarvis has your last message` → `jarvis has received your
  message`, which already exists and matches the tail's `received`.
- the boards' owner-work head beside owed rows (main, hours, shelf) → `¶`:
  0126 ranks owed above owner work (0126:89), and the record beats a board
  (R15).
- the boards' `hours, 2 owed` → `hours`: the text gives a count only to the
  conversation sort, and the head already says `waiting on you`.
- the boards' `seen` for a dried lozenge → not the shell's; never `seen`
  (0125:41).
- `could not open this draft in a browser` (a toast, MainActivity.kt:135) and
  `browser unavailable` (toasts, MessageMarkdown.kt:82, SourcePane.kt:113; a
  status, Artifacts.kt:159) → foot status `could not open {where}`: no toast
  (§3, §4), one helper for every hand-off, and words that name what did not
  open.
- an exception's own text on the login page (AccessLoginActivity.kt:116, 129)
  → Access.kt's words, else `sign-in could not finish`.
- `MMM d, h:mm a`, `h:mm a`, `HH:mm:ss z`, `MMM d`, `MMM d, yyyy` and the
  `UTC` source times → the forms above (§3; 0127, device zone).
- `update the android app to continue` (the workspace tap) → gone with
  `WorkspaceTapActivity`; `update jarvis to continue` is the one wording (§6).
- login `back` and share `return` word buttons → none; system back (ruling 3).
- `could not save this share. try sharing it again.`, `could not read this
  share. try sharing it again.` → `could not save this share`, `could not
  read this share`. `again` is a sort's name, and system back already
  returns to the sharing app.

## open

the lead's rulings (spec §3, §11) settle the earlier list. what remains:

1. proposed to the owner, not adopted: `{at}` in the coming six days as
   `{weekday} {clock}` (`reset reported tuesday 09:00`). it reads faster than
   a date, but it amends 0126's words, which are the owner's.

## added by the tests

| where | words | spoken if different |
| --- | --- | --- |
| head, its words (tests 13, 14) | `jarvis`, then the legend, as text of the head's one heading node: merged into it, not cleared | the sentence for its state |
| index, hidden (keyboard up, a plate open; test 18) | none: no index tab is in the tree | |

test 17 (WholeTest) tells the page from the foot, and a cut a scroll can undo
from one it cannot, by this. spec §3's frame does the rest: the head stands
above the page, the foot below. ShotsTest times the main and play boards from
the moment the page's scroll range last moved.

| where | words | spoken if different |
| --- | --- | --- |
| the page, three leaves side by side | | a horizontal scroll range, swipeable or locked (foundation's `HorizontalPager` keeps it in both). of the nodes outside a plate that carry one inside no other such node, the page is the one nearest the top: nothing in the head scrolls sideways |
