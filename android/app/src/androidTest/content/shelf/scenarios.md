# scenarios: the shelf and its plates

`python3 -I -B make.py` rewrites every directory under `scenarios/`. each
holds `scenario.json` (spec §8) and its bodies. every scenario sets `now` to
`2026-11-28T14:30:00Z`, a saturday. routes not listed answer from the rig's
base. before writing a scenario, `make.py`'s `check` refuses one the service
could not send: an owed final that is not a needs_input or partial question, a delivering message not served by id, an upload in two
states across bodies that repeat, a pending row outside the pending states,
or an instant in a form its route does not write (shapes.md).

## what the rig does with them

read from `src/androidTest/java/…/rig/Fixtures.kt`; a scenario is loaded as
`shelf/<name>`.

- `on` matches the method, the path segment by segment, and the query
  exactly, e.g. `GET /api/drive/files?folder=root&cursor=eyJ…`. an exact route
  wins over the scenario's one wildcard route, `GET
  /api/artifacts/*/*/discussion`, which answers `{"message_id": null}` for
  every edition no message delivered.
- an answer may carry only `status`, `etag`, `body`, `holdMillis`. the rig
  types a body by its extension (`.json`, `.pdf`, `.png`) and mockwebserver
  sets its `Content-Length`; it can send no other header.
- `etag` is the bare tag; the rig quotes it and answers `If-None-Match` with
  304, as the service does. only presence carries one here, as in the
  service.
- `holdMillis` is written as `0` everywhere; no sequence here needs a delay.

## index

| scenario | what it shows | serves |
| --- | --- | --- |
| `plates-over-leaves` | a conversation of 54 rows, the newest 50 on the first page (a flight question with a table, a published handout, a backup failure with a wide log line, a scanned upload, a cited reply whose draft waits for the owner's approval to send: `send_requested`, as 0133 has it, and no proposal), three works, one pending upload, and a drive with folders, a 5-page pdf, an image, a doc, a sheet and a text file. every plate kind opens from the leaf it belongs to, and every listed drive item answers its metadata | test 16 |
| `shelf-rereads-while-settled` | the catalog and the pending uploads change on the third read; presence is the base's and never changes, so only a 3s poll reads them again; my drive is the base's, empty | test 12, shelf half: the polls |
| `shelf-listing-through-presence` | my drive answers a short first page with `next` and a second page, once each; `teaching` on it opens a folder plate; presence moves on every read (added by the tests) | test 12, shelf half: no listing twice |
| `drive-fails-then-answers` | my drive's first read fails, `again` succeeds; its next page meets a stale cursor, `again` starts over with a fresh cursor, and that next page answers; recent is rate limited, then answers | test 22 |
| `pdf-page-survives-recreation` | the 5-page syllabus, reachable from recent or through `teaching` and `seminar, autumn term`, for a plate page that must survive recreation | test 18, plate-page part |
| `shelf-full` | ten works in a catalog that serves `America/New_York`, which the phone ignores (one 160-character title and 240-character description, as the service cuts them; one undated; one from 2025; one with same-day editions; one published at 03:10 utc), four pending uploads in four states (one unnamed), my drive of 37 rows, and a recent listing of fifty plus ten with repeated names | test 17 |
| `plates-in-trouble` | a reply citing an event, a mail whose evidence no longer opens and a mail seen only as a preview; a catalog jarvis cannot read; an owner message with two uploads, one let go (`unavailable`, `abandoned_uncertain`) and one filed, and no pending upload; finds with partial and no results, and one refused for a pasted tab; an empty folder; a recent listing with a file shared without downloads; previews that fail as too large, unsupported, changed (then answering at the new version), disconnected, locked with a password, not downloadable and not previewable | test 17's words at every scale; owner looks |
| `board-shelf` | the Shelf board: three works, `scan-0412.pdf` pending, my drive, and recent with two files; `2 new`, one owed, quiet work. the board's second owed row, the 14:05 send, is the draft's `send_requested`: the owner answers it in the mail viewer, and an owed final must ask a question (terminal.py:204-207) | Shelf.dc.html |
| `board-plate-source` | the Plate board: the cited reply and the mail behind its citation | Plate.dc.html |

`board-shelf` opens on my drive (0120:49). the board draws recent: the test
presses the `recent` row before the screenshot that sits beside it.

## how each plate is reached in `plates-over-leaves`

| plate | from | routes it reads |
| --- | --- | --- |
| source | conversation, the citation `marta’s email · 26 nov` in the 14:05 reply | `GET /api/messages/2e2267b6-…/sources/1` |
| table | conversation, the 09:12 reply's table; `/m/c024c98a-428d-5492-9b68-737c3e6ba381/table/1/b6a76f66ebe6f321914b0bad8accfcd7dc760d7ebe755a5b326591f3013806d0` | `GET /api/messages/c024c98a-…` |
| upload | conversation, the 13:58 row's `file` apparatus; or the shelf's pending row | `GET /api/drive/origin/0a805641-…`, and `…/content` for `save` |
| work | shelf, `the seminar, autumn term` (three editions), or the 11:49 reply's delivered edition; `notes for the referee` (one) opens its plate directly | `GET /api/artifacts/seminar-autumn-term`, `…/{rev}/discussion` for each edition, then `GET /api/messages/{id}` for each message a discussion names: the 11:49 reply (`d4d7b7ef-…`), 27 nov 09:43 and 24 nov 16:22. a plate has no history (`PlateFor`, spec §7), so it reads every delivering message by id, the one on the first page too. the line reads `jarvis 11:49`, `jarvis 27 nov 09:43`, `jarvis 24 nov 16:22` |
| pdf | shelf, recent, `syllabus, autumn term.pdf` (5 pages); or my drive, `passport form, filled.pdf` (2 pages) | metadata, then `…/content?version=37` (or `9`) |
| image | shelf, recent, `seminar room plan.png` | metadata, then `…/content?version=4` |
| no preview | shelf, recent: `reading list, december` (doc), `notes from the 26th.txt` (txt), `attendance, weeks 1–8` (sheet) | metadata only (`preview: false`) |
| folder | shelf, my drive, `teaching`, then `seminar, autumn term`, then `photocopies` (three 1-page pdfs); or `referee reports` | `GET /api/drive/{subject}/{id}`, `GET /api/drive/files?folder={id}`. my drive answers both `root` and `0AH3kQ7mZpR2xUk9PVA`, as the service does |

an artifact launches no browser: the work plate reads only the routes above;
`exit` must hand off `https://<origin>/artifacts/seminar-autumn-term/a41f09…`
through the rig's intent stub. the source plate's `exit` is
`https://mail.google.com/mail/u/me%40example.org/#all/1a21897cbb8d2f04`
and a drive item's is its `url`; the rig must stub every `ACTION_VIEW` so none
leaves the machine.

