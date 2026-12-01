# verify a new signed-in nexus turn

the initial rollout selected a nexus account from a historical
media-ownership record. an operator probe used that account directly, so
the probe established transport and role separation without establishing
which account the owner was signed into. the owner's december 1, 2026 utc
smoke turn `9371b9bf-86c3-446b-9551-931aadafab2d` completed under a distinct
account with no memory tools or capture id. that account had 16 earlier
retained turns at the audit. [rollout evidence](../nexus-memory-client.md)

jarvis stopped the relay and removed both initial credentials. the direct
listener rejected them. the provisioned account had no persisted end-user
tool calls or captured turns. operator probes read an original and wrote
and reopened one handoff note. jarvis retains that note and the empty
capture registration from the rollout. request logs lack caller identity
and cannot rule out other reads using the credentials.

the owner has confirmed the authenticated account. its fresh credentials
are live. all 17 retained turns, including both terminal errors, reached
jarvis once and were acknowledged. the installed api and interactive worker
reopened the handoff note using the new grant.

resolve when a new owner-signed-in librarian turn opens the handoff note,
jarvis retains the turn once with nexus provenance, and the publisher clears
its acknowledged outbox entry.
