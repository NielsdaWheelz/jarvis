# Architecture decision records

Accepted ADRs are permanent records of why Jarvis is shaped this way. They are
not implementation suggestions.

[adr 0134](0134-google-workspace-catchup.md) adopts uniform single-event turns, unattended workspace and the two connector permissions. it owns the main route and google operation qualification.

[adr 0133](0133-viewer-approved-send.md) adopts one viewer approval for each
exact email send and records the remaining autonomous draft-delete proof.

[adr 0132](0132-one-main.md) specifies the successor to wake-specific plans
and jarvis approval gates. adr 0134 supersedes its main admission, workspace consent and retry paths.

[adr 0046](0046-reset-testing.md) supersedes earlier test-retention and
verification-execution requirements during the owner-approved reset. runtime
contracts remain binding; dated evidence remains historical. adr 0065 separately
owns the current native contract and its temporary integration/live proof; it
supersedes the affected session, main-loop, host and capacity decisions below.

[adr 0071](0071-simple-event-driven-v2.md) adopts the v2 target:
same main for every event, scheduled todos, private native repo, durable attachments
and conversational approvals. it supersedes the affected baseline authority,
approval presentation, scheduling and main-containment portions identified there;
slices 1–6 have source qualification; their contracts distinguish isolated proof
from separate candidate qualification. f2 records the installed v2 activation.
memory's separate adrs 0066, 0067 and
0070 remain unchanged.

