# verify the installed skid2 delegation cutover

the new main plan changes the binding of every queued write. an old action or
unpublished worker result can block activation. local tests cover the hub
protocol and schema `0044`. the live socket has passed read-only discovery.
the installed service still needs the following checks before phase 4b.

1. stop `jarvis-home-tunnel.service`. keep the incumbent service running and
   unpaused. drain queued, awaiting approval and executing actions, pending
   v1 acknowledgements and unreported terminal results to zero.
2. let `cutover-hold` stop jarvis. run the sql below against the stopped
   database. require zero queued, awaiting approval and executing actions,
   zero `ack_pending` and zero `unreported_terminal`. verify both native
   cutover and action activation checks pass.
3. activate with unchanged private state. the incumbent provisioning receiver
   expects a v1 payload. after `/opt/jarvis/current` switches to 4a, remove
   `JARVIS_NATIVE_RESEARCH_GRANT` from any local provisioning source
   (`.secrets/jarvis.slice0.env` or `JARVIS_SOURCE_ENVIRONMENT`) before
   `install-private-state --change`. restart `jarvis-home-tunnel.service`
   explicitly and run `deploy/verify-containment`.
4. verify installed discovery, one fresh assignment and one result wake.
   interrupt a launch and confirm recovery by the original action uuid with
   the worker offline. check for zero independent memory exports and read a
   historical v18 answer via `receipt.read`. verify ordinary provisioning
   and a clean bootstrap without the old client.

```sql
select
  count(*) filter (where status = 'queued') as queued,
  count(*) filter (where status = 'awaiting_approval') as awaiting_approval,
  count(*) filter (where status = 'executing') as executing,
  count(*) filter (where tool_name = 'agent.delegate'
    and result @> '{"ack_pending":true}') as ack_pending,
  count(*) filter (
    where status in ('succeeded', 'failed', 'uncertain', 'cancelled')
      and not exists (
        select from message m where m.source = 'action'
          and m.source_message_id = a.id::text || ':' || a.status
      )
      and not exists (
        select from native_invocation i where i.action_id = a.id
          and i.reply_receipt->>'type' = 'tool_result_ref'
      )
  ) as unreported_terminal
from action a;
```

the sql counts historical inline replies as candidates. if any remain,
verify their delivery with `ActionStore.unreported_terminal` before proceeding.
