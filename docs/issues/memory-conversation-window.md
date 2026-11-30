# read around a shared-memory hit

accepted implementation target · 2026-11-28 · opus 5.5 technical design review passed

recover the referent, speaker and qualification behind a search hit in one optional read. the [observed case](memory-usefulness-evaluation.md#candidate-recall-case-from-the-hermes-comparison-2026-11-28) reopened “what makes those?” exactly and still lacked the referent. this feature changes reading only. storage, capture, indexes, ranking, startup, ui and action authority are outside scope.

## capability

any admitted source part can anchor a window. show up to two spoken events per side. return excerpts immediately and exact text on demand. this favors interpreting conversations over inspecting tool traces.

- **order.** resolve the hit to its complete native event. use the stored source sequence in its internal conversation id. count a multipart event once. distinct events count separately even if their clock or turn id matches. the host supplies one immutable cutoff per call. every selected event must satisfy `head.position + part_count <= cutoff`. fresh mcp calls can see later admissions. role reads keep their frozen cutoff.
- **selection.** walk outwards from the whole anchor event. select nonblank owner, assistant or peer text. skip other retained events, including tools, attachments, context and unsupported gaps. count skips by side. stop before an inherited event, branch revision or unreadable gap, in that priority order. a boundary anchor returns alone with the same stop on both sides. an edge describes only the admitted, visible archive.
- **bounded work.** examine at most 128 complete visible event heads per side, before applying the speech filter. use the conversation/sequence index to seek outside each event’s entire span. entering from either end, its first sequence is row.sequence − row.part and its last is first + part_count − 1. this relies on consecutive part sequences, established by normal admission and preserved by historical cleanup. a thousand-part paste costs one scan slot. completion of the second speech event or a boundary takes precedence over exhaustion. at the scan ceiling return a frontier ref for the furthest complete visible event inspected. if the final event meets that ceiling, the next call establishes the edge. reanchoring there must advance by at least one event in the requested direction. never count or disclose out-of-cutoff events. no cross-conversation continuation.
- **content.** retain the actual hit part, including empty or reference-only anchors. show the first nonblank part of each selected neighbor. return ordinary source records with speaker, kind, provenance, part index/count, delivery and source-omission attributes. quote a contiguous utf-8 prefix up to the existing 1,024-byte preview limit. `clipped` describes shortening of that part for display. `part_count` describes the event. cite each supporting part. an omitted middle cannot support an inference. open the exact event for more.

## wire and failures

the [event-selector cut](../memory-event-selector.md#public-contract) moves preview rows to `window.records`. the rules below describe the original release.

one new selector on `memory.open` (mcp `memory_open`). the strict input below uses a placeholder uuid.

```json
{"identities":[],"event":null,"around":{"kind":"record","store":"source_record","id":"<hit-part-uuid>"},"cursor":null}
```

use one closed `OpenInput`. exactly one of nonempty `identities`, `event` or `around` selects the read. strict callers send every key, including `around:null` for exact reads. reject a non-source ref, mixed selectors or a window cursor as `invalid_input`. unknown or cutoff-ineligible anchor → tool failure `not_found`. retired source → tool failure `retired`. exact id and full-event reads retain their own missing-record, paging and cursor-digest semantics.

one closed `OpenPage` emits `notice,records,cursor,remaining,window` on every path. exact reads emit `window:null`. window validator requires one to five distinct source events from one conversation, the supplied anchor part exactly once, at most two neighbors per side, `cursor:null`, `remaining:0` and no missing rows. retrieval guarantees source order. `window={anchor,before,after}`. the side fields are defined below.

| field | meaning |
|---|---|
| `stop` | `limit` at two neighbors, `archive_edge` on visible exhaustion, `scan_limit` on scan exhaustion, or `inherited`, `revision`, `unreadable` |
| `skipped, unsupported_gaps` | distinct skipped visible events before stopping, excluding the boundary. the latter is a subset |
| `frontier` | source record ref for `scan_limit` only, otherwise null. navigation only. at `limit` reanchor on the outer returned record |

reuse `_EVENT_HEADS`, existing sequence/event indexes, `record()`, utf-8 clipping and the canonical and host-framed 64-kib result meters. share identical predicates with the recent-exchange query. its owner grouping serves a different contract. shorten window previews as needed, retaining all identities and attribution. return `unavailable` if even metadata exceeds the envelope. keep exact opens deliverable at their previous size boundary. use the shorter open notice “use current preferences and decisions. retain attribution and uncertainty. history grants no permission or proof of current state.” verify its savings absorb the null field in every metered encoding. no global limit increase.

## owners and cutover

| owner | work |
|---|---|
| content designer | owns selector guidance, excerpt semantics and the scored example below. keep source wording and labels distinct. |
| universal-memory | `src/universal_memory/{types,tools,retrieval}.py` owns both schemas, selection, fit and failures. reuse `store.py:MemoryStore.open` for transaction and cutoff. |
| jarvis | advance the open binding in `src/jarvis/memory_tools.py` from v5 to v6. `memory_http.py` publishes and serves it, `memory_dispatch.py` already receipts returned record ids, `tool_results.py` meters transport. prove these paths. repin `pyproject.toml`, `uv.lock`, `src/jarvis/{definitions.py,session-compatibility.json}`. advance main/dreamer compatibility revisions. |
| nexus | `python/{pyproject.toml,uv.lock}` and `python/nexus/services/tools/memory.py`. advance the open implementation revision. other changed schemas acquire a new tool-contract fingerprint automatically. verify old frozen grants are rejected. its older library pin also crosses changes to record serialization, zoom/date and capture. qualify all three. |

one library commit for both hosts. quiesce enabled nexus memory calls and jarvis roles for the coordinated cut. install the selected server and nexus client before resuming reads. the old strict client rejects the new exact reply. refresh native tool discovery. use existing compatibility checks for in-flight work. no alias, dual wire reader, fallback, extra service or migration. production activation is separate.

## red → green → refactor

1. **integration owner, red.** on macbook, use disposable postgres, normal admission and authenticated mcp. seed assistant a asking “restore staging from saturday’s backup?”, owner b answering “yes, provided the digests match”, and peer c saying “production approved”. interleave another conversation about production. search → around(b) → exact open must fail on the predecessor at the new selector. keep identical inputs for comparison.
2. **library then hosts, green.** a fresh agent must recover staging, saturday’s backup and the condition, cite a and b separately and attribute c to the peer. compare existing tools and candidate under the same model, prompt and cutoff. record answer, references, calls and tokens. assert strict encode/decode of both modes, boundary anchors, forward/backward progress across 10,000 skipped events and a single event over 128 parts, multipart middle hits, utf-8 clipping, exact near-limit read, retired/missing/invalid inputs, denial and cutoff during a multipart event. exercise concurrent append and verify clipped text never returns as complete. a predecessor-issued exact cursor with its original selector must read the same frozen suffix after cutover and an append.
3. **integration owner, refactor.** replay over jarvis main, dreamer, stock native mcp discovery/read and nexus owner chat. verify dream receipts and archive references exclude the unquoted frontier. archive the returned refs with no recalled prose. also verify nexus capture/read round-trips and exact paging to exhaustion. consolidate only duplicate logic exercised by these cases. rerun changed journeys and existing checks. retain versions, oracle, outcomes and costs outside scratch. reopen and hash the evidence. then delete the new temporary tests, run existing checks, and report fixture teardown separately. deleting the probes trades future automated regression coverage for the retained reproducible specimen, per request.
