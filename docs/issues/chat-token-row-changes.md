# the chat token misses changes to older rows

`conversation_token` (`src/jarvis/home_reads.py`) hashes the newest chat
row's time and id and the row count. a client re-reads its retained pages
only when that token changes (`Presence.kt`, `recheckRetained`). a change to
an existing row's projected state leaves the token as it was: a proposal's
status, a draft's `editable` or `send_requested`, a file's filed state, a
workspace block.

impact: an older row can show a stale status for as long as the owner stays
in the app. android's `refresh` button was the only foreground remedy and is
removed by the page-and-foot cut.

mitigation in that cut (owner ruling, 2026-11-28): android re-reads its
retained pages whenever a presence read returns 200, and on resume as before.
this covers changes that also change presence state. the rest stay stale on
the open phone until the next presence change or resume: a file filed or a
workspace block resolved after the turn has gone idle, and anything the owner
does from another device. web polls its visible canvas and is not
affected in the same way; unverified for its chat sidebar.

resolved when the token changes with any change to a chat row's projected
state, and both clients need no second trigger. there is no single "updated"
mark across message, proposal, draft and workspace-block state today, so this
needs a schema decision.
