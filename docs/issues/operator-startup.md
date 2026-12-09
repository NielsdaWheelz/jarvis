# stopped operator commands still take more than 400 ms

## parked inventory

a release's runtime account cannot cache bytecode. compiling it once during installation lowers startup cost. the first inventory still exceeds 400 ms in a fresh mac wheel and can exceed it in a verified release under load.

schema 0033 rehearsals timed process launch through the first stdout byte. both entry points returned identical inventories for six parked inputs in one owner scope. release measurements started after the installer’s dependency verification and help command.

| environment | first output with bytecode | following outputs with bytecode |
| --- | ---: | ---: |
| immutable mac layout, initial paired runs | 238 ms console, 312 ms module | 215–337 ms |
| immutable mac layout, separate serial repeat on a busy macbook | 266 ms console, 533 ms module | 250–544 ms, 7 of 22 over budget |
| mac-hosted linux, unprivileged runtime, concurrent mac rehearsal | 435 ms module | 438 ms median, 519 ms p95/max, 13 of 17 over budget |
| fresh mac wheel before release verification | 1,064 ms console, 938 ms module | 186–311 ms |

the uncompiled linux release took 978 ms on first use and 1,027 ms median thereafter. linux clocks ran inside the container. repeat both installed commands against the same local postgres data, with separate installations for each first call. close when fresh wheels and ordinary verified releases return the inventory within 400 ms under their supported operating conditions.

## archive status and repair

four interleaved fresh installed-wheel runs per version used the same local postgres 0033 database and dependencies on the macbook, with bytecode writes disabled. `jarvis memory status` fell from a 3,058 ms median to 1,292 ms (1,185–1,338 ms). `jarvis memory retry-compression` fell from 3,088 ms to 1,250 ms (1,214–1,393 ms). the commands loaded 714 and 709 python modules respectively. neither loaded the assistant host. these timings include process startup through exit.

a december 9 macbook comparison used the same 0043 fixture, immutable library pin, and release bytecode settings. removing native-agent imports lowered complete-result maxima for status, compression retry and capture retry from 882, 864 and 824 ms to 761, 651 and 665 ms. the same operations in an already-running process took at most 46, 31 and 38 ms. retries still respect both writer leases. receipts are in `~/.local/state/jarvis/qualification/conversation-memory-cutover-20261209/operator-compiled-comparison.json`.

the v4 candidate at jarvis `ed49da43` and universal-memory `7ea19501` was installed into a fresh, bytecode-compiled macbook fixture. completed-result maxima were 604 ms for status, 591 ms for compression retry and 565 ms for capture retry. from an already-imported process with a fresh db connection the maxima were 113, 97 and 110 ms. the commands returned their expected results and respected both writer leases. the cutover remains held. see `~/.local/state/jarvis/qualification/whole-chat-implementation-20261209/operator-final-03/receipt.json`.

the owner approved executing the same stopped commands directly against postgres. status now reads its archive inventory, nexus registration and publication count in one read-only snapshot. a repair's transaction takes the same advisory key as the corresponding writer, checks the existing authority and commits before it prints.

a populated same-database comparison preserved complete status, both source checkpoints and both writer fences. the first direct postgres candidate brought normal fresh retries to maxima of 288 ms for compression and 297 ms for capture. status still reached 748 ms. a three-row inventory took 280 ms in postgres because its estimated cost assumed three unconstrained scans of the singleton state table. identifying the state row cut the plan cost from 2.23 million to 3,821 and query execution to 0.109 ms with the database's normal compilation policy. the corrected exact query ran in 0.148 ms with no compilation. separating capture identities from full memory-view types removed those schemas from the stopped path. the final exact paired macbook cohort recorded maxima of 256.15 ms for status, 170.24 ms for compression retry and 179.58 ms for capture retry, including expected-error commands. on the restored 69,971-part archive with its real owner scope and nexus registration, the same command listed 7,608 conversations and took 409–535 ms across six fresh processes. the storage-sized status gate is still open. the fixture had no rebuilt graph. installed-host response remains unqualified. see `operator-paired-final-01/receipt.json` for the passing fixture and `~/.local/state/jarvis/qualification/whole-chat-cold-next-20261209/archive-reads-final-01/receipt.json` for the restored archive. see `~/.local/state/jarvis/qualification/whole-chat-implementation-20261209/operator-paired-v4-01/receipt.json` and `operator-paired-jit-off-01/receipt.json` in the same directory.

