# stopped operator commands still take more than 400 ms

## parked inventory

the parked inspector now opens postgres directly through the application's connection factory. it loads its query, settings and database driver without initializing the service. the result is its first output.

four fresh installed-wheel processes per entry point read an empty local postgres fixture on the macbook. times include process startup through exit. the first console invocation followed installation in each run.

| command | median at `0da2d95` | median at `8e3b8e4` | range at `8e3b8e4` |
| --- | ---: | ---: | ---: |
| `jarvis list-parked` | 7,128 ms | 668 ms | 558–2,159 ms |
| `python -m jarvis list-parked` | 6,140 ms | 537 ms | 443–642 ms |

both entry points returned identical inventories. the parked operator retains the application's url parsing, error handling and read-only snapshot. importing the driver and establishing the connection still take time. a delayed postgres handshake can also delay the only result.

to reproduce, install the wheel in a fresh environment, supply the paused settings and time both commands against a local database at the application schema. profile imports and connection establishment separately. resolve when an ordinary read returns its inventory within 400 ms on the macbook, or the owner revises the target.

## archive status and repair

four interleaved fresh installed-wheel runs per version used the same local postgres 0033 database and dependencies on the macbook, with bytecode writes disabled. `jarvis memory status` fell from a 3,058 ms median to 1,292 ms (1,185–1,338 ms). `jarvis memory retry-compression` fell from 3,088 ms to 1,250 ms (1,214–1,393 ms). the commands loaded 714 and 709 python modules respectively. neither loaded the assistant host. these timings include process startup through exit.

time both installed commands against a local migrated database with their normal settings. resolution requires the first result within 400 ms, including ordinary startup and database access.
