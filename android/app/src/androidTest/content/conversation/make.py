"""write the conversation unit's fixture scenarios from one invented day.

shapes follow the server as recorded in shapes.md. from this directory:
python3 -I make.py, then python3 -I check.py. the files in files/ are not made here.
"""

import hashlib
import json
import shutil
import uuid
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import quote

OUT = Path(__file__).resolve().parent / "scenarios"
NOW = "2026-11-28T14:30:00Z"
NS = uuid.UUID("8f0d6c1e-5b7a-4c2e-9a41-3e6f2b9d7c10")
UTC = UTC


def uid(name):
    return str(uuid.uuid5(NS, "conversation-fixture:" + name))


def t(stamp):
    return datetime.strptime(stamp, "%Y-%m-%d %H:%M:%S.%f").replace(tzinfo=UTC)


def z(d):
    # pydantic's json encoding of an aware utc datetime (fastapi response models)
    s = d.isoformat()
    return s.replace("+00:00", "Z")


def hexid(name, n=64):
    return hashlib.sha256(name.encode()).hexdigest()[:n]


def canonical(body):
    # rfc 8785 bytes, as llm_tools.canonical_json_bytes writes them (home_http.py:244).
    # for these
    # bodies (ascii keys, no floats) that is sorted keys, no spaces, utf-8.
    return json.dumps(
        body, sort_keys=True, separators=(",", ":"), ensure_ascii=False
    ).encode()


def first_line(text):
    # a todo result's label (native_journal.py:1723-1725)
    return next((line.strip()[:120] for line in text.splitlines() if line.strip()), "")


# ---------- message rows (home_reads._MESSAGES + sources + proposals) ----------


class Row:
    def __init__(self, name, at, role, source, text, **extra):
        self.name, self.at, self.role, self.source, self.text = (
            name,
            t(at),
            role,
            source,
            text,
        )
        self.id = uid(name)
        self.extra = extra

    def json(self, block=None, fenced=False):
        e = self.extra
        if self.source == "native_final":
            sources = e.get("sources", [])
            # a replaced grant fences every source recorded under the old one
            # (citation_sources.py:602-609, home_reads.py:270-293).
            if fenced:
                sources = [dict(slot, state="unavailable") for slot in sources]
        else:
            sources = None
        drafts = e.get("drafts", [])
        present = e.get("present")
        # one draft for an owner's web request made with an editor, and neither an
        # explicit present
        # nor a send request: the server presents the draft
        # (native_journal.py:1810-1820). every owner
        # row here is web, and an editable draft was made with an editor.
        if (
            present is None
            and len(drafts) == 1
            and drafts[0]["editable"]
            and not drafts[0]["send_requested"]
        ):
            d = drafts[0]
            present = {
                "request_id": d["request_id"],
                "ref": {
                    "kind": "draft",
                    "request_id": d["request_id"],
                    "create_action_id": d["create_action_id"],
                },
            }
        return {
            "id": self.id,
            "role": self.role,
            "source": self.source,
            "at": z(self.at),
            "text": self.text,
            "workspace_block": block if block is not None else e.get("block"),
            "ref": e.get("ref"),
            "present": present,
            "sources": sources,
            "artifact_links": e.get("artifact_links", []),
            "drafts": drafts,
            "draft_revision_id": None,
            "draft_revision_error": None,
            "files": e.get("files", []),
            "proposals": e.get("proposals", []),
        }


def owner(name, at, text, **e):
    return Row(name, at, "owner", "web", text, **e)


def final(name, at, text, **e):
    return Row(name, at, "assistant", "native_final", text, **e)


def progress(name, at, text):
    return Row(name, at, "assistant", "native_progress", text)


def failure(name, at, text):
    return Row(name, at, "assistant", "native_failure", text)


def block_row(name, at, text, block):
    return Row(name, at, "assistant", "workspace_block", text, block=block)


def todo_ref(key):
    return {"kind": "todo", "id": uid("todo:" + key)}


def mail_source():
    return [{"slot": 1, "kind": "mail", "state": "available"}]


def draft(owner_row_name, key, subject, editable=True, send_requested=False):
    return {
        "request_id": uid(owner_row_name),
        "create_action_id": uid("draft:" + key),
        "subject": subject,
        "editable": editable,
        "send_requested": send_requested,
    }


def view(slug, rev_seed, prefix):
    return {
        "kind": "view",
        "slug": slug,
        "rev": prefix + hexid(rev_seed, 40 - len(prefix)),
    }


def file_item(key, name, state, media):
    return {
        "id": uid("file:" + key),
        "name": name,
        "state": state,
        "media_type": media,
        "unavailable": state == "unavailable",
        "disposition": None,
    }


# ---------- the day ----------

POOL = {}


def add(row):
    POOL[row.name] = row
    return row


# thursday 26 november (oldest; only in the long day)
add(owner("th-agenda-q", "2026-11-26 08:15:21.408117", "what\u2019s on today?"))
add(
    final(
        "th-agenda",
        "2026-11-26 08:15:40.902336",
        "- 10:00 seminar, room 112\n- 14:00 supervision with tomas\n- the journal "
        "is waiting on your referee decision",
    )
)
# the seminar stays at 10:00 in room 112 until saturday's move (sa-seminar,
# seminar-done); marta's
# 16:02 answer to this draft is the email the 14:05 reply cites.
add(
    owner(
        "th-marta-q",
        "2026-11-26 09:02:18.550912",
        "draft a reply to marta: ask which rooms are free on thursday afternoons, "
        "and about the projector",
    )
)
add(
    progress(
        "th-marta-p",
        "2026-11-26 09:02:44.117064",
        "reading marta\u2019s last two emails.",
    )
)
add(
    final(
        "th-marta",
        "2026-11-26 09:04:10.633581",
        "drafted. it asks which rooms are free on thursday afternoons and whether "
        "their projectors take hdmi. send it?",
        proposals=[
            {
                "action_id": uid("action:send-marta"),
                "status": "succeeded",
                "decision": "approve",
                "owner_message_id": uid("th-send-q"),
                "title": "send draft · Re: seminar room",
                "detail": "to · marta.ruiz@example.org\ncc · none\nbcc · none\n"
                "attachments total · 0 bytes\n"
                "gmail message id · 18d2f41c9e0a7b55",
                "status_label": "sent",
                "draft_revision_id": uid("action:send-marta"),
            }
        ],
    )
)
add(owner("th-send-q", "2026-11-26 09:40:02.218700", "send it"))
add(final("th-send", "2026-11-26 09:40:31.004952", "sent to marta."))
add(
    owner(
        "th-coffee-q",
        "2026-11-26 12:10:05.771230",
        "remind me to buy coffee beans on the way home",
    )
)
add(final("th-coffee", "2026-11-26 12:10:22.390118", "a reminder at 17:30."))
add(
    final(
        "th-coffee-wake",
        "2026-11-26 17:30:00.611904",
        "coffee beans, on your way home.",
    )
)
add(
    owner(
        "th-weather-q",
        "2026-11-26 21:05:12.846611",
        "what\u2019s the weather in lisbon on the 9th?",
    )
)
add(progress("th-weather-p", "2026-11-26 21:05:30.120480", "checking the forecast."))
add(
    failure(
        "th-weather-fail",
        "2026-11-26 21:05:58.453377",
        "i couldn't deliver the final answer. still open: “what\u2019s the weather "
        "in lisbon on the 9th?”.",
    )
)
add(owner("th-weather-again", "2026-11-26 21:07:03.009812", "try again"))
add(
    final(
        "th-weather",
        "2026-11-26 21:07:41.772650",
        "that far out it is guesswork: the outlook for wednesday 9 december is 15° "
        "and dry, with rain likely from the 10th.",
    )
)

