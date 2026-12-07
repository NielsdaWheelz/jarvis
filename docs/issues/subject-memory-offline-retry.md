# offline rebuild exits during a normal retry delay

the offline worker treats an idle pass as a completion check. a scheduled retry can leave that pass idle and cause the command to exit even though the work can recover automatically.

the december 6 postgres probe simulated one provider error. the command reported a blocked rebuild with 9.989 seconds left before the retry. another invocation after that deadline completed the same two-item cutoff. the receipt is `~/.local/state/jarvis/qualification/subject-memory-audit-20261206/offline-cooldown-01/offline-cooldown.json`. `jarvis rebuild-memory --resume` can continue the same build after a delay.

resolve when one invocation waits within its run budget, retries scheduled work, and reports a parked job separately from work that is temporarily waiting.
