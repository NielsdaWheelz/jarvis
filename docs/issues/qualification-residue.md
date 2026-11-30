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

on 2026-11-29, two macbook worktrees remained under
`~/.local/state/dev-server/rehearsals/`. docker desktop's virtual machine
held open files in each checkout after fixture teardown. the rehearsal wrapper
retained the directories. the named receipts are under
`~/.local/state/jarvis/verified-slices/`.

| checkout | source | receipt | check |
|---|---|---|---|
| `rehearsal-_pi2sp9x/checkout` | `2042f5a` | `artifact-catalog/baseline/receipt.json` | initial fixture failed |
| `rehearsal-jmx6kkgj/checkout` | `00318f3` | `bootstrap/local-00318f3/receipt.json` | local schema check passed |

record each checkout's disposal once the wrapper's open-user check clears.

resolved when a read-only inventory establishes each named resource's current
status, any remaining disposable resources are removed through scoped operational
cleanup, and disposition is recorded. preserve canonical application state and
native histories. this documentation cleanup inspected or removed no resources.