# friday 27 november
add(
    final(
        "fr-brief",
        "2026-11-27 07:30:05.118342",
        "good morning. on today:\n\n- 10:00 call with ines about her chapter\n"
        "- marta\u2019s seminar room question is still open\n- recycling goes out "
        "tonight",
    )
)
add(
    owner(
        "fr-move-q",
        "2026-11-27 07:52:41.006215",
        "move tuesday\u2019s supervision with ines from 10:00 to 11:00",
    )
)
add(
    progress(
        "fr-move-p", "2026-11-27 07:53:02.774418", "asking google to move the event."
    )
)
# older stored blocks are projected by home_reads._dated_workspace_block.
BLOCK_OPEN = {
    "id": uid("fr-move-block"),
    "revision": 2,
    "product": "calendar",
    "operation": "update_event",
    "reason": "consent_expired",
    "recorded_state": "needs_owner",
    "state": "superseded",
    "remedy": "none",
    "retry_at": None,
    "history": "the approval request expired",
}
BLOCK_RESOLVED = dict(
    BLOCK_OPEN,
    revision=3,
    recorded_state="resolved",
    state="resolved",
    history="this operation was resolved",
)
add(
    block_row(
        "fr-move-block",
        "2026-11-27 07:53:04.918366",
        "calendar operation blocked.",
        BLOCK_OPEN,
    )
)
add(
    final(
        "fr-move",
        "2026-11-27 07:55:11.407233",
        "google\u2019s question expired before you answered, so tuesday\u2019s "
        "supervision has not moved. "
        "i can ask google again whenever you are ready.",
    )
)
add(
    owner(
        "fr-file-q",
        "2026-11-27 10:05:47.338190",
        "file this with the passport papers",
        ref=todo_ref("renew-passport"),
        files=[
            file_item(
                "passport-form", "passport-form-filled.pdf", "filed", "application/pdf"
            )
        ],
    )
)
add(
    final(
        "fr-file",
        "2026-11-27 10:06:30.912045",
        "filed in drive under passport, next to the old scan. the form still needs "
        "a photo.",
    )
)
add(
    owner(
        "fr-lunch-q",
        "2026-11-27 12:40:11.602873",
        "what\u2019s a good lunch near the department that isn\u2019t the canteen?",
    )
)
add(
    final(
        "fr-lunch",
        "2026-11-27 12:40:39.218806",
        "the noodle bar on the corner is quick and quiet before 13:00. the bakery "
        "opposite the library does soup on fridays.",
    )
)
add(
    owner(
        "fr-page-q",
        "2026-11-27 15:10:02.447391",
        "publish the seminar page with next week\u2019s reading",
    )
)
add(progress("fr-page-p", "2026-11-27 15:10:20.083554", "updating the seminar page."))
add(
    final(
        "fr-page",
        "2026-11-27 15:11:48.665019",
        "published. the seminar page now lists chapters 3 and 4 for thursday.",
        artifact_links=[view("seminar-autumn-term", "seminar", "a41f09")],
    )
)
# a mail attempt that created the todo: its result by creation
# (native_journal.py:1687-1703)
add(
    final(
        "fr-referee",
        "2026-11-27 17:55:30.390257",
        "the journal sent the referee invitation. the report is due monday 30 "
        "november; "
        "i added it to your todos as reply to the referee.",
        ref=todo_ref("reply-referee"),
    )
)
add(
    owner(
        "fr-left-q",
        "2026-11-27 18:20:44.120688",
        "what\u2019s left on the referee report?",
    )
)
add(
    final(
        "fr-left",
        "2026-11-27 18:21:30.557914",
        "nothing written yet. the manuscript and the three papers it leans on are "
        "in drive. a first pass takes about two hours.",
    )
)
add(
    owner(
        "fr-bins-q",
        "2026-11-27 21:02:00.893127",
        "remind me to put the recycling out at 21:30",
    )
)
add(final("fr-bins", "2026-11-27 21:02:15.240661", "a reminder at 21:30."))
add(final("fr-bins-wake", "2026-11-27 21:30:00.402998", "recycling goes out now."))

