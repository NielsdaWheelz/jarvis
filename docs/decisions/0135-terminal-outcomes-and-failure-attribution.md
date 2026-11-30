# 0135 · terminal outcomes and failure attribution

**november 30, 2026.** production attempt `b606a591-e0f6-46d0-ac56-ea233955eede` on release `2e7e35ab` made four committed work writes. its sealed answer accurately listed them. the advertised v7 schema accepted `complete` with the four action ids. settlement rejected that outcome, parked the request and published a host-written notice as the assistant. this change makes the interface describe the choices jarvis accepts and makes infrastructure failures attributable to the host. main owns task judgment, actions, authored content and silence. the host owns execution evidence, permissions and delivery. [repo law](../../README.md#repo-law) · [event contract](0134-google-workspace-catchup.md)

**decisions.** the owner chose one fresh main turn after a rejected final. home uses quiet inline status and preserves proven old notices with corrected display attribution. subscriber continuation is a separate issue. inline status is discoverable while home is open. a fresh turn can act again with ordinary authority and may consume another model turn. original parks and receipts stay recorded.

## a · terminal protocol

**owner:** protocol engineer and developer-content designer. own the wire types and their adapters. retain `response`, `sources`, and `input_outcomes[]`. publish `jarvis_home_message_v8`. each outcome is exactly one closed object. required keys follow.

| decision | fields in addition to canonical `input_id` |
| --- | --- |
| finish, continue, stop | `disposition` = `complete`, `continue` or `stop` |
| wait on the owner or configuration | `disposition=waiting`, `wait_reason=owner_input` or `configuration` |
| wait for action reconciliation | `disposition=waiting`, `wait_reason=external_reconciliation`, `action_refs` = nonempty array of distinct canonical action ids |

generate the stock message schema, acp finish schema and parsers from the same three types. use a nested `anyOf` with required fields and closed objects. retain semantic validation of duplicate input and action ids, delivered-input authority, action ownership and current state. each route keeps its existing action authority. a terminal with no explicit disposition closes its delivered input by default, including on acp after checking its single delivered owner id. reject every explicit foreign id. stock still distinguishes progress from terminal output. preserve stored flat settlement receipts and original seals. a wait resolved during settlement retains its original references in the seal.

designer specimen: “actions this input is waiting on” describes `action_refs`. the schema expresses purpose without teaching a workflow. qualify silence, an authored answer, and genuine waits as equally legitimate choices. the paid neon route can present a schema as instructions and validate locally; hosted generation need not obey every constraint.

**files:** `native_protocol.py`, `definitions.py`, `session-compatibility.json` (main revision), `native_publication.py` (outcome consumption), `antigravity_personal.py::validate_finish`, `native_diagnostics.py`, `tests/antigravity_personal_double.py`. remove obsolete blocker combinations and their diagnostic codes. use the existing schema size bound.

## b · settlement evidence

**owner:** runtime engineer. the failure-content designer owns the vocabulary in b–c. stock keeps the current transaction, input park state, native delivery and product outcome. replace first-person parking prose with one witness: `message(role=host, source=native_failure, processed_at=park_time, request_state=null)`, exact scope and attempt id when known. text is a bounded technical label. keep the underlying reason on the input. the existing chat membership excludes this host source. it has no notification, unread or scheduler entry. memory admission records its host provenance. retire owner excerpts, operation summaries and calendar/draft prose. retain capacity recovery, explicit controls and causal checks.

the parked inspector matches the trusted `native_failure` source regardless of stored role. the same predicate covers historical assistant rows and new host witnesses. retain scope, exact park time, attempt id, the original delivery row and the release watermark. a fenced loss may record prepared delivery without proving provider receipt. compare the full set of corroborated parks and held repairs before and after cutover. an unadmitted input without an attempt stays uncorroborated. duplicate settlement creates no second witness or effect. main can choose a fresh operation.

personal subscriber acp has a second producer. only an actual model finish enters `publish_product`. otherwise persist the terminal status, null `response_id` and empty authored outcomes under the existing lock. preserve attempt ownership, cancellation of unentered actions and the existing queue interlock.

| acp result without a model finish | input / subscriber turn | displayed status |
| --- | --- | --- |
| failed, including before arm | stopped and processed / settled | `turn_failed` |
| cancelled | stopped and processed / settled | `turn_stopped` |
| unknown | waiting/configuration / unknown; `processing_parked_at=null`, ineligible for generic release | `delivery_unknown` |

only `resolve_unknown` ends an acp unknown. extend it to stop and process the original input in its transaction, clear the active warning, and retain its unknown result and receipts. it never rearms the original. a known end records that processing ceased; it proves nothing about task fulfillment. keep a before-arm attempt id null. an authored `Failed` is a real answer. a rejected acp finish call remains a tool error while the session can correct it. a valid echoed finish rejected by application publication retains the completed carrier seal and records a failed product. a local pause, detachment or shutdown before dispatch defers the prepared request.

**files:** `native_settlement.py`, `native_failure_notice.py`, `parked.py`, `antigravity_personal.py::settle/resolve_unknown`. use existing transactions and journals. no new agent, queue, receipt store or tool. a new independent event follows the ordinary main path. the original incident stays under its recorded disposition.

### rejected final

a stock terminal successful at the carrier and rejected at the decoding, rendering or delivered-outcome boundary records one `native_reply_unpublished` host event in the same transaction as the original park and product failure. its source identity is the failed attempt id. it wakes ordinary main and stays outside chat. its content is the fact “the final response could not be published.” the original request and action receipts provide context through existing receipt authority. retain all affected input ids in the failed product receipt with the new event id. the earliest affected delivery is the canonical parent. the event and its descendants can see each affected request's receipt tree, including a separate steer. the other trees keep their existing ancestry. never expose rejected bytes as an authored message.

a rejected terminal starts one follow-up for its affected ordinary inputs. an input that already reports an unpublished reply contributes no follow-up. a separate owner input delivered with it keeps its own eligibility. generic carrier failures and acp finish tool errors use their existing lifecycles. a repeated settlement is inert. a later explicit release grants its own attempt under existing controls. the follow-up settles its own event. it can speak, act, wait or stay silent. the original park remains visible as an attempt fact until its disposition changes through existing controls. no past incident is replayed.

## c · home and history

**owner:** home engineer and ux/content designer. add nullable `system_status` to the existing message page, visible-row and direct reads. for stock, a currently parked owner input marked as an unpublished reply, or carrying the historical final-content-contract reason, yields `reply_unpublished`; all other parks yield `processing_paused`. acp follows the table above using the original turn id and recorded result. otherwise return null. normal waits, blocked to-dos, silence and successful answers have no indicator. host-only inputs remain inspectable in diagnostics.

render the label below the existing message on web and android. designer specimens: “system · reply could not be published” and “system · delivery unconfirmed”. use plain text, accessible attribution, and existing secondary typography. new status adds no conversation entry, unread item, push, focus change or scroll jump. reuse current polling and visible-row refresh. the head token alone misses in-place changes, including clearance. verify both ends of a paginated conversation.

preserve old ids, bodies, stored roles, memory digests, deep links, draft references and notification receipts. a one-time migration sets `message.home.display_author="system"` for proven historical stock failure rows or an acp non-completed result joined by exact same-scope synthetic response id, including before arm. verify producer semantics in release history; no text matching. preserve other home keys. this presentation field is excluded from archive framing. both clients label those rows “system” visibly and accessibly, including on old notification links. pending historical notifications retain identity; commit no new send. ambiguous rows stay as recorded and are inventoried. the memory archive retains its original attribution.

**files:** `home_reads.py`, `home_http.py`, `static/home/home.js`, android `Conversation.kt`, `ChatShown.kt`, message document and refresh paths as needed. reuse `/api/messages/visible` and `/m/{id}`. keep presentation metadata outside archived event identity. add only the migration needed for the selected historical projection.

## d · qualification and cut

**owner:** release engineer, independent of a–c. temporary tests exercise public paths with controlled model decisions, real postgres and actual clients. a red requires the baseline to reach the disputed boundary. service or fixture startup failure is inconclusive.

1. after four synthetic writes, drive the actual stock terminal. show v7 accepts the incident shape at the advertised schema and rejects it at settlement. on v8 both interfaces reject that shape. a valid fixed answer publishes its original text once across restart with four unchanged receipts. exercise silence, foreign ids, empty external waits and an action settling during a valid wait.
2. drive stock failure after partial effects, acp pre-submission failure, cancellation and uncertain delivery after entry. verify attribution, provenance checks, retry eligibility, original receipts and held-repair detection. restart twice. distinguish transport redelivery from a deliberately new action. an authored failure remains visible.
3. exercise current web and android, existing historic notification links and accessible names. observe status appear and clear on already-open and older visible messages; inspect actual notification and unread records. verify a quiet turn and a blocked to-do have no indicator.
4. run detached integration and device rehearsals on macbook. verify a harmless live interaction on each serving carrier, including acp finish; record the negotiated schema or submission evidence and the observed outcome. live speech, tool choice and silence are observations. report any unavailable carrier separately.
5. refactor only duplicates revealed by these cases. rerun green and existing checks; retain hashes, red/green/refactor evidence and cleanup outcomes outside scratch, then delete the temporary tests. update maintained fixtures. use the stopped release gate in either direction. settle recoverable and held attempts on their owning release, drain subscriber turns and retire stale acp bindings. preserve sealed history. serve one contract, with no v7 decoder or fallback. verify installed health separately.


### stopped release

drain recoverable seals and held repairs with the source release. on the stopped database, compare the complete corroborated park and held-repair sets under the source and candidate inspectors. drain all subscriber turns, including unknowns, then run the existing `owner-chat-route fresh-session` operator command for the admitted conversation. 0037 refuses migration while any subscriber turn is open or a binding is active. the kernel repin also rotates native session fingerprints through the existing dependency manifest. the existing stopped snapshot and candidate activation check fence retired contracts. compare the sets on the bound restored copy again before activation. verify health against the installed release separately.

0037 requires a source-pinned restore for rollback. stop and drain the v8 release first. preserve its database and evidence before restoring the older copy. if writes occurred after the cut, keep the newer database as the source of those writes and resolve them before reverting. a restore cannot carry those writes back automatically. do not decode or replay retired seals on either release.

**scope limits and costs.** a hard cut needs stopped time and a fresh acp session. quiet status costs discoverability with the app closed; a recovery turn adds cost and leaves the original failure recorded. provenance repair retains old wording and archival attribution. personal acp currently converts an authored `continue` into an owner wait. the [subscriber continuation defect](../issues/subscriber-continuation.md) is tracked separately. prose quality, unrelated control/workspace cards, receipt APIs, quotas, original incident repair and fleet deployment are separate.

**adversarial review.** claude opus 5.5 passed the design conditional on the four owner decisions. final review receipt `b18eca3b-dd26-4ca8-b117-240b9777569c`. the stopped audit must confirm that the host owned the historical failure source. source history already confirms that producer. the fresh-event review identified the per-input repeat boundary, the home reason projection and the pinned acp finish defect. the kernel now treats invalid finish arguments as a tool error and retains the existing accepted-receipt fence. the implementation review also found the android initial-read regression, fixed in `12e8f68`. the reviewed kernel commit `0a9b9b7` stays reachable on its remote companion branch until integration. the campaign tests were temporary and were removed after qualification.

## candidate qualification

candidate code `6e70959c` passed the detached macbook build, package and postgres checks. the preserved red reproduced v7 accepting the bad shape after four committed writes. on v8 both boundaries rejected it, and a valid final published once after recovery. postgres probes covered mixed recovery and fresh input, receipts, cuts with retired seals, and the controlled acp wire. current chrome and android emulator runs covered older and already-open messages, stable focus and scroll, historic links, and unchanged archive, shown and notification receipts. a focused device retest of `12e8f68` covered opening a saved link during dialog focus and status updates after dismissal. leaving focus can issue one read before recurring polling stops. old browser tabs need a reload and old android installations need the current client to show the new labels.

live codex personal and paid google neon accepted the candidate contract. the separate no-tool neon variant failed before delivery and is tracked in [neon qualification](../issues/neon-live-qualification.md). the contained antigravity sdk host is installed, while main's selector defers that route. live [personal subscriber acp](../issues/antigravity-personal-live.md) awaits designated enrollment. the macbook rehearsal restored 0036, applied 0037, restored the candidate and restored the source again. the source, expected target and rollback inventories matched. production health was checked on the installed predecessor. installed cut qualification, including the stopped data comparison and current handset update, belongs to the release.
