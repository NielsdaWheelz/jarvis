# repository simplification

at `1085a37`, jarvis has 75,980 first-party lines. the requested ceiling is 15,196, a reduction of 60,784. the feasibility of conserving the product at that size is open. count all tracked physical text lines, including blanks, comments, tests and deployment code. the whole checkout contains 91,799 text lines. documentation accounts for 9,784, dependency locks for 1,696, and third-party libraries, font materials and the gradle launcher for 4,339. seven binary files contribute no lines.

from the repository root, substitute the candidate commit to measure again.

```sh
git grep -I -h -e '' 1085a37 -- . ':!docs/**' ':!README.md' ':!uv.lock' \
  ':!src/jarvis/static/home/pdf/**' ':!src/jarvis/static/home/markdown-it-*/**' \
  ':!src/jarvis/static/home/fonts/**' ':!android/gradlew' ':!**/literata_ofl.txt' | wc -l
```

| baseline slice | lines | responsibility |
|---|---:|---|
| python package | 46,466 | google connectors and editors (13,840), event/work/tool modules and shared utilities (8,859), provider and agent integration (8,534), startup/config/schema (5,297), home api and device state (5,145), memory and capture (4,791). these are file-level allocations, including mixed-purpose modules. |
| deployment | 10,162 | install, upgrade, release, cutover, backup and restore |
| android | 8,281 | signed native client, device storage and app packaging |
| browser | 6,332 | home, conversation, file views and editors |
| migrations | 3,443 | schema transitions and retained identities |
| tests | 993 | antigravity and capture retry checks |
| configuration and scripts | 303 | project definition, tooling and verification |

the root readme defines the product contract. each event starts a turn with the same capabilities. the agent decides what to do. effects that send mail or change a calendar event involving another person require owner input. postgres holds product state. the provider runtime, agent kernel, tool library and universal memory library each own separate mechanisms. removing an adapter requires checking its entry point and its caller across that boundary.

## pinned findings through #206

at `9e1a4b5`, the same count gives 72,136 first-party lines, down 3,844 from the baseline including concurrent product work. reaching the ceiling still requires 56,940 lines. python and its session contract account for 44,786 lines. even retiring every other file would leave 29,590 lines above the target.

the current schema contains 29 product tables and alembic’s version table. the fresh-install migration owns physical ddl. 18 relations have current jarvis writers and eight have current memory-library writers, including derived embeddings for historical summaries. the remaining three retain historical model decisions, dated workspace blocks and retired source identities. the strict reader verifies every relation, including those without new product writes. current production occupancy, all json-level identity contracts and the safe size of a rewrite remain unproven. [fresh schema root](https://github.com/NielsdaWheelz/jarvis/pull/193) · [runtime mapping cut](https://github.com/NielsdaWheelz/jarvis/pull/197)

- an owner submission has a request uuid. its attachment slots retain the ids and digests assigned on first acceptance. a citation slot belongs to one immutable reply. reopening it checks the source grant, recorded resource, part, digest and byte interval. a gmail draft retains its draft id as its provider message id changes. [retired attachment lookup](https://github.com/NielsdaWheelz/jarvis/pull/165) · [approved source reads](https://github.com/NielsdaWheelz/jarvis/pull/167) · [bounded projection](https://github.com/NielsdaWheelz/jarvis/pull/181)
- a paid native read position belongs to its invocation and causal history. successful settlement records both the result and usage. an unverified drive copy holds an acknowledged provider file id. the owner can abandon it before verification. collapsing those commits would retire that action. installed occupancy of these historical states is unknown. [causal replay](https://github.com/NielsdaWheelz/jarvis/pull/180) · [read settlement](https://github.com/NielsdaWheelz/jarvis/pull/182) · [abandonment recovery](https://github.com/NielsdaWheelz/jarvis/pull/169)
- replacing the kernel journal requires durable replay. consolidating browser and android readers must account for offline drafts, native sharing and accessible navigation. replacing schema history must preserve the recovery role's grants, bootstrap rows and supported stopped transfers. ownership checks, isolated restores and individual latency measurements cover only their exercised paths. [architecture](../architecture.md) · [restore qualification](https://github.com/NielsdaWheelz/jarvis/pull/162)

## candidates and verification gaps

- on 2026-11-29, pr [#159](https://github.com/NielsdaWheelz/jarvis/pull/159) retired the schema `0020` planner and rewriter at `cf7a13a`, removing 1,111 first-party lines. [#193](https://github.com/NielsdaWheelz/jarvis/pull/193) replaced the old migration graph with an immutable `0030` root for fresh installations. an installed `0030` database takes the real incremental migrations. older releases own their historical upgrade paths.
- `actions.py` (3,063 lines) handles durable execution, agent delegation, workspace receipts and retired worker settlement. check which historic contracts still have unresolved effects before removing a decoder. an uncertain result cannot authorize a second send. a cut needs an explicit transition model and recovery tests at the transaction boundary.
- the release workstation checks the chosen commit, tree and lock against the installed release. the target owns the stopped observation and its exact rehearsal receipt. migration and host publication each cross a boundary where the target must observe the database again. historical cutover sidecars travel to the matching installed target.
- the presence projection and android parser admit states with disputed producers. the existing presence issue identifies candidate edges. verify reachability against current pause, recovery and approval transitions before simplifying the wire. [presence issue](presence-unreachable-states.md)
- each sliced review must trace entity identity from origin through storage and return to the user. the repository-wide identity and invariant inventories, latency measurements and state-machine checks remain incomplete. close this issue when each slice has a verified contract, a measured before/after count and traceable outcomes, and the remaining code and size have been reconciled with the target.
