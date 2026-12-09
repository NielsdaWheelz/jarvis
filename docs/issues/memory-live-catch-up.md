# measure live memory catch-up after a busy day

the owner waived the busy-day replay for cutover. installed throughput remains unmeasured. if arrivals outpace the background worker, original records remain searchable while new summaries lag.

the archived week had 18,676 original parts and a 95th percentile of 403 parts per hour with arrivals. two isolated hour-long replays verified 139 parts at terra medium and 140 at terra low. these were historical replay rates. [cutover evidence](subject-memory-cutover.md)

close when an installed busy day’s backlog clears overnight with ordinary foreground demand, or when a real replay proves the same. start from a verified prefix and measure the admitted and verified cutoffs together. for a replay, count original parts by receipt day in the owner’s time zone. use the second busiest of seven completed days and its recorded overnight arrivals.
