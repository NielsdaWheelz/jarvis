# resolved google approvals can leave the original request waiting

[contract and rollout record](../workspace-approval-waits.md)

observed on jarvis `8a5f9db3` on december 1, 2026 utc. the ten-row sheets
approval `85456fa2-5fff-4967-96f4-c628a280bc9a` completed. its result event
`b8644931-606b-4d33-926a-c52162bed51b` also completed after verifying the
live sheet, while the originating request
`96388096-59d4-4528-9728-fed51f2a04c4` stayed in `waiting/owner_input`.
the unfinished request prevented publication of a new memory authority.
the three waits from the quote task were reconciled against the existing
receipts without replaying the write. other approval waits use the same path.

the approval completion publishes a result event with the original request
as its parent. the final turn settles its delivered result event. the
original wait has no explicit reference to the approvals that justify it.
[approval publication](../../src/jarvis/workspace_consent.py) · [authority check](../../src/jarvis/activation.py)

resolve when a live test proves that an exact approval result clears the wait
it satisfied, including after restart, and preserves an unrelated owner
question or another pending approval. the original operation and result
receipts must remain available.

on december 1 the fix shipped in `834c6f69`. the macbook rehearsal verified
the handoff across restart and with another outstanding wait. production
still has the original quote receipt. google ran the private test append
and clear without an approval. to reproduce the remaining live check,
submit one edit on an editable shared test sheet that triggers a fresh
google approval. [google's approval policy](https://developers.google.com/workspace/guides/mcp-elicitation#when_approvals_are_requested)
