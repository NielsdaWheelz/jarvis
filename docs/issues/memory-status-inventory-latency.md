# full cold memory status sometimes exceeds 400 ms

`jarvis memory status` returns the complete inventory. on the restored archive with 69,971 original parts and 7,608 conversations, all six fresh processes completed in 235–366 ms at an observed macbook load average of 12.02 on 18 logical cpus. at load 27.48 the first completed result took 716 ms, followed by five at 298–337 ms. neither rehearsal ran compaction in the restored database.

the owner accepted this timing variance and retained the full conversation list. this follow-up does not hold the cutover. retry commands and foreground memory reads keep their 400 ms local requirement. [search provider timing](memory-search-provider-latency.md)

close when repeated fresh installed commands consistently return the complete inventory within 400 ms on a representative archive under supported load. verify output parity, including scope, capture status, checkpoints and nexus registration. capture process start through completed output and record host load alongside postgres timings.

[evidence and earlier profiling](operator-startup.md#archive-status-and-repair) · `~/.local/state/jarvis/qualification/whole-chat-cold-next-20261209/archive-reads-compact-01/receipt.json` · `archive-reads-compact-02/receipt.json` in the same directory
