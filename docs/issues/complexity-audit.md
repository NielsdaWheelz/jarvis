# repository simplification

at `1085a37`, jarvis has 75,980 first-party lines. on 2026-11-29 the owner chose to preserve current product behavior and use 15,196 lines as a design target. reaching it would require a reduction of 60,784. count all tracked physical text lines, including blanks, comments, tests and deployment code. the whole checkout contains 91,799 text lines. documentation accounts for 9,784, dependency locks for 1,696, and third-party libraries, font materials and the gradle launcher for 4,339. seven binary files contribute no lines.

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

## size and product boundaries at `f5ab81f`

first-party source totals 72,859 lines, down 3,121 from `1085a37` and 57,663 above the 15,196 target. the server python package and its session contract account for 44,419 lines. android including packaging accounts for 8,470 and the browser for 6,698. at their current size the two clients occupy 15,168 lines, leaving 28 for the rest of the system under that target. the same count rose from 71,934 at `b395bac` to 73,165 at `18dd85e` when the independent gmail attachment feature added 1,231 first-party lines. [gmail attachment change](https://github.com/NielsdaWheelz/jarvis/pull/238)

the owner intends to keep the native android reader. the personal subscriber is an optional route for owner-initiated chat and stays dormant pending live enrollment. both contribute to the size of the retained product. [android reader](../../android/app/src/main/java/dev/niels/jarvis/Plates.kt) · [subscriber qualification](antigravity-personal-live.md)

- an owner submission has a request uuid. its attachment slots retain the ids and digests assigned on first acceptance. a citation slot belongs to one immutable reply. reopening it checks the source grant, recorded resource, part, digest and byte interval. a gmail draft retains its draft id as its provider message id changes. [retired attachment lookup](https://github.com/NielsdaWheelz/jarvis/pull/165) · [approved source reads](https://github.com/NielsdaWheelz/jarvis/pull/167) · [bounded projection](https://github.com/NielsdaWheelz/jarvis/pull/181)
- a paid native read position belongs to its invocation and causal history. successful settlement records both the result and usage. an unverified drive copy holds an acknowledged provider file id. the owner can abandon it before verification. collapsing those commits would retire that action. installed occupancy of these historical states is unknown. [causal replay](https://github.com/NielsdaWheelz/jarvis/pull/180) · [read settlement](https://github.com/NielsdaWheelz/jarvis/pull/182) · [abandonment recovery](https://github.com/NielsdaWheelz/jarvis/pull/169)
- kernel changes must preserve replay of durable effects. schema changes must preserve recovery-role grants, bootstrap rows and supported stopped transfers. [architecture](../architecture.md) · [restore qualification](https://github.com/NielsdaWheelz/jarvis/pull/162)

## campaign result on 2026-11-29

through pr 293, 39 campaign prs removed a net 2,409 first-party engineering lines, including 1,423 application lines. other changes also landed on main. at `42bcdb9` the repository has 73,033 first-party engineering lines, down 2,947 from the baseline and 57,837 above the target.

the message store defines which messages may originate writes. fresh callback admission, action insertion and queued executor entry each recheck the origin. the journal can replay a recorded reply after the origin completes. both chat routes use the same product publication. local mutations commit the effect and its receipt together. private source reopening, worker recovery after restart, the native reader and stopped-release recovery remain product requirements. [write admission](https://github.com/NielsdaWheelz/jarvis/pull/293) · [journal](../../src/jarvis/native_journal.py) · [publication](../../src/jarvis/native_publication.py) · [local mutations](https://github.com/NielsdaWheelz/jarvis/pull/288)

android can display link brackets in a truncated todo title. some historical personal results can be ambiguous because the stored message omits the boundary between the answer and its limitation. the examples use generated data. their incidence in stored owner history is unknown. the title defect and the choice of how to display ambiguous historical results remain open. [android result titles](android-result-title.md)

## adapter replacement trials

- at `29af556`, 18 loopback http cases compared the workspace transport with two clients using mcp 2.3.0. both accepted 262,286 response bytes under a 2,048-byte limit and lost evidence of a mismatched completion id. the higher-level client also resent a write on redirect. keeping the bounded binary transfer grew the 1,832-line module to 1,869 or 1,875 lines. keep the transport until a replacement can enforce the received-byte limit and bind one paid attempt to one write. live google and peak memory were outside this trial. [workspace transport](../../src/jarvis/workspace_mcp.py)
- skid 0.31.1 and 0.34.0 expose a full inventory. the installer and `agent.list` both validate its closed recovery details. the launch receipt separately preserves the original observation. removing about fifty lines of recovery validation would admit contradictory data. source review found no supported producer output that this would make usable. revisit if skid supplies a narrower public contract or emits a valid state that the decoder refuses. [consumer decision](https://github.com/NielsdaWheelz/jarvis/blob/05069d8/docs/decisions/0068-generalized-skid-consumer.md) · [installer](../../deploy/agent-client-functions) · [wire and receipt types](../../src/jarvis/agent_tools.py)

## identity inventory at schema 0034

a fresh postgres 16 database at `b395bac` had 28 product relations and alembic’s version table. 17 product relations have current jarvis writers and eight have memory-library writers. three retain historical model decisions, workspace blocks and retired source identities. all 29 relations have primary keys. the catalog contained 272 columns, including 38 json or jsonb columns, 30 foreign keys, 22 unique constraints, 124 check constraints, 73 indexes and 20 user triggers. the index count includes constraint-backed indexes. the stopped reader inventories all 29 relations. these are schema counts. installed row counts and the contents of historical json remain unknown. [fresh ddl](../../migrations/schema_0030.sql) · [credential inventory](https://github.com/NielsdaWheelz/jarvis/pull/209) · [restore order](../../deploy/memory_snapshot.py)

| relation | identity enforced by postgres | application, external or historical identity |
|---|---|---|
| `message` | uuid, unique source and external message id when supplied, parent fk, unique control sequence. trigger freezes parent, `trace.action_id`, `trace.observed_at` and attachment manifest. | ingress checks parent scope and waking role. web submission uuid identifies a retry. control target uuids and reply citation slots have no individual fks. |
| `owner_shown` | message fk is the primary key. | one observation or clearance per original message. |
| `owner_chat_route` | conversation text key and route-dependent model/effort shape. | deployment owns the conversation namespace. a selection belongs to future submissions. |
| `home_notice` | uuid, one target per kind, unique message or action fk. | sender uses the persistent notice id on retry. provider acknowledgments have their own namespace. |
| `native_attempt` | uuid, unique conversation and sequence, at most one unfenced unfinished attempt per conversation. | kernel request, provider binding, seal and product outcome carry distinct identities. a pre-arm subscriber failure uses its turn uuid for its product outcome. |
| `native_input_delivery` | attempt and message fks form the key. ordinal is unique within an attempt. | kernel identifies a delivery batch by attempt and ordered input ids. several message rows can share its delivery id. subscriber delivery uses its message uuid. |
| `native_invocation` | uuid, unique attempt and native call id, unique attempt and ordinal. separate fks link its attempt, request, action or read position. | frozen proposal carries input ids. replay may point to an earlier original read. the journal compares callback and wire evidence. |
| `read_position` | position key. only a completed read holds both result and settlement objects. | current original position embeds its invocation uuid. recorder checks contract, inputs and eligibility before sharing an original. |
| `agy_session_binding` | uuid, unique host profile and provider session id, at most one current binding per conversation. | host enrollment, working directory and scope govern reuse. |
| `agy_chat_turn` | message fk is the key. attempt and binding are fks. attempt is unique. one prepared or possibly sent turn per conversation. | submission writes its digest both here and in message home. owner reconciliation augments the turn result; an unissued turn can have no attempt. |
| `agy_permission_receipt` | turn fk and provider permission id form the key. | option id belongs to the provider’s particular permission request. |
| `action` | uuid, origin/approval message fks, one successor per superseded action. trigger freezes tool, arguments, contract and origin. | result and arguments carry provider-, tool- and release-specific references. historic send adjudication can require private stopped evidence. |
| `work` | uuid, wake action fk, legal schedule and lifecycle shape. | scheduled occurrence deduplication combines wake action id with its occurrence identity. |
| `event_cursor` | account key, checked json shape for the historic cursor or enrolled marker. | provider grant, label and message ids identify an acknowledgment. publisher hashes the account and provider message id into the arrival identity. |
| `gmail_usage` | project key and bounded units. | the pacific date identifies the accounting period for that project’s current tally. |
| `mail_editor_operation` | google subject and draft id form the key. current operation uuid is unique. generation, state and permitted result keys are checked. | editor checks request digest and revision; gmail can change the provider message id while preserving draft id. |
| `attachment` | uuid, origin and action fks, checked source variant, unique active source digest. | web submission uuid and slot derive its attachment uuid. historical unavailable records retain their own ids. a filed provider resource also needs its drive subject. |
| `workspace_block` | message fk is the key. notice anchor is a message fk. verified receipt must name its origin and applicable grant. | polymorphic origin and operation reference remain historical. home reads the dated record by its original message id. |
| `model_decision` | decision digest key, unique scope and ordinal, optional first-input message fk. | stopped admission reads unresolved historical decision ids. request and submission evidence retain the original format. |
| `memory_lane` | machine and account form the key. trigger preserves lane identity. | the host declaration assigns capture ownership. |
| `source_conversation` | uuid, unique provider and native conversation id, lane fk where applicable. trigger guards identity and capture generation. | parent native id and checkpoints live in the provider namespace. a parent need not have been captured locally. |
| `source_record` | uuid, conversation fk, unique conversation/event/part and conversation/sequence. original fields are immutable. | native turn, parent event and kind-specific attributes refer to source history. one event can span several records. |
| `memory_retired_source_record` | uuid, conversation fk, unique conversation/event/part. insert trigger on live records refuses reuse of the retired uuid or event. | retained tombstones preserve identities after a historical repair. |
| `memory_leaf` | position key, exactly one source-record or note fk, unique on each ref. trigger freezes the link. | tree frontier uses leaf position. the upstream duplicate index has its [own record](memory-leaf-source-index.md). |
| `memory_log` | note uuid and immutable original. stored submission and synthesis provenance are mutually exclusive. | native note saves derive their idempotency submission key from the read position. |
| `memory_summary` | uuid and unique source-id array. trigger requires sorted, unique, existing raw note ids. | historical summary identity survives embedding updates. |
| `memory_node` | level and node index form the key, with bounded geometry. | the memory library maps geometry to its covered leaf interval. |
| `memory_state` | singleton id, bounded frontiers, json arrays for tree parts. | the memory library owns part geometry and ordering. |
| `alembic_version` | version string key. | application and stopped reader require the supported release revision. |

the distinction matters at recovery. `message.trace.native_attempt_id` can deliberately name an unarmed subscriber’s turn uuid. the same input can participate in successive deliveries. a cited calendar event is bound to one original read, whose immutable request supplies the calendar id. a source chip’s ordinal has meaning only within its reply and grant. these are application contracts across structured evidence, outside ordinary foreign keys. [ingress](../../src/jarvis/messages.py) · [journal](../../src/jarvis/native_journal.py) · [subscriber](../../src/jarvis/antigravity_personal.py) · [citation binding](../../src/jarvis/citation_sources.py)

schema 0033 removed the subscriber’s second tool receipt after checking typed rpc identity and wire equivalence. schema 0034 removed the stored attachment source digest and retained uniqueness in an expression index. this inventory identifies the relational keys and the principal json boundaries. the validity of other release-specific json variants and historical rows remains open. [subscriber receipt](https://github.com/NielsdaWheelz/jarvis/pull/214) · [attachment index](https://github.com/NielsdaWheelz/jarvis/pull/232)

at schema 0035, web submission is the sole writer of both subscriber digests. one transaction sets the message’s replay digest and the turn’s digest, which is copied into the native attempt at arm. the runtime role can update the turn digest and lacks update permission on message home. in a synthetic stopped-preflight and live-settlement comparison, changing only the turn digest blocked settlement. using the message digest instead admitted settlement and published one reply. changing or removing only the message digest reversed those results. keep the turn witness. dropping it saves no query and one 64-character value per turn, and would require checking every stored pair before changing the snapshot schema. [submission](../../src/jarvis/messages.py) · [settlement](../../src/jarvis/antigravity_personal.py) · [stopped admission](../../src/jarvis/native_cutover.py)

## candidates and verification gaps

- the 400 ms first-response requirement is still open. a verified linux release produced its first parked inventory in 435 ms under load. four editions took 764 ms from a fresh android process in one controlled sample. target-handset repeat measurements are outstanding. [operator measurements](operator-startup.md) · [edition first frame](android-edition-first-frame.md) · [cold share recovery](android-share-recovery-latency.md)
- removing an action decoder requires checking for unresolved historical effects before retiring its recovery path. an uncertain outcome cannot authorize a second send. [action store](../../src/jarvis/actions.py)
- the release workstation checks the chosen commit, tree and lock against the installed release. the target owns the stopped observation and its exact rehearsal receipt. migration and host publication each cross a boundary where the target must observe the database again. historical cutover sidecars travel to the matching installed target.
- each sliced review must trace entity identity from origin through storage and return to the user. the repository-wide identity and invariant inventories, latency measurements and state-machine checks remain incomplete. close this issue when each slice has a verified contract, a measured before/after count and traceable outcomes, and the remaining code and size have been reconciled with the target.