# saturday 28 november
add(
    final(
        "sa-brief",
        "2026-11-28 07:41:12.044508",
        "good morning. three things are open today:\n\n- the referee report is due "
        "monday\n"
        "- the passport form still needs a photo\n- marta asked whether "
        "thursday\u2019s seminar can move",
    )
)
add(
    owner(
        "sa-flight-q",
        "2026-11-28 08:02:37.915264",
        "book me on a lisbon flight for the 9th, morning if possible",
    )
)
add(
    progress(
        "sa-flight-p",
        "2026-11-28 08:03:05.228731",
        "looking at morning flights on wednesday 9 december.",
    )
)
add(
    progress(
        "sa-flight-p2",
        "2026-11-28 08:05:40.611372",
        "two direct flights fit. comparing fares.",
    )
)
add(
    owner(
        "sa-seminar-time-q",
        "2026-11-28 08:30:05.360944",
        "what time is the seminar on thursday?",
    )
)
add(
    final(
        "sa-seminar-time",
        "2026-11-28 08:30:19.874150",
        "thursday 3 december, 10:00 in room 112. marta asked on thursday whether "
        "it can move to the afternoon.",
    )
)
add(
    owner(
        "sa-sister-q",
        "2026-11-28 08:44:51.102339",
        "remind me to call my sister tomorrow at 11",
    )
)
add(final("sa-sister", "2026-11-28 08:45:03.507718", "a reminder for sunday at 11:00."))
add(
    final(
        "sa-flight",
        "2026-11-28 09:12:44.103521",
        "which flight, 07:10 or 09:40?\n\n"
        "| departs | lands | fare | the catch |\n|---|---|---|---|\n"
        "| 07:10 | 09:05 | €148 | leave home by 05:15 |\n"
        "| 09:40 | 11:35 | €188 | lands after your 11:00 call starts |\n\n"
        "both are direct and refundable for a €30 fee. i have held neither.",
    )
)
add(
    owner(
        "sa-renewal-q",
        "2026-11-28 09:30:15.448203",
        "how long does the passport renewal take at the moment?",
    )
)
add(
    final(
        "sa-renewal",
        "2026-11-28 09:30:44.031966",
        "the office quotes three weeks from the appointment, five in december. "
        "the new one will not arrive before lisbon.",
    )
)
add(
    owner(
        "sa-valid-q",
        "2026-11-28 09:33:02.770415",
        "is my current passport still valid for the trip?",
    )
)
add(
    final("sa-valid", "2026-11-28 09:33:20.296581", "yes. it expires on 14 march 2027.")
)
add(
    owner(
        "sa-shop-q",
        "2026-11-28 10:15:40.189022",
        "add milk, eggs and coffee to the shopping list",
    )
)
add(
    final(
        "sa-shop",
        "2026-11-28 10:15:52.663340",
        "added to shopping: milk, eggs, coffee.",
    )
)
add(
    owner(
        "sa-days-q",
        "2026-11-28 10:31:27.502816",
        "how many days until the referee report is due?",
    )
)
add(
    final("sa-days", "2026-11-28 10:31:35.919263", "two: it is due monday 30 november.")
)
add(
    final(
        "sa-dentist",
        "2026-11-28 10:48:12.355097",
        "the clinic confirmed the dentist on wednesday 2 december at 15:00. it is "
        "in your calendar.",
    )
)
# a citation is prose beside its claim (0124:28); MessageMarkdown.kt draws only the
# label.
# typed ref on the question: its result (native_journal.py:1681-1683)
add(
    owner(
        "sa-photo-q",
        "2026-11-28 11:19:03.551730",
        "what does the passport photo need?",
        ref=todo_ref("renew-passport"),
    )
)
add(
    final(
        "sa-photo",
        "2026-11-28 11:20:27.876119",
        "the photo must be 50 by 70 mm, taken within six months, on a plain white "
        "ground "
        "([the passport office\u2019s email · 24 nov](#source-1)).",
        sources=mail_source(),
        ref=todo_ref("renew-passport"),
    )
)
add(
    owner(
        "sa-where-q",
        "2026-11-28 11:42:30.006448",
        "where can i get a passport photo taken today?",
    )
)
add(
    final(
        "sa-where",
        "2026-11-28 11:43:05.740291",
        "the pharmacy on the high street does them until 17:00 on saturdays, €8 "
        "for four. "
        "the booth at the station is cheaper but often rejects glasses.",
    )
)
add(
    final(
        "sa-marta-back",
        "2026-11-28 12:05:00.817342",
        "marta wrote back: thursday after two works for her too. nothing for you "
        "to do.",
    )
)
add(
    final(
        "sa-plumber",
        "2026-11-28 12:20:15.019584",
        "the plumber offered two appointments.\n\ni need one detail: which visit "
        "should i book?",
    )
)
add(
    final(
        "sa-office",
        "2026-11-28 12:47:09.812605",
        "the passport office opens monday at 08:30. i set a reminder for 08:25.",
    )
)
add(owner("sa-tomas-q", "2026-11-28 12:58:33.470851", "what did tomas send yesterday?"))
add(
    progress(
        "sa-tomas-p", "2026-11-28 12:59:01.112937", "searching yesterday\u2019s mail."
    )
)
add(
    final(
        "sa-tomas",
        "2026-11-28 12:59:40.389904",
        "one email at 16:12: his chapter draft, 31 pages, with a note that section "
        "4 is still rough "
        "([tomas\u2019s email · 27 nov](#source-1)).",
        sources=mail_source(),
    )
)
# the first paper's attempt creates "summary of the three papers" (13:07:12) and reports
# it: the
# result by creation. the second question is typed with that todo's ref: the result by
# ref.
add(
    owner(
        "sa-paper1-q",
        "2026-11-28 13:05:44.215507",
        "summarise the first of the three papers in five lines",
    )
)
add(progress("sa-paper1-p", "2026-11-28 13:06:02.640118", "reading the paper."))
add(
    final(
        "sa-paper1",
        "2026-11-28 13:07:30.955420",
        "- 412 participants, one site, one delay-discounting task\n"
        "- a scarcity prime made the smaller, sooner reward more likely\n"
        "- the effect is large for the field: odds ratio 1.2\n"
        "- the priming check was added after the first 90 participants\n"
        "- no preregistration; the analysis plan is in an appendix dated after "
        "data collection",
        ref=todo_ref("three-papers"),
    )
)
add(
    owner(
        "sa-paper2-q",
        "2026-11-28 13:20:11.380762",
        "and the second?",
        ref=todo_ref("three-papers"),
    )
)
add(
    final(
        "sa-paper2",
        "2026-11-28 13:21:40.062195",
        "- 1,906 participants across four sites, preregistered\n"
        "- the same task and prime, translated and back-translated\n"
        "- the effect shrinks to a third of the original\n"
        "- it loses significance once site is in the model\n"
        "- the authors argue the 2019 prime was stronger; their materials suggest "
        "otherwise",
        ref=todo_ref("three-papers"),
    )
)
add(
    final(
        "sa-pull",
        "2026-11-28 13:31:40.455818",
        "the worker finished the literature pull: 14 papers, 3 of them cite the "
        "replication. the reading list is on the shelf.",
        artifact_links=[view("reading-list-december", "reading", "91bd3a")],
    )
)
add(
    owner(
        "sa-table-q",
        "2026-11-28 13:45:02.931446",
        "put the 14 papers in a table with year and journal",
    )
)
add(
    final(
        "sa-table",
        "2026-11-28 13:46:20.287001",
        "| # | first author | year | journal | tests the effect |\n"
        "|---|---|---|---|---|\n"
        "| 1 | vance | 2024 | journal of behavioral decision making | yes, "
        "reanalysis |\n"
        "| 2 | abara | 2025 | judgment and decision making | yes, null |\n"
        "| 3 | siddel | 2025 | psychological bulletin | yes, meta-analysis |\n"
        "| 4 | marlow | 2020 | cognition | no |\n"
        "| 5 | quint | 2021 | management science | no |\n"
        "| 6 | ferreira | 2021 | journal of economic psychology | no |\n"
        "| 7 | hollis | 2022 | psychological science | no |\n"
        "| 8 | tanaka-brill | 2022 | nature human behaviour | no |\n"
        "| 9 | okafor-lane | 2023 | cognition | no |\n"
        "| 10 | ruiz-patel | 2023 | journal of experimental psychology: general | "
        "no |\n"
        "| 11 | voss | 2024 | decision | no |\n"
        "| 12 | brandt | 2024 | psychological review | no |\n"
        "| 13 | iyer | 2025 | judgment and decision making | no |\n"
        "| 14 | kessel | 2025 | collabra: psychology | no |",
    )
)
add(
    owner(
        "sa-seminar-q",
        "2026-11-28 13:58:09.332947",
        "can you move thursday\u2019s seminar and tell marta?",
    )
)
add(
    final(
        "sa-seminar",
        "2026-11-28 14:05:11.284013",
        "thursday is free after two ([marta\u2019s email · 26 nov](#source-1)). "
        "i moved the seminar to 14:30 in room 204 and drafted a note to marta. the "
        "room is held until friday.",
        sources=mail_source(),
        drafts=[draft("sa-seminar-q", "marta-seminar", "seminar moved to 14:30")],
    )
)
# a todo wake whose input waits on owner_input: the newest final, as every owed final
# must be
# (home_reads.py:150-165, native_journal.py:2018). such a wait needs a needs_input or
# partial
# response (terminal.py:202-205), which the server renders as context, a blank line and
# "i need one detail: {question}" (terminal.py:276-279). a needs_input carries no todo
# result.
add(
    final(
        "sa-referee",
        "2026-11-28 14:11:38.660472",
        "the referee report is due monday, and nothing is written yet.\n\n"
        "i need one detail: should i draft the first section tonight, or wait for "
        "your notes?",
    )
)
# the same wake answered outright, for scenarios that owe nothing.
add(
    final(
        "sa-referee-noted",
        "2026-11-28 14:11:38.660472",
        "the referee report is due monday, and nothing is written yet.",
    )
)

# long replies, each taller than the screen (clear-and-undo)
add(
    final(
        "long-papers",
        "2026-11-28 13:40:22.718894",
        """## summary of the three papers

the referee report rests on three papers. here is what each claims and where it is thin.

### 1. the original study (2019)

- 412 participants, one site, a single delay-discounting task
- people primed with scarcity chose the smaller, sooner reward more often
- **thin spot:** the priming check was added after the first 90 participants

### 2. the replication (2023)

- 1,906 participants across four sites, preregistered
- the effect shrinks to a third of the original and loses significance once site is \
in the model
- the authors say the 2019 prime was stronger; their own materials suggest otherwise

### 3. the manuscript under review

it pools both datasets and reports a small, significant effect. the pooled model is \
the part to check:

```
glmer(choice ~ prime * delay + (1 + prime | site) + (1 | participant), family = \
binomial, data = pooled, control = glmerControl(optimizer = "bobyqa"))
```

| model | n | beta | se | p |
|---|---|---|---|---|
| 2019 alone | 412 | 0.183 | 0.041 | <.001 |
| 2023 alone | 1,906 | 0.061 | 0.029 | .036 |
| pooled, site random | 2,318 | 0.074 | 0.031 | .017 |
| pooled, site fixed | 2,318 | 0.049 | 0.033 | .14 |

the significance depends on treating site as random with only five sites. that is the \
first point i would raise.

> the authors write that the pooled estimate is "robust to specification". the last \
row says it is not.

i can draft the report\u2019s first section from this when you want it.""",
    )
)
add(
    final(
        "long-overnight",
        "2026-11-28 13:52:05.006133",
        """## what came in overnight

nine emails since 22:00. none needs an answer today.

1. **marta ruiz**: thursday after two works for her; she will book room 204 once you \
confirm ([marta\u2019s email · 28 nov](#source-1)).
2. **the journal**: a reminder that the referee report is due monday 30 november.
3. **the clinic**: the dentist on wednesday 2 december is confirmed for 15:00.
4. **tomas**: his chapter draft, 31 pages; section 4 is still rough.
5. **the passport office**: bookings open monday at 08:30; bring the form and two \
photos.
6. **the department**: the heating in the north wing is off on sunday.
7. **a bookshop**: the order from 20 november has shipped.
8. **the bank**: your card statement is ready.
9. **ines**: she would like tuesday\u2019s supervision at 11:00 instead of 10:00.

three of these changed your calendar or todos:

- the dentist is in your calendar for wednesday at 15:00
- the referee report is on monday\u2019s list
- ines\u2019s supervision still shows 10:00; moving it needs google\u2019s leave

the rest is filed.""",
        sources=mail_source(),
    )
)
add(
    final(
        "long-passport",
        "2026-11-28 14:06:31.447220",
        """## the passport renewal, step by step

the form is filled and filed. what is left:

1. **photo.** two prints, 50 by 70 mm, plain white ground, no glasses. the pharmacy \
on the high street does them until 17:00 today.
2. **appointment.** bookings open monday at 08:30 and go within the hour. a reminder \
is set for 08:25.
3. **documents.** the filled form, the old passport, and proof of address. a utility \
bill from the last three months works.
4. **fee.** €85 by card at the counter. they take no cash.
5. **wait.** three weeks at the moment, five in december. the new passport will not \
arrive before lisbon; the old one is valid until march 2027.
6. **collection.** by post with tracking, or in person with the receipt.

nothing here needs you before monday morning, except the photo if you want it done \
today.

the form is in drive as passport-form-filled.pdf, next to the old scan.""",
    )
)

