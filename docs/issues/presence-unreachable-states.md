# presence carries three states the server can no longer produce

found while writing fixtures for the page-and-foot cut (2026-11-28): 0126
has words for these, the android client parses and draws them, and no path
on the server emits them. derived by reading the code, not observed live.

| state | why it cannot occur | where it lives |
|---|---|---|
| paused while work drains, `pausing` | `draining` needs a pause with an armed attempt or a running effect (`presence.py:246`). a pause fences the active attempt in its own transaction (`messages.py:594-617`), arming refuses while paused (`native_journal.py:548-554`), and an effect enters presence only once approved (`write_dispatch.py:571`); since 0132 nothing records an approval | `Presence.kt:121, 155`; `presence.py:79-83, 154-158, 246` |
| `can't reach the model · next try {at}` | `describe_deferral` sets `reset_at` to none for every unavailable route (`kernel.py:144-148`) | `Presence.kt:124`, the `until` branch |
| trigger `recovery`, `recovering` | no input maps to it (`presence.py:31-38`); the 0029 cut refuses `recovery_catchup` inputs | `Presence.kt:108`; `presence.py:253` |

related: `home_reads.owed_messages` is typed `Literal["approval",
"owner_input"]` but its sql emits only `owner_input`; `Presence.kt:171` still
accepts `approval`.

impact: dead branches on both sides of the presence contract, and words in
0126 that no owner will read. no fixture exists for them, so the rig does
not exercise them. the page-and-foot cut leaves them alone: they are the
model layer and the wire, not the view.

resolved when each is either cut on both sides (server projection, android
parser, 0126's words) in one change, or kept with a note saying which server
path is expected to produce it.
