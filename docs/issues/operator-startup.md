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

time both installed commands against a local migrated database with their normal settings. resolution requires the first result within 400 ms, including ordinary startup and database access.

## stock host cleanup

the synchronous `codex-host cleanup personal` command first signals success by exiting. on a two-vcpu emulated x86-64 ubuntu guest with one competing runnable process, four fresh interpreters took 1.91–2.57 seconds after the dependency change, down from 5.35–10.21 seconds. neither the provider nor httpx loaded. the command still verified ownership and refused a misconfigured placeholder. the original host mapping remains mandatory.

the current stock unit started in 10.96 and 13.52 seconds and stopped in 6.21 and 7.02 seconds on that guest, using the pinned stock daemon and synthetic enrollment. all cycles completed without a restart. the service deadlines were met. the remaining operator gap closes when the supported command shows truthful feedback within 400 ms while preserving the cleanup result and failure status.
