# memory orientation across jarvis, nexus and native clients

status: shared behavior settled by orientation-first adr 0078,
2026-11-17. shared guidance and jarvis adoption are source-qualified;
evidence records
the exact dependency and checks. consumer integration and installed acceptance
remain separate. this is not evidence of runtime adoption.

problem: jarvis receives an automatic tree view, but native clients choose whether
to read one and nexus assembles only recent transcript context. shared storage
and available retrieval tools do not provide automatic historical orientation.

## evidence and owning changes

- `src/jarvis/native_runtime.py` already injects the view and acquires a fresh
  top-level lease. jarvis needs guidance changes, not a replacement harness.
- nexus `python/nexus/services/chat/context.py` considers the latest 100 settled
  turns subject to budget, with no tree injection. both generation routes already
  start fresh. its existing `docs/issues/librarian-orientation.md` records the
  former deferral; private activation remains a separate prerequisite.
- read-only dev-server inspection found the conditional memory instruction and
  `jarvis-memory` registration in all six actual profiles: `.codex`, `.codex-work`,
  `.codex-work2`, `.claude`, `.claude-work`, `.claude-work2`. installed files do not
  establish that every existing session loaded them.

## connected native profiles, 2026-11-29

all 18 codex and claude profiles on macbook, dev-server and desktop had an
enabled `jarvis-memory` registration and the same 652-word memory instruction.
huawei was offline. its november 26 qualification covered five profiles with
personal claude disabled. this inventory establishes file and registration
coverage on the reachable hosts. [post-startup usage](memory-usefulness-evaluation.md#native-recall-after-startup-2026-11-29)

the november 28 cleanup restored the installed instructions following the
owner’s request, recorded in source `c6977254-57c9-4a22-9948-7862d4edfda0`.
the dev-server working tree still deletes `assets/memory/instruction.md` and
the installer that appends it to connected profiles. the committed source
retains both. if those deletions ship, a fresh installation will need another
source for the profile text.

## server guidance and cold-start qualification

jarvis serves the compact guidance through mcp `initialize` and
`server/discover`, covered by `tests/test_memory_http.py`. before retiring the
installed guidance, verify that fresh native clients with only the startup cue
complete a multipage view before task work, reuse inherited orientation, and
disclose a memory outage while continuing independent work.
