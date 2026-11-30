# reading parked requests takes seconds to start

`jarvis list-parked` imports every operator and service before opening its database. at `a1f548e`, reading an empty, local postgres fixture took 5.9 seconds through the console script and 8.1 seconds through `python -m jarvis`. missing settings also took over six seconds to report. these were fresh installed-wheel processes on a macbook under concurrent load. the timings include the whole invocation.

the same wheel parsed help and usage errors in 37–163 ms. to reproduce, time each entry against an empty current-schema test database with the paused-settings environment supplied. profile the imports and database read separately. resolve when an ordinary read returns the same inventory within 400 ms on the macbook, or the owner revises that requirement with measured costs.
