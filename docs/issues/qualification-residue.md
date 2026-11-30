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

on 2026-11-29, docker desktop held two macbook rehearsal checkouts after
fixture teardown. the named receipts are under
`~/.local/state/jarvis/verified-slices/`.

| checkout | source | check | cleanup |
|---|---|---|---|
| `rehearsal-_pi2sp9x/checkout` | `2042f5a` | initial fixture failed | removed after the open handle cleared. see `artifact-catalog/baseline/cleanup-retry.json`. |
| `rehearsal-jmx6kkgj/checkout` | `00318f3` | local schema check passed | docker desktop still held the checkout. see `bootstrap/local-00318f3/receipt.json`. |

the second checkout's four preliminary commits are preserved in
`rehearsal-disposition/bootstrap-00318f3.bundle`, based on `a6760f6`.
record disposal when the rehearsal wrapper's open-user check clears.

two receipt-list checkouts at `49c01fa` also remain on macbook.
`rehearsal-_1kz5flr/checkout` was the failed trial and
`rehearsal-pz01jawe/checkout` was the passing trial. both disposable
containers were removed. at 05:44 utc on 2026-11-30, the rehearsal wrapper
still found open handles from the docker desktop vm on both checkouts.
retry scoped removal when the handles clear. the receipts are under
`~/.local/state/jarvis/simplification/1085a37/receipt-list/` in
`scratch-cleanup.json` and `coordinator-cleanup.json`.

resolved when a read-only inventory establishes each named resource's current
status, any remaining disposable resources are removed through scoped operational
cleanup, and disposition is recorded. preserve canonical application state and
native histories.

the drive download custody check at `0c87679` passed on the macbook. its
container and synthetic files were removed. docker desktop still held read
handles in `~/.local/state/dev-server/rehearsals/rehearsal-r_u10wtt/checkout`.
the original receipt and the clean rerun are under
`~/Documents/code/.rehearsal-evidence/jarvis-drive-download-custody/{linux-custody,linux-custody-streamed}/`.
remove this checkout once the rehearsal wrapper finds no open users or container
mounts, then record its disposition.

three owner-reference checkouts remain registered after their disposable databases
were removed. the macos virtualization process still holds directories from
the earlier sql bind mounts. the final rehearsal streamed the sql and removed
its checkout. see `owner-reference/cleanup-status.json` and the three earlier
receipts under `owner-reference/{baseline,baseline-matrix,candidate}/`. the
first candidate commit is retained in `owner-reference/first-candidate.bundle`.
remove the three checkouts when the wrapper finds no open users or mounts.

two service-account trials left read-only docker desktop handles after all
forty fixture containers exited. the macbook checkouts are
`rehearsal-qyir7rsq/checkout` at `145c796` and `rehearsal-dy2qqqm8/checkout`
at `d36962c`. the final comparison streamed its inputs and both source and
candidate checkouts were removed. see `~/.local/state/jarvis/simplification/provision-service-accounts/{before,after}/receipt.json`
and `prototype.bundle`. remove the two earlier checkouts when the wrapper
finds no open users or mounts.