# placement, arrival, send. both replies are far taller than the stream on a pixel_6 at
# font
# scale 1.0, so an opening at the boundary never reaches the bottom, and following an
# arrival to
# its top never reaches the bottom either.
add(
    final(
        "seminar-done",
        "2026-11-28 14:05:11.284013",
        """done. the seminar on thursday 3 december is now 14:30\u201316:00 in room 204.

what changed:

- **time:** 10:00 → 14:30
- **room:** 112 → 204, held until friday
- **invite:** updated for all eleven people; google sent them the change
- **marta:** a note is drafted; nothing has gone to her yet

who has the new time:

- marta, who asked for the move
- tomas, presenting chapter 3
- ines, presenting after tomas
- the other eight on the seminar list, by the invite

who has not answered:

- two of the eight have not opened the invite yet
- ines teaches until 14:00 on thursdays, so she will be a few minutes late

what i could not do:

- the projector in 204 is the old one. i asked facilities for an hdmi adapter and \
have no answer yet.
- room 204 has twenty chairs and no whiteboard. room 112 had both; the booking office \
can move a whiteboard by wednesday if you want one.

what stays the same:

- the reading for the week: chapters 3 and 4
- the sign-up sheet for january presentations, which goes round at the end
- coffee from the department kitchen, which marta has already asked for

if any of this is wrong, tell me and i will change the invite again before anyone \
plans around it.""",
        drafts=[draft("sa-seminar-q", "marta-seminar", "seminar moved to 14:30")],
    )
)
add(
    final(
        "pull-arrives",
        "2026-11-28 14:30:04.218551",
        """the worker finished the literature pull. 14 papers; 3 of them test the \
effect directly:

1. **vance and thornquist (2024)**: a reanalysis of the 2019 data. the effect appears \
only in the first session.
2. **abara et al. (2025)**: a conceptual replication with income shocks instead of \
primes. null.
3. **siddel (2025)**: a meta-analysis of 31 scarcity studies. pooled effect d = 0.08.

the other eleven cite the original study without testing it:

4. marlow (2020), cognition
5. quint (2021), management science
6. ferreira (2021), journal of economic psychology
7. hollis (2022), psychological science
8. tanaka-brill (2022), nature human behaviour
9. okafor-lane (2023), cognition
10. ruiz-patel (2023), journal of experimental psychology: general
11. voss (2024), decision
12. brandt (2024), psychological review
13. iyer (2025), judgment and decision making
14. kessel (2025), collabra: psychology

for the report, the first three matter most. vance and thornquist undercut the 2019 \
claim from inside its own data; abara finds nothing with a cleaner manipulation; \
siddel\u2019s pooled estimate is close to zero.

the full list, with abstracts, is on the shelf as the december reading list.""",
        artifact_links=[view("reading-list-december", "reading", "91bd3a")],
    )
)

add(
    owner(
        "ask-seminars-q",
        "2026-11-28 14:29:31.118204",
        "put the four tuesday seminars in december in my calendar",
    )
)
add(
    progress(
        "ask-seminars-p",
        "2026-11-28 14:29:57.731406",
        "i have the four dates from the autumn plan. adding them as one weekly event.",
    )
)
add(
    owner(
        "play-q",
        "2026-11-28 14:28:40.551093",
        "can you move thursday\u2019s seminar and tell marta?",
    )
)
add(
    final(
        "play-a",
        "2026-11-28 14:29:22.093870",
        "thursday is free after two. room 204 is held until friday, and i drafted "
        "a note to marta.",
        drafts=[draft("play-q", "marta-play", "seminar moved to 14:30")],
    )
)
add(progress("play-p", "2026-11-28 14:29:56.215873", "now moving the event itself."))
add(
    final(
        "play-done",
        "2026-11-28 14:29:56.908254",
        "moved to room 204. the note to marta is ready to read.",
    )
)
add(
    final(
        "dentist-moved",
        "2026-11-28 14:29:47.588391",
        "the dentist confirmed wednesday at 15:30.",
    )
)
add(
    final(
        "supervision-wait",
        "2026-11-27 07:56:00.413102",
        "ines can move the supervision.\n\ni need one detail: which morning should "
        "i request?",
    )
)

# the tail
add(
    owner(
        "tail-q",
        "2026-11-28 14:29:16.204417",
        "check my mail for the journal\u2019s reply and put the new deadline in my "
        "calendar",
    )
)


# ---------- page projection (home_reads.conversation) ----------


def ordered(rows):
    return sorted(rows, key=lambda r: (r.at, r.id))


def pages(rows, new=(), owed=(), blocks=None, fenced=False):
    """split like the server: newest 50 first, each page ascending; one "
    "envelope per page."""
    blocks = blocks or {}
    rows = ordered(rows)
    newest_first = rows[::-1]
    new_ids = [r.id for r in rows if r.name in set(new)]
    owed_rows = sorted(
        [r for r in rows if r.name in set(owed)],
        key=lambda r: (r.at, r.id),
        reverse=True,
    )
    out = []
    for start in range(0, len(newest_first), 50):
        chunk = newest_first[start : start + 50]
        more = start + 50 < len(newest_first)
        last = chunk[-1]
        page_ids = {r.id for r in chunk}
        out.append(
            {
                "items": [r.json(blocks.get(r.name), fenced) for r in chunk[::-1]],
                "next_before": f"{last.at.isoformat()}~message~{last.id}"
                if more
                else None,
                "new": [i for i in new_ids if i in page_ids],
                "new_total": len(new_ids),
                "owed": [r.id for r in owed_rows],
                "owed_total": len(owed_rows),
                **({"agy_queued": False} if not out else {}),
                "permission": None,
            }
        )
    if not out:
        out.append(
            {
                "items": [],
                "next_before": None,
                "new": [],
                "new_total": 0,
                "owed": [],
                "owed_total": 0,
                "agy_queued": False,
                "permission": None,
            }
        )
    return out


def chat_token(rows):
    rows = ordered(rows)
    if not rows:
        return hashlib.sha256(b"").hexdigest()
    head = rows[-1]
    return hashlib.sha256(
        f"{head.at.isoformat()}~{head.id}~{len(rows)}".encode()
    ).hexdigest()


