# measure embedding provider latency separately from local search

one foreground semantic search on the macbook took 553.213 ms while the memory worker was active. the embedding http request took 529.547 ms. postgres took 16.141 ms and total local work took 23.666 ms. the result reopened the expected original. the other two active searches completed in 294 and 280 ms.

the owner kept a 400 ms budget for local work and accepted separate reporting for embedding http delays. search still waits for the complete result. provider overruns do not gate this release.

close when representative installed requests show the full search, embedding http time and remaining local work. confirm the original results and attribute any further misses. the isolated trace at `~/.local/state/jarvis/qualification/whole-chat-terra-medium-20261209/gold-first_refusal/results.json` disappeared after the cutover rehearsal. its recorded timings are above.
