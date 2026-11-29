# copy: the shelf and its plates

every string these surfaces show or speak. rows are `where · words · spoken
if different` (spec §8). braces are slots; a slot's form is fixed in "forms".
an empty `words` cell means the thing has no visible words (a sort, a tap
area); its spoken label is then required. a sort's visible form is its
drawing; no word names one. `·` in visible words is spoken as a comma.

the shell's copy (`content/shell/copy.md`) owns the
time forms, first load, failed and unusable reads, `checked {at}`, `again`'s
spoken labels, a plate's announcement and dismiss label, `copy link`, the
hand-off failures, `signed out` and `update jarvis to continue` (ruling R15:
the shell's vocabulary governs formats, failure rows and plate announcement).
a row that says "the shell's" quotes the shell's words exactly and adds
nothing; the rest are this unit's own, since Shelf.kt and Plates.kt are its
surfaces (spec §6). "rulings" at the end lists how the lead's rulings of
2026-11-28 land here and what is still open.

## forms

| slot | form |
| --- | --- |
| `{clock}`, `{at}`, `{stamp}`, `{full when}`, `{day head}` | the shell's named forms (R2), never rebuilt here; a range joins two of them with `–`. `{stamp}` is a date in a row or a plate's caps: works, editions, files, `changed`, `received`. `{at}` is an instant a claim rests on: `checked`, `as of`, `found at`, `until`, `saved`; and the time in a message's name, `{speaker} {at}` (R6), in the table's caps and the work plate's message line. `{full when}` is a byline or a time-valued field; `{day head}` an all-day date |
| `{speaker}` | `jarvis` or `you`, as the conversation names them |
| `{n}`, `{m}` | arabic numerals |
| `{hash}` | an edition's pin, the one rule for it in every unit: the revision's first 12 hex, or one past the longest prefix it shares with a sibling edition when that is longer (`a41f09939304`; `3e7c55a1d04b2` beside `3e7c55a1d04b8`). it is HomeApi.kt `labelAmong`'s rule (untouched, spec §6), which the conversation's delivered edition and the foot's reference row print, so a pin reads alike wherever it shows |
| `{name}` | the file's name verbatim and whole, extension included (0120:49 "full name"). it wraps; it is never ellipsized |
| `{title}`, `{change}`, `{description}` | the catalog's strings verbatim |
| `{q}` | the find words verbatim, in curly quotes: `“referee”` |
| `{kind}` | from the mime type, table below; spoken as its spoken kind. the shell's `{kind}` in `close {kind}` and a plate's announcement is another thing, the plate's kind (`source`, `file`); this file spells those out |
| `{path}` | folder names verbatim as drive gives them, outermost first, joined with ` / `: `teaching / seminar, autumn term` |

an edition's name, in every unit: `{title}` where the catalog has been read,
on the shelf and the work plate. a chat link stores no title (0123:173, "a
readable slug plus distinguishing pin"), so the conversation's delivered
edition and the foot's reference row name it `{slug, dashes as spaces} ·
edition {hash}`, and a work plate raised from such a row is announced by that
name until its read answers (the shell's rule). `GET /api/home` carries no
title either, and names the current edition, so hours' home line is the slug
alone (hours/copy.md, `{home}`).

zones: every time is in the device zone, and "today" is judged there (the
shell's forms; R2, R15). a catalog date (`last_published_at`,
`published_at`) is no exception: the catalog's served `timezone` is not
used, though 0123:93 and :154 ("an owner-local date") and Artifacts.kt:35-36
use it today.

`checked {at}` is the device clock at the last read that succeeded (R3),
never a server field: not a listing's `observed_at`, a source's
`observed_at` or presence's `as_of`.

the first row that matches wins:

| mime | `{kind}` | spoken kind |
| --- | --- | --- |
| `application/vnd.google-apps.folder` | `dir` | folder |
| `application/pdf` | `pdf` | pdf |
| `application/vnd.google-apps.document`, `application/msword`, `application/vnd.openxmlformats-officedocument.wordprocessingml.document`, `application/vnd.oasis.opendocument.text` | `doc` | document |
| `application/vnd.google-apps.spreadsheet`, `application/vnd.ms-excel`, `application/vnd.openxmlformats-officedocument.spreadsheetml.sheet`, `application/vnd.oasis.opendocument.spreadsheet`, `text/csv` | `sheet` | sheet |
| `application/vnd.google-apps.presentation`, `application/vnd.ms-powerpoint`, `application/vnd.openxmlformats-officedocument.presentationml.presentation`, `application/vnd.oasis.opendocument.presentation` | `deck` | slides |
| `image/*` | `img` | image |
| `text/*` | `txt` | text |
| anything else, or none | `file` | file |

a kind says what the thing is. it does not say whether jarvis can show it:
that is the plate's `preview` (below).

## shelf · works

| where | words | spoken if different |
| --- | --- | --- |
| section heading | `works` | `works`, a heading |
| first load | the shell's `opening works` | |
| a successful empty catalog | `nothing published yet` | |
| catalog read failed (polled), nothing shown yet | the shell's `jarvis did not answer` | |
| catalog read failed (polled), rows kept | the shell's `jarvis did not answer · checked {at}` | |
| catalog answer not usable | the shell's `jarvis sent an answer this phone cannot use`, with ` · checked {at}` when rows are kept | |
| work row, title | `{title}` | |
| work row caps, two or more editions | `{stamp} · {n} editions` | row: `{title}, {n} editions, last {stamp}`; state `collapsed` / `expanded` |
| work row caps, one edition (pressing opens its plate; a lone edition needs no disclosure, 0123:174) | `{stamp}` | row: `{title}, {stamp}` |
| work row caps, undated | `undated · {n} editions`, or `undated` for one | row: `{title}, undated, {n} editions`, or `{title}, undated` for one |
| work row, long-press | | the shell's `copy link` (the current edition's pinned address) |
| unfolded work, first line | `{description}` (absent when null) | |
| unfolded work, editions first load | the shell's `opening the editions` | |
| unfolded work, edition row | `{change}`, else `{title}` | row: `{change or title}, {stamp}` (or `, undated`), then `, edition {hash}` when shown, then `, current` on the current one |
| unfolded work, edition caps | `{stamp}`, or `undated` when `published_at` is null; then ` · edition {hash}` when the edition is undated or shares its day with a sibling; then ` · current` on the current one | |
| unfolded work, edition row, long-press | | the shell's `copy link` |
| unfolded work, editions read had no answer or a 5xx | the shell's `jarvis did not answer`, or with editions kept `jarvis did not answer · checked {at}`; then `again` | `again`: the shell's `try again` |
| unfolded work, editions answer not usable | the shell's `jarvis sent an answer this phone cannot use`, with ` · checked {at}` when editions are kept; no `again` | |
| unfolded work, 404 | `this work is no longer published` | |

an unfolded work's editions are read when it unfolds and again whenever the
polled catalog changes that work's `current` or `edition_count`; no timer of
its own. so the read is not polled, and its failure carries `again`.

## shelf · files

| where | words | spoken if different |
| --- | --- | --- |
| section heading | `files` | `files`, a heading |
| find field, placeholder | `names in drive` | field label `find a file` |
| `find` sort in the field (absent while the field is blank) | | `search file names for {q}` |
| `remove` sort in the field (present while the field holds words) | | `stop searching for {q}` while a find is shown; else `erase the search words` |
| pending upload row | `{kind}` · `{name}` · `{short status}` (origin status, below); `unnamed file` when the name is null | row: `{name}, {spoken kind}, {short status}` |
| pending uploads read failed (polled), nothing shown yet | the shell's `jarvis did not answer` | |
| pending uploads read failed (polled), rows kept | the shell's `jarvis did not answer · checked {at}` | |
| `recent` row, the first row of my drive (a content row, R14) | (no kind) · `recent` · chevron | row: `recent files` |
| `my drive` row, the first row of recent (a content row, R14) | `dir` · `my drive` · chevron | row: `my drive, folder` |
| listing row, a file | `{kind}` · `{name}` · `{stamp}` (the last change) | row: `{name}, {spoken kind}, changed {stamp}` |
| listing row, a file whose `modified` is null (0120:49 "modification date when available") | `{kind}` · `{name}` | row: `{name}, {spoken kind}` |
| listing row, a folder | `dir` · `{name}` · chevron | row: `{name}, folder` |
| listing row, long-press | | the shell's `copy link` |
| second line, when two rows share a name | `in {path}`: the parent's trail, then the parent's own name (`in teaching / seminar, autumn term`; at my drive's top level `in My Drive`, drive's name for its root) | |
| second line, a shared name whose parent drive did not name | `location unknown` | |
| second line, a shared name with no parent | `not in any folder` | |
| second line, two shared names in one folder: appended | ` · changed {full when}` when both have a `modified` and the two differ as shown; else ` · id {last 6 of the drive id}` | |
| first load of a listing or a find, and its next page at the end | the shell's `asking drive` | |
| my drive or a folder, empty | `this folder is empty` | |
| recent, empty | `no recent files in drive` | |
| find, no results | `no file names contain {q}` | |
| any listing, `coverage: partial` | `drive did not search every location` | |
| any listing, read failed, nothing shown yet | `{drive problem}`, then `again` where the drive problem table gives it | `again`: the shell's `try again` |
| any listing, read failed, rows kept | `{drive problem} · checked {at}`, then `again` where the table gives it | `again`: the shell's `try again` |
| any listing, stale cursor (always on a next page, so rows are kept) | `the listing is out of date · checked {at}`, then `again` | `again`: the shell's `start the listing over` |

the shelf's one listing (spec §3) opens on my drive, by route id
(`?folder=root`), as 0120:49 starts the files tab. its first row switches it
to recent in place; recent's first row switches back. both are content rows,
not sorts (R14). a find replaces the listing it was typed over. `remove`
empties the find field (R14), and with the words gone the listing the find
replaced returns: the find words are a local thing, which is §8's meaning of
`remove`. the next page of a listing
is asked for once, when its last row comes into view, whether by a scroll or
because the page is short; it is never asked for again without an act. a
stale cursor's `again` restarts the listing with no cursor. the find field is
one line of at most 255 characters, and `find` is absent while it is blank:
the service refuses a blank find, a longer one or one with a control
character (`home_drive.py:303-312`). a find refused anyway reads `drive
cannot search for these words`.

## drive problems

`{drive problem}`: from the response's status and `detail`. used by listings,
finds, folder plates, file plates and their previews. `again` is offered
only where a retry can succeed (R4, spec §3): no answer, a 5xx, a stale
cursor, and on drive two cases of the same kind: a changed version, which is a
file's stale cursor (`again` restarts from fresh metadata), and a rate limit,
which lifts. a definitive answer (400, 404, 413, 415, 424) shows its words
alone: no `again`, no `checked`. a 424 is mostly a grant the owner must
renew on the laptop (`home_drive.py:159-165, 212`), so `again` beside `not
connected` would promise what a retry rarely does.

| detail (status) | words | `again` |
| --- | --- | --- |
| `drive_disconnected` (424) | `google drive is not connected to jarvis` | no |
| `drive_inaccessible` (404), a file | `this file is gone from drive, or jarvis has no access to it` | no |
| `drive_inaccessible` (404), a folder or its listing | `this folder is gone from drive, or jarvis has no access to it` | no |
| `drive_invalid_input` (400), a find | `drive cannot search for these words` | no |
| `drive_invalid_input` (400), anything else | `this drive address is not valid` | no |
| `drive_rate_limited` (429) with `Retry-After: {s}` | `drive is limiting requests until {at}`: the phone's clock when the answer came, plus `{s}`, rounded up to the minute, so the time shown has not already passed | yes |
| `drive_rate_limited` (429) without it | `drive is limiting requests` | yes |
| `drive_version_changed` (409) | `the file changed while it was opening` | yes: it re-reads the item's metadata, then asks for the content at the version the metadata now names |
| `drive_cursor_stale` (409) | `the listing is out of date` | yes: the listing restarts with no cursor |
| `drive_preview_too_large` (413) | `too large to show here (over 100 mib)` | no |
| `drive_preview_unsupported` (415) | `this file has no preview here` | no |
| `drive_unavailable` (502) | the shell's drive 502 row: `google drive did not answer` | yes |
| `unavailable` (503, jarvis's own middleware), any other 5xx, or no answer | the shell's `jarvis did not answer` | yes |
| any other status, or an answer the app cannot parse | the shell's `jarvis sent an answer this phone cannot use` | no |

404 covers both a file google no longer has and one jarvis lost access to
(`home_drive.py:162-177`); the words say both, and name no sort. a 409
`drive_version_changed` cannot clear by asking for the same version again:
the service refuses any version but the item's current one
(`home_drive.py:431-432`). sign-in loss and 426 are not drive problems: every
read reports them to `ChatHistory.rejectAccess`, and the page reads the
shell's `signed out` or `update jarvis to continue`.

## origin status

one function (`originStatus`, Plates.kt, spec §6) for every upload wherever it
is shown: the shelf's pending rows, the upload plate, and the conversation's
`file` apparatus.

| state, disposition | short (rows, apparatus) | long (upload plate) |
| --- | --- | --- |
| `staged`, `filing` | `only on jarvis` | `only on jarvis; not in drive yet` |
| `created` | `in drive, unverified` | `in drive; jarvis has not verified the copy` |
| `uncertain` | `drive may have it` | `on jarvis; drive may also have a copy` |
| `filed` | `in drive` | (the plate resolves to the drive file; no words) |
| `unavailable`, `historical_deleted` | `deleted` | `this upload was deleted` |
| `unavailable`, `abandoned_uncertain` | `unavailable` | `jarvis no longer keeps this upload; drive may have a copy` |
| `unavailable`, `abandoned` | `unavailable` | `jarvis no longer keeps this upload` |
| `unavailable`, `historical_failed` or any other | `unavailable` | `this upload is unavailable` |

this unit owns the function and so its words (R15); the conversation's file
notes are this short column.

## plates

| where | words | spoken if different |
| --- | --- | --- |
| a plate rises | | the shell's pane announcement, the plate's kind: `source, {title}`, `table {n}`, `work, {title}`, `file, {name}`, `folder, {name}`, `upload, {name}` (`upload, unnamed file` when null); before its read, the shell's rule (the raising row's name, else the kind alone) |
| tap area above a plate | | the shell's `close {kind}`, the plate's kind: `close source`, `close table`, `close work`, `close file`, `close folder`, `close upload` |
| first load, a source, table, work or upload | the shell's `opening this source`, `opening this table`, `opening this work`, `opening this upload` | |
| first load, a drive file or a folder (both read `/api/drive/{subject}/{id}`, which asks google, `home_drive.py:371-381`) | the shell's `asking drive` | |
| a preview, or a folder plate's rows, loading | the shell's `asking drive` | |
| a read failed (not polled), nothing shown yet | a jarvis read (source, table, work, upload) with no answer or a 5xx: the shell's `jarvis did not answer`, then `again`. a read drive answers: `{drive problem}`, then `again` where the drive problem table gives it | `again`: the shell's `try again` |
| a read failed (not polled), old content kept | the same words with ` · checked {at}`; then `again` as above | `again`: the shell's `try again` |
| an answer not usable | the shell's `jarvis sent an answer this phone cannot use`, with ` · checked {at}` when old content is kept; no `again` | |
| title, long-press (work, file, folder, upload) | | the shell's `copy link`: the edition's pinned address, the drive item's `/files/{subject}/{id}`, the upload's `/f/{id}` (Routes.kt) |
| `about`, every plate that has it | | as each table below. not a toggle: no pressed or bound state; the foot's `§ {title}` row is the one statement of what is bound (R10) |
| a hand-off outside failed | the shell's foot status `could not open {where}`, named by the `exit` that failed: `could not open gmail`, `could not open calendar`, `could not open drive`, `could not open docs`, `could not open sheets`, `could not open slides`, `could not open the browser` | |

### source

| where | words | spoken if different |
| --- | --- | --- |
| caps, start | `source {n} · mail`, `source {n} · event`, `{n}` the slot | `source {n}, mail`, `source {n}, event` |
| caps, end | `as of {at}`, from `observed_at` | |
| title, mail | the `subject` field verbatim; `no subject` when absent | |
| title, event | the `title` field verbatim; `untitled event` when absent | |
| byline, mail | `from {sender} · {full when}`. `{sender}`: the `from` field's display name when it has the form `name <address>`, else the field. the date is the `date` field parsed as an rfc 5322 date; the field verbatim when it does not parse. without `from`: `{full when}`; without `date`: `from {sender}`; without both: no byline | |
| byline, event, timed | `{full when}–{clock}` from `start` and `end`; across days `{full when} – {full when}` | the dash is spoken `to` |
| byline, event, all day (`start`, `end` are dates; `end` is exclusive) | `{day head}` for one day; `{day head} – {day head}` for several, the last being `end` less one day | the dash is spoken `to` |
| byline, event, a time that does not parse | the `start` and `end` fields verbatim | |
| event, its zone | `time zone · {zone}`, verbatim, one row per distinct zone named in `start` and `end` (0124:40) | |
| other fields, one row each | `{label} · {value}`, the service's label and value verbatim (`to`, `cc`, `reply-to`, `file`; for events `status`, `location`, `description`, `recurrence`, `recurring event`), one line per `\n` in the value (`attendees` is one per attendee) | |
| a time-valued field (`original start`, `updated in calendar`) | `{label} · {full when}`, or `{day head}` for a date; the value verbatim when it does not parse | |
| coverage `preview` (no body fetched) | `jarvis has only the preview of this mail` | |
| each `coverage.omissions` entry | the table below | |
| passage `missing` | `exact passage unavailable` (0124:39) | |
| folded lines around the cited paragraph (passage `matched` only) | `{n} lines not quoted`, `1 line not quoted`. a line is a non-empty line of the segment text, split at `\r\n`, `\n` or `\r` | `{n} lines not quoted`; state `collapsed` / `expanded` |
| unfetched bytes between two segments of one part and digest | `jarvis did not fetch bytes {a}–{b}`: one-based and inclusive, `{a}` the earlier segment's `end` plus one, `{b}` the later one's `start` (0124:38). before a first segment that starts past 0, `jarvis did not fetch bytes 1–{start}` | `jarvis did not fetch bytes {a} to {b}` |
| a segment found at another time than the caps show | `as of {at}` above it, when the two read differently | |
| foot, mail | `as jarvis found it; gmail may have changed` | |
| foot, event | `as jarvis found it; the calendar may have changed` | |
| `exit`, mail (absent when `original_url` is null: 0124:62 "url when available") | | `open the current message in gmail` |
| `exit`, event (absent when `original_url` is null) | | `open the current event in calendar` |
| `state: unavailable`, or 404 | `source unavailable` (0124:16, :26), as the shell's 404 row has it | |

the folds quote the cited paragraph and the one after it, fold the rest, and
unfold in place. the reply's citation and the source plate share the 0124
words: the conversation's unbound citation reads `(source unavailable)`.

`coverage.omissions` is the service's prose. it is shown through this table,
never verbatim. the table covers every string `project()` can write: its own
(`citation_sources.py:133-134, 218, 286, 320-322, 335-337, 373-375`) and each
partial read's coverage reason with `_` read as a space (`:184-189`), from
gmail.read_thread (`workspace_reads.py:624`), gmail.get_message (`:672`,
`:1271`) and gmail.search (`:1072`, `:1078`, `:1090`, `:1108`, `:1125`).

| entry | words |
| --- | --- |
| `observations at {iso}, {iso}, …` (the service's utc stamps) | `found at {at}, {at}`: each stamp as `{at}`, repeats dropped. nothing when one form remains and it is the caps' own. 0124:62 keeps individual times where they differ, and this keeps them where they differ as shown |
| `no message body was read` | nothing: coverage `preview` already says `jarvis has only the preview of this mail` |
| `metadata partial` | `the mail's headers were not all fetched` |
| `some byte ranges were not read` | `parts of this text were not fetched` (a missing end is known only from this line; gaps between segments are also marked in place) |
| `decoded source text` | `shown as the mail's source text` |
| `only thread membership was observed` | `jarvis saw only that this mail is in its thread` |
| `conflicting {label}` | `the {label} differed between fetches and is left out` |
| `conflicting filenames` | `the file names differed between fetches and are left out` |
| `unsupported or malformed part`, `unsupported part` | `some parts of this mail could not be decoded` |
| `provider or result size limit`, `item exceeds result limit` | `google returned only part of the result` |
| `provider policy omissions` | `google left some search results out` |
| `repeated page token`, `continuation size limit` | `the search that found this mail did not finish` |
| `raw unavailable` | `google did not supply the original mail` |
| `omitted thread members` | `some mails in its thread were not listed` |
| `partial observation` | `jarvis saw only part of this mail` |
| `calendar returned a partial result` | `the calendar returned only part of the event` |
| anything else | `jarvis saw only part of this mail`, or `of this event` |

`item exceeds result limit` afaict never reaches a mail source: a search page
with that reason has no items, and `project()` refuses a search read without
the mail's preview (`citation_sources.py:190-199`). it stays mapped; the
fallback would be as true.

### table

| where | words | spoken if different |
| --- | --- | --- |
| caps, start | `table {n}` | `table {n}, from {speaker}, {at}` |
| caps, end | its message's name, `{speaker} {at}` (R6) | |
| no table with that ordinal and digest in the message | `this table is not in its message` | |
| message 404 | `this message is no longer available` (the message plate's words) | |

### work

| where | words | spoken if different |
| --- | --- | --- |
| caps, start | `work` | |
| caps, end | `{stamp} · current`, or `{stamp} · not current`; `undated` for `{stamp}` when null | |
| title | the edition's `{title}` | |
| first line | `{description}` (absent when null) | |
| second line | `{change}` (absent when null) | |
| other editions heading | `other editions` | `other editions`, a heading |
| other edition row | as the shelf's edition row | as the shelf's edition row |
| the delivering message, one line (pressing follows to it) | caps `message` · `{title}`, its first line as plain text, as an owed row's (R1) · caps `jarvis {at}`, the message's name (R6, R14) | `message, jarvis, {at}: {title}`; action: `go to it`, as the owed rows' |
| that line before its message is read (`GET /api/messages/{id}`, always: a plate has no history, spec §7) | caps `message` · `a reply` | `message, a reply` |
| that read failed, or answered 404 | the title read's failure rule, stated once beside the title rule (conversation/copy.md, docket): `a reply`, then the shell's words for the failure; after no answer or a 5xx the plate's `again` re-reads it; a 404 reads `this message is no longer available` and the line is not pressable | `message, a reply, {the failure's words}` |
| no delivering message (`message_id: null`) | (no line) | |
| the discussion read had no answer or a 5xx (0123:100: a failure affects this line alone) | caps `message` · the shell's `jarvis did not answer`; the plate's `again` re-reads it | |
| the discussion read answered 404 (the edition is gone from the catalog, `home_http.py:484-488`) | caps `message` · the 404's words, `this edition is no longer published`; no `again` | |
| the discussion read's answer not usable | caps `message` · the shell's `jarvis sent an answer this phone cannot use`; no `again` | |
| edition or work 404 | `this edition is no longer published` | |
| `about` | | `write to jarvis about this edition` |
| `exit` | | `open this edition in the browser` |

### drive file

| where | words | spoken if different |
| --- | --- | --- |
| caps, start | `{kind} · drive` | `{spoken kind} in drive` |
| caps, end | `changed {stamp}`; absent when `modified` is null | |
| title | `{name}` | |
| pdf page caps (two or more pages) | `page {n} of {m}` | `page {n} of {m}`; long-click label `copy link` (that page's address) |
| pdf page image | | `page {n} of {m}` |
| image | | `{name}` |
| `before` | | `show page {n−1}`; absent on page 1. on a missing page, `show page 1` (0120:55 "missing pages offer page one") |
| `after` | | `show page {n+1}`; absent on the last page and on a missing page |
| `about`, a pdf of two or more pages | | `write to jarvis about page {n}` |
| `about`, anything else | | `write to jarvis about this file` |
| `exit`, by the item's `url` | | `open in docs` (`docs.google.com/document/…`), `open in sheets` (`…/spreadsheets/…`), `open in slides` (`…/presentation/…`), else `open in drive` |
| preview loading | the shell's `asking drive` | |
| `preview: false`, mime one of `application/pdf`, `image/png`, `image/jpeg`, `image/gif`, `image/webp` | `drive does not allow downloading this file` | |
| `preview: false`, any other mime | `no preview here · it opens in drive` (`in docs`, `in sheets`, `in slides` by the `exit` rule) | |
| pdf, the system cannot render pdfs | `showing pdf pages needs an android system update` | |
| pdf with a password | `this pdf is locked with a password` | |
| a preview the phone cannot draw | `android could not draw this file` | |
| a link to a page past the end | `the file has {m} pages; there is no page {n}` (`1 page` for one) | |
| a page link to a file that is no longer a pdf | `the file is no longer a pdf` | |

the five mimes are the service's preview set (`home_drive.py:30-32`);
`preview` is true only for them and only when drive lets jarvis download
(`:408-409`). an iphone photo (`image/heic`), an svg or a tiff is an `img`
with no preview: drive refused nothing. a drive item has no `save`: `save`
keeps a copy of an upload, which only jarvis holds.

### folder

| where | words | spoken if different |
| --- | --- | --- |
| caps, ancestors | the folder's `trail`, outermost first, joined ` / `; each ancestor opens that folder's plate in its place | each ancestor: `{name}, folder` |
| caps, ancestors when `trail_partial` | `…`, then ` / ` and the trail when it is not empty | |
| caps, an empty trail, not partial | (no line) | |
| title | the folder's name verbatim (my drive's root is drive's `My Drive`) | |
| rows, empty, failures | as the shelf's listing, without its switch rows: `recent` and `my drive` belong to the shelf's one listing alone | as the shelf's listing |
| `about` | | `write to jarvis about this folder` |
| `exit` | | `open in drive` |

the trail never includes my drive (`home_drive.py:384-386`), and an empty or
outermost trail cannot tell a folder in my drive from one outside it (a
shared folder with no parent stops the same loop). so no heading says `my
drive`: it would be a guess.

### upload

| where | words | spoken if different |
| --- | --- | --- |
| caps, start | `{kind} · upload` | `{spoken kind} upload` |
| caps, end | `received {stamp}` | |
| title | `{name}`, or `unnamed file` when null | long-click label `copy link` (`/f/{id}`) |
| status line | the long origin status | |
| 404 | `jarvis has no such upload` | |
| `save` (opens the system's save picker, which may also offer cloud places), while the upload is `staged`, `filing`, `uncertain` or `created` | | `keep a copy` |
| `save` on an `unavailable` upload | (absent: its content answers 410, `home_uploads.py:167-176`, `attachments.py:270-273`) | |
| a copy saved | `saved {at}` | |
| a copy not saved (the write failed, or the content was refused) | `could not save a copy` | |
| the picker dismissed | nothing | |
| `about` | | `write to jarvis about this file` |

## changed

from the words in `src/main` and from the boards.

- `artifacts`, `no published artifacts` → `works`, `nothing published yet`. the
  owner's word is work (0123 names the work and its editions); "artifact" is
  the service's.
- `current edition {12 hex}` and `last published {MMM d, yyyy}` on every
  catalog row → `{stamp} · {n} editions`. the board's `edition a41f09` on
  every row is dropped too: 0123 shows a revision prefix only to tell undated
  or same-day editions apart.
- `{n} editions of {title}` (a word-control) → the row itself unfolds; its
  count is in the caps.
- the board's `today`, `thursday`, `wednesday` → `11:48`, `26 nov`, `25 nov`:
  the shell's `{stamp}`. a past day is never a bare weekday.
- `MMM d, yyyy` in the catalog's zone (Artifacts.kt:35-36) → `{stamp}` in the
  device zone, as every other time (R2, R15); `MMM d, h:mm a` (12-hour,
  `formattedTime`) → `{stamp}`, `{at}` or `{full when}`, by the slot.
- `observed {date} UTC`, the board's `read 14:04` and `as jarvis read it` →
  `as of {at}` and `as jarvis found it`. 0125:21 bars "read" only as a claim
  about the owner; it is kept off jarvis's fetches too, so the word has one
  meaning.
- the board's `mail may have changed` → `gmail may have changed`: the foot
  names the place `exit` opens, and the place that may have changed.
- the Plate board shows no `to` row; the plate shows `to · me@example.org`,
  as every field jarvis fetched is shown (0124:38 "show
  present from, to, cc, date, subject and reply-to"). the board-plate
  screenshot gains that line.
- `email excerpt`, `email preview`, `calendar occurrence` headings → caps
  `source · mail` / `source · event`, title from the subject; a preview says
  so in words.
- `unread bytes {a}–{b}` → `jarvis did not fetch bytes {a}–{b}`, one-based as
  0124:38 has it, without "read".
- `source unavailable` and `exact passage unavailable` stay: they are the
  owner's words in 0124. `could not check source` → the shell's `jarvis did
  not answer`, with ` · checked {at}` when content is kept.
- the coverage omissions, shown verbatim before → the omission table: the
  service's prose carried iso stamps and the word "read".
- `open current in gmail` / `open current in calendar`, `open in drive`,
  `open this edition in browser`, `retry opening…`, `copy file link`, `copy
  edition link`, `copy page link`, `download`, `attach to chat`, `attach page
  to chat`, `discuss this edition`, `open chat message`, `open current
  edition`, `back to message`, `expand table`, `more files`, `previous page`,
  `next page`, `open page 1`, `open the file`, `retry`, `restart search`,
  `search`, `sign in`, `recent`, `my drive` buttons → sorts with spoken labels
  above, a long-press `copy link`, or rows (ruling 3). `open page 1` is now
  `before` on a missing page; `recent` and `my drive` are the listing's first
  rows; the next page of a listing loads at its end.
- `search filenames`, `search results`, the board's `find` placeholder →
  field label `find a file`, placeholder `names in drive`: a bare `find`
  labels the sort's act; drive matches names only, and the placeholder says
  so.
- the board's recent listing with `my drive` last → the shelf opens on my
  drive (0120:49), with `recent` its first row; recent keeps `my drive` as
  its first row, so neither buries the other.
- the board's `scan-0412`, `passport form, filled` → full names
  (`scan-0412.pdf`, `passport form, filled.pdf`), wrapping (0120:49).
- `pending uploads` heading → none; each row's status says it (board).
- `no files found.` → `no recent files in drive`, `no file names contain
  {q}`, `this folder is empty`: say which listing is empty.
- `some locations could not be searched.` → `drive did not search every
  location`.
- `no accessible parent`, `location unavailable` → `not in any folder`,
  `location unknown`.
- `google drive isn’t connected.` → `google drive is not connected to jarvis`.
- `this file is missing or you no longer have access.` → `this file is gone
  from drive, or jarvis has no access to it`: both causes, and no sort's name.
- `google drive is limiting requests. retry in {s} seconds.` → `drive is
  limiting requests until {at}`: a countdown goes stale on a still page,
  "retry" tells the owner to press a sort, and `{at}` keeps the date when the
  limit runs past midnight.
- `the file changed while opening. try again.`, `this search expired. start
  it again.` → `the file changed while it was opening`, `the listing is out
  of date`: no instructions; the sort is there.
- `this file cannot be previewed here.` → `this file has no preview here`; a
  file that was never previewable says `no preview here · it opens in drive`.
- `couldn’t check google drive.` → `google drive did not answer` for a 502,
  and `jarvis did not answer` for jarvis's own 503 or no answer: say whose
  silence it was.
- a retry offered on every drive failure (`DriveRetry`, FilePane.kt:289-294)
  → `again` only where a retry can succeed (R4); a 400, 404, 413 or 415 is an
  answer and shows its words alone.
- `sign in to open your files.`, `sign in to continue`, `update jarvis to
  continue` in panes → removed here; the shell owns signed out and update.
- `could not refresh`, `could not read this response` → the shell's `jarvis
  did not answer`, `jarvis sent an answer this phone cannot use`.
- `couldn’t save this upload.` → `could not save a copy`; a written copy now
  says `saved {at}`, which is what happened.
- `browser unavailable` (a toast), `no browser or drive app is available.` →
  the shell's foot status `could not open {where}`. no toast.
- `password-protected pdf · share a copy to open it separately` → `this pdf
  is locked with a password`: the instruction named an act the plate offers
  as `exit`.
- `pdf preview needs an android system update`, `preview unavailable`, `page
  {n} is unavailable in this file.`, `this file is no longer a pdf.` →
  `showing pdf pages needs…`, `android could not draw this file`, `the file has
  {m} pages; there is no page {n}`, `the file is no longer a pdf`.
- `open in files` (filed), `local copy · drive may have received a file`,
  `only on jarvis · checking the drive copy`, `file unavailable`, `deleted` →
  the origin status table. `deleted` keyed on a disposition the service never
  writes; it now keys on `historical_deleted` (`db.py:961-962`), and each
  other disposition says what is known (`abandoned_uncertain`: drive may have
  a copy). "checking" claimed an activity nothing reports.
- `opening current edition` → the shell's `opening this work`. `opening home`
  goes with the home pane (shell, changed).
- the file and folder plates' spinners → the shell's `asking drive`: both
  wait on google.
- file types `google doc`, `google sheet`, `google slides`, `image`,
  `folder`, a raw mime subtype → the `{kind}` table: three to five letters
  for the column, the full word spoken.
- `{originStatus} · received {date}` on pending rows → the short status
  alone (board).
- the board's `new edition` lozenge on the shelf → not drawn: no read reports
  an edition as new to the owner, and the lozenge means a new reply (0125).
- the Plate board's `*` caps → `source {n} · mail`: a reply names its source
  by a label beside the claim (0124:28, definitions.py:356), so no `*` in the
  reply answers a `*` on the plate.
- `again` on a 424 → none: `google drive is not connected to jarvis` is the
  owner's to fix, not a retry's.
- this file's earlier `{hash}`, the shortest prefix of at least 6 hex → the
  12 hex of HomeApi.kt `labelAmong`: one edition read `edition a41f09` here
  and `edition a41f09939304` in the conversation, and only the shelf could
  change, since it alone knows every sibling and HomeApi.kt is untouched.
- the work plate's message line on a failed or 404 title read: `a reply`
  alone, or no line → the title read's one failure rule (conversation/copy.md,
  docket): the failure's words, with `again` where a retry can succeed. spec
  §3 puts a failed read's words where it happened.

## rulings

the lead's rulings (spec §3, §11), as they land here. they settle the six
questions this file put to the lead, all but the one still marked:

- **origin status** (R15: the unit that owns the surface owns its words).
  `originStatus` is in Plates.kt (spec §6), this unit's file, so the table
  under "origin status" stands for every upload wherever it is shown,
  the conversation's `file` apparatus included, whose notes are this short
  column.
- **the catalog's zone** (R2, R15: the shell's vocabulary governs formats).
  gone: every time is in the device zone. this departs from 0123:93 and :154,
  which spec §1b does not list as amended.
- **a message's time** (R6, R14). a message is named by its speaker and
  `{at}`: the work plate's line ends `jarvis {at}`, the table's caps
  `{speaker} {at}`.
- **answers** (R4). `again` only where a retry can succeed; a 400, 404,
  413, 415 or 424, and an answer the phone cannot parse, show their words
  alone. a changed version (409, a file's stale cursor) and a rate limit
  (429) keep `again`, since a retry can succeed (the lead); the shell's
  failure rows name both. a 404 from a work's discussion read shows the
  404's words and no `again`.
- **the shelf's colophon** (spec §3 gives one to hours alone; R15). none.
  each failure carries its own `checked {at}` where it happened (R3).
- **`work`** (spec §3 names the plate a work; the shell announces it `work,
  {title}`). the conversation's delivered edition is printed `work ·
  {label}` too, so the row and the plate it raises use one word (the lead's
  ruling; 0127:221 recorded `artifact`).

also applied: R1 (the work plate's message line takes the owed rows' title
rule, `a reply` until read); R3 (`checked` is the device clock); R5 (`close
{kind}` on every plate); R10 (`about` shows no bound state); R14 (the switch
rows are content rows; `remove` empties the find field). R7, R8, R9, R11,
R12 and R13 touch nothing on the shelf: it has no words in flight, no index,
no pressable words, no login, share or hours rows.

## open

- copy rows no fixture reaches: a null `modified` (google always sends
  `modifiedTime` afaict, so a fixture would invent it), `trail_partial`
  (reached only through an ancestor drive lists but then refuses, which
  afaict drive does not do), and `until {at}` (the rig cannot send
  `Retry-After`).