# ---------- presence (presence.py read, home_http read_presence) ----------


def presence(
    as_of,
    rows,
    *,
    state="idle",
    until=None,
    reason=None,
    work=None,
    you=None,
    queued=(0, 0),
    workers=0,
    owed=(),
):
    owed_rows = sorted(
        [POOL[n] for n in owed], key=lambda r: (r.at, r.id), reverse=True
    )
    entries = [{"kind": "owner_input", "href": f"/m/{r.id}"} for r in owed_rows]
    body_state = {
        "state": state,
        "until": until,
        "reason": reason,
        "draining": False,
        "work": work,
        "you": you,
        "queued": {"you": queued[0], "other": queued[1]},
        "workers": workers,
        "owed": entries,
        "chat": chat_token(rows),
    }
    etag = hashlib.sha256(canonical(body_state)).hexdigest()
    return {"as_of": t(as_of).isoformat(), **body_state}, etag


def work(since, triggers, activity, mode):
    return {
        "since": t(since).isoformat(),
        "triggers": triggers,
        "activity": activity,
        "mode": mode,
    }


# ---------- other shapes ----------


def receipt(row):
    return {"id": row.id, "message": row.json()}


# a todo is written only inside an attempt, before its final (shapes.md, todos);
# creation sets
# created_at = updated_at (work.py:279). renew passport's wake moved to 16:00 in the
# 11:19 attempt.
TODOS = {
    "renew-passport": dict(
        title="renew passport",
        state="next_up",
        due_date="2026-11-28",
        wake=("2026-11-28 16:00:00.000000", None),
        content="the form is filled; the photo is missing. "
        "jarvis checks again at 16:00.",
        created="2026-11-19 18:44:10.207345",
        updated="2026-11-28 11:20:19.604338",
    ),
    "reply-referee": dict(
        title="reply to the referee",
        state="next_up",
        due_date="2026-11-30",
        wake=None,
        content="report due monday 30 november. "
        "the manuscript and the three cited papers are in drive "
        "under referee, november.",
        created="2026-11-27 17:55:29.880911",
        updated="2026-11-27 17:55:29.880911",
    ),
    "three-papers": dict(
        title="summary of the three papers",
        state="doing_now",
        due_date=None,
        wake=None,
        content="one page per paper: claim, sample, the thin spot. "
        "for the referee report.",
        created="2026-11-28 13:07:12.318406",
        updated="2026-11-28 13:07:12.318406",
    ),
}
TODO_ORDER = ["renew-passport", "reply-referee", "three-papers"]
TODO_SECTION = {
    "renew-passport": "due",
    "reply-referee": "next_deadline",
    "three-papers": "doing_now",
}
TODO_AS_OF = "2026-11-28 14:30:01.502288"


def todo_list(as_of):
    items = [
        {
            "id": uid("todo:" + k),
            "title": TODOS[k]["title"],
            "state": TODOS[k]["state"],
            "due_date": TODOS[k]["due_date"],
            "section": TODO_SECTION[k],
        }
        for k in TODO_ORDER
    ]
    return {
        "as_of": z(t(as_of)),
        "timezone": "UTC",
        "today": "2026-11-28",
        "offset": 0,
        "total": len(items),
        "backlog_remaining": 0,
        "items": items,
    }


def todo_record(key, as_of):
    d = TODOS[key]
    wake = d["wake"]
    return {
        "record": {
            "id": uid("todo:" + key),
            "title": d["title"],
            "state": d["state"],
            "due_date": d["due_date"],
            "wake_id": uid("wake:" + key) if wake else None,
            "wake_at": z(t(wake[0])) if wake else None,
            "repeat": None,
            "wake_until": None,
            "updated_at": z(t(d["updated"])),
            "content": d["content"],
            "created_at": z(t(d["created"])),
        },
        "as_of": z(t(as_of)),
        "timezone": "UTC",
    }


def todo_results(key, world):
    # the world's finals that carry the todo, newest first (home_reads.py:355-388)
    finals = [
        r
        for r in world
        if r.source == "native_final" and r.extra.get("ref") == todo_ref(key)
    ]
    return {
        "items": [
            {
                "message_id": r.id,
                "at": z(r.at),
                "label": first_line(r.text),
                "file_ref": None,
            }
            for r in sorted(finals, key=lambda r: (r.at, r.id), reverse=True)
        ],
        "next_before": None,
    }


def todo_routes(world):
    # every world holds the three todos, so hours and the apparatus name them as the
    # stream does
    routes = [("GET /api/todos?all=true", [ok("todos.json")])]
    files = {"todos.json": todo_list(TODO_AS_OF)}
    for k in TODO_ORDER:
        routes.append((f"GET /api/todos/{uid('todo:' + k)}", [ok(f"todo-{k}.json")]))
        routes.append(
            (
                f"GET /api/todos/{uid('todo:' + k)}/results",
                [ok(f"todo-{k}-results.json")],
            )
        )
        files[f"todo-{k}.json"] = todo_record(k, TODO_AS_OF)
        files[f"todo-{k}-results.json"] = todo_results(k, world)
    return routes, files


def mail_detail(name, observed, fields, body, passage):
    """citation_sources.project for one complete readable body part, passage matched."""
    data = body.encode()
    start = 0
    part = "mime1.0." + hexid(
        "mime-part:" + name
    )  # workspace_mime.py: a lone text/plain is path 0
    digest = hexid("digest:" + name)
    at = t(observed).isoformat(timespec="microseconds").replace("+00:00", "Z")
    begin = data.index(passage.encode())
    return {
        "state": "available",
        "kind": "mail",
        "observed_at": at,
        "coverage": {"kind": "excerpt", "omissions": [], "passage": "matched"},
        "fields": [{"label": k, "value": v} for k, v in fields],
        "segments": [
            {
                "part": part,
                "digest": digest,
                "observed_at": at,
                "start": start,
                "end": start + len(data),
                "text": body,
            }
        ],
        "focus": {
            "part": part,
            "digest": digest,
            "start": begin,
            "end": begin + len(passage.encode()),
        },
        "original_url": None,
    }


PASSPORT_SOURCE = mail_detail(
    "passport-office",
    "2026-11-28 11:19:51.330412",
    [
        ("from", "Passport Office <appointments@passport-office.example>"),
        ("to", "me@example.org"),
        ("date", "Tue, 24 Nov 2026 09:14:02 +0000"),
        ("subject", "Your renewal: what to bring"),
    ],
    "Thank you for starting your renewal.\n\n"
    "Please bring two identical photos. Each photo must be 50 by 70 mm, taken "
    "within the last six months, "
    "on a plain white background. Glasses are not accepted.\n\n"
    "Appointments open on Monday at 08:30.",
    "Each photo must be 50 by 70 mm, taken within the last six months, on a plain "
    "white background.",
)


# ---------- scenario writing ----------


def ok(body, **extra):
    entry = {"status": 200, "body": body}
    entry.update(extra)
    return entry


def presence_entry(body, etag):
    return {"status": 200, "etag": etag, "body": body}


SCENARIOS = []
if OUT.exists():
    shutil.rmtree(OUT)


def scenario(name, world, routes, files, typed=None):
    SCENARIOS.append(name)
    troutes, tfiles = todo_routes(world)
    routes = [*routes, *troutes]
    files = {**files, **tfiles}
    d = OUT / name
    d.mkdir(parents=True)
    doc = {"now": NOW, "routes": [{"on": on, "then": then} for on, then in routes]}
    (d / "scenario.json").write_text(
        json.dumps(doc, indent=2, ensure_ascii=False) + "\n"
    )
    for fname, body in files.items():
        (d / fname).write_text(json.dumps(body, indent=2, ensure_ascii=False) + "\n")
    if typed is not None:
        (d / "typed.txt").write_text(typed)
    referenced = {e["body"] for _, then in routes for e in then if "body" in e}
    assert referenced == set(files), (name, referenced ^ set(files))


