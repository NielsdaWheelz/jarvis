# recover a missing codex daemon listener

on december 10 the macbook's stock codex 0.171.0 process still owned its unix listener, but the socket's directory under `/private/tmp/codex-daemon-501` had disappeared. the launcher's symlink remained. fresh connections could no longer reach the server. the actor that removed the directory is unknown. [upstream report](https://github.com/openai/codex/issues/54893)

the historical memory worker reached 24,832 locally ready parts. it kept the existing tree and deferred uncovered work without charging attempts. an affected worker cannot renew provider access by retrying a deleted address. the recovery boundary is the owner of the stock daemon.

the stock no-progress timer expired and the original processes exited. postgres stopped cleanly. a portable copy preserved 24,832 locally ready parts and 47,160 settled pair jobs. the exact rebuild package resumed the same volume at 09:38 utc with a fresh stock listener. only the two isolated postgres role logins had to be reissued. matching resumed under the same policy and archive declaration. the portable copy and restart receipts are in `~/.local/state/jarvis-active-cutover-20261209/`.

on recurrence, inspect both the exact native process and the resolved socket with a read-only liveness check. confirm the memory worker has released its claims or stopped, then resume the same archive with a newly owned app-server instance. preserve the exact graph, policy and declaration.

close when the normal daemon lifecycle detects the missing listener and recovers access without losing provider custody, charging unsent work, or requiring an unrelated service restart. prove this at the actual owned native transport.