[adr 0075](0075-v2-completion-and-subscription-model.md) adds focused
mail/calendar/web read completion, reliability/integration and the owner's
`gpt6astra-max` subscription model/runtime target. [f1](../mail-calendar-web-reads.md)
has source and separate candidate qualification. [f3](../subscription-model-runtime.md)
has source/candidate qualification under [adr 0076](0076-role-models-and-delegated-choices.md), which selects
main astra/max, memory sol/xhigh and deliberate native-child/per-session skid choices.
[f2](../runtime-reliability-and-integration.md) has isolated source proof under
[adr 0077](0077-production-acceptance-and-fresh-reset.md), reordered by
[fresh-corpus adr 0078](0078-fresh-corpus-first-acceptance.md): reliability repairs, stopped
cutover, preliminary fresh reset, real production journey and final reset.
the [installed evidence](../runtime-reliability-and-integration.md#final-database-reset-and-fresh-capture)
records the product journey, resets and source coverage. [adr 0085](0085-preserve-google-cursors-during-correction.md)
authorized one stopped correction. the retained cursor reoffered 80 old revisions
during its installed check and the operator preserved the corpus. broader search remains deferred.

[adr 0072](0072-native-memory-rollout.md) owns the qualified native rollout
amendments and service access boundaries. source checks and the registry audit
pass; the online installed rollout is qualified with five named profile deferrals,
with nexus and arch deferred.

[orientation-first adr 0078](0078-memory-orientation-first.md) adopts shared orientation-first
guidance and default use of remembered preferences/decisions, with explicit
outage and native-session boundaries. shared guidance and jarvis adoption are
the current slice; nexus/native-profile adoption and installation remain separate.

| ADR | Decision | Status |
|---|---|---|
| [0001](0001-small-personal-agent.md) | One small personal agent system | Accepted; trace amended by 0010/0019; internal gate added by 0019 |
| [0002](0002-optmem-inspired-memory.md) | Immutable raw memory and rebuildable views | Accepted; 0051's erasure extension removed by 0061; append-only notes and derived rebuild remain |
| [0003](0003-natural-discord-and-autonomy.md) | Natural Discord and a narrow approval boundary | Accepted; server organization superseded by 0011; generic local-write scope superseded by 0014 |
| [0004](0004-python-codex-and-tool-kernel.md) | Python, Codex, `provider-runtime`, and `llm-tools` | Accepted; session/context amended by 0012; portable-Web ownership by 0014; generic loop by 0017; exact provider boundary by 0018 |
| [0005](0005-reuse-integrations.md) | Reuse working integrations; defer new ones | Accepted; Discord tool scope superseded by 0011; public Web amended by 0014; revoked Google grant re-consent amended in place |
| [0006](0006-no-workflow-framework.md) | No v1 workflow framework | Accepted; bounded agent-kernel distinction clarified by 0017 |
| [0007](0007-central-messages-and-unified-actions.md) | Central messages and one action ledger | Accepted; schemas superseded by 0010; session by 0012; delivery by 0016; action-resolution by 0017; recorder/cross-run mapping by 0018/0019 |
| [0008](0008-embedding-source.md) | Embedding through an embedding-scoped OpenAI credential | Accepted; amends 0004; disclosure scope amended by 0051 (target) |
| [0009](0009-least-privilege-discord-and-host-rendered-approval.md) | Least-privilege Discord and a host-rendered approval preview | Accepted; Discord permissions superseded/amended by 0011 and 0025; approval remains |
| [0010](0010-minimal-durable-state.md) | Minimal message and action durable state | Accepted; tool naming amended by 0013; delivery amended by 0016; cross-run/recorder facts amended by 0018 and 0019; durable park amended by 0020 |
| [0011](0011-single-channel-discord.md) | One configured Discord channel, transport only | Accepted; supersedes Discord organization/tool scope in 0003, 0005, and 0009; permissions amended by 0025 |
| [0012](0012-resumable-session-and-context.md) | Resumable main session over provider-neutral context | accepted; main saved-session resume/CAS superseded by 0065; canonical context reconstruction remains |
| [0013](0013-unversioned-v1-tools.md) | Unversioned v1 tool names | Accepted; occupied-position evidence amended by 0018 and 0019 |
| [0014](0014-minimal-v1-tool-catalog.md) | Exact minimal v1 tool catalog with portable Web tools | Accepted; supersedes parts of 0003 and 0004; amends 0005; schedule tool spelling amended by 0030 |
| [0015](0015-explicit-v1-proactivity.md) | User-facing proactivity only through requested wakes | Accepted; schedule receipt semantics amended by 0019; tool spelling amended by 0030 |
| [0016](0016-provider-native-idempotency.md) | Provider-native idempotency before terminal uncertainty | Accepted; supersedes delivery semantics in 0007 and 0010; schema cost amended by 0018; attempt ceiling by 0019; Discord delivery amended by 0022; Gmail identity amended by 0024 |
| [0017](0017-extract-agent-kernel.md) | Extract the reusable bounded agent kernel | accepted; main step loop and capacity admission superseded by 0065; isolated one-shot and shared ownership remain |
| [0018](0018-serial-kernel-and-bounded-recovery.md) | Map the serial kernel and bounded recovery into four tables | accepted; main step/checkpoint integration superseded by 0065; original action/read recovery remains |
| [0019](0019-ground-writes-and-close-recovery-seams.md) | Ground writes and close the remaining recovery seams | accepted; current-owner grounding and effect recovery remain; main claim/capacity mechanics superseded by 0065 |
| [0020](0020-pin-the-implemented-kernel-boundary.md) | Pin the implemented kernel release boundary | accepted; pins superseded by later locks; main session-reference CAS/admission mechanics superseded by 0065 |
| [0021](0021-qualify-adapters-in-their-owning-slices.md) | Qualify adapters in their owning slices | Accepted; amends Slice 0 proof timing in 0017–0020 without weakening final acceptance |
| [0022](0022-accept-bounded-discord-delivery-ambiguity.md) | Accept bounded Discord delivery ambiguity | Accepted; amends 0016 |
| [0023](0023-use-a-stable-gmail-rfc-identity.md) | Use a stable Gmail RFC identity | Superseded by 0024 |
| [0024](0024-use-a-stable-gmail-effect-header.md) | Use a stable Gmail effect header | Accepted; supersedes 0023 and amends 0016 |
| [0025](0025-accept-existing-discord-role-authority.md) | Accept existing Discord role authority | Accepted; amends 0009 and 0011 |
| [0026](0026-pin-codex-compatible-kernel-wire.md) | Pin the Codex-compatible kernel wire protocol | accepted for isolated one-shot wire; main wire replaced by native callbacks/output under 0065; pins superseded |
| [0027](0027-bound-slice-2-read-observations.md) | Bound Slice 2 connector observations, Web boundaries, and usage accounting | accepted per-operation connector/Web bounds; main aggregate quotas and old pins superseded by 0065 |
| [0028](0028-qualify-current-local-account-models.md) | Qualify the exact current ChatGPT local-account model set without fixing its cardinality | Accepted; supersedes 0026's two-current-route conclusion while preserving its wire/schema decision |
| [0029](0029-represent-calendar-unspecified-ends.md) | Represent observed Calendar events whose end is unspecified | Accepted; supersedes 0027's concrete-end requirement for observed normal events |
| [0030](0030-namespace-the-scheduled-wake-tool.md) | Namespace the scheduled-wake tool while preserving its message source | Accepted; amends the tool spelling in 0014, 0015, and 0019 |
| [0031](0031-deploy-v1-on-the-existing-devbox.md) | Deploy v1 on the existing devbox with an isolated host-native service and database | Accepted; backup/reboot portions superseded by 0033; listener and host collectors amended by 0051 (target) |
| [0032](0032-stream-encrypted-backups-to-dedicated-r2.md) | Stream encrypted backups to dedicated off-host R2 storage and restore only into clean state | Superseded by 0033 before activation |
| [0033](0033-defer-backups-and-host-reboot.md) | Deploy without a reboot and defer backup/restore beyond v1 | Accepted; supersedes 0032 and amends 0031/Slice 7 |
| [0034](0034-reserve-two-foreground-envelopes.md) | Reserve two worst-case foreground envelopes in each rolling admission window | superseded by 0065; no rolling turn/token reservations |
| [0035](0035-contain-codex-app-server-authority.md) | Own and fail closed on the complete Codex App Server authority surface | accepted containment principles; exact native host/version/catalogue and callback protocol superseded by 0065 |
| [0036](0036-default-calendar-reads-to-primary.md) | Default Calendar list reads to the owner's primary calendar | Superseded by 0037 after the owner clarified the all-calendar product requirement |
| [0037](0037-read-and-use-all-owner-calendars.md) | Read and target every owner-visible Google calendar | Accepted; automatic predecessor admission migration superseded by 0047 |
| [0038](0038-truthful-terminals-and-bounded-calendar-completeness.md) | Use typed truthful terminals and host-owned bounded Calendar completeness | accepted typed completeness; main terminal extended with waiting/input dispositions by 0065 |
| [0039](0039-personalize-only-the-main-agent.md) | Give Main the owner's voice and stable personal context | Accepted; amends the Main role and public-Web search behavior |
| [0040](0040-shared-kernel-durable-decisions.md) | Shared kernel with durable inference and Read positions | accepted isolated decision/read receipts and owner-bound transactions; 0065 adds three native journals and replaces main decision/session integration; memory changes remain targets |
| [0041](0041-control-shared-codex-workers.md) | Control shared Codex workers through host-owned services | historical worker control superseded by 0052; shared cognition endpoint/pin superseded by 0065 |
| [0042](0042-track-latest-stable-codex.md) | Track latest stable native Codex without widening authority | superseded by 0065 for the separate contained endpoint; unrelated coding hosts retain their own update policy |
| [0043](0043-retain-main-thread-through-native-compaction.md) | Retain Main's thread through native compaction | healthy in-process compaction/reuse remains; saved-session resume/CAS and old recovery superseded by 0065 |
| [0044](0044-control-tmux-agents-through-skid.md) | control peer tmux agents through the common skid cli | accepted implementation target; supersedes 0041's worker routing and launcher; native observation/halt, single-session closure, partial-stop uncertainty and 64 kib bounds superseded by 0048; transport by 0049 |
| [0045](0045-use-the-ordinary-fleet-cli.md) | ordinary fleet cli and opaque references | accepted implementation target; supersedes 0044 cli grammar and roster; info preflight, session projection and partial-stop uncertainty superseded by 0048; cli argv and refs by 0049 |
| [0046](0046-reset-testing.md) | remove the old testing system before redesign | accepted reset; scoped memory exception in 0051/0054 and temporary native integration/live exception in 0065 |
| [0047](0047-require-current-admission-journals.md) | require current admission journals | superseded by 0065; retired admission journal is removed during stopped cutover |
| [0048](0048-align-with-the-herdr-fleet-cli.md) | align with the herdr fleet cli | accepted implementation target; live acceptance `NOT_RUN`; supersedes 0044/0045 native observation, single-session closure, info preflight and 64 kib bounds; skid cli codec superseded by 0049 |
| [0049](0049-drive-herdr-through-an-ssh-gate.md) | drive herdr through an ssh gate | accepted implementation target; production activation `NOT_RUN`; supersedes the skid cli transport, codec, refs and preflight of 0044/0045/0048 |
| [0051](0051-universal-memory.md) | one corpus, admitted capture, pull-only retrieval and logical erasure | current source implemented under 0054/0066/0070; amends 0002, 0008, 0031, 0040 and scoped 0046 verification; exclusion/erasure removed by 0061; online installed qualification passes under 0072 with named deferrals |
| [0052](0052-cut-worker-control-to-current-skid.md) | cut worker control to current skid | accepted implementation target; production activation and service qualification `NOT_RUN`; supersedes worker transport, roster, refs and receipt codecs of 0044/0045/0048/0049; worker schemas/targets/launch/observation superseded by 0064 |
| [0053](0053-retain-only-the-selected-release.md) | retain only the selected release, with one temporary installation candidate | accepted; amends 0031's deployment policy and 0047's temporary normalizer handling |
| [0054](0054-simplify-universal-memory.md) | postgres activation, independent extraction and small retained checks | current source and scoped retained checks implemented; extraction superseded by 0066; historical jarvis import/provenance deferred; erasure group removed by 0061 |
| [0055](0055-batch-native-memory-by-size-or-age.md) | native per-conversation size/age batches and independent episodes | extraction policy superseded by 0066's chronological compression; historical rationale, no runtime activation |
| [0056](0056-save-agent-notes-over-mcp.md) | direct agent notes with optional conversation attribution | installed native/sdk saves and exact receipt replay pass; optional provenance retained, main access extended by 0057, erasure removed by 0061; named model-check deferrals remain |
| [0057](0057-let-jarvis-main-save-notes.md) | jarvis main saves notes through the same append function | installed normal main save and external reopening pass; original native invocation identity, durable recorder and no gate/action |
| [0058](0058-start-dreaming-from-new-notes.md) | daily dreamer begins with pending notes; later v2 adds work context | installed automatic synthesis/reference/cursor/quiet completion pass under 0066; later work context remains deferred |
| [0059](0059-let-main-search-memory-directly.md) | main searches memory directly, including scheduled read-only turns | installed main's five reads pass, including lexical/semantic search; scheduled grants retain isolated proof; recaller removed by 0060 and ranking superseded by 0063 |
| [0060](0060-replace-recaller-with-reranked-search.md) | remove the recaller; shared search retrieves and reranks evidence | installed caller-driven search/open pass under 0063's rank fusion; shared bounds, no new agent/table; named profile deferrals remain |
| [0061](0061-remove-memory-forgetting.md) | remove forgetting from the one-user prototype | implemented source; no conversation exclusion/erasure, policy, tombstones or dedicated checks; append-only sources/notes, repair and derived rebuild remain |
| [0062](0062-simplify-memory-recovery-and-capture.md) | disposable memory computation and atomic event capture | installed atomic capture, original preservation and outage/restart recovery pass; disposable background inference; rolling-capacity wording superseded by 0065; named capture deferrals remain |
| [0063](0063-simplify-memory-policy-and-retrieval.md) | global memory policy, automatic activation, rank fusion and agent discretion | online installed qualification passes under 0072 with named deferrals; orientation amended by 0066; learned reranking deferred, no mandatory agent procedure or mcp status |
| [0064](0064-simple-worker-orchestration.md) | simple worker orchestration | implemented design; source, darwin/linux providers, native consent, real postgres crash/recovery and local service/cognitive wait checks pass; installed fleet, external Discord delivery and production activation `NOT_RUN`; supersedes affected 0052 worker contracts and amends notification/concurrency |
| [0065](0065-native-agent-supervision.md) | native main, canonical requests and durable callback evidence | installed same-release host, owner resume, native callbacks and actual discord delivery pass; current physical google and worker journeys remain separate; replaces main step loop, capacity reservations and file pause state |
| [0066](0066-optchat-memory-adoption.md) | optchat memory adoption | installed jarvis archive/view, fixed fresh-turn context, compaction and quiet dreaming pass; [current receipts](../universal-memory.md#native-memory-installed-qualification) retain named profile deferrals |
| [0067](0067-nexus-owner-chat-memory.md) | nexus owner-chat memory client | accepted distinct backend client, complete processor-chain admission and tagged note provenance; retired chat routes and no-capture scope superseded by 0070; historical source qualification in [memory integration evidence](../universal-memory.md#12-integration-evidence) |
| [0068](0068-generalized-skid-consumer.md) | generalized skid consumer | source adapter removes launch model/effort and reads installed state; 0072's installed service-uid mount and both online gateway reads pass; worker effects/observation remain separate |
| [0069](0069-terminal-only-workers.md) | terminal-only skid workers | terminal-only source implemented; isolated proof passes; 0072 advances to v10/enrolled host names and retires v9 receipts; installed cutover separate |
| [0070](0070-nexus-capture-and-memory-delivery.md) | nexus capture and memory delivery | implemented source with isolated functional proof; future-only durable nexus exports and explicit provenance; audit resolved under 0072, nexus installation deferred to its next release; usefulness/load, historical import and backup deferred |
| [0071](0071-simple-event-driven-v2.md) | simple event-driven v2 | accepted documentation target; one main, scheduled todos, conversational consent, ordinary private repo, private originals and existing skid observation; browser/credential products/interactive deliverables deferred; slices 1–6 source-qualified with distinct isolated/candidate proof, installed activation separate |
| [0072](0072-native-memory-rollout.md) | native memory rollout | online installed qualification passes: schema `0008`, v10 service reads, twelve sdk connections, nine model journeys, ten capture cuts, quiet memory and outage/restart recovery; five profile deferrals remain, arch later, nexus next release |
| [0073](0073-per-conversation-memory-baselines.md) | per-conversation native capture baselines | accepted healthy/new capture with explicit pending unreadable histories; complete identity inventory and immutable established cuts retained; source and online installed capture qualified; unreadable histories remain pending |
| [0074](0074-private-native-socket-publication.md) | private native socket publication | slice 4 implementation correction; private physical socket plus application-only file bind; coordinated restart/remount; source/candidate qualified, production cutover separate |
| [0075](0075-v2-completion-and-subscription-model.md) | v2 completion and subscription model | f1/f3 source and candidate qualified. f2 owns installed evidence. 0076 refines role choices, 0077 production scope and 0078 reset order |
| [0076](0076-role-models-and-delegated-choices.md) | role models and delegated choices | source/candidate qualified: main astra/max, fixed memory sol/xhigh, deliberate native-child/per-session skid choices and worker v11; installed jarvis activation separate |
| [0077](0077-production-acceptance-and-fresh-reset.md) | production acceptance and fresh reset | accepted scope: f2 repairs and installed journey, explicit historical native unknown permitted, finite fresh reset with private/source data preserved; ordering superseded by the fresh-corpus decision |
| [0078](0078-fresh-corpus-first-acceptance.md) | fresh-corpus-first acceptance | owner-approved preliminary reset → real production journey → final reset; original recovery/uncertainty evidence preserved, large-corpus warm-up latency unqualified |
| [0078](0078-memory-orientation-first.md) | orientation-first shared memory | shared guidance for jarvis, nexus and native sessions. jarvis uses the fitting ready view specified in 0081 |
| [0079](0079-bounded-serial-compaction.md) | bounded serial compaction | owner-approved 2,048-byte exact copies and up to eight inferred nodes per atomic serial batch; source/live candidate qualified and installed, combined acceptance separate |
| [0080](0080-first-valid-compaction.md) | first valid compaction | accept the first valid hard-fitting summary while prompting for 512 bytes; source/live candidate qualified and installed, general quality and parent cost unmeasured |
| [0081](0081-ready-memory-for-main.md) | ready memory for main | owner-approved shared fitting ready view, explicit admitted backlog and unchanged operative recovery; indefinite historical staleness accepted, source, installed foreground dispatch and combined journey qualified |
| [0082](0082-ready-seeds-and-nightly-priority.md) | ready seeds and nightly priority | owner-approved committed-ready seed prefix with full admitted reads and no skipped seeds; existing due-nightly attempt precedes compression after foreground work |
| [0083](0083-dreamer-cumulative-input-budget.md) | dreamer cumulative input budget | owner-approved 1,000,000 reported-input ceiling for the measured composed role; other bounds stay fixed and post-generation overshoot remains possible |
| [0084](0084-dreamer-continuation-context.md) | dreamer continuation context | owner-approved 1 mib cumulative host context ceiling; source and stopped quiet completion passed on `650eb7c` and selected `34d1620`. strict overflow remains possible |
| [0085](0085-preserve-google-cursors-during-correction.md) | preserve google cursors during the f2 correction | isolated correction qualified. installed preflight reproduced 80 old revisions on the retained cursor. corpus preserved |
| [0086](0086-native-recovery-and-memory-availability.md) | bounded native recovery and independent shared memory | both cuts installed. original mail, note and independent capture verified |
| [0087](0087-private-web-home.md) | private web home | installed and owner-accepted at `0017`. the owner chats on the web, jarvis publishes the canvas and discord delivers alerts |
| [0088](0088-storage-and-memory-recovery.md) | development storage and central memory recovery | mac rehearsal, local disk sampling, the first production off-host recovery and seven scheduled backups verified |
| [0089](0089-native-capture-repair.md) | native capture repair | corroborated boundary loss, claude archive capacity and targeted native source recovery |
| [0091](0091-source-backed-reports.md) | full answers in web chat | remove discord-era final reply limits and let jarvis handle broad answers and corrections in conversation |
| [0092](0092-memory-freshness.md) | fresh shared memory | recent owner exchanges, service-owned indexing and measured historical catch-up after web home |
| [0093](0093-subscription-model-refresh.md) | subscription models and memory cost | target role selection, local startup recovery and an isolated 6.2 upgrade candidate |
| [0094](0094-worker-tools-and-native-context.md) | worker tools and long native turns | existing skid verbs, native compaction and recovery from confirmed terminal context exhaustion |
| [0095](0095-context-cost.md) | context cost | approved design scope for mail, native steering, shared orientation and host-table publication. qualification pending |
| [0096](0096-calendar-on-demand.md) | calendar on demand and quiet background work | retire calendar polling, retain deliberate calendar access, and make routine background work quiet in chat and notifications |
| [0097](0097-todo-home.md) | todo home | one owner todo list on the default canvas. questions, proposals and answers live in conversation |
| [0098](0098-conversation-capture.md) | conversation capture | prospective design. only jarvis main archives ordinary tools. external conversations retain source-proven answers and reports |
| [0100](0100-host-bound-summary-fields.md) | host-bound summary fields | one correction per atomic batch, with distinct installed progress, capacity and recall verdicts |
| [0101](0101-outgoing-mail-attachments.md) | files in outgoing gmail | verified source bytes, gmail draft revisions, conversational consent and positive sent evidence. source, detached, connected-account and installed smoke checks passed on schema `0022` |
| [0102](0102-historical-capture-cleanup.md) | historical capture cleanup | remove external tool traffic at deployment while preserving conversations and the identity of older references |
| [0103](0103-codex-history-admission.md) | selected codex history after rewind | preserve saved originals and resume from the proved cut |
| [0104](0104-maintenance-without-owner-pause.md) | maintenance without an owner pause | installed. named operator custody preserves canonical controls and compatible work |
| [0105](0105-native-android.md) | native android and discord retirement | implementation authorized. installed acceptance remains open. |
| [0108](0108-codex-quota-standby.md) | ordered codex standby accounts | source and isolated qualification complete. installed acceptance remains open. |
| [0109](0109-existing-codex-credits.md) | use existing paid codex credits | accepted. amends the billing and selection rules in 0108. |
| [0111](0111-native-antigravity-neon.md) | native antigravity for paid neon | proposed. full agy main between the two installed routes. |
| [0113](0113-desktop-worker.md) | desktop worker on the managed skid fleet | v13 predecessor. the v14 placement cut supersedes the fixed roster |
| [0114](0114-automatic-foreground-recovery.md) | automatic foreground recovery | source and isolated candidate qualified. installed recovery and historical disposition are separate. |
| [0114](0114-skid-worker-placement.md) | skid worker placement | installed. jarvis captures the enrolled machine when admitting a write. |
| [0115](0115-web-home-address.md) | web home address | accepted. ordinary navigation stays at the bare domain and exact objects keep their links. |
| [0116](0116-chat-composer-attachments.md) | attach files to the open chat draft | implemented. isolated web, service and handset acceptance passed. installation pending. |
| [0117](0117-inline-todo-viewer.md) | inline todo viewer | source and isolated candidate qualified for web and android. every active title opens in place. |
| [0118](0118-chat-reading-and-approvals.md) | reading and deciding in chat | 0124 delivered reading. [0134](0134-google-workspace-catchup.md) governs workspace permissions. [0133](0133-viewer-approved-send.md) governs the owner mail viewer. |
| [0119](0119-owner-gmail-draft-editor.md) | owner gmail draft editor | one human-operated editor for verified jarvis drafts. installation and live qualification separate. |
| [0120](0120-drive-files.md) | drive files and documents | implemented; live qualification and the stopped cut remain open. |
| [0121](0121-exact-chat-draft-revisions.md) | exact draft revisions from chat | immutable revision reader and matched client cut. installed qualification pending. |
| [0122](0122-chat-sidebar-and-phone-alerts.md) | chat sidebar and phone alerts | implemented. transcript-first chat and optional native enrollment. installed acceptance pending. |
| [0123](0123-artifact-library.md) | artifact library and workspace addresses | one row per published work, pinned editions, recorded deliveries and a matched web/android cut. |
| [0124](0124-citations-and-viewer-delivery.md) | citations and work in the viewer | retained mail/calendar evidence, expanded chat tables and portable reports. |
| [0125](0125-new-shown-and-owed.md) | new, shown and owed in chat | accepted. device-local rehearsal precedes shared receipts. |
| [0126](0126-presence.md) | show when jarvis is working | implemented. additive presence read, web and android mark. installed acceptance open. |
| [0127](0127-drive-prototype-qualification.md) | qualify drive on the owner's account | accepted. keep changes in a fresh synthetic fixture. |
| [0127](0127-the-daybook.md) | the conversation as a daybook | installed. web and android share the reading design and authoritative receipt. |
| [0128](0128-docs-rest.md) | use the standard docs api | accepted. direct owner-account proof covers revisions, edits and suggestions. |
| [0129](0129-drive-blob-rest.md) | transfer drive blobs through the standard drive api | direct owner-account proof passed at 100 mib. matched runtime qualification remains open. |
| [0130](0130-drive-conditional-revision.md) | condition drive revisions on the exact file tag | direct 100 mib write and in-flight rejection evidence. matched runtime qualification remains open. |

The two published ADRs numbered 0078 retain their distinct titles and paths.
the decisions numbered 0114 and 0127 likewise retain their distinct titles and paths.

To supersede an ADR, add a new ADR that names it, provides observed evidence,
documents migration impact, and updates the normative specification and current
verification requirements.

ADRs 0001 through 0006 were written on the same day as the specification they
justify. They are founding rationale rather than records of decisions taken under
observed pressure. That is worth knowing when reading SPEC section 13's
"observed evidence" bar for future ADRs: the bar applies to changing these
decisions, not to how they were originally reached.