def rows(*names):
    return [POOL[n] for n in names]


SATURDAY = [
    "sa-brief",
    "sa-flight-q",
    "sa-flight-p",
    "sa-flight-p2",
    "sa-flight",
    "sa-photo-q",
    "sa-photo",
    "sa-seminar-q",
    "sa-seminar",
    "sa-referee",
]
FRIDAY_BLOCK = [
    "fr-move-q",
    "fr-move-p",
    "fr-move-block",
    "fr-move",
    "supervision-wait",
]
OWED_DAY = ["sa-referee", "supervision-wait"]
SHOWN = ("POST /api/shown", [{"status": 204}])


def message_routes(names, blocks=None):
    """GET /api/messages/{id} answers the row itself (home_http.py:340-345): what hours
    reads
    for an owed title it has not loaded, and a link followed before the first page
    lands."""
    blocks = blocks or {}
    routes = [
        (f"GET /api/messages/{POOL[n].id}", [ok(f"message-{n}.json")]) for n in names
    ]
    files = {f"message-{n}.json": POOL[n].json(blocks.get(n)) for n in names}
    return routes, files


def idle_presence(rs, as_of="2026-11-28 14:30:00.208113", owed=()):
    body, etag = presence(as_of, rs, owed=owed)
    return body, etag


# board: main
rs = rows(*FRIDAY_BLOCK, *SATURDAY)
p = pages(rs, new=["sa-seminar", "sa-referee"], owed=OWED_DAY)
pb, pe = idle_presence(rs, owed=OWED_DAY)
mroutes, mfiles = message_routes(OWED_DAY)
scenario(
    "board-main",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
        (f"GET /api/messages/{POOL['sa-seminar'].id}/sources/1", [ok("source-1.json")]),
        *mroutes,
    ],
    {
        "messages.json": p[0],
        "presence.json": pb,
        **mfiles,
        "source-1.json": mail_detail(
            "marta-room",
            "2026-11-28 14:04:38.912006",
            [
                ("from", "Marta Ruiz <marta.ruiz@example.org>"),
                ("to", "me@example.org"),
                ("date", "Thu, 26 Nov 2026 16:02:11 +0000"),
                ("subject", "Re: seminar room"),
            ],
            "Thursday afternoon works for everyone I asked. Room 204 is free from "
            "two until five, "
            "and I can hold it until Friday if you confirm by then.\n\n"
            "The projector in 204 is the old one; bring the adapter.",
            "Room 204 is free from two until five",
        ),
    },
)

# board: writing
rs = rows("sa-brief", "sa-photo-q", "sa-photo")
p = pages(rs, new=["sa-photo"])
pb, pe = idle_presence(rs)
scenario(
    "board-writing",
    rs,
    [
        SHOWN,
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
        (f"GET /api/messages/{POOL['sa-photo'].id}/sources/1", [ok("source-1.json")]),
    ],
    {"messages.json": p[0], "presence.json": pb, "source-1.json": PASSPORT_SOURCE},
    typed="here it is. file it with the form and book the earliest slot",
)

# board: night captures a paused conversation with resume at the field.
rs = rows("sa-photo-q", "sa-photo", "ask-seminars-q", "ask-seminars-p")
pb, pe = presence("2026-11-28 14:30:00.208113", rs, state="paused")
scenario(
    "board-night",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
    ],
    {"messages.json": pages(rs)[0], "presence.json": pb},
)

# board: play, the event moved and the note to marta ready on the draft handle.
rs = rows(
    "sa-brief", "sa-photo-q", "sa-photo", "play-q", "play-a", "play-p", "play-done"
)
pb, pe = idle_presence(rs)
scenario(
    "board-play",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
    ],
    {"messages.json": pages(rs, new=["play-a", "play-done"])[0], "presence.json": pb},
)

# test 4: a notice tap on the newest of four new replies
burst = [
    "sa-brief",
    "sa-photo-q",
    "sa-photo",
    "sa-marta-back",
    "sa-office",
    "sa-pull",
    "sa-dentist-moved",
]
add(
    final(
        "sa-dentist-moved",
        "2026-11-28 14:12:26.907731",
        "the clinic moved wednesday\u2019s dentist appointment to 15:30. your "
        "calendar already shows the new time.",
    )
)
# a server state and the states a test turns it to share one presence body while
# presence is
# unchanged: the rig allows one body per etag on a route across a test (Fixtures.kt
# `representations`).
rs = rows(*burst)
pb, pe = idle_presence(rs)
mroutes, mfiles = message_routes(["sa-dentist-moved"])
for name, new in (
    (
        "notice-opens-newest",
        ["sa-marta-back", "sa-office", "sa-pull", "sa-dentist-moved"],
    ),
    ("notice-opens-newest-followed", ["sa-marta-back", "sa-office", "sa-pull"]),
    ("notice-opens-newest-shown", []),
):
    scenario(
        name,
        rs,
        [
            ("GET /api/messages", [ok("messages.json")]),
            ("GET /api/presence", [presence_entry("presence.json", pe)]),
            SHOWN,
            *mroutes,
        ],
        {"messages.json": pages(rs, new=new)[0], "presence.json": pb, **mfiles},
    )

# test 4, the scroll: the same tap on the newest of three new replies, each taller than
# the stream
# (clear-and-undo's world), so neither the boundary's placement nor the bottom shows its
# first line.
# no turn: a reply taller than the stream is not reported until its end has been on
# screen.
rs = rows(
    "fr-file-q",
    "fr-file",
    "sa-brief",
    "sa-photo-q",
    "sa-photo",
    "long-papers",
    "long-overnight",
    "long-passport",
)
pb, pe = idle_presence(rs)
mroutes, mfiles = message_routes(["long-passport"])
scenario(
    "notice-opens-tall-newest",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
        SHOWN,
        *mroutes,
    ],
    {
        "messages.json": pages(
            rs, new=["long-papers", "long-overnight", "long-passport"]
        )[0],
        "presence.json": pb,
        **mfiles,
    },
)

# test 5: nothing posts as shown off the page
rs = rows("fr-file-q", "fr-file", "sa-brief", "sa-photo-q", "sa-photo")
pb, pe = idle_presence(rs)
mroutes, mfiles = message_routes(["sa-photo"])
for name, new in (
    ("sampling-waits-for-the-page", ["sa-photo"]),
    ("sampling-waits-for-the-page-shown", []),
):
    scenario(
        name,
        rs,
        [
            ("GET /api/messages", [ok("messages.json")]),
            ("GET /api/presence", [presence_entry("presence.json", pe)]),
            (
                f"GET /api/messages/{POOL['sa-photo'].id}/sources/1",
                [ok("source-1.json")],
            ),
            SHOWN,
            *mroutes,
        ],
        {
            "messages.json": pages(rs, new=new)[0],
            "presence.json": pb,
            "source-1.json": PASSPORT_SOURCE,
            **mfiles,
        },
    )

# test 6: the first reply lands just before launch and its notice soon after, on the
# conversation;
# the second lands while the owner is on hours, so it is still new when its notice
# comes.
add(
    final(
        "notice-r1",
        "2026-11-28 14:29:57.884106",
        "the worker finished the literature pull: 14 papers, 3 of them test the "
        "effect directly. "
        "the reading list is on the shelf.",
        artifact_links=[view("reading-list-december", "reading", "91bd3a")],
    )
)
add(
    final(
        "notice-r2",
        "2026-11-28 14:30:12.630951",
        "the clinic moved wednesday\u2019s dentist appointment to 15:30. your "
        "calendar already shows the new time.",
    )
)
held = rows("sa-brief", "sa-photo-q", "sa-photo", "notice-r1")
landed = held + rows("notice-r2")
ph, eh = idle_presence(held)
pl, el = presence("2026-11-28 14:30:13.104772", landed)
for name, rs, new, body, etag in (
    ("notice-held-while-reading", held, ["notice-r1"], ph, eh),
    ("notice-held-while-reading-shown", held, [], ph, eh),
    ("notice-held-while-reading-landed", landed, ["notice-r2"], pl, el),
):
    scenario(
        name,
        rs,
        [
            ("GET /api/messages", [ok("messages.json")]),
            ("GET /api/presence", [presence_entry("presence.json", etag)]),
            SHOWN,
        ],
        {"messages.json": pages(rs, new=new)[0], "presence.json": body},
    )

