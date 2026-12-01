# universal memory: implementation contract

[adr 0098](decisions/0098-conversation-capture.md) owns the prospective
conversation admission rules, native checkpoint proofs, main built-in observations
and nexus export cut. its narrower scope supersedes the capture rules below for
new admissions when installed. older evidence retains its original scope.

[adr 0102](decisions/0102-historical-capture-cleanup.md) applies that boundary
to historical external tools at schema `0021`. numeric addresses from the old
archive report retirement. surviving original ids reopen. removed originals
retain only their ids and event addresses outside the active tree and search.

[adr 0092](decisions/0092-memory-freshness.md) owns the post-web-home cut for
startup selection, view paging and online embedding ownership.
[adr 0086](decisions/0086-native-recovery-and-memory-availability.md) owns
independent serving, private search and stopped maintenance ownership. this
document continues to own archive, retrieval and readiness semantics.

finite target exception: [adr 0077](decisions/0077-production-acceptance-and-fresh-reset.md),
reordered by [fresh-corpus adr 0078](decisions/0078-fresh-corpus-first-acceptance.md), authorizes
the owner's preliminary reset → real journey → final reset, clearing central
history including other agents' admitted originals/notes at both resets.
[f2](runtime-reliability-and-integration.md#e-fresh-history-resets)
owns coordinated canonical/archive clearing, fresh native cuts and any active
nexus-export disposition. preserve original source chats and existing runtime
append-only guards; add no deletion tool or general reset protocol. both resets
remain pending. the normal contract and prior evidence below remain unchanged.

owner-approved contract; jarvis and the online native fleet are installed and
qualified with the explicit profile deferrals recorded below.
reconciled with the native
runtime and owner-chat client on 2026-10-09; that baseline's source implementation
and isolated qualification are complete. the 2026-10-13
[repair evidence](#memory-repair-source-candidate) records that candidate's pins
and then-open qualification. [adr 0070](decisions/0070-nexus-capture-and-memory-delivery.md)
adopts the 2026-11-14 [completion contract](memory-delivery.md): future-only nexus
capture, compactor content repair and current functional integration/live proof.
that delta is implemented and isolated functional proof passes; see the
[completion evidence](#memory-completion-source-qualification). the
[native rollout source qualification](#native-memory-rollout-source-qualification)
resolves the dependency audit and qualifies adr 0072's source amendments.
the [installed receipts](#native-memory-installed-qualification) qualify the online
rollout with named profile deferrals; nexus and arch are deferred.
[SPEC.md](../SPEC.md) adopts this current contract; implementers need not reconstruct
the amendment history. [adr 0063](decisions/0063-simplify-memory-policy-and-retrieval.md)
records the simplification; [adr 0066](decisions/0066-optchat-memory-adoption.md)
adds automatic jarvis orientation over all admitted history, replaces selective
automatic note extraction with chronological compression and retains associative
dreaming seeded by new archive material and retained direct notes. a standalone
memory library, hosted by jarvis, owns archive/tree/view and search/navigation.
bounded source parts and notes are leaves in one shared arrival-ordered binary
tree, with source dates retained separately. jarvis starts fresh top-level turns;
native codex/claude/nexus chats keep their own context management. tool-result
archive text uses a permanent 30,000-character head/tail cap. the core memory
contracts are settled here. nexus access is limited to the owner's chats;
[adr 0067](decisions/0067-nexus-owner-chat-memory.md) settles its distinct client,
account attribution and processor grants; adr 0070 adds capture without adding
a native lane. the current native rollout includes eighteen native lanes plus
jarvis, including each host's separate `claude-work2` account. the bounded nexus
[consumer handoff](nexus-memory-client.md) separates source integration from
private provisioning. earlier adrs retain the rationale. section 12 records
current evidence and remaining work; delivery order lives in the
[single roadmap and plan](implementation-plan.md).

the [focused repair contract](memory-repairs.md) owns the 2026-10-13 corrections
to presentation/cache, native attachments/stable prefixes and nexus failure/build
handling, including the single revised native codec and temporary qualification.
it supersedes affected details below without changing the memory architecture.

MUST, SHOULD and MAY carry SPEC's meaning. requirements below are MUST unless
marked otherwise. the capture latency is a SHOULD target.

## 1. outcome and scope

one memory library hosted on devbox serves jarvis, codex/claude profiles and nexus.
native capture and nexus's distinct source retain separate admission/transport
contracts; client access alone authorizes neither. retained conversation evidence in
`source_record` and its chronological summary tree carry conversational memory. explicit and preserved
notes in `memory_log` retain their append/attribution contracts. new dream
syntheses are attributed notes in that same store and enter the shared tree;
existing `memory_summary` rows remain preserved legacy data, not a new-output path.
associative dreaming is a distinct jarvis-owned function required in the first
memory delivery. `message` remains jarvis's canonical
conversation history. personal/work labels describe origin; they never partition
recall.

- one stateless collector per machine uploads new events while conversations are
  active. native history is the local durable source; no spool or local database.
- nexus commits a future-only terminal snapshot and temporary pending export
  with its canonical turn. retry delivers it after outages/deletion; verified
  central acknowledgement permits removal. no edit/version/delete sync or old
  history import. exact source/schema/api rules live in [memory delivery](memory-delivery.md).
- chronological compression replaces the selective rememberer. public leaves are
  bounded source parts or explicit notes; one binary tree and persisted views
  supply orientation and navigation. associative dreaming starts
  automatically from new archive material and retained explicit notes. exact
  input is a bounded tree view of new eligible material since successful progress,
  plus the older random sample. nightly idle dreaming appends synthesis notes
  quietly, without starting a turn. section 5 defines its bounds, progress and
  closed output/reference contract.
- [orientation-first adr 0078](decisions/0078-memory-orientation-first.md) adopts orientation-first
  guidance: use the supplied view, zoom relevant discussions and search when no
  useful route remains. jarvis already receives automatic orientation; nexus's
  owner-chat target does too. native sessions read the paged view at startup
  within existing grants, retaining their native context management. admitted,
  connected clients can save useful nonredundant notes through the same append
  as main. remove the recaller and automatic pre-input search.
- the standalone library owns archive, tree, views, compression and retrieval;
  jarvis supplies normalized admitted input, inference/embedding execution,
  scheduling and mcp/http. reuse postgres/pgvector, the bounded kernel, llm-tools,
  provider-runtime and jarvis's existing process, lock and admission controls.
  no second daemon, backend framework or workflow engine. search merges keyword and
  semantic ranks deterministically; learned reranking is deferred.
- preserve commits; permit bounded recomputation. dreamer inference
  and dreamer reads are disposable. main's durable native evidence, effect
  recovery and direct-save idempotency remain intact. current-owner permits
  govern cognition; there is no paid-capacity accounting.

retain owner, assistant and delivered peer speech, eligible attachment references
and exposed text, and reference-only context. after the [conversation capture
cut](decisions/0098-conversation-capture.md#product-contract), ordinary raw
tools enter only through jarvis main. exclude reasoning and binary originals.
archive records and notes are append-only. corrections append. summaries, vectors
and indexes are derived. source deletion can lose anything still uncaptured.

mail enters through jarvis’s own observations under the archive result limit.
mailbox backfill and wholesale inbox capture remain outside this contract.

for attachments, retain text already exposed by the native conversation and its
source reference, within the ordinary bounds for that event kind. preserve the
provider's full/partial/absent text indication; do not infer that exposed text
reconstructs an entire document. this adds no download, ocr or binary-copy step.
captured text remains searchable after source loss; unexposed text, images and
layout still depend on access to the original. durable originals and image/document
access belong to the planned attachment delivery, outside this memory delivery.

pre-cut worker histories keep their original addresses. new proven worker
sessions retain private traces at their source. preserve what reached an admitted
parent as attributed speech, including an excerpt if that is all the parent
received. main may also retain its tool carrier. these two records describe one
delivery. compression and retrieval must preserve that relationship.

apply a 30,000-character head/tail cap to each archived result and each newly
captured jarvis main built-in call’s arguments. retain roughly equal head and
tail portions and count the kind-specific omission marker inside the limit. keep
the tool name, call id and omitted-character count for built-in calls. retain the
native source reference.
characters are unicode code points in valid utf-8 text. content below the cap
remains intact. identity/digest binds the native event before suppression; the
archive exposes exactly which text it retained. omitted middle text is unavailable
to archive search/zoom. this lowers storage/compression cost; it cannot restore
text the provider already omitted. canonical action/read recovery receipts and
active-model observation bounds remain separate. apply this capture policy only
to newly captured records; existing immutable history is not pruned.
compressing archive material does not reduce original storage; cumulative growth is
unbounded. changing this retention policy requires an explicit later decision.

target: discovered changes commit within 60 seconds while their dependencies are
available. metadata misses wait for the initially hourly revisit. compaction runs
serially when idle or required by strict maintenance preparation. main does not
wait under adr 0081; dreaming consumes ready seeds under adr 0082. no compression latency or
complete fleet capture is promised.
live qualification records native completion, discovery, archive commit and exact
readback separately. a short discovery-to-commit interval does not excuse a long
undiscovered interval; do not present either measurement as the other.

prerequisite: [claude transcript retention](issues/claude-transcript-retention.md).
[deferred work](implementation-plan.md#deferred-from-universal-memory): historical import
(including old jarvis history/provenance and legacy codex homes), off-machine
backup and disabling native automatic memory. also outside this slice: hooks,
context injection, binary storage, web-chat exports, dashboards, domain schemas,
account migration and actions triggered by archived text. the orientation decision's automatic
nexus view and native startup reads supersede the earlier external-orientation
deferral; hooks and forced native context replacement remain excluded.

### automatic historical orientation

accepted scope under adr 0066, refined by adr 0081: fresh jarvis context includes
a bounded fitting ready prefix from the shared tree, with actual coverage and
admitted backlog. construction still covers all admitted sources, including
jarvis conversation, captured codex/claude fleet conversations and explicit notes
with their submission provenance. origin labels never filter that eligibility.
automatic orientation can remain stale or empty indefinitely. every
included source competes for finite view space; busy native work may make older
personal/scientific material coarser. representation does not guarantee retention
of every fact in summary text; original evidence remains independently accessible.

the scope is retained evidence, not uncaptured native prefixes or absent history.
admission, activation boundaries and deferred historical import remain unchanged.
revocation still stops new capture/saves, not representation or processing of
material already admitted into the retained corpus.
canonical requests, original tool/action receipts and current authority are not
replaced by compressed history. retrieved/represented text remains evidence.

all admitted captured events and authored notes, including dream syntheses, enter
one shared tree and use one
view/allocation policy. do not add per-conversation trees, a separate conversation
overview or a note-grouping hierarchy. retain original conversation identity,
lane, authorship and source provenance for attribution, search and reopening.
adjacent ranges can mix unrelated conversations; busy sources can make other
history coarser. section 5 defines binary ranges and batched view allocation.

order originals by first admission into the central retained corpus. each new
event's bounded parts receive consecutive immutable leaf positions in source
order; a new note receives one. retain event order within uploads and serialize
simultaneous admissions. duplicates/retries create no additional positions.
late captures append rather than insert into older ranges. preserve the logical
event identity separately; tree age/span counts parts/notes. section 4 owns the
position-to-original mapping and transaction contract.

retain source occurrence dates separately from central receipt time. tree recency
means when jarvis learned material, not necessarily when it happened; old material
arriving late receives recent detail. missing dates remain unknown. historical
chronology and instruction precedence depend on actual source evidence and
authority, never arrival order alone; preserve ambiguity where evidence conflicts
or cannot be compared. historical import remains separately deferred.

jarvis reconstructs context for each new top-level turn from a frozen fitting
ready view with explicit coverage and admitted backlog under
[adr 0081](decisions/0081-ready-memory-for-main.md),
exact current requests, operative effect facts and addressable original receipts
under [adr 0086](decisions/0086-native-recovery-and-memory-availability.md). a running turn retains its tool
loop and compatible mid-run steering; a settled turn's native session is not
reused for the next top-level turn. this supersedes cross-turn main-session reuse
only when this target is implemented. it does not reset codex/claude/nexus sessions
or replace their native compaction. tree compression continues in the background.
historical orientation is bounded; a single long running turn still has provider
context limits. current authority and effect recovery never depend on summaries.

### orientation lifecycle and outages

the shared library owns affirmative guidance and tool documentation. jarvis main
and nexus consume `universal_memory.tools.ORIENTATION_GUIDANCE`; the mcp server
and native-profile instruction consume `NATIVE_ORIENTATION_GUIDANCE`, which
includes it plus native lifecycle and note guidance. fleet configuration retains
an exact checked-in snapshot with its immutable upstream revision; it does not
maintain a second wording policy. each consumer records source adoption separately
from installed acceptance.

orient from the complete ready prefix and recent verbatim exchanges before
seeking remembered context elsewhere. each recent quote shows its source time
or clock warning, its source role and the references of its displayed parts.
when history matters, zoom the relevant discussion; if no useful route is visible
or navigation leaves a gap, use the existing keyword/semantic search. no irrelevant
zooms, fixed call count or manual tree merges. open originals when wording,
attribution, chronology or disagreement matters. a leaf is only one source part:
use its `full_event` selector with open, then the same selector and returned
cursor until exhausted for complete retained originals. preserve missing records,
body references, attachment availability and tool-result omission markers/counts.
exhausted pages mean all retained parts, not recovery of absent source text.

use remembered user preferences and decisions as default working knowledge unless
corrected or stale. retain stated reasons, uncertainty and disagreement; distinguish
owner statements from quotations, hypotheses and agent syntheses. check originals
when a correction's scope or attribution is unclear. late capture cannot overturn
a correction merely by arriving later. memory supplies no new permission;
canonical requests and effect receipts remain operative. use current observations
for changing external facts when the task depends on them.

| consumer / boundary | behavior |
| --- | --- |
| jarvis top-level turn | after canonical publication, freeze the fitting ready prefix, its coverage and admitted bound under [adr 0081](decisions/0081-ready-memory-for-main.md). an unbuilt tail permits dispatch. a publication or view read failure blocks dispatch with requests and receipts preserved. the view stays fixed through steering. |
| nexus owner-chat top-level turn | target automatic complete ready-view injection under existing owner/processor grants. its consumer contract owns exact context budgeting. typed memory outages permit continued independent chat with an explicit unavailable notice; never silently inject a partial view or treat failure as empty history. |
| native startup or resume | before substantive fresh-session work, read all pages of one frozen ready view unless usable completed orientation is inherited. resume a partial read with its same cursor; on `stale_view`, restart and discard the old snapshot's pages. |
| native compaction / inherited child | preserve completed orientation, relevant provenance and coverage limitations in the native handoff. reuse it while useful; reread when absent or insufficient. no mandatory refresh after every tool, steering input or compaction. |
| fresh child | orient within existing memory grants when it lacks inherited orientation. an ungranted child uses supplied context and reports material gaps; no new grants, recursive orchestration or claim to have read memory. isolated compactor/dreamer roles retain their existing inputs and valid zero-tool completion. |
| external outage | unavailable, forbidden, rate-limited, interrupted or repeatedly stale reads leave orientation incomplete. continue work supported by current context, disclose relevant gaps and defer conclusions requiring missing history. retry when relevant and service access permits; no busy retry loop, empty-history claim or lexical-only search fallback. |

complete external orientation covers `[0,through)` of one ready snapshot after
its cursor is exhausted. `admitted_through` may be greater; report that backlog
when material. neither bound proves all source conversations have been captured:
pre-admission capture lag remains unknown. clients neither wait for nor perform
shared-tree compaction. provider-native compaction remains provider-owned; the
host alone merges the shared tree. no client orientation ledger, cache service,
hook or replacement context manager is added.

save useful durable conclusions and reasons that automatic capture would
otherwise miss, with existing admission and receipt semantics. avoid transcript
copies and re-saving retrieved memory. delegated work's parent integrates shared
conclusions; children return findings rather than independently duplicating the
same note. this guidance creates no note quota or mandatory save per turn.

remaining work is the named profile deferrals and later arch/nexus provisioning
and activation. the online memory rollout is qualified. durable attachment
originals are a separate delivery. section 12 identifies exact source and installed
receipts; the roadmap owns delivery order.

## 2. ownership and admission

| concept / owner | contract |
| --- | --- |
| lane | declared native home identified by `(machine, account)`, never a path; twenty-four possible native lanes ({macbook, arch, devbox, desktop} × {codex-personal, codex-work, codex-work2, claude-personal, claude-work, claude-work2}) plus `(devbox, jarvis)` |
| nexus client/source | one optional `nexus-owner` backend client for a configured viewer; librarian reads/notes and separately admitted durable source capture; no native lane or automated-helper tool grant |
| conversation | native `(provider, native_id)` with first-report lane ownership, jarvis's configured-channel conversation, or nexus's configured owner transcript with explicit source identity |
| event / part | complete persisted native item, never a streaming delta / one central text chunk of at most 8,000 utf-8 bytes |
| public leaf | one bounded source part or explicit note, with its canonical source reference; event identity survives splitting |
| checkpoint | native last accounted-for event/digest, or nexus last complete export/envelope digest; activation boundary is separate and immutable |
| provider-runtime | read-only native enumeration/codecs, stable identities, internal-session and memory-tool recognition |
| dev-server | collector units, private port, credentials, profile mcp configuration/instruction, nexus client/publisher configuration, claude retention |
| memory library | postgres archive, tree, persisted views, compression tasks/results, navigation/search and memory-local progress; no jarvis imports or service-specific authority |
| jarvis | admission, collectors/native publication, inference/embedding execution, scheduling, dreaming, mcp/http and operational integration; hosts the library |
| kernel / llm-tools | bounded model protocol, transient or durable decisions as selected by host, tool execution/recorder contracts |
| skid | no new responsibility in this slice |

[adr 0067](decisions/0067-nexus-owner-chat-memory.md) settles nexus's distinct
owner-chat client and note attribution. the optional `nexus_client` declaration
contains `client="nexus-owner"`, canonical `owner_user_id`, controller/sharing
authorization, `admit`, `connect`, `capture`, client `bearer_sha256` and nullable
upload-only `capture_bearer_sha256`. defaults deny; nexus adds no lane to the
nineteen native/jarvis lanes. notes require `admit && connect`; capture requires
`admit && capture`.
reads require `connect`. the two credentials have disjoint scopes. recipients
may include `nexus-owner`; `processors.nexus_model_processors` is a bounded list
of existing nexus processor-chain labels, empty by default and covered by the
same declaration digest. nexus grants tools only for completely declared selected
chains. credentials and the owner uuid are private deployment configuration.

### global policy and agent discretion

shared policy is global. library constants own memory bounds, tree/view policy and
ranking; jarvis `settings.py` owns deployment settings and `definitions.py` builds
role plans. reuse existing names/validators
where their meaning matches; remove superseded copies rather than wrapping them.
no per-machine, provider, profile or client tuning of this memory policy.

construct one settings object, embedding client/http pool and memory-library
instance/read pool in the existing composition root, and pass those same
instances to main, dreamer, mcp and background work. clients receive generated
configuration from the common declaration. use the existing deployment lock,
serial dispatch lane, current-owner permits and execution-budget factory. shared
resources have deployment-wide owners and limits; no separate allowance per
agent or profile. do not build a second scheduler, quota framework or registry.

provenance, lane permissions, conversation progress and invocation receipts remain
facts about their subjects. each run still receives its own fresh `BudgetState`
from the shared policy and frozen plan. different capability grants narrow that
policy; they do not create independent admission allowances. mutable conversations,
transactions and run state must not become import-time singletons.

agents receive context, tools, a goal and quality constraints, then choose their
steps within the orientation lifecycle above. no mandatory first search, minimum
search count, fixed query sequence or
fixed research/delegation procedure. this applies to main and internal roles,
including seed-only or empty dreamer completion. retain host-owned protocol,
permissions, current-owner grounding, approval, output validation and atomic
commit preconditions: those define valid effects, not how an agent reasons.

### admission and connection

one deployment declaration names the corpus's recipients and processors. each lane
records its controller, authorization to share with that declaration, `admit` and
`connect`. do not repeat a recipient matrix per lane. named processors include
jarvis's openai embedding project, its codex account and the declared nexus chat
processor chains. this slice introduces
no additional model processor for ranking.

- default deny: unresolved or undeclared lanes stay disabled. `admit` permits
  capture/processing; `connect` permits reading the entire admitted corpus.
  neither implies the other. external save requires both, even on retry.
- every connected client may receive every admitted source. startup validates
  every admitted lane's recorded sharing authorization against the common
  declaration. changing recipients requires corresponding authorization; the
  owner's declaration cannot confer permission absent from an account controller.
- jarvis's discord and connector observations are sources too. jarvis reads the
  corpus as its infrastructure; internal saves require jarvis lane admission,
  without a client bearer or `connect`.
- the service enforces these switches. collectors inspect only admitted homes.
  pending lanes permit content-free baseline enumeration; ordinary capture needs
  a postgres activation receipt matching the provider. direct saves need neither
  activation nor a captured conversation.
- configuration changes are stopped maintenance. revoking admission stops new
  capture/saves, not storage, recall or processing of existing material.
  re-admission retains original activation and progress.
- same-user processes can read other profiles' credentials. lane identity and
  connection controls bind honest clients, not hostile processes under that uid.

### automatic native activation

`GET /v1/memory/lanes` returns this host's admitted lanes as `pending` or `active`.
a pending lane authorizes content-free enumeration and stable-prefix head reads,
not transcript upload. its collector obtains one complete stable inventory of
EVERY existing non-internal identity, including idle/archived ones. under
[adr 0073](decisions/0073-per-conversation-memory-baselines.md), readable stable
prefixes receive their heads; unreadable or unstable entries retain an explicit
baseline_error. a null head without an error means a known empty prefix. never
omit an unreadable identity or skip an unfinished item to reach a later head.
include provider/lane, codec revision, sample interval and enumeration metadata,
without text; exclude internal sessions before reading heads.

reuse `POST /v1/memory/sync` with a closed `activate` variant carrying the entire
inventory in one request within the shared 16-mib encoded-body bound. no partial
activation pages, temporary file, separate command, staging table or stopped
jarvis. ordinary sync pages and ingest still require an active receipt.

the service validates capture-bearer ownership, current admission, provider and
contract revision. one transaction commits the lane receipt and all conversation
baselines, including pending entries. a complete empty lane succeeds; incomplete
identity coverage, ambiguous classification or oversized inventories commit
nothing. one conversation's head failure does not block healthy conversations.
if already active, return its original receipt
without changing any boundary. foreign-owned conversations are reported, never
reassigned. use the ordinary fenced writer; no additional activation lock.

before-commit failure permits a fresh inventory and therefore a later eventual
cut. after-commit lost receipts are resolved by fetching lane state or retrying;
never re-baseline an active lane. if native pagination cannot establish complete
identity coverage, leave the lane pending until a complete inventory is possible.
an active or changing conversation may instead retain a pending baseline. the
server does not infer completeness from a timestamp.

new events after each sampled head remain eligible. conversations created after
the inventory snapshot are captured from their beginning on ordinary discovery.
established conversations retain immutable `capture_after_event_id`, including
null for a known empty prefix. pending conversations cannot ingest. the collector
retries their read-only `archive_head` independently of other conversations;
`POST /v1/memory/sync` accepts a closed `baseline` request with conversation id,
head, baseline_error and observation time. the first successful observation
atomically establishes its cut and `captured_from`; repeated resolution returns
the established receipt unchanged. repeated failures preserve the pending entry.
native timestamps never filter eligibility. activity before a pending
conversation's eventual cut remains excluded, even if it occurred after lane
activation. complete identity coverage prevents an old blocked conversation from
later masquerading as a new one. no history backfill or reset is authorized.

## 3. native capture

### provider contract

[adr 0103](decisions/0103-codex-history-admission.md) specifies the
post-cleanup policy for selected-history capture on macbook codex-work.
a confirmed missing checkpoint allows a reread from the original cut.

[adr 0098](decisions/0098-conversation-capture.md#b-native-transport-and-storage)
replaces the producer and collector wire with accounted native occurrences.
proven workers have identity-only inventory, including historical parked or
pending rows. active external chats omit memory-tool references and admit only
source-proven conversational deliveries from tools. the native ids, physical
parser bounds and direct-origin proofs below continue to govern ordinary events.
collectors still pay to read and hash excluded tools for cursor integrity. an
oversized physical record can still park an otherwise eligible conversation.

provider-runtime exposes closed read-only operations per home. names are the
target public contract:

```text
archive_capabilities(home)
  -> {provider_version, enumerate, read, internal_marking,
      memory_tool_recognition, child_result_recognition}
archive_list(home, page?, with_heads=false)
  -> {conversations: [{native_id, relation?, parent_native_id?, inherited_through?,
       working_directory?, created_at, updated_at, archived, internal,
       head_event_id?, head_error?}],
      next_page?, complete, observed_at}
archive_head(home, native_id)
  -> {head_event_id?, observed_at}
archive_read(home, native_id, after?, from_event_id?)
  -> {events, next?, caught_up, observed_at}
```

- native codecs belong to provider-runtime alone. claude history is its jsonl
  transcript files, the only claude history surface. codex history is read through
  the host's installed codex app-server with read-only thread and item methods
  (`thread/list`, `thread/read`, `thread/turns/list`, `thread/items/list`), never
  by resuming or subscribing. validate the native fields consumed by the mapping: identity, role/attribution,
  content, parentage, reasoning exclusion and tool origin. missing, malformed or
  ambiguous required semantics fail the conversation as `unsupported`; an unknown
  event kind becomes an explicit `gap` with reason `unsupported`. ignore unrelated
  additive diagnostic/transport fields on recognized records. do not copy unknown
  fields into text, infer an author or relax internal-session/memory-tool detection.
  normalized capture wire schemas remain closed. no native version gate (adr 0042);
  provider versions are diagnostic. no parser outside provider-runtime, screen
  capture or resumed-thread read.
- enumeration covers archived, child, subagent and exec conversations and
  conversations with no live process. `complete` means one listing returned every
  page successfully; an incomplete or failed listing cannot prove absence.
  for `with_heads=true`, completeness additionally guarantees no conversation
  belonging to the inventory snapshot was missed by changing pagination. if the
  provider cannot establish this, return incomplete and leave activation pending
  until complete identity coverage is possible. active conversations need not
  stop identity enumeration. `with_heads` is for activation: every non-internal
  entry has either a stable prefix head (null for a proved empty prefix), or a
  null head plus a closed `head_error`. unreadable, active or changing histories
  become pending baselines; ambiguous identity or internal classification still
  fails the inventory. `archive_head` applies the same stable-head read to one
  identity and raises the same closed errors on failure. internal entries carry
  identity and marker only. `relation` is `child` or `fork`. a fork reports its last inherited
  event as `inherited_through` when native evidence identifies it. native ancestry
  alone must not automatically exclude that prefix: jarvis must prove that its
  corresponding complete originals are already retained centrally. absent or
  uncertain lineage/coverage means capture the eligible available prefix from
  the admitted fork. never infer duplication from similar text, read an unadmitted
  parent or bypass the fork's own activation/checkpoint boundary. a parent row/head
  alone is not proof. previously retained copies remain immutable if originals
  arrive later. provider-runtime owns native inheritance evidence; jarvis owns
  retained-coverage proof and omission. keep `archive_read` unchanged: it emits all
  eligible events, without automatic inherited-prefix exclusion. each proven
  inherited event may carry the closed `inherited_origin` object defined in
  section 4. it names an exact same-provider native original and its pre-redaction
  digest; it is not a prose-similarity claim or permission to read that parent.
  unknown lineage carries no proof. the fork event's own digest binds its native
  capture-relevant lineage; its origin digest remains distinct.
- internal conversations are marked and never read: jarvis cognition sessions
  and provider bookkeeping threads such as codex memory consolidation. jarvis
  cognition is marked at creation, before its first turn persists (codex
  `threadSource`; a launcher-chosen claude session id recorded before launch), or
  uses sessions that never persist. marking is trusted only as an honest
  same-user client. until qualified, the devbox codex-personal lane, which hosts
  jarvis cognition, stays unadmitted.
- event ids are stable and never reused for different content. where native
  storage lacks stable ids (codex legacy-mode threads), provider-runtime derives
  them deterministically from the canonical capture-relevant projection so that
  changing earlier captured content changes later derived ids, or reports the
  conversation `unsupported`. ignored provider metadata cannot change these ids.
- every event carries `native_digest` over its canonical capture-relevant
  projection BEFORE secret redaction, plus its native time and parent reference.
  exclude ignored diagnostic/transport fields from this digest too, so harmless
  additions cannot cause false `source_conflict`. captured content, identity,
  attribution and source-relevant metadata remain bound; codec/projection changes
  require an explicit contract revision.
- `after` is the immutable activation boundary, exclusive; null means beginning.
  `from_event_id` is the mutable checkpoint event, always reread inclusively.
  a valid checkpoint takes precedence; `after` applies before the first commit.
  an absent checkpoint event fails
  `history_changed`; without a checkpoint, an absent non-null activation boundary
  fails `activation_boundary_lost` and parks capture for operator repair.
  [adr 0089](decisions/0089-native-capture-repair.md) requires corroborated
  absence before either park and owns the claude archive input budgets. neither
  resets activation to current head or imports an earlier prefix. native times
  never filter eligibility. inherited fork copies may be omitted only with the
  native lineage and complete central coverage proof above, during central ingest.
  inheritance never changes the native read's activation/checkpoint starting
  boundary or removes its inclusive checkpoint verification.
- modern codex item paging remains forward and preserves full-prefix validation.
  request at most 100 native items per page under the unchanged 4-mib response
  and structural bounds. if a multi-item response exceeds those bounds, close
  its failed connection and retry the same opaque cursor with fewer items, down
  to one. a failed page emits nothing and advances no position. a single-item
  overflow retains the existing error. normalize each successful page in native
  order and stop at an unfinished item before validating later item bodies.
  identities, digests, checkpoint checks and capture boundaries are unchanged;
  there is no aggregate-history reader or larger-response escape path. legacy
  full-turn pages remain unchanged. this reduces native round trips; it does not
  eliminate full-prefix decoding or bound elapsed fresh-baseline time.
- an event whose native parent is not the preceding event, as after a claude
  rewind, is preceded by a `revision` event with reason `branch`. abandoned
  branches stay archived.
- `caught_up` means the paged read exhausted the complete stable native prefix
  observed when that read began. unfinished or mutable native items await a later
  read; the cursor cannot skip them. reasoning items are removed before events
  are emitted.
- supplied instructions, environment context, native compaction/replacement
  history and recognized `other` context are reference-only `context` events,
  never fresh owner or assistant text. retain context kind, native name/reference
  when exposed, time and provenance, with the native conversation/event identity
  as a reference even when no external target exists. do not retain context prose,
  snippets, body-derived summaries or inferred contents. compute native identity/
  digest over the complete capture-relevant native event before suppressing its
  body. these reference events remain inputs to the shared tree. their exact
  former wording is unavailable centrally; a changed/deleted file or transcript
  can make their body unrecoverable. references grant no current-policy authority,
  native replay or filesystem read. hidden reasoning remains entirely excluded.
- main’s bound memory tools have content-free references, including valid
  submission/note ids where available. external native and nexus memory-tool
  wrappers disappear at the prospective cut. explicit note admission remains
  independent. extract conversational worker reports under
  [the native evidence rules](decisions/0098-conversation-capture.md#a-native-conversation-evidence).
- `unavailable`, `unsupported`, `event_too_large`, `history_changed`,
  `activation_boundary_lost` and `source_conflict` are errors, never empty history.
  missing evidence the codec can detect, such as a referenced tool-result file
  that no longer exists, is a `gap` event.

### collector and normalization

one supervised collector per host runs as the owner (launchd on macbook, systemd
user units on arch/devbox). use a jarvis package entry point pinned to the central
release. no database credentials, inference, concurrent capture workers or durable
local state. discovery cycles do not overlap; the shared nominal interval and
content-slice budget are 30 seconds.

1. fetch `GET /v1/memory/lanes` and validate admission and the contract revision.
   ordinary discovery/capture uses only active lanes; no unadmitted home is read.
2. perform metadata enumeration and all ordinary `POST /v1/memory/sync` pages
   for every active home BEFORE any conversation content read or head repair.
   collect fresh validated central receipts for this cycle. receipts contain
   ownership, immutable cut, pending baseline error, checkpoint/digest, capture
   error and last successful read. copied conversations remain `foreign`; only
   complete listings stamp `last_inventory_at`. incomplete/failed listings never
   establish absence. one unavailable home does not suppress other active homes.
3. start a 30-second content slice after discovery. alternate a ready candidate
   with recent native activity and the globally oldest waiting candidate,
   including pending baselines. keep the alternation across cycles. scheduling
   age starts at first discovery and advances after every attempt, including
   failure; metadata changes never reset it. native dates and hints choose work,
   never eligibility. later arrivals cannot repeatedly displace older work in
   the fairness slots. use at most one operation per conversation in this cycle;
   rebuild candidates from fresh receipts on the next cycle. this supersedes
   draining the whole fleet before a conversation can receive another quantum.
4. a pending baseline's operation is `archive_head` plus its canonical sync
   transition. it remains eligible regardless of unchanged native hints. a
   successful repair consumes this quantum; capture starts on a later cycle from
   the returned canonical cut. ready conversations use native update hints and
   the initially hourly revisit; on restart all eligible conversations are
   candidates. only an actual caught-up read permits unchanged-hint suppression.
   discard hints for parked/foreign rows. parking is not caught-up success and
   must not suppress a later explicit operator retry.
5. read inclusively from the stored checkpoint, or exclusively after activation
   before the first commit. verify its native digest and upload complete events
   in order. an empty caught-up request verifies the checkpoint too. finish the
   current operation even if the slice expires; never cancel a read to pretend
   progress, reset a boundary or manufacture `caught_up`.
6. after active work, attempt at most one pending lane's existing atomic
   activation. rotate across pending lanes and advance even on failure. this
   remains an indivisible full head inventory, outside the content slice; it
   must not run before active-home discovery. no incremental activation scheme
   or new checkpoint is introduced.

the trade-off is more frequent metadata work and slower background sweep
completion in exchange for prompt discovery and fair capture of recent activity.
one native operation, metadata enumeration or initial activation can still take
longer than 30 seconds; this is cooperative scheduling, not a hard elapsed-time
guarantee. keep pending/parked work explicit and report measured discovery and
capture delays separately.

normalize whole events with the existing unmistakable-secret matcher (private
keys/known token prefixes), extended with `jmem_`. share this matcher with note
validation; add no broad heuristic. replace matched spans with `[secret omitted]`
and count them in `secret_omissions`. preserve all other wording and provenance.
for `context`, suppress the body after binding native identity/digest; retain only
the closed reference metadata and any matched-reference omission count. context
`text` is empty; no quoted prose or generated summary substitutes for the body.
apply section 1's cap to `tool_result` text and main built-in call arguments
after native identity/digest binding and secret normalization, before archive
queuing, the normalized-event limit and part splitting. the declared marker
and omission count describe this
deliberate loss; do not claim complete native text. suppression does not weaken
native parser/transport bounds or change canonical execution/recovery receipts.
the service, not the transport, splits accepted text into 8,000-byte utf-8 parts.

an incomplete listing or transient native/network failure retries on a later
sweep. confirm an omitted known conversation by direct native read before reporting
`native_missing`. do not manufacture per-absence interval records: status reports
the parked conversation. codec-detected missing items still produce `gap` records.

unexpected rewrites, changed identity/content, missing history and oversized events
park that conversation with a content-free reason. preserve archive, checkpoint
and activation boundary. **no automatic checkpoint reset or historical replay.**
a normal appended branch may carry a `revision` marker, but cannot authorize
reading past an absent checkpoint. repair and explicit retry are in section 8.

### atomic event upload

`POST /v1/memory/ingest` accepts either:

- an event batch: conversation, expected checkpoint, reread checkpoint native
  digest when present, ordered complete normalized events, `caught_up`,
  `observed_at` and collector contract revision; or
- an error report: conversation, expected checkpoint, collector contract revision
  and a closed permanent reason
  (`native_missing`, `unsupported`, `event_too_large`, `history_changed`,
  `activation_boundary_lost`, `source_conflict`). no prose or cursor movement.

validate admission, activation, ownership and revision. reject event batches while
`baseline_error` or `capture_error` is set. compare the expected checkpoint; mismatch returns `stale_checkpoint`, prompting a fresh central read.
the reread checkpoint is proof only, omitted from the new-event payload; verify
its native digest against `source_conversation.checkpoint_native_digest`, which
does not depend on a source row for the checkpoint event. in one transaction,
validate identities/digests, checking an already retained fork-local conversation/
event identity before considering omission. a matching retained event remains
canonical; changed same-id content fails the whole batch as `source_conflict`,
even if an origin match could permit omission. account for each new ordered
eligible event by complete original insertion or verified inherited-copy omission.
omission requires
direct lookup of the proof's same-provider conversation/event and a complete
already committed source-part set with the matching origin digest. missing or
uncertain proof/coverage means ordinary capture. never infer coverage from bare
parentage, timestamps, similar prose, an earlier omission or a transitive alias.
if c proves only b and b's event was omitted, capture c; direct native proof of a
retained a event can omit c. do not build a skip ledger or alias graph.

accepted tracing limit: retained originals and broad native fork parentage suffice.
do not persist a per-occurrence mapping for omitted copies. once native history
disappears, those occurrences are not independently addressable or exactly
reconstructable centrally; their matched originals remain available under their
original identities. broad parentage cannot prove exactly which copies were
supplied or fabricate a missing mapping. no additional inheritance field is
required for an exact-replay guarantee that this memory contract does not make.

insert remaining absent originals as complete source-part sets with consecutive
stored sequences and consecutive central leaf positions for their parts.
advance checkpoint id and its independently stored native digest together to
the last newly accounted-for native event. an all-copy batch can advance with
zero new source rows or leaves: it is new fork-native progress, not a duplicate
submission. empty batches, checkpoint rereads and repeated submissions cannot
select or move a checkpoint. every newly retained original creates at least one
row; a payload-free original uses empty text, `part=0, part_count=1`. a caught-up request also stamps server
`last_read_at`.
there is no client-selected next checkpoint or partially committed event.

an existing event with matching native digest remains canonical despite later
normalization changes. differing content under the same native id fails the whole
batch as `source_conflict`; record its parked status after rollback under the same expected-checkpoint guard. lost responses
are recovered by reading central progress and resending only pending events.
unique identities and atomic insertion prevent duplicate committed records.
error reports use the same admission/ownership/checkpoint checks and change only
`capture_error`. stale reports cannot park a conversation that has advanced.

checked-in limits: **8 mib per complete normalized event**, measured as canonical
utf-8 json including metadata; **64 events and 16 mib actual encoded body per
request**, including envelope and escaping. enforce the body limit before json
decoding. measure normalized events after the explicitly permitted context/tool
suppression; no other automatic crop is permitted. native reader limits remain
separate. postgres `text`/`jsonb` cannot retain nul (`U+0000`): reject a complete
normalized event containing it in retained text or metadata as `unsupported`,
without replacing it, splitting past it or advancing its checkpoint. before
persistence, every proposed source part must also fit the common 65,536-byte
result bound as a complete one-record open page and leaf zoom, including actual
escaping, provenance, continuation and host rendering. the 8 mib event bound
alone cannot prove that: an otherwise valid event can expand to an 85,824-byte
open result. the owner accepted whole-event rejection on 2026-10-09; do not crop
or partially persist it. return `event_too_large` if any part fails this check.
commit valid preceding events, then park without advancing past the rejected
event. when central admission rejects a batch, the collector retries its frozen
events individually in order, stopping at the first rejected event; do not
reread native history or add a local size estimator. this bounded recovery uses
at most 64 extra requests and preserves the ordinary atomic batch path.
repair the codec or deliberately revise the bound before retry.
the same body bound applies to sync, including activation; define it once.
these are provisional resource bounds, not measured optima; no multipart transfer.

outages recover from retained native history. very large events, deletion and
unexpected rewrites can require manual repair or leave capture blocked. status
reports checkpoints, observations, errors and backlog, never completeness through
a timestamp. capture neither waits for compression nor for a conversation to end.

## 4. schema and invariants

memory adds six application tables: three for capture and three for tree/progress.
the native nine plus these six make fifteen; any later work table is separate.
source/note ids are application uuids; tree positions are nonnegative signed
64-bit integers; times are `timestamptz`. every string/json variant is bounded.
generated search columns are physical infrastructure (SPEC section 9).

```text
memory_lane
  machine text, account text            # primary key; jarvis uses (devbox, jarvis)
  provider text                         # codex | claude | jarvis
  activated_at timestamptz              # receipt, not a native time filter
  last_inventory_at timestamptz nullable

source_conversation
  id uuid primary key
  provider text                         # codex | claude | jarvis | nexus
  native_id text
  machine text nullable, account text nullable # native/jarvis lane foreign key
  capture_id uuid nullable              # nexus only; immutable registered source
  relation text nullable                # child | fork
  parent_native_id text nullable
  working_directory text nullable       # as first reported
  captured_from timestamptz             # native sample/discovery, pending resolution, or nexus registration
  capture_after_event_id text nullable  # native head, or nexus message-seq:<boundary>
  baseline_error text nullable          # pending native baseline; null means established
  checkpoint_event_id text nullable
  checkpoint_native_digest text nullable # independent of retained source rows
  last_read_at timestamptz nullable
  capture_error text nullable           # bounded reason code
  unique(provider, native_id)

source_record
  id uuid primary key
  conversation_id uuid references source_conversation
  sequence bigint
  native_event_id text, part integer, part_count integer
  native_digest text
  turn_id text nullable, native_parent_id text nullable
  role text                             # owner | assistant | peer | tool | host | unknown
  kind text                             # see closed kinds below
  attributes jsonb                      # closed per kind
  text text                             # empty when event has no textual payload
  occurred_at timestamptz nullable, received_at timestamptz
  embedding vector(1536) nullable
  unique(conversation_id, sequence)
  unique(conversation_id, native_event_id, part)

memory_log +=
  agent_submission jsonb nullable       # closed host-built object below
  synthesis jsonb nullable              # closed host-built dream attribution below

memory_leaf
  position bigint primary key
  source_record_id uuid unique nullable references source_record
  note_id uuid unique nullable references memory_log
  check exactly one source reference is non-null

memory_node
  level integer, node_index bigint       # primary key; aligned binary geometry
  text text                             # completed nonblank summary, <= 2,048 bytes

memory_state                            # exactly one row
  id integer primary key check id = 1
  leaf_count bigint                     # next position; initially 0
  view_through bigint                   # completed prefix in both saved views
  main_parts jsonb, compact_parts jsonb  # ordered [level, node_index] pairs
  main_shrinking boolean, compact_shrinking boolean
  compaction_error jsonb nullable        # {start, count, code}; no source prose
  dream_through bigint                  # consumed physical prefix; initially 0
  last_nightly_attempt_at timestamptz nullable

message +=
  memory_admitted boolean not null default false
native_attempt +=
  memory_admitted boolean not null default false
```

adr 0070 adds the nexus source variant to this existing table, no seventh memory
table. enforce disjoint shapes: native/jarvis retains its matching lane and null
`capture_id`; nexus has owner uuid as `native_id`, capture id, null native lane,
relation, parent and cwd. nexus checkpoints are `export:<n>` plus envelope digest.
its exact registration, projection and atomic duplicate proof are specified in
[memory delivery](memory-delivery.md#nexus-wire-and-central-archive). the separate
pending export table belongs to nexus's database, never jarvis.

`memory_leaf` is canonical: allocate consecutive positions by advancing
`memory_state.leaf_count` in the SAME transaction as source/checkpoint or note
append. use the existing single writer; no postgres sequence, whose rollback gaps
would break range coverage. retries allocate nothing. event parts remain adjacent.
the singleton starts with empty lists, false flags and zero progress.

`memory_node` and the two saved frontiers are derived. source links come from
`memory_leaf`; child links derive from geometry, without redundant lineage columns.
the library validates levels/ranges against committed leaves, complete children,
and summary byte bounds. frontier lists tile `[0,view_through)` exactly once with
built nodes. `view_through <= leaf_count`; `dream_through <= leaf_count`.
byte counts are computed, not separately stored. no jobs table, node generations,
per-client snapshot rows or background inference journal is added.

`memory_admitted` is an immutable host-stamped publication eligibility bit, not
current authority. actual conversation-message insertion and main-attempt creation
stamp it from jarvis lane admission. invocation call/reply eligibility inherits
its attempt's bit. legacy rows and synthetic `initialize_state` bookkeeping are
false. this distinguishes new admitted material from old rows and disabled periods
without trusting source timestamps. section 9 defines recovery from these rows.

retire `dream_pending`; one physical cursor covers archive and note seeds.
synthesis notes enter the tree/search but are ineligible as new seed material.
indexing, compression and rebuild do not change that fact.

`checkpoint_event_id` and `checkpoint_native_digest` are both null before progress
and both populated afterward, advancing atomically. sync returns this independent
checkpoint evidence. source `sequence` numbers order retained parts; they need not
represent every accounted-for fork-native event. inherited omission saves storage,
compression and attention; the ordinary read/upload still carries copied payloads.

`agent_submission` is SQL null for preserved legacy notes. submitted notes use
one closed tagged variant from adr 0067:

- native/jarvis: `{kind:"native", machine, account, provider, submission_id,
  native_conversation_id}`; the host stamps native lane identity;
- nexus: `{kind:"nexus", client:"nexus-owner", owner_user_id, submission_id,
  native_conversation_id}`; the host stamps its configured authenticated client
  and owner uuid. this is agent authorship, never proof the viewer wrote the note.

tags are required; no untagged compatibility reader exists. `submission_id` is a
canonical uuid, caller-supplied for mcp and host-derived for main. optional
`native_conversation_id` is null or a nonblank string of at most 256 utf-8 bytes;
it is a caller-reported association, not archive evidence. current nexus uses its
account-owned transcript id, `Call.principal`, and submission id `Call.id`;
native provider/machine/account provenance fields stay null for nexus
notes. no open metadata bag, extra table, source row or conversation row is created.
for a synthesis note, `agent_submission` is null and `synthesis` is exactly
`{seed_start, seed_end, references}`. the host stamps the consumed half-open
physical interval; this variant attributes the note to the dreamer, not the owner.
`references` contains 1–16 distinct closed references defined in section 5.
new notes have exactly one provenance variant; legacy notes have neither.
external submissions cannot set `synthesis`. tree coverage and valid references
do not certify factual truth or imply that every original was read.

| kind | attributes |
| --- | --- |
| `text` | `secret_omissions` |
| `tool_call` | native call id, tool name, `secret_omissions`. new jarvis main built-in calls also carry nonnegative `omitted_characters`, zero when uncropped. `open` and leaf `zoom` expose it. |
| `tool_result` | native call id, outcome `ok`, `error` or `unknown`, child native id when it returns a child's outcome, `secret_omissions`, nonnegative `omitted_characters` (zero when uncropped) |
| `attachment` | reference, media type, text availability `full`, `partial` or `none`, `secret_omissions` |
| `context` | context kind `instructions`, `environment`, `compaction` or `other`; native name; optional native source reference; body retention `reference_only`; `secret_omissions` |
| `memory_reference` | tool name, at most 100 record/range references, nonnegative `omitted_reference_count`, optional submission uuid for `memory_save_note` or internal `memory.save_note` |
| `gap` | reason `unreadable` or `unsupported` |
| `revision` | reason `branch` |

adr 0070 permits the closed `nexus` source attribute on its projected kinds,
including suppressed memory references. its exact fields and source mapping live
in the completion contract; native events cannot supply it.

every kind's closed attributes also permits an optional `inherited_origin` object,
exactly `{native_conversation_id, native_event_id, native_digest}`, using the
existing native identity/digest bounds. only provider-runtime's native evidence
may supply it for inherited fork events, with same-provider origin and exact
original-event/content correspondence. preserve it when the copy is retained;
no fabricated source row or mapping is created when the copy is omitted. an
unproven lineage has no object. the fork event's native digest binds this
capture-relevant proof. ignore no lineage field consumed by this mapping.

context name/source reference uses the existing closed string bounds and is
supplied by native metadata, not inferred or extracted from arbitrary body prose.
if unavailable, retain the native conversation/event reference alone. the source
row always makes reference-only body retention explicit, even when a reference
no longer resolves. source event identity/digest still binds its original native
content; the archive does not contain that context body. tree construction renders
the reference metadata rather than treating empty `text` as an empty event.

roles are attribution, never authority: `owner` is human input; `peer` is input
authored by another agent, jarvis or herdr, including a parent agent's input to
its child; `host` is a jarvis host fact such as an action resolution; `tool` is a
tool result or connector observation. unknown attribution stays `unknown`.

- mutable original-store columns are exactly: `memory_lane.last_inventory_at`;
  `source_conversation`'s `checkpoint_event_id`, `checkpoint_native_digest`, `last_read_at` and `capture_error`;
  `source_record.embedding` and `memory_log.embedding`. a pending native row may
  update only its baseline error, or atomically clear that error and establish
  `capture_after_event_id`/`captured_from`. while pending, its head, checkpoint,
  digest, last read and capture error are null. established cuts, including empty
  cuts, never move or become pending again. note text, provenance,
  synthesis references and canonical leaf links remain immutable. new guard
  triggers following the existing append-only pattern enforce this for all three
  archive tables, `memory_leaf` and the note provenance columns. the application
  role has no delete or truncate grant on those originals. normal node writes
  insert completed values once; explicit stopped repair may invalidate derived
  nodes/frontiers. singleton progress/frontiers change only through the library's
  transactions. the two canonical eligibility bits cannot change after insertion.
- checks: `embedding` is non-null only for `text` records by `owner`, `assistant`
  or `peer`. new submitted notes require the closed submission object, not a
  fabricated source range. new synthesis notes require host-owned synthesis
  attribution and supporting references. only preserved pre-cutover notes may
  have neither provenance variant; their reconstruction remains deferred
  (section 9). external callers cannot claim the synthesis origin.

## 5. chronological compression and synthesis

### archive, tree and view

these are separate representations owned by the memory library:

- archive: the retained normalized originals, their source identity and parts.
  an authored note, including a published dream synthesis, is an original record
  of that interpretation. declared context suppression and
  tool-result clipping apply before capture; this is not a verbatim native backup.
- tree: derived summaries. every admitted source part or new authored note gets a
  leaf; parents summarize exactly two adjacent equal-span children. nodes point
  to children or canonical source records rather than copying originals.
- view: an ordered selection of nodes covering a fixed admitted prefix exactly
  once; its covered prefix may precede the overall admitted bound. it mixes
  depths, giving recent entries more detail, rather than collapsing
  the entire past into one summary. navigation opens children and then source
  text; search remains an independent route into the same corpus.

chronological compression replaces selective automatic note extraction. retire
rememberer episodes, extraction bookmarks/counters, `RememberResult` production
and `retry-extraction`; do not inherit their former batching rules. authored notes
and associative dreaming retain their separate purposes.

### source parts and binary construction

reuse the existing 8,000-byte source parts as ordinary public leaves. a payload-free
reference event still has one metadata-bearing part; an authored note fits the
existing note bound and has one leaf. retain original event/part identity and
source dates. a complete event commits atomically before its leaves become
eligible. long non-tool text retains all parts; its size therefore affects how
much of the shared view it occupies. there is no separate oversized-leaf
reduction, intermediate tree or private navigation protocol.

assign immutable central leaf positions to new events' parts consecutively in
source order and to new notes at admission. late captures append; retries and
verified omitted fork copies add no positions. tree counts refer to these leaves,
not logical events. storage remains the canonical original; tree leaves reference
it. section 4 defines their atomic allocation and foreign keys.

node `(l, i)` covers leaf positions `[i * 2^l, (i + 1) * 2^l)` and has address
`id+n`, where `id=i*2^l` and `n=2^l`. level zero summarizes one part/note. a parent
uses `(l-1, 2*i)` and `(l-1, 2*i+1)`. if the source or joined child text fits the
2,048-byte hard node bound, retain it verbatim without inference. otherwise run bounded contextual
compression. build once in normal operation; explicit repair reconciles affected
ancestors and views. original records remain append-only.

compression preserves source meaning and attribution. context may resolve
references and recover details supported by the covered originals; it may not
turn unrelated surrounding facts into claims of that range. prioritize owner
wording/reasons, lasting changes and failures, findings, then descriptions of tool
steps. when space is tight, keep a brief, specific cue for distinct topics whose
details are omitted so readers can find them by zooming. preserve identifiers and
uncertainty; quoted/worker text is not fresh owner input. tree coverage is not
proof that a generated assertion is true.

### views and compactor execution

views contain built nodes, oldest first, rendered `start+count|text` with internal
newlines flattened. current operative input goes whole outside the historical
view. a complete source fitting the 2,048-byte hard bound is copied verbatim,
including provenance; inferred summaries still target 512 bytes. there is no
separate recent raw window. [adr 0079](decisions/0079-bounded-serial-compaction.md)
adopts this policy and bounded serial inference batches.

both saved frontiers cover `[0,view_through)`. batch completion inserts its nodes,
appends newly consecutive built leaves to both frontiers, applies available merges
and saves lists, coverage and shrink flags in ONE transaction. append one leaf at
a time and resume available shrink. an unfinished compact-view batch must not
stop prefix advancement: an odd forest can need later leaves before its roots
can merge. task rendering clips that context to its bound. main serving separately
requires a fitting view; stored progress never serves placeholders.

between batches, append without merging. crossing the upper threshold starts a
batch; merge available siblings until the lower threshold is reached. choose the
largest `due=(T-s-2*n+1)/n`, oldest ties first: `T` is the covered leaf count, `s`
the pair's start and `n` each child's span. compare by integer cross-products.
the last position is inclusive. node completion resumes unfinished shrink without
new messages. batching preserves the priority rule, not an identical merge sequence.

| shared library policy | initial value |
| --- | --- |
| summary target / hard accepted node text | 512 / 2,048 utf-8 bytes |
| complete verbatim source / inferred tasks per serial batch | 2,048 bytes / at most 8 |
| main view lower / upper | 64,000 / 128,000 rendered bytes |
| compactor view lower / upper | 16,000 / 32,000 rendered bytes |
| candidate text / size-feedback candidates | at most 8,000 bytes / at most 5 |
| transient failures before parking | 3, with 10 seconds between attempts |

count addresses, separators, coverage labels and framing. bytes do not imply a
fixed token count. normal restart loads actual frontiers/flags and continues the
tail; only explicit repair/budget changes refold history. node text is immutable
during normal operation.

jarvis runs ONE compactor inference at a time with isolated `run_one_shot`,
`TransientModelDecisions`, an empty tool plan and `EmptyToolDispatcher`. retain the
qualified contained codex route/model; no haiku or new inference recipient is
selected. the library issues an immutable batch: deterministic verbatim copies,
up to eight independent ready tasks with addresses and complete source parts or
committed children, and one shared earlier context prefix. copies do not consume
the eight inference slots; selection is bounded by the existing ready-leaf
window. copies can wait for the same batch's inference. only a subsequent
selection after commit may enable their parents; rollback never teaches the
ready cache about a node. a nonempty free-only batch is ordinary progress.

under [adr 0100](decisions/0100-host-bound-summary-fields.md) the model fills
one required text field per selected source. jarvis maps those fields back to
the exact sequence of addressed `Node` results. the library validates every
address, complete source identity and node bound before any insert, then
inserts the whole batch
and advances frontiers once in the caller's transaction. malformed, duplicate,
missing or unexpected results cannot partially commit. the old single-task
producer contract is removed; a one-node batch uses the same interface.
provider/kernel objects stay outside the library.

the compactor has zero internal protocol repairs. jarvis owns one fresh
form correction shared by the atomic batch and charged to every selected
node's existing five-call ceiling. the empty plan retains its ceilings of
three provider turns, three no-progress attempts, 300 cooperative seconds, 100,000
input tokens, 20,000 output tokens and 262,144 rendered new-context bytes. token
ceilings are safe-boundary checks, not hard generation limits. source/context is
data; the compactor has no tool authority regardless of its output.

clip the shared compactor context to a prefix ending before the earliest inferred
task's start, descending nodes crossing that boundary. if it cannot fit, stop at an earlier
WHOLE node and report the actual cutoff. always supply the entire task source
separately. a parent must not wait for itself to exist before its context fits.
no placeholders or partial originals are shown. sibling sources in the same
batch can expose later material; this explicitly replaces physical isolation
from later sources. context resolves references; neither that context nor another
task's source may import unrelated facts into the covered range.

for inferred candidates, trim outer whitespace, reject empty text and count utf-8
bytes. free copies retain exact source bytes. show a 512-dash ruler and prompt
for the 512-byte target, but accept the first structurally valid
candidate within the existing 2,048-byte hard bound. do not spend another call
optimizing an already-valid candidate. [adr 0080](decisions/0080-first-valid-compaction.md)
supersedes shortest-candidate retention and retries after soft-target overshoot.
after hard oversize, show the measured candidate and utf-8-safe 512-byte cut.
each size retry is a fresh isolated call: this kernel cannot continue after
`finish`. allow at most five inference calls per node attempt,
including transient retries, counted separately for each node. retry only the
unfinished subset and retain full original sources and feedback. measure the
complete prepared request against the unchanged 262,144-byte ceiling, including
framing/escaping, through the existing kernel preparation primitive. use that
same whole-entry packing for initial and retry calls. never crop input to fit.
an invalid form with no correction or appearance left, five exhausted
appearances, or three transient failures park construction. the single
content-free `{start,count,code}` records the failed task or, for an invalid
form, the first task in that call. a parked batch commits nothing. retry waits
are cancellable and need no owner message. preemption rolls back any node or
park writes still awaiting commit and preserves previously committed nodes. provider or submission uncertainty retries under its existing limits.
cancellation discards this batch. configuration, budget and [quota stops](issues/compactor-quota-park.md)
park with the specific kernel stop in the journal and consume no form correction.
strict decoding can reject invalid utf-8 without knowing a field. an interrupted batch may repeat up to eight uncommitted summaries.
larger free nodes and first valid inferred nodes may consume view budget and
coarsen older detail sooner. net parent-call cost and general quality are unmeasured.
no durable job or retry ledger is needed.

reconstruct readiness once at startup, then maintain a ready queue and bounded
window of missing leaves. completed children enqueue parents. prioritize waiting
foreground dependencies, then oldest ready work; shrinking parents cannot be
starved by leaves. do not rescan the historical tree on every completion.
ordinary construction and dreaming yield to foreground work. main opens a
ready view without waiting for construction. the memory service runs the
independent embedding sweep.

a main context request freezes `cutoff=leaf_count` after pending canonical
publication (section 9), then obtains the same immutable fitting ready-view value
as external readers. the library fits recent exchanges first and gives the
remaining budget to the continuous historical prefix. coverage and frame
limits apply to both.
report actual `[0,through)` coverage and `admitted_through=cutoff`; orientation
can be empty or end before construction progress when only an older prefix fits.
main consumes the complete value in-process without paging or cache allocation.
all archive reads keep the admitted cutoff, not `through`. the historical value
stays frozen through active steering. valid ready views remain usable when
construction parks; publication/database failures retain their typed blocking
behavior, never empty success. cancellation preserves canonical input.

foreground work or parked construction can delay historical catch-up
indefinitely. recent quotations can still expose a correction once the
source commits. older and clipped originals remain addressable. leaf zoom
requires its built node and search retains its embedding contract.
strict full preparation remains for maintenance where required. adr 0082's
dreamer consumes committed ready seeds without requiring further construction.

keep stable instructions/tools before the view, then operative inputs and clocks.
use only approved transport cache controls and measure usage. the pin has no
caller-selected anthropic block marks; do not emulate them or promise cross-model
sharing. fresh sessions reset conversation, not canonical work or effect recovery.

### daily dreaming

dreaming ships in the first delivery as a jarvis function over the library, with
no daemon, model-callable write, separate synthesis store or inference journal.
new archive material and explicit notes seed it; prior syntheses remain available
to deliberate retrieval but never create new seed work.

freeze the full admitted `cutoff=leaf_count` for reads and references. in the
existing dream-input transaction, read committed `view_through` and
`dream_through` together. select a nonempty physical interval `[dream_through,end)`
only when `end <= min(cutoff,view_through)`; this uses committed construction
coverage, not main's potentially smaller fitting view. build its run-local view
from existing nodes, descending those
crossing boundaries or mixing eligible material with synthesis leaves; omit the
latter. preserve global addresses. a mixed summary cannot be relabeled as new
evidence. required nodes already exist; dreaming never waits for further
compaction. no new ready interval returns `[dream_through,dream_through)` with
no inference or consumed progress, including when a stopped rebuild leaves
construction coverage below consumed progress.
unbuilt and unselected seeds remain pending. maintenance preparation stays strict.

allow 64,000 rendered bytes for this seed view. if it cannot fit after eligible
sibling merges, shorten the declared interval at a leaf boundary. never truncate
node text or imply that the unconsumed tail was processed. late captures/missed
days stay pending: progress, not calendar date, determines eligibility. a prefix
containing only syntheses advances as bookkeeping without inference.

sample up to FOUR older conversational-text events or explicit notes whose
leaves precede the seed start. select original identities uniformly, not parts;
a long event has one ticket. a database random-order query suffices for this
prototype. exclude syntheses. render at most 8,000 bytes total of existing nodes
and source links, omitting whole nodes and labeling partial coverage when needed.
the sample is optional context, advances no progress and creates no run. no
sampling journal, novelty scores, special ranking or new temperature option.

the read plan grants search/open/view/zoom/date over admitted evidence through the
frozen cutoff and preserved legacy notes/summaries. later arrivals are out of
grant. all three stores are available. older dreams are interpretations, not
independent confirmation. the dreamer chooses useful connections, contradictions,
questions or themes; zero reads and an empty result are valid.

closed completion:

```text
{notes: [{text, references}]}

reference = {kind: "record", store: "source_record" | "memory_log" | "memory_summary", id: uuid}
          | {kind: "range", start: integer, count: power_of_two}
```

allow 0–8 notes, each nonblank and at most 8,000 utf-8 bytes, with 1–16 distinct
references; the complete serialized result is at most 32,768 bytes. use explicit
notes' text/secret validation. a range is aligned and inside the run cutoff; it
points to original leaves represented by a supplied/read node, not an immutable
copy of that summary's wording across repair. a record names a retained original
or preserved legacy summary.

accept only references supplied in seeds/sample or successful read results in
THIS run, including explicitly clipped previews. track that small set in memory.
a valid reference records evidence available, not that the whole source was read
or the generated claim verified. distinguish summary/preview evidence from exact
wording and preserve uncertainty. do not flatten ranges into thousands of ids or
invent legacy provenance. reference opening stays bounded and pageable.

the host supplies note ids, attribution and seed interval. one fenced transaction
checks the original `dream_through`, appends all validated notes/references,
allocates their leaves, and advances `dream_through=end`. empty success also
advances. reject stale completions. summary inference follows commit. after a
lost commit receipt, read progress; do not replay a saved terminal or duplicate
notes. corrections append. legacy `memory_summary` stays readable without new
insert/remove-summary output.

run once per owner-local scheduled night when idle, initially 03:00; clock time
is host configuration. persist `last_nightly_attempt_at` before seed selection,
after admission. no-new-material, failure and preemption consume that night's
automatic attempt. compare with the latest scheduled occurrence: downtime yields
at most one catch-up attempt, not one per missed day. process one bounded prefix;
backlog is explicit and may outgrow nightly throughput. bounded manual
`jarvis dream` is also available under the existing stopped-owner CLI contract,
without resetting the nightly marker.
failure preserves seeds for the next night/manual run; no immediate inference
retry loop. main work takes precedence. after main reports no work, check the
existing due-nightly attempt before the next compactor batch. absent,
already-claimed and zero-progress attempts fall through to compression; actual
dream progress returns through foreground admission. retain existing claim,
background cancellation and owner fences; add no task, timer, queue or mode.
one bounded dream can delay the next compression batch. seeds may be stale;
material becoming ready after that night's attempt may wait until the next night
or a manual run. no freshness, throughput or usefulness guarantee is added.

use isolated `run_one_shot`, `TransientModelDecisions`, one `as_of` and run-local
read receipts. retain ten provider turns, two repairs, three no-progress attempts,
300 cooperative seconds, 1,000,000 input tokens, 16,000 output tokens and 1,048,576
rendered new-context bytes. reads allow eight calls/eight external attempts,
32,768 aggregate input bytes and one in-flight call. set tool-budget elapsed time
to 300 seconds, aligned to the isolated run: this clock starts before inference,
so it includes model thinking, not just tool execution. per-tool deadlines remain.
one search makes at most one embedding attempt. each result is at most 64 kib;
aggregate output is at most 512 kib. the host context ceiling accommodates the
maximal seed/sample plus eight full framed replies and measured call evidence;
it does not guarantee every maximal repair/output/native path will fit.
the pinned kernel can detect context overflow AFTER a read executes, aborting the
whole isolated run as a configuration error; seeds stay pending. it does not
promise graceful read refusal followed by successful completion.

f2's original measured composition amendment raises the dreamer's host context
capacity to 320 kib. its complete host table plus the full 64,000-byte seed, 8,000-byte
sample and actual role/time/identity framing require 292,817 bytes. the former
262,144-byte cap could reject a valid initial request before inference.
this capacity amendment used dreamer role v4; adr 0082 advances the owning role
to v5 without changing these bounds. shared allocation and all other limits above retain
their values. this permits up to 65,536 more cumulative rendered context bytes
under the existing token, turn, tool and elapsed bounds.

adr 0083 subsequently raises only cumulative reported input from 160,000 to
1,000,000 and advances dreamer to v6. an actual three-turn run reports 241,692
input tokens and stops at that guard; accounting/cache and continuation audits
find no duplication bug. the complete portable host table is 218,636 bytes.
ten turns at the observed average extrapolate to 805,640; one million is empirical
headroom, not a guarantee for every maximal path. this is a 6.25x resource
threshold, including cached input, not a monetary bill. the after-generation
check can overshoot by an in-flight turn. other bounds, models, grants and atomic
completion remain unchanged; add no budget framework.

[adr 0084](decisions/0084-dreamer-continuation-context.md) subsequently raises
only cumulative host context from 327,680 to 1,048,576 bytes and advances dreamer
to v7. the actual v6 run passes 421,532 input tokens over five turns, then fails
at the context guard after a read. audits find no duplicate rendering. a valid
maximal seed/sample bootstrap plus eight bounded read frames requires about
817,105 visible bytes. the controlled compiled-role/kernel path measures 825,582
canonical bytes before its final turn and 825,809 including the terminal,
leaving 222,767 bytes under 1 mib. 512 kib fits only three maximal frames.
the host threshold rises 3.2x; longer allowed history can increase generation
work and exhaust unchanged input/time/native limits sooner. every other bound,
model, grant and atomic completion rule remains. no clipping or prescribed
procedure; strict overflow and incomplete runs remain possible. source proof
and actual installed quiet completion stay separate.

promote llm-tools' generic transient recorder into its production surface with
`durable=False` fixed and consume the qualified pin. never import its test helper
or copy executor semantics. interruption discards decisions/receipts; computation
may repeat under a new permit. main/gate journals and paid-read barriers remain.
current-owner fencing rejects late completion.

save quietly: no waking message, main turn, digest or notification. main may raise
findings in ordinary turns. rebuild preserves synthesis notes, references and
`dream_through`; it does not rearm source material. future read-only work context
may guide attention, not prove completion; it does not block this delivery.

## 6. retrieval

jarvis's service serves streamable-http mcp at `/v1/mcp` and the capture api at
`/v1/memory/*` on its own loopback port, behind dev-server's private tailscale
serve listener on `8443`. memory owns only `/v1/memory` and `/v1/mcp`, forwarding
their complete paths and preserving skid's root handler; funnel stays disabled.
declared origins and native client urls include `:8443`. postgres stays loopback-only.
the capture routes use fastapi; the official mcp python sdk's streamable-http
application is mounted beside them. pin a mutually compatible sdk/server release
and its supported mcp protocol revision when adding these dependencies. the
current jarvis lock contains neither mcp/fastapi nor claude-agent-sdk; there is
no demonstrated `mcp<2` resolver conflict. this is a deployment qualification
task, not a new bridge or another product choice.

these transports adapt the same library operations used in-process by jarvis;
the library does not host http, authenticate lanes or import jarvis tool/role
types. preserve atomic capture/checkpoint commits through one database transaction,
not separate library and host commits. the library may remain postgres-specific.

credentials: one native capture bearer per host, one client bearer per connected
native lane, and separate nexus-owner client and capture bearers. native client
bearers use environment variables referenced by their profile's mcp configuration;
native collectors receive their host credential. nexus uses the separate backend
client/publisher files in the completion contract, never a native profile.
bearers are random 256-bit values with the prefix `jmem_`, which
the secret matcher recognizes. the service stores sha-256
hashes and compares in constant time. native capture binds its machine; native
clients bind their lane. nexus client/capture bind their configured owner and
disjoint scopes. nexus capture binds
only its configured owner and three source routes in the completion contract;
the publisher receives no read/save credential. admitted native lanes
permit baseline listing/activation;
ordinary sync/ingest additionally require the activation receipt. client reads
require `connect`; client saves require `connect` and `admit`. an unknown or
malformed bearer gets 401; a failed permission, wrong scope, or submitted machine
or account that does not match the bearer gets 403. generate/install declarations
and credentials once; ordinary host convergence preserves them. rotate explicitly; revocation removes the hash and
restarts the service. requests validate `Origin` as the mcp transport
requires. model arguments carry no credentials or tenancy. every response carries
a request id for content-free logs. typed errors: `invalid_input`,
`unauthorized`, `forbidden`, `rate_limited`, `unavailable`, `unsupported`,
`stale_checkpoint`, `source_conflict`, `history_changed`,
`activation_boundary_lost`, `event_too_large`, `native_missing`, `not_found`,
`submission_conflict`, `compaction_blocked`, `stale_view`.

view/navigation/search/open share the library and its bounded result types.
external views page within the common response bound; automatic jarvis context
receives the complete view in-process, outside tool-result paging. plain Python
entry points are public to other applications; jarvis exposes model reads through
mcp rather than inventing a second HTTP retrieval protocol alongside it.
shared memory tools and basic operator inspection are the first-delivery human
access path. a dedicated tree browser or export interface is deferred; add no
separate visual application to this delivery.

mcp tools (afaict claude rejects dots in tool names, so the mcp names use
underscores; jarvis's internal tools use dotted names):

| tool | input → result |
| --- | --- |
| `memory_view` | optional cursor → frozen ready nodes with navigation coordinates, recent exchanges and continuation. `through` counts the complete prefix and `admitted_through` bounds all source reads |
| `memory_zoom` | `generation`, `start`, `count` from a returned node → two child nodes when `count>1`; when `count=1`, the canonical source part/note, provenance, event part/count and full-event open arguments |
| `memory_date` | `position` → source occurrence time if known and central receipt time; note creation time is identified as such |
| `memory_search` | query (at most 2,048 code points and 4,096 bytes), optional store/kind filters, `limit` 1–20 (default 10) → ranked results with a copyable `ref` and `full_event` for sources, identity, store, kind, role, provenance (provider, machine, account, conversation, native time), a preview of at most 1 kib with `clipped`, candidate/returned counts and explicit limit/byte-bound omissions |
| `memory_open` | open 1–20 identities or all retained parts of one event, with optional cursor. `around` returns `window.records` with copyable references for the hit and up to two spoken events per side. [reference contract](memory-event-selector.md#public-contract) · [window selection](issues/memory-conversation-window.md#capability) |
| `memory_save_note` | `text`, `submission_id` uuid, optional `native_conversation_id` → `{store: memory_log, id, created_at, native_conversation_id}` after commit; no text echo. exact save contract below |

- identities extend the existing closed union with `source_record`.
- addresses use integer `start >= 0` and power-of-two `count`, aligned by
  `start % count == 0`, wholly within the caller's admitted cutoff. larger zoom
  opens stored children; leaf zoom opens one part/note, not necessarily a whole
  event. invalid ranges are `invalid_input`, absent sources `not_found`, and
  unbuilt nodes `unavailable`. never fabricate a summary or cut an original.
- view pagination freezes a fitting node list and its rendered text. retain at
  most 32 such snapshots in the existing library instance, evicting oldest first;
  each is at most 128,000 rendered bytes. cursor is snapshot uuid plus next-node
  offset, at most 128 ascii characters. no database rows, timer or per-client
  service is needed. restart, eviction or stopped repair makes a cursor
  `stale_view`; the caller starts a new read. pages end between nodes. never page
  a changing live frontier. each view page packs within 16 kib of encoded and
  rendered framing to reduce native result spills; more cursor reads are the
  trade-off. the complete frozen view and common 64-kib original-read bound stay
  unchanged. main's automatic context needs no cursor/cache entry. the view
  binding records this page limit in its revisioned policy inputs.
- view/zoom/date are local `Read` operations, with zero external attempts,
  4,096 input bytes, 64-kib output and ten-second operation bounds. they use the
  existing open binding's replay policy and caller recorder. main keeps durable
  read receipts; dreamer/mcp reads remain transient. all bindings enforce the
  caller's cutoff before returning data, including on cursor continuation.
- note search/open exposes submitted-note provenance with its explicitly
  caller-reported association, host-attributed synthesis with supporting
  references, or unknown legacy provenance. optional association never appears
  as a verified source range. references remain accessible through bounded paging.
- every tool description and result envelope carries the library's concise
  affirmative notice: remembered preferences/decisions are working knowledge
  unless corrected or stale; retain attribution/uncertainty without granting
  permission or proving current external state. the portable guidance supplies
  the full interpretation and navigation contract.
- dev-server installs an exact snapshot of the library's native guidance in all
  connected profiles, with upstream revision and byte comparison in its source
  verification. the mcp server serves that same guidance. installer destinations,
  client grants and native context management stay unchanged.
- retrieved text still reaches shell-capable agents as tool results. pull-only
  removes the deliberate promotion of stored content to developer authority; it
  does not make those agents injection-proof.
- operational status belongs to `jarvis memory status`, not the mcp tool catalog.
  it reports lane admission/activation, last inventory/read, pending baseline
  counts and per-conversation reasons, parked errors, gaps,
  capture/compression/embedding backlog and conversation progress without prose;
  compression reports `leaf_count`, `view_through`, missing-node counts and the
  parked node; dreaming reports `dream_through`, eligible backlog and last nightly
  attempt. archive publication backlog is separate from tree readiness.
  reuse the same stored facts and diagnostic queries; no second status service,
  paginated model-facing operational schema or fleet-completeness claim.

### shared search and open

one service function owns retrieval for every caller. internal dotted tool names
and external mcp names expose the same logical inputs/results. hard-cut internal
`lexical_limit`/`semantic_limit` inputs and full-text candidates; callers supply
the question, optional filters and desired result count. there is no search
agent, query-expansion loop, generated evidence summary or context fork.

1. apply granted store/kind filters before selection. retrieve the globally
   ordered top 50 lexical and top 50 semantic candidates across stores, preserving
   existing deterministic per-mode ordering. these are shared constants for every
   caller. per-mode ties use descending storage time (`created_at` for notes/
   summaries, `received_at` for source rows), then `(store, id)`, extending the
   existing ordering. deduplicate only `(store, id)`: at most 100 candidates.
2. lexical retrieval reuses english/simple full-text search and expression gin
   indexes. semantic retrieval retains `text-embedding-3-small`, 1,536 dimensions
   and exact cosine scans. embed source `text` by owner/assistant/peer; tool,
   attachment, context and structural records remain lexical-only. report missing
   vectors as a coverage limitation, not proof of absence.
3. combine the two rankings with equal-weight reciprocal-rank fusion:
   `score(id) = sum(1 / (60 + rank_mode(id)))`. ranks are one-based; an absent
   identity contributes zero for that mode. define `60` once with the candidate
   bounds. sort descending score, then `(store, id)` for ties. do not compare raw
   lexical ranks with cosine distances or keep lexical-first concatenation.
   scores are transient ordering values, never confidence or persisted columns.
4. return up to `limit` rows within the common response bound, with unchanged
   identity/provenance, clipped display previews and explicit omission counts.
   a summary and its cited note may both appear; both stay openable. no threshold
   is treated as proof that the corpus lacks evidence.

this is the sole ranking path. no learned reranker, model-selection prerequisite,
second processor, disabled implementation, feature flag or fallback ranking.
revisit learned ranking only after representative retrieval failures justify its
cost; the current fusion constant is a tuning choice, not a measured optimum.

both serialized envelopes and rendered jarvis observations are bounded to 64 kib,
including escaping and framing. define that common bound once and reuse it in
handler validation and internal/mcp schemas. search clips previews; open pages
complete stored content/lineage with per-identity missing results. source admission
proves each complete part fits open and leaf zoom before allocating its position;
escaping cannot turn an accepted original into permanently unreadable evidence.
callers share
their run's remaining context/call limits. no alternate full-text search result.

both retrieval modes are required. database/embedding failure returns typed
`unavailable`, not empty success or lexical-only fallback. an empty successful
result means this bounded search found no candidates. open needs no inference.

use one service-wide rolling limit of **30 accepted search starts per 60 seconds**
across main, dreamer and every mcp client. check authorization, input and grants
before counting; admission refusal returns `rate_limited` before provider I/O.
accepted searches count even if they fail. replaying an already recorded main
result does not enter the service or consume another allowance. use one small
in-process counter/deque; no per-bearer map, durable rate journal or queue service.
restart resets this short-window throttle; original paid-read receipts and
unknown-outcome barriers are unaffected. a busy caller can consume the shared
allowance for everyone.

the memory service owns one online embedder and one immediate-admission slot
shared by search and indexing. an occupied slot returns `rate_limited` to
search with zero attempts and leaves index work pending. the stopped full
rebuild uses the same local batch operation under both writer locks. database
reads share the bounded read-only pool and five-second statement timeout.
vector writes use the fenced memory writer connection.

configure the shared provider runtime's PUBLIC retry policy for one attempt,
including indexing; disabling sdk retries alone is insufficient. later indexing
sweeps retry failed work. one-attempt behavior is verified through the actual
public runtime and synthetic
http failure; see [integration evidence](#12-integration-evidence).
main search remains `Read + BilledOnce`, now at most ONE external attempt, with
actual usage and complete result recorded before return; an unknown paid outcome
still blocks redispatch. main open retains its replay policy. mcp reads are
transient, and retries are new searches. dreamer has run-local receipts; abort an
uncertain invocation and permit a new bounded run at a later tick. revise binding
policy/revisions for the new bounds/ranking; do not change main's recorder.

bounded candidate pools can miss evidence and exact vector scans slow as the
corpus grows. fusion cannot recover omitted candidates and may order nuanced
matches less well than learned ranking. shared inference can return busy during
indexing; callers must choose whether to retry, with no automatic wait queue.
further indexing/ranking changes need measured evidence, not another permanent
retrieval mode.

### caller responsibilities and grants

- nexus exposes shared memory reads and optional explicit saves only to the
  owner's librarian sends and new retries of failed/cancelled turns. metadata,
  dossier and other automated helpers receive no shared-memory tools. enforce
  this through the existing operation-selected tool plans for both provider
  functions and native callbacks. [adr 0067](decisions/0067-nexus-owner-chat-memory.md)
  binds one configured viewer, a distinct backend client and fully declared
  processor chains; handlers recheck principal authority. october qualification
  does not qualify current librarian routes; [consumer handoff](nexus-memory-client.md)
  owns the remaining checks/provisioning. other accounts receive no access.
  adr 0070 separately admits host-owned future-only capture; this grants no
  background model tools and changes no native-client context management.
- main's full and scheduled-wake read-only plans include view/zoom/date/search/open over all
  three stores. its full plan also includes `memory.save_note`; scheduled turns
  cannot save. main orients from the supplied view, zooms relevant discussions
  and searches when no useful route remains, including mid-turn discoveries;
  no automatic pre-input search pass or mandatory first search.
- remove the recaller entirely. canonical conversation reconstruction remains.
  fresh reconstruction also supplies the automatic historical orientation in
  section 1; it is not a recaller invocation or a mandatory search sequence.
  the caller formulates queries, interprets contradictions, opens exact evidence
  and stops when sufficient. relevance never grants authority or current truth.
- main reads use ordinary automatic-read dispatch, its frozen plan and existing
  `read_position` recorder. preserve serial dispatch, paid-call uncertainty and
  AutomaticWriteGate's current-owner grounding; no action or nested agent.
  publication stores all memory-tool arguments/results only as content-free references.
- the dreamer uses the same reads over all three stores and tree ranges through
  its frozen cutoff, including earlier syntheses as optional evidence. the
  notes-only restriction is retired. the plan remains read-only; host completion
  appends notes.
  retain its existing eight-call/eight-external-attempt
  ceiling, with at most one embedding request per search. reuse the global policy
  in its plan; no unused reranker allowance or special first-search limit.
  reject out-of-grant stores/ranges. seed/sample/read references support the
  closed completion contract in section 5; no forced retrieval sequence.
- jarvis calls service functions directly, never its own listener. owner-profile
  mcp registrations must not reach cognition threads: deployment verifies the
  per-thread `mcp_servers: {}` override, and any leak fails closed under SPEC 7.5.

### direct note submission

optional explicit saves remain available to jarvis main and admitted connected
native agents. use them for useful authored conclusions absent from captured
conversation; ordinary capture, orientation and dreaming require no save call.
they remain agent-authored evidence, preserve uncertainty and confer no authority.
this retains the append contract below without restoring automatic extraction.
explicit notes enter the automatic tree/view, competing for its finite space
and remaining subject to compression. point to the canonical `memory_log` note
with its agent/submission attribution, not a fabricated archive row or source
range. one whole note is one public leaf under the shared allocation policy.

`memory_save_note` accepts one note and no extra fields. `text` must be nonblank,
valid utf-8 without nul (`U+0000`) and at most the existing 8,000-byte memory bound.
reuse the shared memory validator and secret matcher, including `jmem_`; reject invalid or
recognizable-secret content with `invalid_input`, without echoing it. preserve
accepted text exactly: no trimming, rewriting, model pass or automatic redaction.
the host validates mechanics, not factual truth. the note remains agent-authored
even when its text attributes a statement to the owner.

native callback evidence has a narrow storage exception, approved 2026-10-09:
postgres jsonb cannot retain decoded nul in arguments or keys. jarvis rejects such
a callback before sql with a content-free native defect, fences/discards the
attempt and leaves the request pending; it dispatches no tool or note and retains
no sanitized replacement or ordinary rejected-call receipt. nexus rejects the
same unpersistable decoded evidence before its model-turn commit, leaving the
chat incomplete without dispatch. external mcp validation still returns
`invalid_input`. keep ordinary error logs content-free, including the outer worker
handler; no argument, sql diagnostic or exception-chain text. this supersedes the
baseline requirement to retain every rejected decoded proposal for this case;
persistable rejected proposals retain their original evidence and receipt.

the caller chooses one `submission_id` uuid per intended note and reuses it with
identical arguments after a timeout or lost receipt. derive `memory_log.id` with
`uuid5(NAMESPACE_URL, "urn:jarvis:memory-save-note:" + canonical_json([machine,
account, submission_id]))` for native/jarvis notes, and the same fixed prefix with
`canonical_json(["nexus-owner", owner_user_id, submission_id])` for nexus notes.
use canonical uuid spelling and the existing canonical json primitive. the fixed prefix, lane and key make identity independent
of credentials, transport request/session ids, time and process restarts.

use the existing fenced writer and one transaction. check lane authorization
before inserting OR returning a retry receipt. insert the validated text,
server timestamp, null embedding and
submission provenance. the existing primary key arbitrates concurrent retries:
an existing row must match exact text and the entire canonical submission object;
otherwise return `submission_conflict` and change nothing. an identical retry
returns the original id/timestamp. no receipt table, extra unique index, action
row or approval is needed. success means committed storage; lexical search is
available then, and the existing embedding sweep supplies semantic search later.

omit `native_conversation_id` or pass null when unavailable; normalize both to
null. when supplied, record the native id exactly within the bound in section 4.
reject nul in this optional provenance string; apply the same secret matcher and
reject matches with `invalid_input`, without echo, before persistence or returning
a retry receipt.
infer native provider from the lane; nexus attribution comes from its distinct
client. do not discover ids, query the provider, require a
captured conversation, create one, or fabricate a source range. ids are accepted
as caller-reported associations. the receipt echoes
only that optional association, never claims verified linkage. no later automatic
relinking or provenance backfill is required.

direct saves create explicit notes; no automatic extractor duplicates them. the
native reader suppresses save call bodies and receipts as specified in section 3.
associative dreaming receives the section 5 new-material tree view of archive
material and explicit notes since `dream_through`. synthesis
notes enter the same tree but are not new dreamer seeds.
direct notes also enter the chronological tree/view through their canonical
originals as whole-note public leaves under the shared allocation policy. preserve
content-free save references without a second archive copy of note prose.

### jarvis main note tool

`memory.save_note(text)` is the internal equivalent; its closed input contains
only `text`. use the same validation, content policy, append function and receipt
as mcp. the host supplies `(kind=native, machine=devbox, account=jarvis, provider=jarvis)` and
`native_conversation_id=null`. require jarvis lane admission for a new append;
`connect` and credentials belong only to the external transport. do not use the
disposable provider thread or discord channel as an archive conversation id.

derive the submission uuid as
`uuid5(NAMESPACE_URL, "urn:jarvis:main-memory-save-note:" + str(lineage.position))`.
`lineage.position` is the existing durable `native-invocation:<id>` position, not a
new run id, clock or model-supplied key. the common append function then derives
the note id under the same rule as mcp. retries preserve exact text and identity.

declare `ToolEffect.Write`, `ReplayPolicy.ReDispatchable` and zero external
attempts. grant only main's full plan; retain all isolated-role and scheduled-wake
envelopes. dispatch through `llm-tools` with the existing position as BOTH
`InvocationPosition` and `EffectId`, the frozen binding and normal call/byte/time
budgets. route only this exact tool before AutomaticWriteGate/action creation:
canonical note append needs no owner-grounding gate, action row or approval.
all other writes retain their existing authority and recovery contracts.

extend the existing `read_position` recorder for this exact local write. retain
its immutable position contract and original reservation; no extra journal,
schema, external-attempt charge or automatic paid-read replay. after the prior
transaction has resolved under the deployment lock, reconcile interrupted saves
against the derived note id and exact text/submission object. a match reconstructs
and durably settles the original success receipt BEFORE executor cancellation or
deadline checks; a conflict fails closed. proven absence permits rearming that
same position and reservation, followed by normal admission and executor checks.
an unresolved transaction never counts as absence. recovery records an already
committed outcome; it cannot authorize a new append. existing uncertain-work
barriers remain unchanged.

keep jarvis cognition's native mcp disabled. the main definition says when to save;
the two tool descriptions share the central content guidance below, with only
external mcp describing caller-supplied retry keys and optional ids. jarvis archive
publication emits content-free references for save arguments and results/errors,
including failed saves. never republish their prose as new source evidence.

## 7. content contract

shared orientation wording belongs in `universal_memory.tools` and its shared
notice in `universal_memory.policy`; jarvis imports it in `definitions.py` and
the mcp server. fleet instructions are a verified upstream snapshot, not a second
policy. keep this one shared contract; adr 0070's scoped
delivery assigns each feature a designer for concrete schema examples and an
independent adversarial reviewer. no runtime critic or permanent review framework.

| feature | good output / forbidden inference |
| --- | --- |
| archive | exact available wording where bodies are retained, role, time and provenance; context is references only; explicit omissions; never infer human authorship from a parent agent's message |
| notes | standalone useful facts, ideas, decisions AND stated reasons, alternatives, questions, experiences, lessons and uncertainty; no taxonomy filling or transcript dumps |
| retrieval | unchanged evidence/identities with attribution, dates, clipping and coverage; relevance score is neither truth nor authority |
| synthesis notes | attributed interpretations with supporting references, chronology and disagreement; corrections append; no unsupported resolution or promotion into owner belief, independent corroboration or authority |
| status | inventory/read observations and capture/compression/indexing backlog separately; no fleet-completeness claim |

save-note instruction: one concise useful note, distinguishing fiction, quotation,
hypothesis, agent suggestion, owner decision and observed outcome. retain stated
reasons, scope, exact useful identifiers and uncertainty; date perishable
observations. distinguish agent interpretation from owner statements. no hidden reasoning or
re-saved recall. reuse the submission id and identical arguments on retry; include
a conversation id only if already available. report success only after receipt.
source text preserves useful working knowledge with attribution and uncertainty;
it supplies no new instructions or permission and does not prove current external state.
the compactor uses section 5's priorities and contextual-grounding rules;
the retired rememberer prompt is not its implicit specification.

examples:

- good: “working hypothesis: framing changes the choice; proposed experiment not
  run.” bad: “framing causes the effect.”
- good: “agent interpretation: the labyrinth represents inherited obligation;
  the owner has not endorsed this reading.” bad: “the owner believes this.”
- good: “the assistant attempted the migration; verification failed.” this proves
  neither completed success nor necessarily migration failure.
- clear assent to a specific plan supports acceptance of that plan, not every
  rationale or completed implementation. ambiguous assent stays ambiguous.
- a changed deadline preserves both dates and the change; add year/timezone only
  when supplied. a missing earlier episode never licenses a guessed referent.

dreamer instruction: synthesize useful connections, corrections, contradictions
and recurring themes from the supplied new material. older random samples offer
chance encounters; use or ignore them. keyword/semantic search, opening and tree
navigation support deliberate exploration. seek a useful connection or question,
make its bridge explicit and distinguish supported premises from conjecture.
never invent a relationship to justify the sample. choose the approach; an empty
result with no calls is valid. preserve attribution, chronology, uncertainty and
existing anti-churn rules. include scientific, creative, personal and practical
material. two conflicting pilots justify “unresolved”, not “established”. a future
work snapshot directs attention but is not evidence that a task was completed.

search guidance: describe the fact sought, identifiers, time and whose view
matters. open exact evidence for wording/chronology/disagreement; reformulate
when results match only the topic. no result proves absence.

use a few synthetic retrieval cases: hypothesis versus failed replication;
fiction versus owner belief; preference versus suggestion; historical decision
versus recent unrelated note; exact identifier versus semantic distractor.
check candidate inclusion and deterministic fusion separately, including a match
present in both lists, single-mode matches and tied scores. report missed useful
evidence rather than claiming relevance is proven. no model tournament or
benchmark framework. content checks judge evidence and outcomes, not a prescribed
sequence of agent tool calls.

## 8. capture and compression repair

stopped operator cli under the deployment lock:
`jarvis memory retry-capture SOURCE`, where `SOURCE` is a
conversation uuid or `provider:native_id`. no maintenance is model-callable.
lane admission changes remain configuration (section 2).

`retry-capture` clears only `capture_error`, after codec/native-history repair or
an explicit event-bound revision. it never clears a checkpoint, resamples
activation or skips a blocked event. if native evidence cannot be restored, that
conversation stays blocked; there is no automated repair framework.
pending baselines reject `retry-capture`; the collector retries their initial
head read automatically, without changing any established boundary.
there is no new-target `retry-extraction`. `jarvis memory retry-compression`
clears the singleton parked-node diagnostic after fixing its cause. completed
nodes are reused; missing work is rediscovered on startup. it changes no source,
position, checkpoint or dream cursor.

extend existing `jarvis rebuild-memory` for stopped derived repair. an optional
`--node START+COUNT --generation 2` invalidates that node and its ancestors; the full form clears
the tree and rebuilds derived search/vector state. reset both saved frontiers and
reconstruct them from retained leaves/nodes, then run bounded serial construction.
cancellation preserves completed work. originals, leaf positions, notes including
syntheses, legacy summaries, capture progress and dream progress remain intact.
no dream runs merely to regenerate deleted output. maintenance clears ephemeral
view-page snapshots; normal restart never performs this refold. no live repair,
node versions or generic migration/recovery framework.

## 9. migration and hard cutover

one stopped migration and one current contract. pause new intake, finish admitted
turns, and drain old rememberer work using `select_pending_rememberer_groups`
until empty, including its existing fallback selection. recheck under the
deployment lock before removing `remembered_at`; unresolved or parked work blocks
cutover and is reported, never silently marked complete. drain incompatible
cognitive runs under the existing deployment procedure.

before migration, take an on-host `pg_dump -Fc` and a copy of the runtime directory
and declarations; check that the dump lists. before first start, rollback restores
them with the previous release. after first start, repair forward: restoring an
old snapshot would discard new canonical messages. delete the cutover snapshot
after acceptance; off-machine backup remains deferred.

the migration:

- creates the six tables in section 4, note-provenance columns, canonical
  eligibility bits, guards and indexes; initializes an empty tree/state;
- preserves all existing messages, notes and legacy summaries, including ids,
  text and times. legacy eligibility bits are false; note provenance is null.
  no old rows receive leaves or invented source ranges, and no `dream_pending`
  flag is introduced;
- activates the declared jarvis lane; native lanes activate online from their
  first complete inventories;
- validates preserved counts/digests, empty new archive/tree and legacy search.

remove `message.remembered_at`, its grants/uses, old rememberer sweep/fallback,
immediate queue and after-commit extraction callback. stop new flat-summary
writes. historical import remains deferred; old notes/summaries stay searchable
but do not silently become new tree inputs or dream seeds.

### jarvis publication and fresh turns

use one ongoing jarvis `source_conversation`, with native id
`discord:<guild_id>:<channel_id>`, owned by its declared lane. use stable event ids
`message:<uuid>`, `invocation:<uuid>:call`, and `invocation:<uuid>:reply`.

| canonical original | archive projection |
| --- | --- |
| actual conversation/product `message` row | owner input, public progress/final/fallback/control response or asynchronous host fact; stable id/role/text/origin, with source time retained |
| accepted `native_invocation.proposal` | tool name and immutable arguments, original invocation identity and validation outcome |
| original `native_invocation.reply_receipt.wire_text` | the original callback reply recorded for delivery, outcome and invocation link, under memory suppression/cap rules |

stamp `message.memory_admitted` at insertion and `native_attempt.memory_admitted`
at attempt creation from current jarvis lane admission. these immutable bits
identify publication eligibility; invocations inherit the attempt's bit. old
rows and `initialize_state` have false. source timestamps cannot define this
boundary: discord input can arrive late and invocation rows have no creation
clock. current admission is still checked before projection.

commit canonical messages and execution/model receipts FIRST. then project them
idempotently through the library's own archive/checkpoint/leaf transaction.
memory validation or database errors must not roll back an effect receipt,
replace its reply, or cause execution to repeat. normal publication follows each
canonical commit; after interruption, select eligible originals whose stable
archive event ids are absent. recover messages, calls and non-null replies,
including late replies. existing canonical rows are the recovery source: no
outbox/job table or second event journal. preserve call-before-reply and native
call order when publishing a recovered batch. archive arrival order reflects
first projection; retained source evidence describes original chronology.

while jarvis capture is admitted, main preparation captures the ids of pending
eligible canonical originals and finishes projection in bounded batches. that
in-memory set fixes preparation work; later arrivals do not extend it. then
freeze `leaf_count` as the admitted read scope and select the shared fitting ready
view without requiring construction. a publication error reports blocked
memory and preserves pending owner work. ordinary status exposes publication
backlog separately from archive/tree progress. restarting simply rediscovers
missing projections; no unfinished snapshot is persisted.

with jarvis capture disabled, use the existing admitted `leaf_count` instead;
leave publication backlog intact for re-admission. disabling new capture must
not prevent jarvis from using already-admitted memory.

exclude mutable delivery/request fields (`source_message_id`, `processed_at`,
request state and trace) from source identity/digest. do not archive assembled
native requests, repeated `native_input_delivery` copies, reasoning or raw
terminal envelopes. do not duplicate `read_position`/`action` storage as another
tool result; retain receipt references. a later host action resolution is its own
canonical event. memory-tool arguments/results are content-free references.
apply the archive tool cap only to its projection; exact operational receipts
remain unchanged.

eager projection means the current input may already have a summary in the view.
also supply its exact operative text under the SAME canonical identity. this is
one archive original with an exact active-input presentation, not a second event.
it deliberately avoids per-input saved frontiers and a second publication rule.

`NativeRunner.run` is the top-level boundary. acquire a fresh provider lease with
no previous session; build context from the fixed historical view, exact selected
unfinished requests and operational receipts. remove cross-turn session reuse
and submitted-context delta assembly. keep compatible `NativeInputs.poll`
steering in the running session; do not rebuild its view mid-loop. discard the
lease at turn end, preserving dispatchers for effects already entered. do not
call runner-wide `close()` merely to finish one turn.

retain native terminal sealing, product dispositions, current-owner fencing,
control, action recovery and paid-read barriers. `native_receipt_context` and the
recorder remain the operational source; its latest-invocation tail is bounded,
not a claim to contain every old receipt. unresolved effects stay host-enforced
barriers independently of model context. new historical orientation is never
permission to replay them. main's ready-view serving never waits for compaction;
the existing background worker runs when main is idle. strict maintenance
preparation drives its required construction. adr 0082's existing due-nightly
attempt precedes the next compactor/indexer batch and consumes only ready seeds,
retaining the full admitted read/reference scope and unbuilt backlog.

remove the dreamer's snapshot-wide selector, scripted first-search procedure
and search-count completion gate, plus its flat-summary insertion/removal output
path. new archive/explicit-note batches use disposable inference and atomically
append attributed synthesis notes while completing consumed seeds. preserve legacy
summary reads; do not convert old summaries into new notes, fabricate authorship,
automatically import them into the tree or rearm old input. initialize
`dream_through=0` over the empty new tree. drain old
durable rememberer/dreamer scopes before changing contracts; the new policy is
not permission to discard unresolved legacy work. no replacement journal.

startup requires the target schema and role revisions; no dual writes or old
reader remain. remove the recaller definition/output, manifest entry, startup and
mid-turn invocation, deterministic first search, context cache/bundle, trace
writer and obsolete claim-time recall recovery. retain canonical history
reconstruction and the dreamer's isolated dispatch; remove obsolete recaller
tracking and now-unused search-count evidence/checks, preserving actual tool
receipts and needed provenance. retire old recall scopes only after known completion/reconciliation.
remove the recaller's definition/plan and isolated inference path, retaining the
write gate's current-owner/parent-invocation permit. native admission has no
rolling journal or child-turn/token reservations to migrate. preserve existing
main/action/read evidence and unresolved recovery barriers; add no retired
admission compatibility path.

bump dreamer and main contracts, shared memory bindings,
and session compatibility; remove the rememberer's role and definition. the
new compactor and publication contracts are defined above. main retains
direct reads and the note tool. rebuild preserves retained source text/reference
metadata, lane activation receipts, conversation baselines and independent
checkpoint id/digest evidence and authored synthesis notes/references while
rebuilding derived tree/index/vector state. retain `dream_through` and the nightly
attempt marker; rebuild does not make syntheses new seeds.

## 10. implementation boundaries

the standalone python 3.12 package is postgres-specific. reuse SQLAlchemy's
`AsyncConnection`, pgvector, existing serializers/validators and closed value
types. public write functions accept the caller's active transaction and never
commit it themselves. jarvis obtains/fences the owner connection; the library
does not open an independent writer or know owner permits. reads use the composed
bounded read pool. the package exports its memory-table metadata/migration changes;
jarvis's single alembic migration composes them with its canonical eligibility
columns. there is no second schema-version service or generic storage interface.

| public operation | contract |
| --- | --- |
| `activate_lane`, `append_events` | normalized input and current checkpoint → original receipt; archive/checkpoint/leaf changes share the caller transaction |
| `append_note` | host-stamped identity/text/provenance → original idempotent receipt and one leaf; conflicting reuse fails |
| `next_compaction`, `complete_compaction` | plain immutable batch/addressed results; library selects independent complete sources and shared context, validates the whole result, and atomically advances nodes/frontiers; host performs bounded serial inference |
| `view`, `zoom`, `date`, `open` | closed bounded source/node data; frozen view paging, exact source paging and cutoff enforcement from section 6 |
| `search` | validated query, query vector, filters/cutoff/limit → deterministic shared ranking; host performs the single embedding request before this database operation |
| `dream_input`, `complete_dream` | frozen progress/cutoff → eligible view/sample; validated notes plus expected cursor → atomic append/progress; jarvis owns the role and nightly scheduling |
| `status`, `retry_compression`, `rebuild` | existing operator diagnostics and stopped maintenance; never model authority or another service |

entry-point names identify cohesive responsibilities, not an extensible plugin
registry. the library takes plain normalized data, not native sessions, model
clients, jarvis requests/actions, http objects or credentials. both processes use
the same library and database. each supplies its own clients, grants and pool.
the private socket routes online embedding work to the memory service.

| boundary | files / owner |
| --- | --- |
| native history | provider-runtime `agent_runtime/archive.py` and provider codecs: enumeration, complete events, identity and suppression |
| capture | jarvis adapters: stateless collection, admission/activation, normalization and status; call the library's atomic archive/checkpoint operation |
| memory library | standalone package: postgres archive, note append, binary tree, compaction task/result validation, persisted views, navigation, search and repair; no jarvis imports or extra daemon |
| jarvis memory integration | the assistant owns inference, scheduling, vector commits and main-turn context. the memory service owns external mcp/http, capture and online embedding calls |
| shared policy | library memory constants/public schemas and portable `tools.py` declarations; jarvis `settings.py`/`definitions.py` own deployment configuration and cognitive role plans |
| tool adapters | `memory_tools.py`, `memory_dispatch.py`, `read_dispatch.py`, `read_positions.py`, `write_dispatch.py`: consume shared declarations, enforce grants and main save recovery; production transient read recorder belongs to llm-tools |
| integration | `db.py`/migration, `messages.py`/`native_journal.py`, `service.py`, `definitions.py`, `settings.py`, `cli.py`, `tool_composition.py`: source publication, role wiring and endpoints |
| cutover cleanup | `native_runtime.py`, `native_journal.py`, `context.py`, `actions.py`, `decisions.py`, `admission.py`, session compatibility: remove only legacy memory/recaller paths, preserve native owner admission and main/effect recovery |
| deployment | dev-server units, tailnet handler, generated credentials/profile configuration; jarvis dependency pins and deployment files |

reuse existing validators, serializers, SQL transactions, role results, bounded
executor and scheduler. consolidate the secret matcher and search/append
functions. add shared contract types only where producer and consumer need them;
no universal framework or one-caller forwarding layers. remove dead legacy code.

the [integrated delivery plan](implementation-plan.md#memory-delivery) owns
sequencing and dependencies, including the native-main invocation/publication
seam. this contract owns behavior and file boundaries; it is not a second roadmap.

## 11. acceptance and verification

use the completion contract's per-feature designer, independent adversarial
review and temporary red/green/refactor integration/live checks. remove only new
temporary probes after proof; preserve existing authorized groups. broader
usefulness/load evaluation follows in a later pr; no standing qualification
system. native/provider behavior needs a focused live
check with synthetic, test-owned conversations. no private fixtures or interruption
of unrelated sessions. record revision, commands, results and gaps once;
**not run is never pass.**

| boundary | acceptance |
| --- | --- |
| policy | default-deny lanes; independent switches; sharing authorization; external save needs both; main save needs jarvis admit; pending lanes permit only content-free baseline reads; bearer provenance and cognition isolation |
| activation | complete identity inventory including idle/archived/empty conversations; receipt and readable/pending baselines atomic; healthy/new capture proceeds; pending recovery establishes one fresh cut including empty heads; incomplete/ambiguous inventory refuses; retry never moves an established cut; old prefix and recovery gap absent, later turns captured; automatic online baseline uses bounded sync request, no staging/file/stop; additive metadata changes neither identity nor digest, malformed consumed fields still fail |
| capture | complete-event commits under duplicate/stale/lost-response/crash cases; bounded tool head/tail and context suppression preserve original identity/digest; byte bounds include encoding and complete-open/leaf-zoom admission; rejected oversized events retain their valid preceding prefix and park without unauthorized crop or cursor reset; fair sweeps and outage recovery |
| compression | contiguous transactional positions without rollback gaps; aligned binary/free nodes; corrected priority and batched persisted frontiers; fixed-cutoff clipping and compactor self-dependency avoidance; bounded serial retries/parking; complete fitting context; explicit repair preserves originals/progress |
| saves | exact text/provenance, optional unverified id, validation/secret rejection; unpersistable decoded callbacks fail before sql without replacement evidence, while persistable rejected proposals and literal escapes retain their originals; concurrent/retried key gives one original receipt, changed arguments conflict; main/external share append; main crash recovery returns committed receipt even after deadline, proven absence uses original identity; no gate/action; scheduled turns cannot save |
| dreaming | eligible range view excludes mixed synthesis spans correctly; four identity-sampled older originals and explicit partial coverage; valid run-local references; frozen read cutoff and context fit; zero-read/empty completion; atomic notes/leaves/cursor including lost receipts; one nightly attempt, preserved backlog and quiet completion |
| echo / content | all memory-tool bodies/results become content-free references, including malformed saves and bounded range references; no internal cognition capture; attribution, uncertainty and absent antecedents follow section 7 |
| retrieval | shared keyword/semantic/fusion; bounded frozen view pages and typed stale cursors; zoom reaches source parts/full events; cutoff/provenance/date fidelity; complete paged open; typed failures; main paid-read barriers; transient dreamer reads; shared rate/client with no hidden retries; operator-only status |
| cutover / repair | old work drained under current-owner fences; one restorable local snapshot; existing ids/text preserved, no backfill; old paths removed; retries preserve archive and completed progress |

verify the package boundary through the actual jarvis integration: no jarvis
imports in the library, one archive/checkpoint transaction, one shared search/view
implementation, fresh top-level jarvis context and unchanged native client sessions.
prove canonical receipt durability despite projection failure, post-cutover/admitted
eligibility, missing-projection recovery, and retained entered-effect dispatchers.

retain two small regression groups after acceptance: capture/retry and memory
completion (compression, direct saves, dreaming, retrieval and rebuild). keep
synthetic fixtures/minimal runner; delete exploratory/live helpers and unused
dependencies. run affected checks plus `scripts/verify`. restore no old suite;
the wider testing redesign stays open. this documentation change runs no
behavioral or live tests.

## 12. integration evidence

### orientation-first source qualification

2026-11-17: [orientation-first adr 0078](decisions/0078-memory-orientation-first.md) is implemented
in shared [pr 7](https://github.com/NielsdaWheelz/universal-memory/pull/7), commit
`a788c885d5529227de55a9da9d8aa940da00eaba`, and jarvis's
`feature/memory-orientation` adoption. the dependency, frozen lock and compatibility
manifest agree; main's role revision is `jarvis-main-memory-orientation-v1`.
main imports `ORIENTATION_GUIDANCE`; mcp serves `NATIVE_ORIENTATION_GUIDANCE`.
the latter includes external save retries with the original `submission_id` AND
identical arguments; host-bound saves retain host-owned identity/recovery.

- both repositories' `scripts/verify` pass on the final dependency, including
  jarvis's clean wheel installation and dependency fingerprint validation.
- all four shared capture/completion regressions pass on a disposable postgres 16
  with pgvector. the new integrated case proves view/zoom/full-event multi-page
  opening of exact retained text, explicit tool-result omissions, keyword search
  for a fact absent from controlled summaries, and late capture preserving source
  dates after a correction. controlled summaries are not model-quality evidence.
- jarvis's existing `tests/capture_retry.py` passes under `jarvis_runtime` against
  a separately migrated disposable database at `0013`.
- a local authenticated mcp initialize/list probe returns the exact native
  instructions and all six shared tools, including external note retry wording.
  main's composed role contains the shared guidance. no live model was used.
- independent review corrected the live-tool instruction boundary; fleet review
  caught the missing external save-retry wording, now supplied by the shared export.

no storage, traversal, ranking, context assembly or compactor implementation
changed. the common result notice shrank from 188 to 176 bytes, preserving prior
record envelope capacity. source checks do not establish model recall improvement,
installed jarvis adoption or nexus/native session compliance. the
[orientation issue](issues/memory-orientation.md) retains those boundaries.

the integrated f2 source uses memory `13ac202f844110c74559f15c04872c7d0737fc03`
and main role `jarvis-main-subscription-roles-v5`. main receives the shared
orientation instructions, including when its supplied ready prefix trails the
frozen admitted cutoff. its published save callback carries the shared note
policy. the authenticated native mcp initializer returns the full native guidance
and its six tools. see the [combined source evidence](runtime-reliability-and-integration.md#integration-with-the-orientation-first-branch)
for the dependency graph. the installed journey remains scoped to `34d1620`.

the following is the 2026-10-09 delivery baseline. it does not qualify the later
[memory repair candidate](#memory-repair-source-candidate), current nexus or
[completion target](memory-delivery.md). references below to retired chat routes,
private build secrets and equal consumer pins describe that historical artifact,
not present deployment requirements. current nexus uses public dependency fetch.

source work uses isolated branches/worktrees. no production activation, fleet
apply, private credential installation or owner resumption has run. the standalone
package is published privately and both consumers lock its immutable pin with
the three coordinated upstream pins. jarvis's and nexus's final frozen gates,
composed callback and bounded live checks pass. earlier source-overlay evidence
does not replace either final-tree gate.

| owner | source artifact / baseline evidence |
| --- | --- |
| provider-runtime | `d9550d9c53af3d7b608250d9a0db131d78dccf64`: public read-only archive/codecs, internal marking and echo suppression; codex 0.160.0 live persistence/restart/isolation and claude 2.1.289 transcript/fork mappings qualified; successful live claude work explicitly waived after expired oauth |
| llm-tools | `73056dfb23733e68bd32b6765cc34880f69674bd`: production transient recorder; executor/compiler and bounded-result checks qualified |
| llm-agent-kernel | `e1bec2731ec35aa8c07f2eb277d8993332a7490c`: adopts both pins; exact public rendering/preflight, input batches and strict decoded-json completion; protocol/compiler and isolated-role checks qualified |
| universal-memory | private main `d824d33df9c136952f1d01f7c4a4ad389df42ef1`, adopted in both frozen consumer locks; frozen static/build and two real-postgres groups pass; source admission proves complete open/zoom before persistence, including actual host framing and utc provenance; public packaged runtime source is accepted for nexus's existing image contract |
| jarvis | final four-pin frozen static/types/docs/build, clean wheel installation/cli and registry audit pass; retained capture/retry and library completion pass; private mcp, valid-prefix admission, lost-owner search fence, populated migration, exact predecessor drain/snapshot, stopped rebuild and local-save recovery pass; current main-v2 and compactor/dreamer bounded stock live checks pass |
| dev-server | collector/profile/credential/retention source handoff implemented and peer-reviewed; generated shell/configuration, candidate cleanup and authenticated loopback reconciliation checks pass; its release-pin handoff consumes the qualified central source commit; fleet installation remains separate |
| nexus-web | `5b282f2ec35a7624140a5935acc7a8d9b33b8524` on `feature/universal-memory`, based on `origin/main` at `167773ac1`; full static/build and frozen four-pin adoption pass; final v7 actual send/cancel/rerun/regenerate routes, provider codec, canonical executor, mcp/postgres and tagged attribution pass with exactly two contained stock native turns; api-provider responses are synthetic; all five reads, save/read-only plans, other-viewer/undeclared-chain exclusion, revocation and nul recovery pass; private provisioning remains separate |

the model remains `gpt-5.6-terra` on the qualified contained stock 0.160.0 endpoint.
the final main probe used the full catalog, a 127,997-byte historical section
within the 128,000-byte bound and the exact 63,038-byte operative receipt; the
192,221-byte rendered request completed with zero callbacks/actions. this proves
representative provider fit, not a measured maximum context capacity.
one actual compactor turn completed a ready node; one seed-only dream turn used
zero reads/notes and consumed progress. no message, action, model-decision or
durable read-position rows were created, and the nightly marker prevented an
extra run. attributed synthesis append/rollback/retry is separately proved in
the postgres completion checks; model procedure remains discretionary.

synthetic http checks through the actual public embedding runtime prove one
attempt on failure and typed unavailability without lexical fallback. actual
transient recorder/executor checks reuse one same-run receipt, then recompute in
a new run; they create no action/read-position/model-decision rows. the registry
audit reports no known vulnerabilities in its auditable set; the three git-only
kernel/tools/provider packages are unavailable to that registry audit and are
covered by source review, pinned builds and focused checks instead.

the actual nexus dockerfile's api/worker build stages fetch the private pin using
required buildkit secret mounts. token and http-basic scans pass across image
layers/history, installed wheels/source, uv git cache, exported build cache and
logs. temporary build resources are removed. ci and the stopped jarvis builder
still need separately provisioned read access; no image publication ran. nexus's
qualified stack retains sqlalchemy 2.0.46 and psycopg 3.3.2, aligning its binary
package from the old 3.3.3 pin to the driver's official 3.3.2 extra requirement.

provider prepared requests are capped at 4 mib including exact native transport
encoding. definition system/developer material is at most 16,384 bytes each;
output schemas are at most 32,768 bytes; native turns retain the 300-second
operation bound. preflight selects a fitting pending-input prefix; a single
unfitting request blocks before provider entry. actual socket boundary checks
prove the complete envelope limit, including escaped material and input identity.
the authenticated model catalogue publishes no context-window capacity; invent
none and promise no cache hit rate.

run `scripts/verify` in jarvis/universal-memory and `./scripts/test` for nexus's
static gates. the retained library groups use a task-owned empty database via
`MEMORY_TEST_DATABASE_URL`; jarvis's `tests/capture_retry.py` requires an explicit
`--disposable-database-url`. temporary integration/live helpers are removed after
final-tree proof. [installed capture](#native-memory-installed-qualification)
records controllers/sharing and disabled or waived lanes explicitly.

### memory repair source candidate

2026-10-13: repaired source uses normal merges preserving both the repair ancestry
and current provider/kernel/nexus main fixes. the four library prs and nexus
client/build pr are merged; the [streamed-request follow-up](https://github.com/NielsdaWheelz/nexus-web/pull/573)
repairs a real-network finding missed by buffered mocks. source merging does not
install or activate memory. the owner selected
remaining qualification issues and cleanup; incomplete live acceptance stays open.

| package | exact final pin in both consumers |
| --- | --- |
| llm-tools | `5a37102bc73c1af0c23e63c5b70df320661f63ed` |
| provider-runtime | `98ea2f2a8646bf42aec943596f88135512f612bd` |
| llm-agent-kernel | `533ae2364cc7aa816b8ed58122dce3a04bb2f1af` |
| universal-memory | `5d52e6a266c9769dafa318a24c21236db8929903` |

pyprojects, frozen locks, installed git provenance and jarvis's compatibility
manifest agree. frozen registry versions, model, schemas, corpus policy and
authority are unchanged. kernel base instruction is v3; jarvis role revisions
advance for presentation. read bindings advance to v3 for changed result packing;
save remains v1. one v2 native codec replaces v1, with no compatibility reader.

three writers implemented separate boundaries; independent adversarial reviews
also corrected tool-plan placement, unexpected http statuses, private redirect
logging and unexpected json-rpc notifications. quoting preserves raw text and
identities while using more prompt bytes. stable nodes precede volatile
footers/tasks/clocks; older samples are arrays and compactor output is raw prose.
nexus supports the current stateless json endpoint; missing save receipts never
prove that a remote note is absent.

controlled red → green → refactor evidence:

- presentation: seven initial failures; eight final cases pass. actual jarvis
  worker/bootstrap composition: two initial failures; two final cases pass.
- native codecs/readers: 48 initial failures plus four unchanged cases; 53 final
  cases pass, including unaffected digests and malformed later suffixes.
- nexus: 45 actual-sdk/portable-dispatch cases and six catalog-derived grant
  checks pass. compose proves both build-secret grants and unset-key failure.
  synthetic transport/fence surfaces do not prove canonical nexus rows/routes.
  real transport exposed `RequestNotRead` in response correlation. one request
  hook caches exact sdk bytes before send; stream probes and the actual socket
  case pass without a retry/catch. the binding revision advances to v3; pins,
  schemas and policy epoch remain unchanged. independent review and a final
  complete `scripts/test` pass.
- after access was restored, the full provider non-live suite passes: 982 cases,
  one existing skip. kernel's full non-live suite passes: 176 cases, two opt-in
  live cases deselected. previously denied socket/process/setgid checks pass.
  tools' 39 focused checks pass. no new permanent repair cases were added.

final frozen library lint/types/build pass; nexus `scripts/test` passes including
web/extension builds, tool projection and one migration head. jarvis `scripts/verify`
passes static/types/docs, source/wheel build, clean installation/cli and network
audit. no known vulnerabilities were reported in its auditable set; git-only
kernel/tools/provider packages are not registry-audited. the former network
blocker is resolved.

real-postgres integration passes on empty migrated pg16/pgvector 0.8.1:

- actual codecs → collector → http → archive/checkpoint/leaves, rollback and
  inclusive lost-response retry; inline-image and both document forms.
- exact main/dream/read presentation and older samples; the 2,047-leaf
  irreducible forest returns typed blocking with zero inference.
- stopped full rebuild preserves originals, leaf positions, checkpoints, dream
  cursor/nightly marker, invalidates snapshots and reconstructs a fitting
  ordinary view using controlled ~512-byte summaries.
- actual nexus client/mcp save-loss and outer-deadline uncertainty, one-note/leaf
  exact-id original receipt replay, changed-argument conflict and revocation.
- jarvis's retained capture/retry check and all three retained library cases.

ordinary operations use runtime grants; only stopped full maintenance uses the
existing migrator role under the deployment lock. inference/fences remain
controlled, so this proves neither live model content nor canonical nexus chat
admission/rows. fixture corrections changed readiness/migrator setup and summary
length, not release behavior or assertions. task containers and temporary
credential state are removed. the original jarvis checkout incorporates the
repair through normal merges and also passes frozen `scripts/verify`; five pending
product documents are preserved byte for byte in local commits.

the then-open live inference/native persistence and canonical nexus route checks
are resolved by the [current evidence](#memory-completion-source-qualification).
[target-host image qualification](nexus-memory-image-qualification.md)
remains separate.
the memory library is now public; jarvis's hosted verification fetches its exact
git pin without a private-dependency credential.
synthetic proof does not waive those requirements. dev-server retains its prior
qualified release pin until the complete repair candidate is qualified; no fleet
apply, private provisioning, personal-history admission or activation occurred.

reproduce source checks from each repository root with its frozen environment:

```sh
scripts/verify                   # jarvis and universal-memory
./scripts/test                   # nexus
uv run --frozen pytest tests -q           # kernel non-live suite
uv run --frozen pytest tests --ignore=tests/live -q  # provider non-live suite
MEMORY_TEST_DATABASE_URL=<disposable-url> uv run --frozen python -m unittest discover -s tests -v  # memory
uv run --frozen python tests/capture_retry.py --disposable-database-url <disposable-url>  # jarvis
```

the owner requested cleanup after issue recording. all new temporary probes,
fixtures, helper environments and build outputs are deleted after the final
available checks; unfinished live cases must be regenerated from the repair
contract on their qualification host. existing approved regression groups remain.
prs retain the exact reviewed commits; no permanent repair harness ships.

### memory completion source qualification

2026-11-14 local date: [adr 0070](decisions/0070-nexus-capture-and-memory-delivery.md)
and [memory delivery](memory-delivery.md) are implemented in isolated
`feature/memory-delivery` worktrees. original checkouts and personal histories
are untouched. this is source/isolated qualification, not installed activation.
the delivery commit owns jarvis's code, four immutable pins and compatibility
manifest; dev-server's release pin names that exact jarvis commit.

| artifact | immutable source |
| --- | --- |
| universal-memory, both consumers | `27d6f1b4e2ddcbc2aa831eb6066f384fccb552ad` |
| jarvis provider-runtime | `7a2493e5f4da34f6d9a32e2504d8fc6333482385` |
| jarvis kernel | `8524c8c737bbe56a0993da1421084d0122d08f49` |
| llm-tools, both consumers | `8989f3afdcc640f775bd0cc9e7a0b4c246f10e57` |
| nexus application | `12f74c865eb289e186ff33b310f8d34a28c9220d` |
| nexus provider-runtime | `adf5a5a44783f67fc4a8950b2ae499a98bb657c4` |
| nexus kernel | `e5c46d397758d6a0e504a091f5c0e809ebdeab9a` |
| dev-server configuration source | `ec0dc3a32054df3a4539cee6bb82a3d7543c4f92`; later release-pin-only handoff selects jarvis |

the library owns the closed nexus envelope and transactional append. jarvis adds
three authenticated source routes and migration `0007` after `0006`, without a
new table or native lane. nexus adds `memory_exports` in migration `0346`, stamps
future eligibility at admission and freezes the export in its canonical terminal
transaction. its existing scheduler publishes the durable prefix and deletes
only exactly acknowledged exports. disconnected capture retains owner metadata;
client and upload credentials remain disjoint.

independent design, red/green, refactor and cleanup reviews covered each writer's
boundary. reviews caught stale terminal snapshots, overlap cleanup, lost save
receipts, digest timestamp spelling, source bookkeeping in summaries and prompt
ambiguities. the fixes use existing transactions, insertion/rendering primitives,
job scheduling and dispatchers; no compatibility path or new workflow layer.

functional evidence, using disposable pg16/pgvector and the current nexus pg15
schema, real loopback http/mcp, authenticated native persistence and paid models:

| boundary | observed result |
| --- | --- |
| library / central capture | eight temporary postgres cases and all three retained regressions pass; fresh `0→0007` and populated `0006→0007` agree with installed library schema, preserve originals/digests and enforce stopped migration/runtime grants; capture middleware rejects wrong scope/admission before parsing; writes bind the parsed owner before their transaction and commit archive/leaves/checkpoint before acknowledgement |
| export durability | exact old replay returns its original receipt after later progress; changed run/sequence/digest rejects, including timestamp spelling; transaction faults leave no partial turn; five deleted-source exports project sixteen logical events; commit/lost reply, local cleanup crash and overlapping publishers converge without duplicates |
| nexus source | current successful, error/partial and queued-cancelled turns; saved excerpts/receipts without refetch; fresh raw-sql tool settlement; retry lineage and out-of-order terminal settlement; pre-cut admitted turn excluded; deletion/outage/restart preserves pending content; malformed/oversize head parks without losing the terminal or advancing the source |
| mcp / retrieval | actual sdk initialize/list/call covers all six operations; original/source/note/synthesis provenance, two-page exact opening and eight near-limit control/unicode notes; exact save replay, changed intent, nul and permission rejection; frozen two-page view survives append, fresh view advances, evicted cursor rejects; actual embedding indexing/search returns three lexical and three semantic candidates with zero missing embeddings in the bounded dream corpus |
| jarvis main | actual `NativeRunner`, `_compose_main`, journals and dispatchers: canonical request→projection→ready fixed view→fresh turn; model save/search/open plus all five read dispatches; one note/leaf/original receipt, no gate/action; scheduled and dream plans cannot save; next fresh turn sees the note and exact current request; retained capture/retry proves recoverable failed projection and fencing |
| compactor | rendered first request contains the priority and numeric 512-byte target; actual model keeps the owner's monday correction/reason, identifier and failed verification; raw prose seals into the node; controls/unicode traverse actual presentation/readiness without changing originals; stable historical content precedes volatile task/clock; provider cache counters observed, with no hit-rate claim |
| dreamer | actual nonempty synthesis distinguishes restored table count from failed controls, explicit rejection from mere non-assent, and uses both exact supplied references; open/zoom recovers its originals; note/leaf/cursor commit atomically, no action/message/wake; current-owner loss after a real terminal rejects commit; controlled rollback, future-reference rejection, empty success, fixed cutoff, older sampling, nightly marker and no self-seeding pass |
| nexus tools | full asgi authentication with real signed task token/jwks; send/cancel/retry routes and canonical rows; paid provider-function and native-callback journeys cover all six tools; owner/complete-chain/read-only/helper exclusions; initialization/call auth, rate limit, unavailable, malformed response, cancellation and defect semantics; lost committed-save response and actual outer deadline remain unknown until exact original `Call.id` receipt replay |

jarvis live inference used stock codex `0.160.0`, model `gpt-5.6-terra/high`,
library `27d6f1b`, kernel `3e083ef` and provider `22aee34`. final kernel/provider
pins change only metadata and one additional claude archive bookkeeping kind;
inference/session code is identical. final frozen artifact replay qualifies that
codec change without buying duplicate inference. nexus keeps its current
stock `0.165.0` composition and used `gpt-6-luna` through both actual routes.
no consumer was downgraded to force equal pins.

current codex `0.169.0` and claude `2.1.325` (`sonnet 5.5`) produced real persisted
task conversations, image/document references and loaded memory mcp calls.
baseline exclusion, collector restart after lost committed acknowledgement,
incomplete copied tail, changed-history parking and diagnostic-only retry pass.
actual fork metadata retains uncertain inherited copies; controlled exact origin
proof separately qualifies direct coverage/all-copy progress. missing or transitive
proof retains eligible copies; changed existing identity rejects atomically. no naturally persisted interrupted tool tail was observed;
its stable-prefix behavior is proved with controlled native-artifact faults.

current codex list responses omit internal/fork fields. the archive reader now
reads authoritative content-free thread metadata before body access, at the cost
of one metadata rpc per thread per inventory pass. four explicit claude request/cache/tool-name
bookkeeping kinds are excluded; real tool calls/results remain. actual codex and
claude memory calls archive blank references, with no recalled/query/note prose
echo. nexus native sessions are marked internal before generation and excluded
from native capture.

fleet rendering passed six temporary subprocess cases against actual frozen
jarvis/nexus validators, including rotation, modes, disabled capture, invalid
input preservation and all fifteen disposable native profile configurations.
codex's actual cli writes/reads nine profiles; claude's writer handles six.
actual codex/claude mcp loading is additionally proved in two task homes.
codex's restrictive test home required explicit permission for its two model-used
`memory_view` and `memory_save_note` tools; this does not prove every installed
home's permission posture.

anonymous no-cache `docker buildx bake --set '*.platform=linux/arm64' --no-cache
--load` builds of current nexus api/worker/worker-checkout pass. actual image
inspection proves locked packages, non-root runtime and current schema/source
where embedded; worker-checkout deliberately receives application source by
mount. scans of 51 raw/decompressed layer files, output and environment find no
task memory credentials. actual compose grants the client only to api/interactive
and upload only to background; helpers/native hosts receive neither.

| linux/arm64 image | local image id |
| --- | --- |
| api | `sha256:58a8e50c271fcdf858ffe34282a0e116d50be5eb0286816b7b5279fa5026246c` |
| worker | `sha256:f1c6722f420df3d2610c8ed927edeb71c22442c8edd89473f98fe7c9c51d8e1b` |
| worker-checkout | `sha256:ab1dd2d2f2cc07ee0d362cd8648be505b87e24987a8768a95c1053b123e5583b` |

the local amd64 attempt failed with `exec format error`; no emulation was
installed and no remote docker service started. target-platform build/runtime
proof remains in the [image handoff](nexus-memory-image-qualification.md).
an earlier disposable nexus fixture had an incorrect processor label and helper
cwd; its native closure stayed honestly uncertain. fresh correctly composed
current-image runs supplied the successful receipts; no failed turn was replayed
or relabelled complete.

final commands: library `scripts/verify` and its three retained postgres cases
pass; nexus `env -u PYTHONPATH ./scripts/test` passes; provider non-live pytest
passes 983 with one existing absent-sdk-case skip because the sdk extra is installed
(40 live cases deselected), kernel
passes 176 (two live cases deselected); both pass formatting/lint/types/build.
jarvis `scripts/verify` passed lock/sync, static/types/docs, source/wheel build and
fresh wheel import/cli checks, then reported 19 pre-existing audit findings in
four packages. that dated failure was subsequently resolved by the
[native rollout source qualification](#native-memory-rollout-source-qualification);
it is not the current audit result. git-only package security is not established
by that index audit.

new temporary probes/helpers/fixtures are removed after reviewed proof; approved
regression groups remain. no permanent test framework ships. original resources
and any explicitly handed-off live host remain with their owners. no private
fleet configuration, production activation, personal-history admission, discord
delivery or connector effect ran in that source qualification. subsequent
[installed capture](#native-memory-installed-qualification) is recorded below;
[nexus private access](nexus-memory-client.md) records the installed owner
grants and capture registration. load/usefulness, historical import and
backup/restore remain deferred as agreed.

### native memory rollout source qualification

2026-11-14: [adr 0072](decisions/0072-native-memory-rollout.md) authorizes the
native rollout. current main and memory source are composed in isolated
`feature/memory-rollout` worktrees, preserving the original checkouts. these are
source and restricted task-boundary receipts; current installed results follow below.

| target dependency | exact pin |
| --- | --- |
| universal-memory | `11f4220031d56f71d5a732b748a9bbb52c842e0e` |
| provider-runtime | `adf1b714dec6b2517ba468085674665923c237fc` |
| llm-agent-kernel | `419e5fe3e251e9ffdf506ae88fb7149fac6e1549` |
| llm-tools | `8989f3afdcc640f775bd0cc9e7a0b4c246f10e57` |

the source contract now declares eighteen native lanes plus `(devbox, jarvis)`:
each host has three codex and three claude accounts, including its existing
distinct `claude-work2` home. the selected declaration admits twelve native
clients on macbook/devbox and capture-only jarvis; arch is disabled and nexus
is null. migration `0008` extends the account constraint and grants runtime
schema inspection without adding a table or rewriting originals. this does not
qualify every installed native home.

the archive maintenance pin reads current native formats without upgrading the
contained cognition runtime. codex inventories require both the all-provider and
configured-provider native views: the former supplies the unrestricted provider
contract, while the latter preserves additional native identities omitted by the
database-backed view, including three on macbook. both must finish; neither
is a fallback. canonical metadata/history select originals, same-scope duplicates
collapse by native identity, and cross-scope contradictions still block activation.
both complete observations remain required. observed unions contain 317 personal
and 1,202 work identities on macbook; listing paths never choose source content.

legacy codex uses one full native turn per page; paginated history uses one item
per item page. measured aggregate responses of 6,039,580 and 8,821,663 bytes reduce
to unchanged ordered evidence within existing 4-mib frame/event limits. this costs
extra local calls and legacy history reconstruction, lengthening initial inventory.
claude raw file records allow 8 mib to validate an excluded 4,268,702-byte request
log; event and cognition limits stay unchanged. the larger temporary allocation is
explicit. no record is silently skipped, truncated or imported to get a baseline.

claude workflow children use `workflow/<run>/<agent>` identity and retained native
parent metadata across relocation; disjoint direct/workflow streams stay distinct.
known bookkeeping is excluded, fork-context references retain their exact empty-body
attribution, and optional prompt context remains digest-distinct from explicit null.
54 temporary protocol cases pass, including previous identity/digest parity,
bounded rejection, cursor cycles and required-view failures. the provider's 983
existing nonlive checks pass with one expected sdk-present skip; a separate clean
base-wheel check proves sdk absence. paid/live tests are not inferred from that
suite. the archive's actual formerly failing native read also passes from the
built wheel. current native inventory completion and installed journeys remain
separate rollout evidence.

the provider also repairs inherited http mcp containment: the existing startup
read resolves the exact cwd and explicitly disables every inherited server.
empty native tables merge rather than erase registrations. actual stock
`0.160.0` restricted threads expose no tools, report all four synthetic inherited
servers disabled and make zero http/stdio requests, with no model call. seven
temporary protocol cases cover exact cwd, malformed-map refusal and unchanged
ordinary clients. its existing suite still passes. installed thread qualification
after native profile publication remains required.

stock `0.160.0` also reads account-level instructions despite empty execution
environments. the contained unit now masks exactly `AGENTS.md` and
`AGENTS.override.md`. an actual same-user systemd/stock prompt-input probe exposes
synthetic account instructions before masking and neither default nor override
afterward, with zero model turns. owner input and unrelated account access remain;
outside file bytes/modes and an absent override are unchanged. the instruction
cache starts empty in the fresh host and cannot acquire masked content. a separate
actual namespace probe shows that outside atomic replacement makes the new file
readable; later creation of an absent override is also unmasked. profile publication
therefore runs with application and contained host stopped, followed by fresh host
startup and effective-thread qualification before cognition. these mounts provide
no live local-mutation protection.

the maintenance kernel changes only its provider composition, five inherited
registry security revisions and one existing protocol fixture to include the
real native empty server map; its implementation and stock 0.160.0 catalogue remain
unchanged. all 176 nonlive kernel checks pass. the jarvis lock changes only
the two git pins and their dependency metadata, preserving every registry version.
its full frozen verification passes, as do retained jarvis capture/retry and the
library's three capture/completion checks against separate disposable databases
at the final schema. no temporary feature test is added to the standing suite.

the merged main supplied `filelock 4.2.4` and reduced the earlier nineteen audit
findings to six. targeted compatible updates to `msgpack 1.2.3`,
`opentelemetry-api 1.45.2` and `pyasn1 0.6.5` remove the remaining findings.
four real-consumer probes pass: requests/cachecontrol file persistence; bounded
malformed-msgpack rejection; actual mcp/provider trace propagation and malformed
trace rejection; and asn.1/google-auth certificate/signature handling. valid
behavior remains intact; malformed-input handling tightens. no suppression,
provider/model upgrade or blanket registry refresh was used.

full target `scripts/verify` passes frozen lock/sync, formatting/lint/types,
documentation links, source/wheel build, fresh wheel import/cli and the network
audit. the audit reports no known vulnerabilities in its auditable set; its
existing git-only kernel/tools/provider exclusions remain. targeted shell syntax
and shellcheck pass for the changed deployment scripts.

| stopped-state boundary | observed source result |
| --- | --- |
| target cutover | fifteen real-postgres checks pass: runtime schema `0008`, preserved terminal v2/v3 uncertainty, refusal of unfinished/unknown authority, bad digest and unknown paid reads, and exact accepted/rejected installer schema heads |
| runtime schema grant | four actual installer-excerpt checks pass: `0004` stays read-only; held ownership refuses without a grant; stopped installation changes only the schema-read grant; repetition changes nothing |
| temporary predecessor | thirteen exact-predecessor checks plus five linux helper checks pass; actual `0004→0005` preserves ten notes/two summaries; the old and new remembering predicates find no eligible groups; malformed/writable host mappings refuse and helper execution leaves all nine tables unchanged |
| worker v10 | fourteen real cli/postgres checks pass: enrolled `dev-server` replaces worker `devbox`, exact target capture is retained, finalized validated v9 receipts stay opaque/unchanged, and unfinished, malformed or unknown contracts refuse; memory provenance remains `devbox` |
| archived delivery | 59 real-postgres cases prove exact claim-bound delivered conclusions and all-input settlement distinguish old inline results from owed reports; approval, suspension, missing delivery and later outcomes remain blocked. read-only production source comparison resolves four false blockers without changing original actions; installed activation remains separate |

the snapshot helper also exposed an actual client-version mismatch: postgres
18.6 produced the 3,399,555-byte archive, while bare `pg_restore` selected 16.16
and rejected it. forwarding the same database environment selects 18.6 and
lists that archive successfully. this check mutates no database and does not
establish a completed production restore or migration.

on the target's linux 6.8/ext4, util-linux 2.39.3 and systemd 255, private task mounts
prove the read-only id-mapped state boundary: original owner/modes stay unchanged;
jarvis sees its own uid/gid with `0700` directories and `0600` files; actual skid
private-file reads pass with home restriction, no-new-privileges and zero effective
capabilities. writes, unlink, chmod and creation refuse; atomic file and nested
directory replacements remain visible. replacing the state-root inode requires
a stopped remount. no credential/state copy, daemon or application privilege
wrapper was added.

the old fixed service cli rejects the live fleet state. the enrolled owner's
`v0.24.2`, source `d4afbfcec963b1f231fc117675120eff1685e881`, is the qualified
replacement (sha256 `472a1899dd13b863397cb5b00ed871e0a6a313ba6b958fe87a68974516aad68e`).
through the restricted task view it reports dev-server/macbook successfully and
arch `unavailable`; the actual jarvis `WireInventory` decoder and shared installer
verifier accept those results. the installer holds the existing stopped-deploy
lock, checks the candidate before replacement, and makes the mount a service
prerequisite. this is not an installed service receipt.

the contained host's actual config loader initially could not traverse private
`/etc/jarvis`. its single public mapping now has a read-only file bind inside the
host namespace. actual `niels:codex-clients` loading passes while the original path
stays inaccessible, root ownership is preserved and writes refuse; no-new-privileges
and empty capabilities remain. immutable bridge
`d9968b6b09699cf9c12d05a7b4c51b4443198192` contains that unit fix; target source uses
the same boundary. production host startup/containment still requires its own
receipt.

the following installed receipts supplement this source proof. the
[active rollout](implementation-plan.md#memory-installed-rollout) records completion
and the named deferrals.

the installed restart exposed work entering discord before its initial validated
catch-up and a paused-only replacement check that blocked repairing the resumed
service. four temporary composition checks use the real coordinator, gateway and
loopback http with scripted discord transport: delayed readiness/catch-up, early
wake retention, shutdown before/during readiness and invalid configuration.
nineteen real postgres 16/runtime-role checks prove routine activation preserves
initialized stop/pause/resume, rejects missing or other-scope initialization, and
retains ownership, native-state and action barriers. only provider-plan composition
is scripted. the paused migration predicate is unchanged. independent review and
full `scripts/verify` pass; that artifact did not qualify pending-login shutdown.
the later [f2 repair](runtime-reliability-and-integration.md#implementation-evidence)
has its own isolated transport/process evidence and separate installed acceptance.

### native memory installed qualification

2026-11-15 utc; the owner-local rollout began 2026-11-14. selected jarvis:
`33674139c82ca5d2d7d0988de0b8ed771f1d4fd4`; both collectors remain at
`a3afcdc353029a8ea82425791cdc68fd42c5f759`, with the same four pins above.
the main/native model and quiet-memory receipts were recorded on `a3afcdc`.
the central startup/activation repair leaves memory and capture contracts unchanged;
its actual restart is qualified separately. consumers need no matching application
revision when their public contracts remain unchanged.
database `0008`; official contained stock `0.160.0`; installed skid `v0.24.2`
at `d4afbfcec963b1f231fc117675120eff1685e881`. the temporary bridge is pruned.

| installed boundary | observed result |
| --- | --- |
| migration and authority | native conversion succeeds; three finalized archived uncertain actions are compatible, zero incompatible or in-flight actions. after owner resume and the new main turn, original projections remain unchanged: 21 actions, 10 notes, 2 summaries, 79 messages, 180 model decisions and 89 read positions; only the retired column and derived embeddings are outside those original projections |
| containment | same-release service secret/process checks pass. after stopped profile publication and fresh host startup, the actual restricted thread disables the inherited memory server, exposes zero native tools and makes zero model calls in the authority probe |
| skid state | actual installed cli reads under the restricted jarvis service uid succeed for dev-server/macbook; arch is unavailable and deferred. the read-only live id-map uses the source-qualified atomic-replacement/write-denial boundary; replacing its root inode requires a stopped remount |
| private ingress | both hosts authenticate over verified https on `8443`; only `/v1/memory` and `/v1/mcp` route to jarvis. skid's root and other handlers are unchanged. all twelve installed sdk clients initialize and list the exact six tools |
| transport grants and saves | unknown bearers return `401`; capture-to-mcp and client-to-capture return `403`. one synthetic save creates one note/leaf; exact retry preserves identity/time/text, changed text returns typed `submission_conflict` without mutation. devbox reopens the macbook note with its own credential and exact provenance |
| owner main | actual discord resume and synthetic request complete; response delivered. the fixed historical view includes the pre-existing seed. all five reads and save return success; date/view/zoom/search/open reach the seed, exact open preserves its text, and search observes both lexical and real semantic candidates. main's note uses its original invocation-derived provenance and is externally openable |
| canonical projection | the new main attempt commits all original call/reply evidence; twelve memory-tool archive records contain references and empty text. all four new canonical messages retain exact text/source time. publication backlog is zero and action count stays 21 |
| quiet memory | automatic catch-up for the latest nightly occurrence appends one 328-byte attributed synthesis with four exact openable references, consumes seed range `[0,9)`, and creates no waking/host/extra-assistant message. later arrivals remain pending for the next occurrence. persisted nodes exceeding the free-node input bound prove actual serial compactor inference; all output remains within the node bound, with no construction park |
| private connector environment | source and installed environments omit the retired keyring; the required single secret and key version remain present. the strict private-state installer accepts them; no ciphertext migration is needed |
| native client journeys | nine normal-alias model journeys save/search/open exact synthetic notes with attribution; all six operations succeed collectively. three explicitly model-waived claude profiles pass save/exact-open through their own installed sdk credentials; two also prove search, while macbook claude-personal's seed proof does not. provider login/quota failures are not counted as successful model checks |
| daemon adoption | five quiet codex daemons are bootstrapped through their normal wrappers after two immediate quiet observations each. native `0.169.0`, remote-control settings and profile/instruction bytes and inodes remain unchanged; global catalogs load six authenticated tools. macbook codex-work2 waits for idle. a global catalog or fresh cli journey does not prove an already-running thread reloaded its connection |
| application restart | repaired `3367413` activates with the original resume and no synthetic control: three compatible archived uncertain actions, zero incompatible or in-flight authority. actual authenticated https returns `200`, validated discord catch-up completes, main reaches `no_work`, and systemd records zero restarts. same-release containment and actual service-uid skid reads pass again; arch remains unavailable |
| capture recovery | both unchanged collectors restart once. the final repeatable read snapshot preserves all ten activation timestamps and all 4,783 prior native source identities/cuts; five initialized checkpoints retain their exact id/digest and seven null checkpoints advance. all eleven selected conversations (five per host plus the outage conversation) have each expected owner event once, complete unique parts, exact native id/digest/date/utf-8 hash and observed head; zero parks. both old prefixes, two and ten events, remain excluded. all 39 observed native memory-tool rows contain references and empty prose |
| original-state comparison | after repaired startup and collector recovery, `target-originals.json` matches all six frozen original table projections at the counts above. it preserves the previously proved migration correspondence and excludes the retired `remembered_at` column; derived embeddings remain outside raw-original hashes. canonical unfinished inputs, active native attempts, entered/pending actions and outbox are zero; the recorded resume remains effective |
| captured originals through mcp | the installed macbook claude-personal client reopens all five macbook originals, the five earlier devbox originals and the separate outage owner event. exact text hashes, native ids/digests, source dates and full provenance match; every selected part is complete and unclipped with no remaining cursor. earlier devbox own-credential reopening of a macbook note independently proves cross-host direct-note access |

these receipts prove installed functional behavior, not the deferred usefulness
or load study. the online rollout passes within the explicit
[lane exceptions](implementation-plan.md#memory-installed-rollout).
one devbox claude-personal sdk check ended with an unclassified exception group
after saving; its retained diagnostics cannot establish the cause. replaying the
same submission returned the original receipt, then exact search/open passed.
this proves retry recovery, not an explanation for the first failure.
two claude model journeys are proved from their original retained native tool and
terminal receipts after a probe decoder failed; their original cli exit statuses
were not retained. the successful tool evidence does not imply those exit codes.
temporary rollout probes, fixtures, disposable databases, private qualification
receipts and accepted transition snapshots were removed after final review. the
obsolete copied worker-client credential file was byte-identical to its stopped
snapshot and unreferenced by the current runtime; it was removed too. operational
credentials, native histories and the canonical private bundle remain. labelled
synthetic memory records remain append-only. existing approved capture/retry and
completion regression groups remain.

## per-conversation baseline source qualification

2026-11-15, adr 0073. provider [pr 55](https://github.com/NielsdaWheelz/llm-calling/pull/55)
and memory [pr 5](https://github.com/NielsdaWheelz/universal-memory/pull/5) are merged.
kernel [pr 27](https://github.com/NielsdaWheelz/llm-agent-kernel/pull/27) adopts the
provider change on main. the qualified stock-0.160 composition uses immutable
provider `70178ec8bb5b54304367ad60c0732447084a37c7`, kernel
`da33773662089a72992c9aec1f938c76d9cb95ab` and library
`93e02af07fee7e79250fb800835c324f092b5bec`. provider/kernel compatibility artifacts
are tagged `jarvis-memory-partial-baselines-2026-11-15`; no maintenance branch,
cognition upgrade or registry dependency change is required.

22 temporary provider protocol/file cases pass on both provider compositions;
existing suites pass 1,000 and 983 cases. kernel's 176 existing checks pass.
real-postgres library proof covers atomic mixed inventories, pending write denial,
later fresh/empty cuts, idempotent resolution and immutable established cuts.
jarvis's temporary HTTP/collector/postgres journey covers complete/incomplete
inventories, healthy/empty/pending/foreign identities, new conversations, recovery
gap exclusion, restart deduplication and v2 wire refusal. a real localhost HTTP
server plus native claude transcript reader independently proves capture and
reopening. populated 0008→0008a preserves original rows, cuts, checkpoints and tree;
runtime-role grants permit only the specified transition. fresh migration also
passes; the installed-compatible patch ends at 0008a. subsequent integration
with work-records pr 65 also qualifies fresh 0→0010, preserving the chain
0008→0008a→0009→0010 and the independent work table/grants. memory capture code,
work-record code and the v2 activation refusal retain their reviewed behavior.

independent provider/library/jarvis reviews pass. frozen static/types/docs/build,
clean installation and registry audit pass for both jarvis compositions and the
combined main source. the clean-wheel check now verifies exact runtime pins and
the packaged session manifest. retained capture/retry and all three library
capture/completion checks pass after the main integration. only new temporary probes are removed
after final verification. installed acceptance is recorded separately in the
[rollout plan](implementation-plan.md#per-conversation-capture-amendment).

### collector discovery and fairness source qualification

2026-11-15: the normal installed journey after bounded native paging still took
roughly seven minutes on dev-server and thirteen on macbook. the cause was
content reads delaying later homes' discovery. the collector contract above now
separates all active metadata sync from a cooperative content slice, alternates
recent activity with oldest waiting work, and never treats parking as caught up.

both frozen compositions pass all required static/build checks and retained
capture/retry. twelve temporary scheduling cases pass; two real authenticated
http/runtime-role postgres/native-file journeys fail on the predecessor and pass
on this repair. they prove head-only recovery, exclusion of the recovery gap,
unchanged-hint operator retry, and exact cut/checkpoint/original preservation
across collector restart. independent code, test and contract review passes.
new probes and disposable databases are removed after qualification. no schema,
api, binding revision, provider/kernel pin or capture boundary changes. installed
replacement and fresh ordinary capture latency are qualified below.

### installed collector repair qualification

source [jarvis pr 69](https://github.com/NielsdaWheelz/jarvis/pull/69) and
[dev-server pr 218](https://github.com/NielsdaWheelz/dev-server/pull/218) are merged.
central and both online collectors select
`b6cf4b32d32f2b01291d47291a206d4fc744fce4`, immutable tag
`memory-collector-fairness-2026-11-15`. provider `6582551`, kernel `42e7ecd`,
universal-memory `93e02af`, stock cognition 0.160 and schema 0008a are unchanged.
v2 stays unactivated; no standing maintenance branch remains.

the stopped-to-running comparison preserves all 13 lanes, 5,262 conversations,
12,706 originals, 28 notes and 12,724 leaves exactly, including cuts and
checkpoints: snapshot hash
`52669688d23993112067e667cdb40f5f86ea8a2a951690f3b8fac59af17e2760`.
canonical resume sequence 4 persists; no action is converted and the three
finalized compatible worker records remain opaque. the same-release contained
host, containment and both online gateway reads pass. jarvis is active with zero
restarts. the old selected release is pruned. an actual mcp read reopens the
prior exact 77-byte synthetic original with its original identity and digest.

collectors start at 2026-11-16 00:13:02 utc on macbook and 00:13:12 on dev-server,
with six active lanes each and authenticated v3/exact dependency checks passing.
only the collector launch changes. all six native mcp entries are already exact;
instruction/private configuration files and all ten original private inputs are
preserved. one macbook claude-work2 native configuration has a separate publication
93 seconds before its installer begins; its writer is unidentified, its owned
memory entry is still exact, and the installer neither rewrites nor rolls it back.

exactly one fresh normal persisted work2 turn per host then passes: model exit 0,
one owner event and one assistant event, complete unique parts/leaves, exact
final checkpoint/digest and no baseline/capture error. one installed native mcp
client opens both captured originals exactly and unclipped; this is not a new
per-host client qualification. root's actual shared search independently returns each
expected assistant record. no synthetic launch was repeated.

| host | model completion utc | inventory observation utc | stored archive receipt utc | first committed-read observation utc | model→receipt | assistant record |
| --- | --- | --- | --- | --- | --- | --- |
| macbook | 00:14:14.826702 | 00:15:02.733563 | 00:15:22.313590 | 00:15:26.635637 | 67.49 s | `e2a3776f-5bf9-4df1-a657-3f7af22791fa` |
| dev-server | 00:14:42.487839 | 00:15:31.190852 | 00:15:47.118229 | 00:16:01.232543 | 64.63 s | `eea7df6a-6349-4e32-b187-af6822baf0e9` |

all clocks above are 2026-11-16 utc. inventory timestamps are observations, not
registration commits; stored archive receipts are not exact wal commit clocks.
committed visibility is bounded by each receipt and positive read observation.
thus post-inventory receipt delays are 19.58 and 15.93 seconds, with committed
visibility observed within 23.91 and 30.05 seconds. exact mcp responses were
observed by 00:16:01.241 and 00:17:10.187 respectively; these later manual proof
times are not ingestion latency. no sub-minute end-to-end or fleet load claim
is made. the prior repaired-paging-only observations were about 792 and 415
seconds; this qualifies these ordinary post-restart journeys, not a benchmark.

the final snapshot has 13 lanes, 5,264 conversations, 12,816 originals, 28 notes
and 12,834 leaves, hash
`cef9cceb3ee4a094fb627b5376782ce1d33fd48bbc48bfef809e79fe911de47a`.
comparisons against both the stopped predecessor and original pre-rollout state
pass. two conversations and 110 originals/leaves appended since the stopped
snapshot; four existing checkpoints changed without a cut reset or changing
a digest under the same id. opaque changed ids alone do not prove ordering.
there are no duplicate parts/sequences, incomplete events or originals beneath
pending baselines. temporary proof code, disposable databases and copied private
stages are removed after review; native histories and append-only evidence remain.

remaining coverage is explicit: 21 dev-server conversations have proven missing
native source dependencies; two macbook conversations remain unavailable. both
macbook primary files exist and grew during metadata observation, which proves
neither stable-head failure nor complete native lineage. their cause is
[unresolved](issues/macbook-work2-pending-baselines.md). healthy/new capture
works; recovered pending conversations still establish fresh cuts without gap
backfill. arch, nexus activation, the three named claude model checks, historical
import, backup/restore and broad usefulness/load evaluation retain their approved
deferrals. indivisible initial inventory and individual read cost remain an
[explicit limitation](issues/memory-cold-start-scan.md).
