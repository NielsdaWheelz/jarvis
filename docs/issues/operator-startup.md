# parked inventory still takes more than 400 ms

the parked inspector now opens postgres directly through the application's connection factory. it loads its query, settings and database driver without initializing the service. the result is its first output.

four fresh installed-wheel processes per entry point read an empty local postgres fixture on the macbook. times include process startup through exit. the first console invocation followed installation in each run.

| command | median at `0da2d95` | median at `8e3b8e4` | range at `8e3b8e4` |
| --- | ---: | ---: | ---: |
| `jarvis list-parked` | 7,128 ms | 668 ms | 558–2,159 ms |
| `python -m jarvis list-parked` | 6,140 ms | 537 ms | 443–642 ms |

both entry points returned identical inventories. the parked operator retains the application's url parsing, error handling and read-only snapshot. importing the driver and establishing the connection still take time. a delayed postgres handshake can also delay the only result.

to reproduce, install the wheel in a fresh environment, supply the paused settings and time both commands against a local database at the application schema. profile imports and connection establishment separately. resolve when an ordinary read returns its inventory within 400 ms on the macbook, or the owner revises the target.