# test 7: the crossing. the server turns to the owner's row as the held 201 is sent.
base7 = rows(
    "fr-file-q", "fr-file", "sa-brief", "sa-photo-q", "sa-photo", "sa-referee-noted"
)
sent7 = owner(
    "cross-sent",
    "2026-11-28 14:30:08.512334",
    "what time does the passport office open on monday?",
)
after7 = [*base7, sent7]
pa, ea = idle_presence(base7)
pq, eq = presence(
    "2026-11-28 14:30:09.771205",
    after7,
    state="queued",
    you={"state": "queued", "ahead": 0},
    queued=(1, 0),
)
scenario(
    "send-crosses-at-receipt",
    base7,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", ea)]),
        (
            "PUT /api/messages/*",
            [{"status": 201, "holdMillis": 2000, "body": "receipt.json"}],
        ),
    ],
    {
        "messages.json": pages(base7)[0],
        "presence.json": pa,
        "receipt.json": receipt(sent7),
    },
    typed=sent7.text,
)
scenario(
    "send-crosses-at-receipt-sent",
    after7,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", eq)]),
    ],
    {"messages.json": pages(after7)[0], "presence.json": pq},
)

# test 8: held, checked, discarded
rs = rows(
    "fr-file-q", "fr-file", "sa-brief", "sa-photo-q", "sa-photo", "sa-referee-noted"
)
pb, pe = idle_presence(rs)
scenario(
    "held-send-and-discard",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
        # held past okhttp's 45 s read timeout (HomeApi.kt:166): the client sees a true
        # io failure.
        # the answer it never reads is the service's own refusal, so nothing was
        # committed.
        (
            "PUT /api/messages/*",
            [{"status": 503, "holdMillis": 50000, "body": "offline.json"}],
        ),
        (
            "GET /api/submissions/*",
            [
                {"status": 503, "holdMillis": 1500, "body": "unavailable.json"},
                {"status": 404, "body": "not-found.json"},
            ],
        ),
    ],
    {
        "messages.json": pages(rs)[0],
        "presence.json": pb,
        "unavailable.json": {"detail": "unavailable"},
        "not-found.json": {"detail": "Not Found"},
        "offline.json": {"detail": "jarvis is offline"},
    },
    typed="ask marta whether room 204 has a working projector",
)

# test 9: about binds a todo; the docket and leafing leave it
rs = rows(*FRIDAY_BLOCK, *SATURDAY)
pb, pe = idle_presence(rs, owed=OWED_DAY)
mroutes, mfiles = message_routes(OWED_DAY)
scenario(
    "about-binds-a-todo",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
        *mroutes,
    ],
    {"messages.json": pages(rs, owed=OWED_DAY)[0], "presence.json": pb, **mfiles},
    typed="draft the first section of the report from the summary",
)

# test 10: the docket. the owed final is on screen at the bottom; two earlier unanswered
# questions are above it.
docket = [
    *FRIDAY_BLOCK,
    "sa-brief",
    "sa-flight-q",
    "sa-flight-p",
    "sa-flight-p2",
    "sa-flight",
    "sa-photo-q",
    "sa-photo",
    "sa-marta-back",
    "sa-plumber",
    "sa-office",
    "sa-tomas-q",
    "sa-tomas-p",
    "sa-tomas",
    "sa-paper1-q",
    "sa-paper1-p",
    "sa-paper1",
    "sa-seminar-q",
    "sa-seminar",
    "sa-referee",
]
owed10 = ["sa-referee", "sa-plumber", "supervision-wait"]
rs = rows(*docket)
pb, pe = idle_presence(rs, owed=owed10)
mroutes, mfiles = message_routes(owed10)
scenario(
    "docket-cycles-owed",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
        (f"GET /api/messages/{POOL['sa-tomas'].id}/sources/1", [ok("source-1.json")]),
        (f"GET /api/messages/{POOL['sa-seminar'].id}/sources/1", [ok("source-2.json")]),
        *mroutes,
    ],
    {
        "messages.json": pages(rs, owed=owed10)[0],
        "presence.json": pb,
        **mfiles,
        "source-1.json": mail_detail(
            "tomas-chapter",
            "2026-11-28 12:59:22.506118",
            [
                ("from", "Tomas Lind <tomas.lind@example.org>"),
                ("to", "me@example.org"),
                ("date", "Fri, 27 Nov 2026 16:12:40 +0000"),
                ("subject", "chapter 3 draft"),
            ],
            "Here is the full draft of chapter 3, 31 pages. Section 4 is still "
            "rough; I would rather you skip it "
            "for now and look at the method.\n\nTomas",
            "Section 4 is still rough",
        ),
        "source-2.json": mail_detail(
            "marta-room-2",
            "2026-11-28 14:04:38.912006",
            [
                ("from", "Marta Ruiz <marta.ruiz@example.org>"),
                ("to", "me@example.org"),
                ("date", "Thu, 26 Nov 2026 16:02:11 +0000"),
                ("subject", "Re: seminar room"),
            ],
            "Thursday afternoon works for everyone I asked. Room 204 is free from "
            "two until five, "
            "and I can hold it until Friday if you confirm by then.",
            "Room 204 is free from two until five",
        ),
    },
)

# test 12 (presence half): a 200 re-reads every retained page; an older row changed
LONG_DAY = [
    n
    for n in POOL
    if n.startswith(("th-", "fr-", "sa-"))
    and n not in ("sa-plumber", "sa-dentist-moved", "sa-referee-noted")
]
rs = rows(*LONG_DAY)
assert len(rs) > 50
owed_before = ["sa-referee"]
owed_after = ["sa-referee"]
new12 = ["fr-move", "sa-seminar", "sa-referee"]
before = pages(rs, new=new12, owed=owed_before)
# the replaced grant also fences the head page's three sources
# (citation_sources.py:602-609)
after = pages(
    rs,
    new=new12,
    owed=owed_after,
    blocks={"fr-move-block": BLOCK_RESOLVED},
    fenced=True,
)
assert len(before) == 2
older_ids = {i["id"] for i in before[1]["items"]}
assert POOL["fr-move-block"].id in older_ids and POOL["fr-move"].id in older_ids
pa, ea = presence("2026-11-28 14:30:00.208113", rs, owed=owed_before)
pb_, eb = presence("2026-11-28 14:30:09.640512", rs, owed=owed_after, workers=1)
assert pa["chat"] == pb_["chat"]
older = f"GET /api/messages?before={quote(before[0]['next_before'], safe="_-!.~'()*")}"
assert after[0]["next_before"] == before[0]["next_before"]
for name, state, owed, body, etag in (
    ("presence-rereads-older-page", before, owed_before, pa, ea),
    ("presence-rereads-older-page-superseded", after, owed_after, pb_, eb),
):
    head = {i["id"] for i in state[0]["items"]}
    mroutes, mfiles = message_routes([n for n in owed if POOL[n].id not in head])
    scenario(
        name,
        rs,
        [
            ("GET /api/messages", [ok("messages.json")]),
            (older, [ok("messages-older.json")]),
            ("GET /api/presence", [presence_entry("presence.json", etag)]),
            *mroutes,
        ],
        {
            "messages.json": state[0],
            "messages-older.json": state[1],
            "presence.json": body,
            **mfiles,
        },
    )

