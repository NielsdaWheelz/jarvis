# the chat token misses changes to older rows

`conversation_token` (`src/jarvis/home_reads.py`) hashes the newest chat
row's time and id and the row count. changing an existing row's proposal
status, draft editability or file state can leave all three inputs unchanged.

impact: an older row can show a stale status while the owner keeps the
conversation open.

mitigation in that cut (owner ruling, 2026-11-28): android re-reads its
retained pages whenever a presence read returns 200, and on resume as before.
this covers changes that also change presence state. the rest stay stale on
the open phone until the next presence change or resume: a file filed after the turn has gone idle, for example, or a
projection changed from another device. web polls its visible canvas and is not
affected in the same way; unverified for its chat sidebar.

resolved when the token changes with any change to a chat row's projected
state, and both clients need no second trigger. there is no single "updated"
mark across message, proposal, draft and workspace-block state today, so this
needs a schema decision.