## sequences

`then` is consumed in order and its last entry repeats.

| scenario | route | then | what it is for |
| --- | --- | --- | --- |
| `shelf-rereads-while-settled` | `GET /api/artifacts` | before, before, after | the third read (about 6s after settling) publishes a sixth edition of `reading list, december` at 14:30:04; it rises to the top with `14:30 · 6 editions`. reads stop while another leaf is settled, so the change waits for the shelf |
| `shelf-rereads-while-settled` | `GET /api/drive/pending` | staged, created, `[]` | `scan-0412.pdf` reads `only on jarvis`, then `in drive, unverified`, then leaves the shelf |
| `shelf-rereads-while-settled` | `GET /api/presence` | no route of its own: the base's, under its etag `idle`, so 304 after the first read | a catalog or pending read paced by presence changes reads once and never again, so test 12's cadence goes red against it: spec §11 takes "one small read every 3s while on screen, rather than re-reading only on presence change" (added by the tests) |
| `shelf-listing-through-presence` | `GET /api/drive/files?folder=root`, then `…&cursor=eyJ…` | one answer each | the first page is two folders and `next`; its end is on screen at once, so the second page may be asked for without a scroll, once. the journal must show each of the two requests at most once however long the shelf stays settled; a third, or either twice, fails test 12. recent is served once for a test that switches to it |
| `shelf-listing-through-presence` | `GET /api/drive/{subject}/10pDi…`, `GET /api/drive/files?folder=10pDi…` | one answer each | `teaching`'s plate and its one row, `seminar, autumn term`; its listing too is asked for once while the plate is up (added by the tests) |
| `shelf-listing-through-presence` | `GET /api/presence` | one worker running, then the base's idle, twelve times; the idle repeats | every presence read for about 72 s is a 200 with a new state, so a listing re-read on a presence change, not only on a timer, shows twice in the journal (test 12). the idle answer is the base's own body, `../../../rig/scenarios/base/presence.json`, under its etag `idle`, since an etag names one body: an edit to the base changes this scenario, and make.py's check never sees that body. so `as_of` steps back on each idle read, which the app reads only against `work.since` (Presence.kt:334) and the service never does (added by the tests) |
| `drive-fails-then-answers` | `GET /api/drive/files?folder=root` | 502 `drive_unavailable`; thirty rows with `next` `eyJ…QlEy…`; the same thirty with a fresh `next` `eyJ…Q203…` | the first read shows the shell's drive 502 row, `google drive did not answer`, and `again`, with no `checked`: nothing has succeeded yet. `again` shows the rows |
| `drive-fails-then-answers` | `GET /api/drive/files?folder=root&cursor=eyJ…QlEy…` | 409 `drive_cursor_stale` | reaching the end asks for the next page; it is stale, and the kept rows read `the listing is out of date · checked {at}`, the phone's clock when the first page answered (`14:30`); `again` (`start the listing over`) re-reads with no cursor, which answers the thirty rows with a fresh cursor: this one went stale when google refused its page token (`home_drive.py:160-161`), and a new list gets a new token (afaict; google's tokens are opaque) |
| `drive-fails-then-answers` | `GET /api/drive/files?folder=root&cursor=eyJ…Q203…` | the last seven rows, no `next` | the restarted listing's end asks for it at once, whatever its scroll: it answers, so the stale words do not come back. the journal reads root (502), root, cursor 1 (409), root, cursor 2 |
| `drive-fails-then-answers` | `GET /api/drive/files?recent=true` | 429 `drive_rate_limited`, then thirty files | switching to recent shows `drive is limiting requests`. the service adds `Retry-After` when google sent one, which the rig cannot send, so the `until {at}` form is unexercised |
| `plates-in-trouble` | `GET /api/drive/{subject}/1ewxwz…` (`minutes, draft.pdf`) | version 5, then version 6 with the same `modified` | the plate's first read names version 5. drive's version counts every change, even one the owner cannot see, so no later listing disagrees with the plate and no stamp lies past the phone's clock |
| `plates-in-trouble` | `GET /api/drive/{subject}/1ewxwz…/content?version=5`, `…?version=6` | 409 `drive_version_changed` always; the pdf | the plate shows `the file changed while it was opening` and `again`. `again` must re-read the metadata, then ask for version 6, which answers the pdf. asking for version 5 again gets the 409 forever, as from the service (`home_drive.py:431-432`). the journal reads metadata, content 5, metadata, content 6 |