# test 14 (tail half): owner-work words, only in the tail
rs = rows("sa-brief", "sa-photo-q", "sa-photo", "sa-referee-noted", "tail-q")
# read 1 (14:30:00.208) is queued with no attempt armed, so the attempt arms after it
# (presence.py:111-119, 218-219, 250). the elapsed time stays under 20 s, so the slot
# stays blank.
since = "2026-11-28 14:30:01.902417"
pr, er = presence(
    "2026-11-28 14:30:00.208113",
    rs,
    state="queued",
    you={"state": "queued", "ahead": 0},
    queued=(1, 0),
)
pm, em = presence(
    "2026-11-28 14:30:03.311742",
    rs,
    state="working",
    work=work(since, ["you"], "gmail", "read"),
    you={"state": "working", "ahead": 0},
)
pc, ec = presence(
    "2026-11-28 14:30:09.425018",
    rs,
    state="working",
    work=work(since, ["you"], "calendar", "write"),
    you={"state": "working", "ahead": 0},
)
scenario(
    "tail-says-owner-work",
    rs,
    [
        ("GET /api/messages", [ok("messages.json")]),
        (
            "GET /api/presence",
            [
                presence_entry("presence-received.json", er),
                presence_entry("presence-mail.json", em),
                presence_entry("presence-mail.json", em),
                presence_entry("presence-calendar.json", ec),
            ],
        ),
    ],
    {
        "messages.json": pages(rs)[0],
        "presence-received.json": pr,
        "presence-mail.json": pm,
        "presence-calendar.json": pc,
    },
)

# test 15: clear, undo, commit
rs = rows(
    "fr-file-q",
    "fr-file",
    "sa-brief",
    "sa-photo-q",
    "sa-photo",
    "long-papers",
    "long-overnight",
    "long-passport",
)
new15 = ["long-papers", "long-overnight", "long-passport"]
pb, pe = idle_presence(rs)
# turned to the cleared page as the clear's 204 is sent: no read reports it before or
# after.
for name, new in (("clear-and-undo", new15), ("clear-and-undo-cleared", [])):
    scenario(
        name,
        rs,
        [
            ("GET /api/messages", [ok("messages.json")]),
            ("GET /api/presence", [presence_entry("presence.json", pe)]),
            ("POST /api/shown/clear", [{"status": 204}]),
            SHOWN,
        ],
        {"messages.json": pages(rs, new=new)[0], "presence.json": pb},
    )

# test 17: the foot at its fullest
rs = rows(*FRIDAY_BLOCK, *SATURDAY, "dentist-moved")
pf, ef = idle_presence(rs, owed=OWED_DAY)
mroutes, mfiles = message_routes(OWED_DAY)
FULL_TYPED = (
    "tell marta yes to thursday at 14:30 in room 204.\n"
    "ask her to bring the adapter for the old projector.\n"
    "the reading list goes out by wednesday.\n"
    "tomas presents first, then ines.\n"
    "keep the room until 16:00 in case we run over.\n"
    "and file the passport photo with the form."
)
for state, new in (("", ["dentist-moved"]), ("-shown", [])):
    scenario(
        "full-foot" + state,
        rs,
        [
            ("GET /api/messages", [ok("messages.json")]),
            ("GET /api/presence", [presence_entry("presence.json", ef)]),
            *mroutes,
        ],
        {
            "messages.json": pages(rs, new=new, owed=OWED_DAY)[0],
            "presence.json": pf,
            **mfiles,
        },
        typed=None if state else FULL_TYPED,
    )

# test 19: placement, arrival, send
p0 = rows(
    "fr-file-q",
    "fr-file",
    "sa-brief",
    "sa-photo-q",
    "sa-photo",
    "sa-seminar-q",
    "seminar-done",
)
p1 = p0 + rows("pull-arrives")
sent19 = owner(
    "place-sent", "2026-11-28 14:30:16.090412", "thanks. that is everything for today."
)
p2 = [*p1, sent19]
i0, e0 = idle_presence(p0)
i1, e1 = presence("2026-11-28 14:30:06.333817", p1)
i2, e2 = presence(
    "2026-11-28 14:30:17.402911",
    p2,
    state="queued",
    you={"state": "queued", "ahead": 0},
    queued=(1, 0),
)
# five server states, each reached by the act that commits it (scenarios.md, sequences).
for name, rs, new, body, etag in (
    ("placement-arrival-send", p0, ["seminar-done"], i0, e0),
    ("placement-arrival-send-shown", p0, [], i0, e0),
    ("placement-arrival-send-arrived", p1, ["pull-arrives"], i1, e1),
    ("placement-arrival-send-sent", p2, ["pull-arrives"], i2, e2),
    ("placement-arrival-send-settled", p2, [], i2, e2),
):
    scenario(
        name,
        rs,
        [
            ("GET /api/messages", [ok("messages.json")]),
            ("GET /api/presence", [presence_entry("presence.json", etag)]),
            *(
                [("PUT /api/messages/*", [{"status": 201, "body": "receipt.json"}])]
                if name.endswith("arrived")
                else []
            ),
            SHOWN,
        ],
        {
            "messages.json": pages(rs, new=new)[0],
            "presence.json": body,
            **({"receipt.json": receipt(sent19)} if name.endswith("arrived") else {}),
        },
        typed=sent19.text if name.endswith("arrived") else None,
    )

# test 24: antiphon (spec ruling 13). one of each class, each clock its own minute so a
# drawn time
# names its message: a turn, a trace, a notice (a failure), a second turn, a reply, then
# a turn with
# two consecutive handles and a reply ending in a code block.
an = [
    owner(
        "an-q",
        "2026-11-28 09:10:04.512230",
        "what\u2019s the weather in lisbon on the 9th?",
    ),
    progress("an-p", "2026-11-28 09:11:21.040118", "checking the forecast."),
    failure(
        "an-fail",
        "2026-11-28 09:12:37.880402",
        "i couldn't deliver the final answer. still open: “what\u2019s the weather "
        "in lisbon on the 9th?”.",
    ),
    owner(
        "an-again",
        "2026-11-28 09:14:02.301977",
        "try again, and keep it short this time please",
    ),
    final(
        "an-reply",
        "2026-11-28 09:15:44.659031",
        "that far out it is guesswork: 15° and dry on wednesday 9 december, rain "
        "likely from the 10th.",
    ),
    owner(
        "an-files-q",
        "2026-11-28 09:20:13.118660",
        "file both with the passport papers",
        files=[
            file_item(
                "an-form", "passport-form-filled.pdf", "filed", "application/pdf"
            ),
            file_item("an-scan", "passport-old-scan.pdf", "filed", "application/pdf"),
        ],
    ),
    final(
        "an-files",
        "2026-11-28 09:21:50.774415",
        "filed both under passport. the form\u2019s checksum, if the office asks:\n"
        "\n```\nsha256 3f1c 9a0e 51b2 77d4\n```",
    ),
]
ab, ae = idle_presence(an)
scenario(
    "antiphon",
    an,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", ae)]),
        SHOWN,
    ],
    {"messages.json": pages(an)[0], "presence.json": ab},
)

turns = [
    *rows("th-marta-q", "th-marta", "th-send-q"),
    owner(
        "an-attachment-only",
        "2026-11-28 09:22:10.123451",
        "",
        files=[
            file_item("an-archive", "archive-notes.pdf", "filed", "application/pdf")
        ],
    ),
    owner(
        "an-markdown",
        "2026-11-28 09:23:52.189225",
        "> take the second reading.\n\n```\nsample = 17\n```\n\n| reading | count "
        "|\n| --- | --- |\n| seventeen | 17 |",
    ),
]
pb, pe = idle_presence(turns)
mroutes, mfiles = message_routes(["th-marta"])
scenario(
    "antiphon-turns",
    turns,
    [
        ("GET /api/messages", [ok("messages.json")]),
        ("GET /api/presence", [presence_entry("presence.json", pe)]),
        *mroutes,
    ],
    {"messages.json": pages(turns)[0], "presence.json": pb, **mfiles},
)

print("\n".join(SCENARIOS))
