# a contained host shutdown timeout can strand release activation

on december 1, 2026 utc, jarvis release change
`f0fdb03c-9e73-4e78-85fd-6c1493f77c78` entered its applying phase. the
personal codex service exceeded its 10-second stop deadline. systemd killed
the process and left the unit failed. the release stayed held. after the
operator confirmed empty process and cgroup state and cleared the failure,
retry stopped at a second check because the auxiliary hosts were still active.
the installer had interrupted its stop sequence before reaching them.

the recovery path is to verify the bound hold and the stopped process state,
then use the existing `close-native` operation for that same change and retry
activation. the release evidence is retained on macbook under
`workspace-approval-waits-0039/read-failure-fix`.
[activation](../../deploy/activate-release) · [hold and native shutdown](../../deploy/cutover-hold)

resolve when a detached rehearsal injects a stopped unit with a timeout and
retries the same release change. prove that retry finishes the native shutdown
sequence, keeps the existing hold and deployment evidence, and rejects a
populated cgroup. the reason the codex process missed its stop deadline remains
unknown.
