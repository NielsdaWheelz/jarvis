# open a memory event from any source preview

implementation proposal · 2026-11-30

a caller that finds a source should be able to cite the part it saw or read the retained event containing it. the archive supplies the arguments for both operations. callers can inspect provenance without learning how the archive keys its tables.

## incident

on november 30, 2026, a codex caller used the provider's conversation id in `memory_open.event.conversation_id`. it got three `not_found` results for records it had just seen. all three originals were recovered 7.4 seconds later. the production memory service began stopping for deployment at 22:43:53 utc, 26 minutes after the misses.

the archive assigns each conversation a uuid. codex also assigns a uuid, so either one passes input validation. only the archive uuid paired with the native event id identifies an event for `memory_open`. search and around returned both conversation ids. a two-child zoom labeled the provider id simply `conversation` beside `event`. the open tool description left the namespace implicit. all three source record ids were already available. [original caller trace](</Users/nnandal/.codex-work2/sessions/2026/11/30/rollout-2026-11-30T14-16-05-01a22e87-8cc5-7e70-96ae-1e78324fc263.jsonl:60>) · [tree renderer](https://github.com/NielsdaWheelz/universal-memory/blob/7ba54453969270a5c9514eadd8565b6f2d31c536/src/universal_memory/tree.py#L389-L393) · [exact lookup](https://github.com/NielsdaWheelz/universal-memory/blob/7ba54453969270a5c9514eadd8565b6f2d31c536/src/universal_memory/retrieval.py#L864-L869)

to reproduce, open native event `01a21efc-9e11-7af2-b47c-4088b8dbb3f5` with conversation `01a21e0f-c19e-7460-9274-ba7f060219d5`. it misses. change only the conversation to `cd7f96f0-abe8-4669-b229-f5aa43bda5b8`. it returns source `7cd9419e-48b5-4861-b30a-752a653d16bd`. this comparison reproduced for all three events on the live service.

the same mistake occurred on november 24. a discord conversation id yielded `invalid_input` because it was plain text. the archive uuid opened the same event. [earlier call](</Users/nnandal/.codex-work2/sessions/2026/11/24/rollout-2026-11-24T00-59-23-01a20cc8-0118-7991-98c1-1eb1b9e75152.jsonl:62>) · [corrected result](</Users/nnandal/.codex-work2/sessions/2026/11/24/rollout-2026-11-24T00-59-23-01a20cc8-0118-7991-98c1-1eb1b9e75152.jsonl:97>)

## public contract

| starting point | caller action |
|---|---|
| a search hit or a row in `open(around=…).window.records` | pass `row.ref` in `open(identities=[…])` to read the exact part. for a source, pass `row.full_event` as `open(event=…)` to read the event. this works from a middle part, a clipped hit, and every neighbor in a window. |
| a recent exchange | pass the existing `excerpt.event` as `open(event=…)`. cite the displayed `fragment.ref`. |
| a node from view or zoom | pass the node's `generation`, `start` and `count` to zoom. at `count=1`, pass the returned `full_event` to open. old stored headers work by the same route. |

for the owner record in this incident, the two new fields on the preview are

```json
{
  "ref": {
    "kind": "record",
    "store": "source_record",
    "id": "7cd9419e-48b5-4861-b30a-752a653d16bd"
  },
  "full_event": {
    "conversation_id": "cd7f96f0-abe8-4669-b229-f5aa43bda5b8",
    "native_event_id": "01a21efc-9e11-7af2-b47c-4088b8dbb3f5"
  }
}
```

- **preview shape.** search and window rows retain their existing fields, including top-level `store,id` for citation consumers. derive `ref` using the existing record reference and `full_event` using the same rule as leaf zoom. every source preview has an event selector. a note or summary has its own record reference and `full_event: null`. derive these values from the selected row within the read cutoff. they require no additional query or persisted identity.
- **tree navigation.** include the existing archive generation on each returned navigation node, alongside `start`, `count` and `text`. stamp it from the serving snapshot or validated zoom range. this is an output projection. a leaf zoom that returns an original has no child nodes and incurs no extra bytes. keep the existing generation notices so historical clients and capture can interpret both generations. a stale view cursor still restarts orientation from a fresh snapshot. newly rendered leaf headers label provider provenance `native_conversation_id`. treat stored node text as historical content. tool discovery explains the coordinate route even when that text contains the old label.
- **exact reads.** the selector is the archive conversation uuid paired with the native event id. keep exact-record replies and cursor encoding at their existing wire shape. a continuation uses the identical selector and returned cursor through exhaustion at its frozen cutoff. return each visible retained part in order with its omission metadata. a selector confers no additional visibility.
- **failures.** a malformed selector yields `invalid_input`. a well-formed event selector with no visible match yields `not_found`, subject to the existing `retired` rule. service failures surface as `unavailable` or a transport error. the caller can correct a bad reference or wait for service recovery according to that outcome. resolving a miss in a second namespace could silently select another conversation.

## implementation sequence

1. **shared library.** in `universal-memory`, define the preview projection in the public result types and build it at the existing search and window preview boundary. an exact page carries exact or missing rows in `records` and `window: null`. a window page carries its previews in `window.records` and emits an empty top-level `records`. the portable tool schema compiler requires distinct literal tags for object unions. exact and preview records share every `kind` tag, so the two row schemas sit at distinct wire paths. the window shape changes in one coordinated cut. reuse one event-selector constructor for preview and leaf zoom. update the tree renderer, public node projection, and tool descriptions together. measure the finished serialized result with the existing canonical and host-framed meters. search retains ranked order and accounts for hits omitted for size. windows shorten preview text to fit and return `unavailable` if required metadata alone exceeds the limit. keep the 64 kib result and 16 kib view-page limits. [library retrieval](https://github.com/NielsdaWheelz/universal-memory/blob/7ba54453969270a5c9514eadd8565b6f2d31c536/src/universal_memory/retrieval.py#L641-L648)
2. **consumers.** pin the same reviewed library commit in jarvis and nexus. update affected tool bindings, lockfiles and session compatibility declarations. release the provider-runtime patch separately for callers of codex and claude raw archive reads. it retains refs from window previews and typed range generations. jarvis uses the capture projection, whose admitted records and digest are stable for a given native event. nexus uses neither raw archive reader. both applications keep their existing kernel and provider-runtime pins. old strict readers reject additional response fields, so install matching readers before serving them the new shape. exercise the jarvis native mcp, main and dreamer paths and nexus's strict result decoder. capture and dream receipts must still cite the records actually returned. an event selector alone supplies no evidence for unread sibling parts. [jarvis bindings](../../src/jarvis/memory_tools.py) · [dream receipts](../../src/jarvis/memory_dispatch.py) · [existing cross-host contract](memory-conversation-window.md)
3. **release.** coordinate enabled readers and the server using the existing stopped cutover. refresh native tool discovery and resume compatible sessions. after activation, open one known visible source with an already authorized client and verify its expected record id. record the release, result and id without copying the source body. a typed miss, wrong id or transport failure fails that read check and retains its own diagnosis. use the existing release recovery procedure if needed. [serving checks](../../deploy/cutover-hold)

## acceptance

run the end-to-end regression on macbook with disposable postgres, normal admission, and authenticated tool calls. retain and verify the evidence hashes before removing the temporary probes. the fixture contains two conversations sharing a native event id, distinct archive and provider uuids, distinguishable source text, and a target event large enough to paginate. seed a middle part that search can find, an explicit source omission, and old-format tree text.

1. on the predecessor, show that the search and window hits lack the advertised selector. on the candidate, open the exact middle part using the search hit’s reference. follow every event page starting from search, the window, a recent excerpt, and old and new tree previews, using the published routes above. compare ordered part ids, retained text and omissions with the fixture. a neighbor or the second conversation must open its own event.
2. exercise the two observed mistakes. a uuid-shaped provider id with no archive match misses. a discord-style provider id fails validation. a retired source reports retirement. a simulated service interruption surfaces as unavailability or transport failure. verify each outcome through the client.
3. continue a predecessor-issued exact cursor after the cut and a later append. it must return the original visible suffix. exercise a note or summary, a predecessor-admitted near-limit record through exact open and leaf zoom, a full window, and a near-limit view page. verify actual encoded sizes, clipping and omission counts in the host frames. keep the existing search candidate ordering and verify citations from the strict host outputs. replay archived generation-1 and generation-2 replies and check their extracted range references against the predecessor. verify that a new reply naming a part twice yields one part citation. replay equivalent window replies through the codex and claude raw readers and compare their native ids and capture digests with the predecessor. verify that window citations include the returned parts and that range citations carry the typed generation.

implementation is ready when those checks pass on the coordinated candidate. installed acceptance requires the post-activation read receipt.