## the content

the owner convenes a seminar, referees a paper, flies to a conference on 9
december and keeps a nightly backup. `Marta Ruiz` is the seminar office's
invented sender, as on the Plate board; every address is `example.org`. ids
are uuid5 under one namespace; drive ids are invented in google's alphabet;
gmail ids lead with their mail's time in milliseconds, shifted 20 bits, as
gmail's do.

| thing | id |
| --- | --- |
| drive subject | `109876543210987654321`, the rig base's, as hours' |
| my drive root | `0AH3kQ7mZpR2xUk9PVA` (route id `root`) |
| `teaching` folder | `10pDi37IIb00j6mL0nT9Osb-dywvFfnli` |
| `seminar, autumn term` folder | `1s5YpkiPczysqQ3S3DxSRNabOxT-Z8oZd` |
| `syllabus, autumn term.pdf` | `1bTXUEuzUWbfLfrynUuRgftlVtrTbmRU8`, version `37`, 5 pages |
| `seminar room plan.png` | `1cEbZhcH9e3nsWMXNLqK3KJDf8K-MsTmL`, version `4` |
| `passport form, filled.pdf` | `1Qv9XzItAHL9G0gDMWF5Rh8u_fypNEwFS`, version `9`, 2 pages |
| `scan-0412.pdf` upload | `0a805641-e2d5-5d7f-8fea-30cde4bce017`, staged, 1 page, `size` 841: the served bytes' length |
| 09:12 reply, owed (`i need one detail: which flight, …`), the table | `c024c98a-428d-5492-9b68-737c3e6ba381` |
| 11:49 reply, delivers edition `a41f09939304` | `d4d7b7ef-e7be-59c1-b2d5-e3b5fdc3df59` |
| 12:31 reply, new, the wide code block | `b2501b5b-8db6-5da2-8b5e-2e2ce7d75577` |
| 14:05 reply, new, the source; its draft `send_requested`, so not owed | `2e2267b6-208a-52c9-a9df-3893196afa22` |
| 27 nov 09:43 reply, delivers `c7a2e1`, second page | `f813974a-2736-5867-a1b5-f710fcad9948` |
| 24 nov 16:22 reply, delivers `5d0e3b`, second page | `e860e451-8a27-5211-91b4-5989f703d5e8` |
| the second page's query | `before=2026-11-27T10%3A02%3A41.411870%2B00%3A00~message~6cb0a1cc-f8e9-51bc-9f94-8ec7ce5846c3` |
| seminar editions | `5d0e3b…` (24 nov), `c7a2e1…` (27 nov), `a41f09…` (28 nov 11:48, current) |
| `plates-in-trouble` reply | `a3b0bf0e-85cd-50e8-9c4f-628adb9f2e33`: slot 1 event, slot 2 unavailable on open, slot 3 a preview |
| `plates-in-trouble` uploads | on the 10:05 owner message (`f8c02c0e-766d-5be7-9674-a23f48468de3`), reached by its `file` apparatus. `385710ce-c8a2-5879-a2fc-2f8131df9aa4`, `room plan, hand drawn.jpg`: `unavailable`, `abandoned_uncertain`, so `unavailable` short and no `save`. `b54e5f13-2649-567f-83c8-1791e153f169`, `household ledger, 2026.xlsx`: `filed`, so `in drive`, and its plate resolves to the drive file. the row's `files[]`, the origin reads and pending (the base's `[]`) agree, as the live join makes them |
| `plates-in-trouble` previews, all version 5, on my drive's root unless said | `conference poster, a0.pdf` 413; `staff room whiteboard.png` 415; `lecture notes, week nine.pdf` 424; `minutes, draft.pdf` 409, then version 6; `bank statement, november.pdf` (`1RsjMvuZttd_RMXwnEVm9WlpHgwpOcvwx`) answers a pdf locked with the invented password `lantern-0412`; `tenancy agreement, from the agent.pdf` (`15wq1Zgm_S_v_wsuUfRwImFf76ZLbpCMs`, in recent only, no parent) is shared with downloads off, `preview: false`; `household ledger, 2026.xlsx` and `IMG_0412.HEIC` have no preview. a 413, 415 or 424 shows its words with no `again` |

