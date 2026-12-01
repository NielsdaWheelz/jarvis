# bind nexus memory to the intended signed-in account

the initial rollout selected a nexus account from a historical
media-ownership record. an operator probe used that account directly, so
the probe established transport and role separation without establishing
which account the owner was signed into. the owner's december 1, 2026 utc
smoke turn `9371b9bf-86c3-446b-9551-931aadafab2d` completed under a distinct
account with no memory tools or capture id. that account had 16 earlier
retained turns at the audit. [rollout evidence](../nexus-memory-client.md)

the nexus relay socket is stopped and disabled. jarvis removed both
credentials and rejected them on its direct listener. jarvis and its memory
service remain active. the provisioned account had no persisted end-user
tool calls or captured turns. operator probes read an original and wrote
and reopened one handoff note. jarvis retains that note and the empty
capture registration from the rollout. request logs lack caller identity
and cannot rule out other reads using the credentials.

confirm the intended account before publishing credentials. use the subject
of an ordinary authenticated nexus turn and the owner's explicit account
choice as the deployment evidence. resolve after the chosen account reads
the handoff through a real librarian turn, and jarvis retains that turn
once with nexus provenance and acknowledges the outbox. acknowledge every
eligible retained turn for the chosen account, including terminal errors.
the ordinary publisher covers turns admitted after enrollment.
