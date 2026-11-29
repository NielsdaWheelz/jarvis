# hours copy

every string hours can show or speak. rows are `where · words · spoken if
different`; an empty spoken cell means the words are spoken as written. `·` in
visible words is spoken as a comma; months are spoken in full. headings are
announced as headings. "action:" is a row's click label, as in the
conversation's copy; a sort's spoken label says what it does here.

times and dates are the shell's table (shell/copy.md, "times and dates"), by
its names (spec §3 words): `{stamp}` for owed rows and results, `{due}` for
todo dates, `{at}` for `checked`, `next check` and `check was due`, `{day
head}` for the leaf's date. failed reads use the shell's rows (shell/copy.md, "first
load and failed reads"). hours adds no format and no failure wording of its
own; it adds only the first-load words of its own reads. examples are the
shell's output for now = saturday 28 november 2026, 14:30.

## slots

| slot | form | example |
|---|---|---|
| `{title}` | the docket's title, by the one rule stated in conversation/copy.md, docket (spec §3, foot 4): a reply's first line as plain text, a block's `{product} · {operation, _ as space}: {its needs-you words}`, `a reply` until read. on hours two lines at most, then `…`; spoken whole | `two plumbers can come before the 10th: orchard lane plumbing on wednesday 2 december …`; `gmail · unlabel message: jarvis’s label is still on the message. take it off in gmail` |
| `{label}` | a result's server label as plain text by the same rule, and a link the 120-character cut left open keeps its text and loses its marks; empty: `a reply`. the server takes the first nonblank line of the response's own text, stripped, at most 120 characters (`native_journal.py:1722-1724`): for a partial result that is its text's first line, not the rendered `partial result — …` line | `found the photo rules` |
| `{todo}` | the todo's title as written | `renew passport` |
| `{home}` | the home's slug, dashes as spaces, as the conversation's delivered edition | `the week ahead` |
| `{state}` | `doing now` · `blocked` · `next up` · `backlog` · `done` · `cancelled` | |

what a reply's first line is. every owed final is rendered by
`render_terminal` (`src/jarvis/terminal.py:263`): a `needs_input` with context
opens with its context, one without opens `i need one detail: `, and a
`partial` opens `partial result — {limitation}`. the title is that line, its
prefix kept. a block's stored text (`gmail hit a problem checking for new
mail.`, `workspace_blocks.py:424-427`) is its entry in the stream, never its
title.

## page

| where | words | spoken if different |
|---|---|---|
| top of hours | `{day head}`: `saturday 28 november` | |

the board draws it and the lead kept it (2026-11-28): the leaf is a day, and
`today` and `monday` in its rows read against it.

## owed

| where | words | spoken if different |
|---|---|---|
| heading, rubric small caps | `owed` | |
| heading, when no row is owed | absent | |
| row, a reply; follows to its message | `{title}`, then `{stamp}` at the end: `i need one detail: which seminar, the reading group or the methods seminar?` · `14:05`; from an earlier day, `27 nov` | `needs a reply, {stamp}: {title}`, the docket's form; action: `go to it` |
| row, a workspace block; follows to its message | `{title}`, then `{stamp}`: `gmail · unlabel message: jarvis’s label is still on the message. take it off in gmail` · `11:42` | `needs a reply, 11:42: gmail, unlabel message: jarvis’s label is still on the message. take it off in gmail`; action: `go to it` |
| row, its message not yet read | `a reply`, no stamp | `needs a reply`; action: `go to it` |
| row mark | rubric `¶` | not spoken |
| the title's read (`GET /api/messages/{id}`, not polled) had no answer or a 5xx. these three rows are the title read's one failure rule (conversation/copy.md, docket), on the row's second line | `a reply`, then `jarvis did not answer` and `again` | `needs a reply, jarvis did not answer`; `again`: `try again` |
| that read answered 404 | `a reply`, then `this message is no longer available` (the message plate's words); no `again`, and the row is not pressable | `needs a reply, this message is no longer available` |
| that read answered anything else, or an answer that does not parse | `a reply`, then `jarvis sent an answer this phone cannot use`; no `again` | `needs a reply, jarvis sent an answer this phone cannot use` |
| presence's `google` wait | no row of its own; the foot's consent line carries it | |
| the round's block, which the server records as the round opens (`consent_required`) | no row while the consent line shows: the line is the round (spec §3, foot 4; conversation/copy.md, docket). hours learns a block's state from the message it reads for the title; while the consent line shows, an owed row whose message is not yet read is not drawn, so the round's block never shows and then goes. with no consent line, an unread row stands as `a reply` at once. after the round, the block is a row only while it still needs you: expired, `calendar · create event: google’s question expired before you answered` | |

an unread row has no stamp: presence's `owed` names only the message
(`/m/{id}`), so its time is unknown until the read. `again` follows the
spec's rule (§3 freshness): offered only where a retry can succeed.
a 426 is the page's (`update jarvis to continue`).

## the home page

| where | words | spoken if different |
|---|---|---|
| line, after owed; its title follows to the work's plate | `home` (kind, small caps) · `{home}`: `home · the week ahead` | `home page, {home}`; action: `open the work`; long-click label `copy link` |
| the line's `exit` | (sort) | `open {home} in the browser`: `open the week ahead in the browser` |
| `exit` could not hand off | the foot's status, `could not open the browser` (shell/copy.md, links and hand-offs) | |
| first read failed | `home` · `jarvis did not answer` | |
| a re-read failed; the line stays | under it, `jarvis did not answer · checked {at}` | |
| an answer the phone cannot use | `jarvis sent an answer this phone cannot use`, then ` · checked {at}` when the line stays | |
| no home page | no line | |

`home` on a first failure names the read, as `checked` names the index's; it
does not say a home page exists. the words stand where the failure happened
(spec §3 words).

## todos

| where | words | spoken if different |
|---|---|---|
| section `due` | `due` | |
| section `next_deadline` | `next deadline` | |
| section `doing_now` | `doing now` | |
| section `blocked` | `blocked` | |
| section `next_up` | `next up` | |
| section `backlog` | `backlog` | |
| row in `due`, due today | `{todo}` · `{due}`: `today` | `{todo}, due today, collapsed` |
| row in `due`, due earlier | `{todo}` · `overdue · {due}`: `overdue · 26 nov` | `{todo}, due 26 november, overdue, collapsed` |
| row in `next deadline` | `{todo}` · `{due}`: `monday`, `tomorrow`, `8 dec` | `{todo}, due monday, collapsed` |
| row in `due` or `next deadline`, blocked or doing now | the end gains ` · blocked` or ` · doing now`: `today · blocked` | `{todo}, due today, blocked, collapsed` |
| row in a state section, dated | `{todo}` · `due {due}`: `due thursday`, `due tomorrow`, `due 8 dec`, `due 15 jan 2027` | `{todo}, due thursday, collapsed` |
| row in a state section, undated | `{todo}` | `{todo}, collapsed` |
| an exact link's row no longer active, above the sections | `{todo}` · `{state}`, or `{state} · due {due}`: `done · due 20 nov` | `{todo}, done, due 20 november, collapsed` |
| any row, folded | | action: `expand` |
| any row, unfolded | | `expanded` in place of `collapsed`; action: `collapse` |
| any row, long-press | | long-click label `copy link` |
| row mark (ring) | | not spoken |
| first read in flight | `opening todos` | |
| a successful empty snapshot | `no active todos` | |

an index failure is the colophon's. a row in a date section names its state
only when it is blocked or doing now (good.md, rule 1).

## an unfolded todo (0117)

| where | words | spoken if different |
|---|---|---|
| notes | the record's `content`, as written; nothing when empty | |
| check ahead | `next check {at}`: `next check 16:00`, `next check 29 nov 18:00` | |
| check passed (only while jarvis is paused: otherwise a due wake is taken within seconds, `work.py:448`) | `check was due {at}`: `check was due 09:00` | |
| `about` (`§`) | (sort) | `write to jarvis about {todo}`. not a toggle, and no bound state: the foot's reference row is the one statement of what is bound (spec §3, reference) |
| `about` while the draft is locked | Drafts.kt's `settle the earlier message first.`, verbatim (spec §6), in the foot | |
| result row; follows to its message | `result` (kind, small caps) · `{label}` · `{stamp}`: `result · found the photo rules · 27 nov` | `result, found the photo rules, 27 november`; action: `go to it` |
| a result's file; follows to the file's plate | `file` (kind) · `drive file`, then ` · page {n}` when the ref has a page: the conversation's delivered drive file | `file, drive file`, `file, drive file, page 4`; action: `open the file` |
| no results | nothing: no heading, no line | |
| results beyond the first fifty | no control: the next page loads when the last result comes into view, appended below | |
| that page in flight | `opening earlier results` | |
| that page had no answer or a 5xx (not polled) | `jarvis did not answer`, then `again` | `again`: `try again` |
| that page answered 404 | `this todo is no longer available`; no `again` | |
| that page answered anything else (the server's 422 for a cursor it refuses, `home_http.py:425-426`), or an answer that does not parse | `jarvis sent an answer this phone cannot use`; no `again` | |
| record, first read in flight | `opening this todo` | |
| results, first read in flight | `opening results` | |
| record or results failed, nothing shown yet | `jarvis did not answer` | |
| record or results re-read failed; content stays | `jarvis did not answer · checked {at}` | |
| an answer the phone cannot use | `jarvis sent an answer this phone cannot use`, then ` · checked {at}` when content stays | |
| the todo is gone (404) | `this todo is no longer available` | |

0117 keeps results' paging; ruling 3 leaves no word-control for it and §8
no sort, so reaching the end is the act (the lead, spec §11). older pages
are not polled.

## colophon

| where | words | spoken if different |
|---|---|---|
| after the last section | `checked {at}`, the device clock at the last index read that succeeded, never the index's `as_of` (spec §3 words): `checked 14:30` | |
| an index re-read failed; the list stays | `jarvis did not answer · checked {at}` | |
| the first index read failed | `jarvis did not answer`, in the list's place; no colophon | |
| a short or unreadable snapshot (0117) | `jarvis sent an answer this phone cannot use`, then ` · checked {at}` when the list stays | |

## alerts (the colophon's second line)

| where | words | spoken if different |
|---|---|---|
| permission denied, or notifications off for jarvis | `alerts are off for this phone` | |
| its `exit` | (sort) | `open notification settings` |
| `exit` could not hand off | the foot's status, `could not open notification settings` | |
| another installation holds the slot, folded | `alerts go to another phone` | `alerts go to another phone, collapsed`; action: `expand` |
| the same, unfolded | `moving alerts here stops them on the other phone.` then `move` · `keep` | `alerts go to another phone, expanded`; action: `collapse`; `move`: `move alerts to this phone`; `keep`: `keep alerts on the other phone` |
| after `keep` | folded again: `alerts go to another phone`. nothing is put, and the line stays while another installation holds the slot | |
| after `move`, until it settles | `moving alerts to this phone` | |
| `move` failed | `could not move alerts`, then `move` · `keep` | |
| this phone enrolled | no line | |
| not enrolled, slot empty or this installation's | no line: enrolment runs by itself, and a failure retries on the next resume | |

`move` and `keep` are pressable words: each rests on a hairline that thickens
to a stem under the finger, with no change of ink (spec §3 motion).
the words of this section stand (the lead, 2026-11-28).

## owned elsewhere, shown on hours

the head (0126), the foot, `signed out` with `exit` spoken `sign in`, and
`update jarvis to continue` are the shell's and unit a's. so are the plates an
owed row, a result, a file or the home line raises: a message plate when its
message is in no loaded page (spec §5.2), named by its speaker and `{at}`,
and every plate's dismissal, spoken `close {kind}` (shell/copy.md, plates).
hours has `again` only on its two reads that are not polled, an owed title
and a page of earlier results, and only after no answer or a 5xx.

## changed

- `todos` heading → `{day head}` (the board; kept by the lead). the leaf is a day,
  not a list.
- `checked MMM d, h:mm a z` → `checked {at}`, the device clock at the last
  read that succeeded, not the server's `as_of` (0127; shell; spec §3 words).
- `· last checked …`, `could not refresh` → `jarvis did not answer · checked
  {at}` where the read failed (spec §3 words; shell).
- `could not read this response` → `jarvis sent an answer this phone cannot
  use` (shell).
- `retry` buttons → none on a polled read; the poll retries (spec §3
  freshness). `again` on the two reads that are not polled, after no answer
  or a 5xx only (spec §3 freshness).
- spinner → `opening todos`, `opening this todo`, `opening results`,
  `opening earlier results` (first load is words).
- `▸` / `▾` → the board's ring; the state is spoken, not drawn in text.
- `due today · Nov 28`, `overdue · Nov 26`, `due · Dec 12` → `today`,
  `overdue · 26 nov`, `due 12 dec`: the shell's `{due}`, by section, since the
  heading already says due.
- the board's `due today` heading → `due`. the server's `due` section also
  holds overdue work; the board's own `monday` row there is the server's
  `next deadline`.
- the board's owed titles, `send the note to marta?` and `which flight, 07:10
  or 09:40?` → the docket's titles, a reply's first line (spec §3, foot 4). no reply
  the server renders opens with its question.
- `jarvis check scheduled for …` / `was due …` → `next check {at}` / `check
  was due {at}`, in the shell's `next try {at}` form: the clock is kept, and a
  date is added only when the check is not today. the board's `checks again`
  is true only of a repeat.
- `copy todo link`, `copy edition link` → long-press, long-click label `copy
  link` (ruling 11). no toast; android shows its own clipboard notice.
- `discuss this todo` → `about`, spoken `write to jarvis about {todo}`. the
  board's `… about this todo` names no todo when several are unfolded.
- the board's pressed `§` on the bound todo → no state (spec §3, reference).
- `linked results` heading and `open result` → a `result` kind on each row, as
  0127's apparatus prints kinds, with the docket's action `go to it`.
- `open file` → a `file` row, `drive file` with its page when it has one, the
  conversation's delivered-file words; action `open the file`.
- `earlier results` / `latest results` → the next page loads at the last
  result, appended, so there is no `latest` to return to.
- `enable alerts on this phone`, `retry alert setup`, `alert setup is
  unconfirmed.`, `sign in to finish alert setup` → gone. setup starts by itself
  (ruling 12); sign-in is the page's.
- `notifications are blocked on this phone.` + `open notification settings` →
  `alerts are off for this phone` with `exit`, spoken `open notification
  settings` (spec §3 alerts).
- `enabling here moves future alerts to this phone.` → `alerts go to another
  phone`, unfolding to `moving alerts here stops them on the other phone.`
  `move` `keep`. the line states the fact; the fold states the cost.
- the board's `alerts reach this phone` → no line (the lead, 2026-11-28).
- `opening home` → gone. the home page never opens by itself (ruling 6).
- `browser unavailable` → the foot's `could not open {where}`: `could not open
  the browser`, `could not open notification settings` (shell).
- `open this edition in browser` → `exit`, spoken `open {home} in the
  browser`: hours can hold two `exit`s at once (the home line's and the
  alerts'), so each names what it opens.

## added by the tests

rows a test needed that the copy above does not give. the builders build to
them.

| where | words | spoken if different |
|---|---|---|
| check ahead and check passed, as the tests find them (HoursTest, AcrossTest) | one node whose text is the whole line: `next check 15:30`, `check was due 09:00`. the time's fixed cells (paper's `Time`, which sets its own text) sit inside the line and do not split it: the line sets its text to the joined words | |

test 17 (WholeTest) unfolds rows by these, as the shelf's work rows and the
consent line already write them.

| where | words | spoken if different |
| --- | --- | --- |
| a todo row, and the alerts line `alerts go to another phone` | | `collapsed` and `expanded` are the row's state, not words of its label: the label begins with `{todo}` (or `alerts go to another phone`) and ends before the state, `{todo}, due today` with state `collapsed`. spoken, it reads as the rows above |
