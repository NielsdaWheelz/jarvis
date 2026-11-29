# good content: the shelf and its plates

the shelf is a catalogue; a plate is the object laid on the table. a row
answers one question, "is this the one?", and a plate says what the thing is,
where it lives, when it last changed and what jarvis knows of it. then it
stops. the owner decides; the page does not persuade.

0127 asks copy to say what is known and what the owner can do. the words say
what is known; a sort's spoken label says what the owner can do with it here.

| rule | good | bad |
| --- | --- | --- |
| lowercase, present tense, plain fact. no apology, exclamation or "please". | `google drive did not answer · checked 14:30` | `Oops! Couldn't load your files. Please try again.` |
| say only what is known. a state the service has not settled is said as unsettled. | `drive may have it` (an uncertain upload) | `uploaded` for the same row |
| a row is kind, the whole name, and the one fact that tells it from its neighbours: a date, or where it lives when names repeat. no mime types. no ids, unless nothing else tells two rows apart. | `pdf · scan-0412.pdf · only on jarvis` | `scan-0412… · application/pdf · 6f1c2a3b · received nov 28, 1:58 pm` |
| a work row says when it last changed and how many editions; an edition hash appears only to tell undated or same-day editions apart (0123). | `11:48 · 3 editions` | `current edition a41f09c2e7b1` on every row |
| no visible word points at a sort or a gesture: no sort's name as a label or an instruction, no `tap`, no `press`. a word that says what happened or what is known is not a name, though it shares a sort's root: §3's own `N cleared` and `could not save shown messages`. a sort's spoken label says what it does here. | `saved 14:31`; `as jarvis found it`; spoken `open in drive` | visible `find` as a placeholder, `tap exit to open` or `try again`; spoken `exit` |
| at most a dozen words, one line where it sits (0127). | `the listing is out of date` | `this search has expired because the page token is no longer valid. start it again.` |
| errors are words where they happened, with `checked` and the phone's clock at the last read that succeeded, never a server's stamp; the old content stays. `again` appears only where a retry can succeed; a definitive answer (a 400, 404, 413, 415, 424) shows its words alone. never a toast, dialog or spinner. | `jarvis did not answer · checked 14:31` under rows still shown | a toast `browser unavailable`; a cleared list; `again` beside `too large to show here`; `checked` from a listing's `observed_at` |
| first load is words, never a spinner. a drive read says it is waiting on google. | `opening this work`; `asking drive` | a circular progress indicator, or `loading…` |
| times are the shell's forms, 24-hour, spoken in full. a date in a row or caps is `{stamp}`: today `14:05`, another day `26 nov`, another year `3 jan 2025`. an instant a claim rests on (`checked`, `as of`, `until`, `saved`) is `{at}`, which never drops the clock: today `14:31`, another day `27 nov 23:58`, 180 days or more away `30 oct 2025 16:02`. a message is named by its speaker and `{at}`. every time is in the phone's zone, catalog dates too. no pattern of the shelf's own. a past date is never a bare weekday. | `26 nov`, spoken `26 november`; `checked 27 nov 23:58`; `jarvis 11:49` | `thursday`; `Nov 26, 2:05 PM`; `checked 27 nov`; a work dated in the catalog's zone |
| evidence is verbatim. a source's fields and text, and drive's names, keep their own case and spelling; only interface words are lowercase. a field the service fetched is shown even when its value is an id: the no-ids rule above is for rows, and a plate's evidence is what jarvis saw (0124:40 keeps "recurrence identity when present"). the service's own prose about evidence is put in the owner's words. | the subject exactly as the mail has it; `My Drive` as drive names its root; `recurring event · 5q8n2k7r3t1v9h4m6b0d2f8h1j` | a subject lowercased; `observations at 2026-11-28T14:04:10.553012Z` on a plate; a fetched field left out for looking opaque |
| one word, one meaning, across the app. | `cleared` (0125), `current`, `upload`, `work`, `found` (what jarvis fetched) | `seen`, `read` (of the owner or of jarvis's fetch), `artifact`, `chat`, `error`, `submission`, `recover` |

never said: `seen`; `read` (0125 bars it for the owner; it is kept off
jarvis's fetches too, which are `as of`, `found` or `fetch`); `error`,
`submission`, `recover` (0127); `artifact` (the owner's word is `work`);
`chat` (the leaf is the conversation); `loading`; `please`, `sorry`; a sort's
name standing as a label or an instruction (`exit`, `again`, `find`, `save`,
`about`, `before`, `after`, `remove`, `clear`, `send`, `add`); a bare weekday
for a past date.

a reviewer checks a string against this page in order: is it a fact; is it the
owner's next decision; is it short; does any forbidden word appear; does a
sort hide inside it, as a label or an order.