the archive inventory now reads the current owner's published event ids once and uses a partial source index covering eligible text, receipt time and embedded state. status and the existing publication reader preserve their exact scope. on the restored archive, the owner publication query fell from 47–59 ms to 15–21 ms. the analyzed indexed embedding query ran in 38–46 ms versus about 108 ms before the index. the index adds work to source inserts and to writes that change embedded state. the migration refreshes planner statistics before the stopped switch.

the process still produces about 3.83 mb of complete status json. after the migration and query improvements, the full archive returned the same counts in 337–579 ms across the last six fresh processes. three exceeded 400 ms. the already-imported status operation took 123–138 ms, and serialization took 11–12 ms. see `~/.local/state/jarvis/qualification/whole-chat-cold-next-20261209/archive-reads-analyzed-01/receipt.json`.

the final candidate converts only uuid and timestamp fields and writes compact json. the parsed inventory remains identical. at an observed macbook load average of 12.02 on 18 logical cpus, all six fresh commands on the restored archive completed in 235–366 ms, including the first. a separate load-average 27.48 cohort took 716 ms on the first command and 298–337 ms thereafter. both returned the whole list. the two cohorts used a stopped restored archive, with no compactor in that database. see `~/.local/state/jarvis/qualification/whole-chat-cold-next-20261209/archive-reads-compact-02/receipt.json` and `archive-reads-compact-01/receipt.json` in the same directory.

the owner kept the 400 ms completed-result rule, including cold start. a persistent operator transport would need to preserve which owner can repair capture or compaction and support repair when the normal writer is stopped. the current implementation keeps the existing command and authority.

the owner later accepted the [full cold status timing exception](memory-status-inventory-latency.md) and kept the complete output. the 400 ms completed-result requirement still applies to both installed retry commands under their normal settings.

## stock host cleanup

the synchronous `codex-host cleanup personal` first signals success by exiting. on a two-vcpu emulated x86-64 ubuntu guest running the release's managed python 3.12.13 with one competing process, two fresh interpreters took 1.71 and 1.60 seconds, down from 3.38 and 3.32 seconds. cleanup still checked ownership and the placeholder before removing it. the import trace showed neither the provider protocol nor httpx on the cleanup path.

the generated stock unit used the pinned daemon and synthetic enrollment. three start/stop pairs took 8.18/6.33, 9.36/6.42 and 8.37/6.58 seconds. each published the socket, reached active, then stopped cleanly with zero restarts. the fixture met the 20-second start and 10-second stop deadlines. the operator gap closes when the supported command shows truthful feedback within 400 ms while preserving cleanup and its failure status.

## stopped workspace disconnect

in a macbook rehearsal with two release-compiled wheels and the same postgres 0035 fixture, four fresh processes confirmed a synthetic workspace disconnect in 1.16–2.55 seconds before simplifying the settings loader and 1.16–1.27 seconds after it. this measures process launch to the first stdout line, after the local grant is durably disconnected. it includes no google request. close this case when the installed command provides truthful feedback within 400 ms while still fencing live deployment ownership and preserving the disconnect result.

## stopped native admission

on the macbook, a fresh installed wheel took 2.29 seconds from process launch through
exit for `python -m jarvis check-paused`. the generated postgres 0035 scope had one
pending request, a canonical pause, 65,537 accepted web invocations and 65,537 completed
read positions. the previous release exceeded the postgres parameter limit on this
history. time the installed command through its first truthful result on both empty
and populated scopes. resolution requires feedback within 400 ms while retaining the
release-specific repair finding or the canonical pause confirmation.
