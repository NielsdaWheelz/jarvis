# google approval waits

deployed · december 1, 2026 utc · live sheets approval verification open

## problem

google finished the ten-row sheets edit and jarvis verified the result. jarvis
closed the result turn, but the original request still said it was waiting for
the owner. that stale request blocked the nexus rollout. the quote requests
were repaired from their receipts. the same bug can recur on another request.
[incident](issues/workspace-approval-parent-wait.md)

the result event already points back to the original request. the request
lacks an explicit record of which approval it was waiting for. a request can
also have another approval or a real question for the owner. clearing a wait
by parent id alone can close the wrong obligation.

## contract

when jarvis pauses a request for google approval, it records the exact approval
or approvals it needs. a result clears its own dependency. the request stays
waiting until its last named dependency resolves. each provider result can
still open its own turn. on the last result, that event takes over from the
original request. the original request, approval receipt, and result stay
available in the same history.

the owner choosing an option, google returning an outcome, and jarvis handling
that outcome are separate events. success, decline, and an uncertain write
remain distinguishable in the result. for example, an uncertain write can end
the wait for an approval while the new result turn still needs to check what
google did. a free-text question continues to use `owner_input` and stays open
until handled through that path.

## implementation

1. **identify the approval.** use the first card's uuid as the stable approval
   reference. record it on the existing approval row and carry it forward when
   google supplies a replacement card. each card keeps its own uuid for owner
   responses and receipts. expose the stable reference in the typed
   `approval_pending` result for the accepted invocation. a repeated offer for
   the same open call returns its existing reference. the connector still
   owns the exact deferred call, owner choice, and provider outcome.
   [offer and continuation](../src/jarvis/workspace_consent.py)
2. **record the exact wait.** add a native `waiting` outcome with
   `wait_reason: workspace_approval` and a bounded, nonempty set of distinct
   approval references. teach the model to use it when handing off to a card.
   the host validates every reference against its durable offer, accepted
   invocation, owner scope, and exact originating input. reject foreign,
   invented, and mismatched references. persist the unresolved set in the
   existing request trace and use the existing card to show the wait. if a
   final response tries to park a request with a deferred approval as
   `owner_input` and supplies no owner question, require a corrected outcome.
   a genuine owner question keeps its existing outcome. the model names the
   dependency. jarvis decides whether the evidence permits waiting or continuing.
   [native outcomes](../src/jarvis/native_protocol.py) · [request settlement](../src/jarvis/native_publication.py)
3. **settle with the result.** in the existing conversation lock and database
   transaction, save the terminal approval receipt, append its deduplicated
   waking result, and clear the reference only if the same scoped request
   still names it in a `workspace_approval` wait. a replacement is an
   intermediate receipt and carries the same dependency forward. while other
   dependencies remain, keep the request waiting. on the last result, clear
   the wait and record `continued_by` to that result. reuse the same decision
   at native settlement. if the result was recorded before the model's final
   response, settle from the existing result instead of parking the request.
   keep the existing parent link and delivery path.
   [result publication](../src/jarvis/workspace_consent.py) · [waking inputs](../src/jarvis/messages.py)
4. **keep recovery exact.** retries of the local settlement use the same
   receipt and event identity. a stopped request stays stopped. preserve the
   existing grant and target checks before submission. if the process dies
   after a write may have reached google, publish uncertainty and reconcile
   against the receipt or target before authorizing another write. if the
   outcome is still unknown, keep that fact visible for the owner. the
   authority check keeps treating real unresolved work as a blocker.
   [provider recovery](../src/jarvis/workspace_consent.py) · [authority check](../src/jarvis/activation.py)

the change adds one approval lineage field and one native outcome. it uses
the existing postgres transaction, request trace, result event, and delivery
queue. the extra bookkeeping makes restart recovery independent of what the
model says in a later turn. google still owns its prompts and saved approvals.
jarvis keeps its durable cards and its owner-only email and calendar rules.
[workspace policy](decisions/0134-google-workspace-catchup.md)

## verification and rollout

1. reproduce the stuck request through the normal approval path in an isolated
   rehearsal on macbook with postgres and a controlled google response. assert
   the actual stored request state, approval receipt, result event, and number
   of external submissions.
2. run the same path after the fix. cover both orders of arrival between
   native settlement and the provider result, a restart before submission and
   after result commit, and repeated result delivery. verify one result event
   per terminal approval and one handoff per completed wait. test two approvals
   on one request, a replacement card, an unrelated owner question, a stopped
   request, a missing approval reference, and a foreign approval reference.
   also test a crash after possible provider submission. the result must
   remain uncertain and jarvis must avoid repeating the write.
3. review production holds before the cut. keep existing card ids and receipts.
   initialize existing cards with their own reference and leave older generic
   waits unbound. reconcile any stale wait individually using its exact approval,
   result, and original request. keep ambiguous holds open for review. a
   rehearsal on the current schema and data shape must prove the migration
   preserves open cards and existing history.
4. deploy the schema and native contract together. use a disposable live sheet
   edit that requires a fresh google approval. observe the approved edit once,
   read it back, verify the exact parent wait and result turn settle, and
   confirm the old receipts remain available. check that a settled wait drops
   out of the maintenance census and a real outstanding wait still appears.
   retain the evidence, remove the temporary tests and fixtures, and close
   the incident only after these checks pass.

## rollout record

the macbook rehearsal reproduced the stuck parent and then verified settlement
through the native runtime and postgres with a controlled google response.
it also verified that the maintenance census kept a real outstanding wait
and dropped a settled one. the release migrated a stopped copy of production
from schema `0038` to `0039` before activation. production now runs `834c6f69`
on `0039`. the release's off-host backup passed verification.
[implementation](https://github.com/NielsdaWheelz/jarvis/pull/386) · [release](https://github.com/NielsdaWheelz/jarvis/releases/tag/rollout/workspace-approval-waits)

a live append to a disposable private sheet wrote one row, confirmed by a
separate read. a second live call cleared that test cell and read it back.
google executed both without a prompt. the historical quote approval still
has its original id and provider receipt. the remaining check needs an
editable shared test sheet for which google requests fresh approval.
[incident](issues/workspace-approval-parent-wait.md) · [google's approval policy](https://developers.google.com/workspace/guides/mcp-elicitation#when_approvals_are_requested)

the first attempt to clean up the fixture exposed a failure in the new
google error responses. all three responses must emit `approval_ref` as
`null` for an ordinary error and as the exact uuid for a pending approval.
omitting the field made jarvis reject its own response and restart. the
correction keeps the declared tool schemas and historical receipts intact.

google requested approval to trash the empty test workbook. the signed-in
owner chose allow once. the provider receipt created one result turn and
cleared the wait on the exact original request. a fresh metadata read
confirmed the workbook was in trash. this verifies the live drive handoff.
the shared sheets check remains open.