the cited mail's body has nine non-empty lines before the cited paragraph and
four after the paragraph that follows it, so a plate that quotes the cited
paragraph and the next one folds `9 lines not quoted` above and `4 lines not
quoted` below, as the board does. the passage is `room 204 is free from two
until five`, bytes 429 to 465 of a crlf text of 628 bytes.

in `shelf-full`, `minutes.pdf` appears in `staff meetings` and in `teaching /
seminar, autumn term`, and `receipt.pdf` twice in `expenses, november` (19:28
and 19:30 on 27 nov); the three parent folders' metadata is served for the
location line. the catalog names `America/New_York`, and the phone ignores it
(copy.md, zones): every date is in the device zone, utc on the rig.
`notes after the department dinner` was published at 2026-11-28T03:10Z, so
its row reads `03:10`; `27 nov` (22:10 in new york) means the catalog's zone
leaked in. the ten rows, top to bottom, with their caps:

| work | caps |
| --- | --- |
| travel for the conference, 9–11 december | `13:02 · 2 editions` |
| why the nightly backup stopped, 28 november | `12:40` |
| the seminar, autumn term | `11:48 · 3 editions` |
| notes after the department dinner | `03:10` |
| notes for the referee | `26 nov` |
| reading list, december | `21 nov · 5 editions` |
| the 160-character reading-room title | `12 nov · 2 editions` |
| household budget, 2026 | `2 nov · 4 editions` |
| outline for the conference talk | `30 oct 2025 · 2 editions` |
| notes on habit, from the old seminar | `undated`, spoken `notes on habit, from the old seminar, undated` |

test 16's clause "a published home is a line on hours" is unit B's; no shelf
scenario serves a home. the lead folds `hours`'s home-line scenario into test
16, as the plate-page part of test 18 is folded from
`pdf-page-survives-recreation`.
