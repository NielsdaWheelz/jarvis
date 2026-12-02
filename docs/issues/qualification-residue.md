# old qualification resources

problem: v1 qualification reports retain inventories of disposable databases and
private runtime directories awaiting cleanup. their current existence is unknown;
removing the reports does not establish that the resources were removed.

impact: obsolete probes may still occupy local/host storage and retain private
runtime state. no current leak or resource exhaustion is established.

evidence: the cleanup-obligation sections in the historical
[slice 4](https://github.com/NielsdaWheelz/jarvis/blob/42f1fa21c3d2f687a3f3fafc9366fea41023e0cb/docs/qualification/2026-09-05-slice-4.md#qualification-resource-cleanup-obligations),
[slice 5](https://github.com/NielsdaWheelz/jarvis/blob/42f1fa21c3d2f687a3f3fafc9366fea41023e0cb/docs/qualification/2026-09-06-slice-5.md#qualification-resource-cleanup-obligation)
and [slice 6](https://github.com/NielsdaWheelz/jarvis/blob/42f1fa21c3d2f687a3f3fafc9366fea41023e0cb/docs/qualification/2026-09-07-slice-6.md#qualification-resource-cleanup-obligation)
reports name the exact resources. later deployment housekeeping does not record
disposal of these inventories.

resolved when a read-only inventory establishes each named resource's current
status, any remaining disposable resources are removed through scoped operational
cleanup, and disposition is recorded. preserve canonical application state and
native histories.

on november 30, the macbook's remaining 11 detached jarvis rehearsal checkouts
were removed under their scratch locks after checking for mounts, open files and
local changes. these included bootstrap, both receipt-list runs and all three
owner-reference runs. five original checks passed and six failed. four failed
runs never produced every promised output. original receipts and available
evidence were reopened and hashed. all eight distinct revisions were recovered
in a fresh repository. the per-checkout results, original receipt paths and
recovery bundle are under
`~/.local/state/jarvis/simplification/old-workspace-cleanup/rehearsals/`.

the drive download custody check at `0c87679` passed on the macbook. its
container and synthetic files were removed. on november 30, docker desktop
released `rehearsal-r_u10wtt`. under the scratch lock, the wrapper's checks
found no open users or container mounts. the checkout and its registration
were removed. the original check, verified source bundle and cleanup hashes
are recorded in
`~/Documents/code/.rehearsal-evidence/jarvis-drive-download-custody/linux-custody/cleanup-final.json`.

the two service-account trials passed. on 2026-11-30 the docker desktop
handles cleared and the macbook checkouts `rehearsal-qyir7rsq` and
`rehearsal-dy2qqqm8` were removed. the per-trial evidence hashes and
cleanup results are in `~/.local/state/jarvis/simplification/provision-service-accounts/recovery-20261130-{before,after}.json`.

on november 30, three further checks passed and their fixtures exited, but their checkout cleanup encountered an unrelated docker container disappearing between listing and inspection. repeating the mount, open-user and checkout checks under the scratch lock removed all three. the shared rehearsal wrapper owns that race. reproduce it by ending an unrelated disposable container during cleanup. the wrapper should finish when the checkout is unused and still retain it when a container holds a mount. [android trial](https://github.com/NielsdaWheelz/jarvis/pull/326) · [browser trial](https://github.com/NielsdaWheelz/jarvis/pull/327) · [calendar trial](https://github.com/NielsdaWheelz/jarvis/pull/330)

on december 2 utc, the status controls runtime check passed and removed its
database. docker desktop retained read handles to the bind source in macbook
checkout `rehearsal-2wb21lhb`. the repeat mounted an external temporary copy
and removed its checkout. the first checkout can be removed once the handles
clear and the regular locked cleanup checks pass. its receipt and the repeat
are under `~/.local/state/jarvis/operations/jarvis-status-controls.VCvONTaC/`.
