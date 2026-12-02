# unattended google workspace

accepted adr 0134 · 2026-11-29. the [repo law](../../README.md#repo-law) governs product judgment. the connector and runtime implement this contract. production activation is a separate release.

amended november 29. the owner chose google's approval-capable endpoint for foreground workspace calls. jarvis shows a form only when google requests a decision. a saved choice belongs to google. background gmail polling still uses the unattended endpoint. both endpoints can omit results. the two owner-only actions below retain their existing controls. [google's approval protocol](https://developers.google.com/workspace/guides/mcp-elicitation)

amended november 30. google approval cards have no jarvis deadline. the host
records the exact deferred call, releases the turn, and submits the google
continuation only after an authenticated owner choice and a current grant and
target check. a delayed result enters main as a new event. catalog results
reopen through the invocation receipt. typed reads recover the exact wire
result inside their existing projection when the same read is called again
in that event's request lineage. a replacement
google form requires a fresh choice. an interrupted transmission with an unknown
outcome is recorded for reconciliation. owner mail send review remains manual
and reopens until the owner answers or the draft or grant changes. google
controls its own standing approvals and can still require review. [provider
limits](../issues/google-standing-approval.md)

for a selected gmail attachment, an owner can also grant `gmail.readonly` to the same agent client. jarvis first asks the foreground interface for the file on that message. the gmail api looks up that part on the same message and supplies the file id for its download. a file embedded in the message requires a read of the message’s mime parts. only the selected file leaves the connector. later downloads repeat both steps and check the file against its receipt. search, message text, originals and drafts keep using the agent interface. [gmail attachment api](https://developers.google.com/workspace/gmail/api/reference/rest/v1/users.messages.attachments/get)

## product

on the personal codex account, a gmail arrival opens the ordinary main turn
on `gpt-6.2-sol` at medium effort. other personal main turns use
`gpt-6.2-astra` at max effort. the host selects from the source of the
waking event. each turn has main's tools and authority.

every distinct event starts its own main turn with the same tools and standing authority. the ai decides what the event means, whether and how to act, and whether and how to respond. only sending email or creating, editing or deleting a calendar event involving another person requires the owner’s input on that action.

this decision supersedes event batching, steering into active main, interactive google choices and route-dependent main authority in adrs 0086, 0107, 0111 and 0132. adr 0133 still governs each owner-operated send. the enrolled agent may edit drafts where google exposes that operation. historical effect and read receipts keep their original contracts.

## what failed

in production turn 588 on `810a78d`, six gmail searches, one full message read and a drive search succeeded. two other message reads returned google tool errors whose reason jarvis discarded. gmail did not request approval. a calendar choice expired on jarvis’s own 120-second timer. a later resume returned 202 and scheduled nothing. the turn started a stock spreadsheet tool outside the jarvis tool plan. a later stock inventory contained the same alias. its start notification arrived after dispatch and the adapter fenced the turn before a final answer. drive had found the editable workbook. no cell edit was recorded.

the local `fix/google-catchup` branch at `368b127` contains containment, diagnostic and stale-resume fixes. it supplies the baseline for this replacement.

## contracts and ownership

| owner | owns | entry point and final contract |
| --- | --- | --- |
| event delivery | event identity and admission | one distinct event queues one serialized main turn, including arrivals during another turn. three new gmail message ids in one poll yield three events. redelivery keeps the original identity. an immediate tool reply belongs to its invocation. a distinct delayed result enters main. explicit pause and resume use the transport control contract. pause can interrupt the active attempt, as can process shutdown. ordinary chat, including the word “stop”, goes to the ai. |
| capability publication | which operations have a callable path | use the existing `ToolCatalog`, frozen `ToolPlan` and google’s `tools/list`. every main route presents the same bound operations. use another qualified route or keep the event pending if none is available. a bound tool’s failure is a tool result. an out-of-plan native tool that actually starts fences the affected attempt and records a host defect. its completed receipts survive. |
| google connector | authentication, transport and the two restricted effects | one enrolled agent identity. foreground calls use `/mcp/v1` and present the choices google supplies. background arrival polling uses `/mcp/v1self`. grant and refresh belong to account setup. return provider omissions, expired credentials and unavailable operations to main. |
| model | all task decisions and authored content | one main definition for every source. originals, search results, official schemas, past receipts and the owner’s own words are available as evidence. the model chooses tools, arguments, presentation and when it is finished. |

**wire shape.** reuse mcp `tools/list → {tools[], nextCursor?}` and `tools/call({name, arguments})`. each binding has service, operation, upstream input schema, output schema when supplied and read/write effect. reuse `native_invocation` for the call, `read_position` for a read and `action` for a write. an ack, an observed value and an unknown outcome are distinct. transport redelivery cannot repeat the original effect. main may choose a new ordinary action after a lost reply and risk a duplicate. retire the ordinary `effect_outcome_unknown` veto in both admission paths. no new table, domain schema or public ingress.

**application interface.** `workspace.tools` takes `product` and an optional `name`. the list identifies each operation’s callback. a named lookup returns google’s schemas. `workspace.read` and `workspace.write` take `product`, `name` and `arguments_json`, a json object encoded as text. writes use the existing request-bound action envelope. reads expose byte offsets and a digest for continuation. `gmail.get_message` owns private message sources. `gmail.create_draft` owns editable drafts. both have typed callbacks. the connector checks the enrolled grant, operation effect and protected arguments at dispatch. a previously unseen operation needs an effect classification before it can enter either journal.

**ingress.** `PUT /api/messages/{submission_id}` accepts a chat submission or exactly `{"control":"pause"}` or `{"control":"resume"}`. replaying the same intent returns 200. a changed valid intent returns 409. headers in both clients send the control independently of the chat draft. a terminal reply closes its delivered event unless the ai explicitly continues, waits or stops it. an independently delayed result carries the waiting parent’s reference into a new turn.

**provider answers.** the ai can select ordinary gmail text, exact mime or attachments. when google supplies a short plain-text body, one read can return it with its private source. self-mode lists carry their visibility scope even if google supplies no omission count. preserve any count it does supply. a tool error carries service, operation, representation, origin and available http/rpc status and provider reason. an unexplained 200 with `isError` stays `unknown`. omit arbitrary upstream text, credentials and body content from diagnostics. a write with an ambiguous reply stays uncertain. [gmail formats](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/get_message) · [google error handling](https://developers.google.com/workspace/guides/mcp-elicitation#error-handling)

**the two owner actions.** the connector owns both boundaries before dispatch. every event source gets the same tools. only the owner can supply the input for a protected act. stock’s own sign-in and control sockets belong to the host process. the shell and its children receive the notes checkout and its git transport. a release-owned policy prevents project settings from adding an independent app connection. the shell cannot read the enrolled credential directory, including across normal credential rotation. new raw stock sessions use service-private storage. jarvis keeps canonical conversation and receipt history in its existing database.

- **mail.** keep the send-capable `owner_gmail` credential in the owner-operated mail viewer. main can prepare drafts. sending, replying, forwarding and deliberately causing an email through another product require the owner, including drive’s emailed access request. the same boundary holds for native apps and delegates. [gmail tools](https://developers.google.com/workspace/gmail/api/reference/mcp) · [drive access requests](https://developers.google.com/workspace/drive/api/reference/mcp/tools_list/request_access)
- **calendar.** preserve the connector’s participant gate. main can read shared events and create an ordinary event with no other participant. an invite reply, changes involving another person in the old or proposed event, and modes that act on others’ invitations belong to the owner in google calendar. exclude those effects from agent dispatch, including `respond_to_event`. a prior solo read can race a guest addition. **existing-event mutations stay an unqualified capability wherever the provider cannot enforce the boundary at mutation time.** separate solo creation remains available. [participant race and release proof](../issues/calendar-participant-race.md) · [calendar tools](https://developers.google.com/workspace/calendar/api/v3/reference/mcp)

## tradeoffs

- **unattended access costs coverage.** on november 29 public self-mode discovery returned 25 gmail, 8 calendar, 9 sheets, 12 drive and 2 docs tools. sheets includes formulas, append and structural batches. calendar omits even solo deletion. actual calls still depend on account and resource. google’s saved approvals expire after 90 days. an unavailable result ends that operation without a prompt or alternate credentials. [endpoint matrix](https://developers.google.com/workspace/guides/mcp-server-tools) · [google’s approval limits](https://developers.google.com/workspace/guides/configure-mcp-servers#known_issues)
- **uniform turns cost latency and route capacity.** a correction arriving mid-turn waits for its own turn and may arrive too late to prevent the first effect. main checks the actual stock process before admission. personal and paid stock supply the same callbacks and native tools. antigravity lacks equivalent native goal tools. fresh unpinned work can use another qualified stock route. work already pinned to an unavailable route waits. [route qualification](../issues/main-route-tool-parity.md)
- **model judgment allows different outcomes.** two turns may read different mail or change different cells. google documents a workbook-wide write revision but its read contract gives no matching revision. ordinary in-place edits can race another editor. the model chooses whether to check. [sheets read](https://developers.google.com/workspace/sheets/api/reference/mcp/tools_list/get_spreadsheet) · [sheets write](https://developers.google.com/workspace/sheets/api/reference/mcp/tools_list/update_spreadsheet#writecontrol)
- **the hosted route needs a callable binding.** the paid stock route consumes jarvis callbacks. the host binds authenticated discovery through its frozen callbacks. stock simplifies some json schema constraints when rendering tools to the model. the callback validates the full schema. both sheets services are enabled in the enrolled project. its full drive grant qualified live. [setup](https://developers.google.com/workspace/sheets/api/guides/configure-mcp-server) · [accepted scopes](https://developers.google.com/workspace/sheets/api/reference/mcp/tools_list/update_spreadsheet)

## examples for design review

these examples illustrate possible choices in the original catch-up. the ai might read a few messages or many, add the solo appointment, or fill a supplier row. each remains its decision. keep these examples out of runtime instructions, templates and test expectations.

| designer | an example of good content |
| --- | --- |
| mail and sources | “jonny quoted $475 including tax. $225 reserves the date. alex’s terms are still unclear.” the source date and a private link make the earlier quote legible. an unexplained failure stays unexplained. |
| spreadsheet and commercial terms | a supplier’s unit price, delivered total, currency, quantity and rush increment mean different things. “usd 1,250 for the lot of 100, freight excluded” is a useful cell comment when that is what the supplier wrote. this example is invented. |
| calendar and conversation | “added the ring drop-off for sunday at noon” fits an accepted solo creation. “you mentioned sunday at noon. google didn’t return the event” fits a different observation. the wording and the decision belong to main. |
| tool surface and delivery | a sheet operation exposes google’s name and arguments. a failed message read can expose “google returned an error without a reason.” the conversation can still contain the officiant quote. |

## handoff and qualification

these acceptance points use the existing runtime, journals and oauth grant. filenames are under `src/jarvis/` unless qualified.

| order | owner and files | release evidence |
| --- | --- | --- |
| 1 | ingress and main — `messages.py`, `events.py`, `native_runtime.py`, `native_journal.py`, `definitions.py` | deliver two queued events, one mid-turn and one duplicate. three distinct events get three turns with identical authority. remove maintainer-imposed task strategies and outcomes from code, prompts and configuration. |
| 2 | host inventory — `kernel.py`, `deploy/codex-host`, `tool_composition.py`, `session-compatibility.json` | compare actual host inventory with the frozen plan on each main route. suppress implicit stock apps before turn start. retain independently bound tools. a registered sheet call returns normally. a simulated unbound native start fences and records the defect. |
| 3 | provider and evidence — `workspace_mcp.py`, `workspace_host.py`, `workspace_reads.py`, `workspace_writes.py`, `citation_sources.py`, `actions.py`, `write_dispatch.py` | open an actual message and its private source. exercise both a value edit and a structural edit on a disposable sheet. use fixtures for ambiguous writes, lost replies, unknown reads and the two owner boundaries, including a concurrent calendar guest. |
| 4 | conversation delivery — `workspace_blocks.py`, `home_http.py`, `static/home/home.js`, android `Workspace.kt` | remove the unattended approval/wait/resume path across host and clients. cut over pending forms as dated history, preserve existing receipts and outstanding effects, and issue no writes on upgrade. |

**red → green → refactor → delete.** acceptance covers event delivery, callable tools, faithful reporting of results and the two owner permissions. no test grades how the ai chooses to handle any task or what outcome it reaches. run temporary end-to-end scenarios through normal chat and event entry on macbook. prove red on the existing host. drive a successful read and a failed read through the real callback, then inspect the journal. a free mixed catch-up is an observation. distinguish live from simulated evidence and exercise protected actions with fixtures.

the cut retires superseded callable paths and controls together. historical receipts and entered effects retain their identities. refactor the implementation, reopen and hash evidence outside scratch, record live coverage and cleanup separately, then delete temporary tests and fixtures. record any upstream limit that prevents live proof. production activation is a separate release decision.

**adversarial review.** independent claude opus 5.5 reviewed the contract and its revision. calendar authority, event admission, route parity and zero-code feasibility became explicit release conditions. its final amendment distinguishes immediate owner transport controls from ordinary speech. google’s scope list and the existing drive grant settled the consent question. [accepted scopes](https://developers.google.com/workspace/sheets/api/reference/mcp/tools_list/update_spreadsheet)

## qualification and limits

- on november 29 the owner counted two conversations in gmail. the unattended search returned zero, reported at least two policy omissions and had no next page. the foreground search returned both conversations and reported no omissions, first with a limit of 50 and again with the original limit of 3. it used the same query and enrollment. google requested no new approval. the installed agent found the previously saved pdf from the message and verified its bytes.
- later on november 29 the owner granted mailbox read access to the same installed agent. a request from the android app found the return email and downloaded its pdf directly from gmail. the owner reopened the private link, downloaded the file in the phone browser, and its size and sha256 matched the earlier original. [upstream raw message issue](../issues/gmail-raw-originals.md)
- the mac postgres rehearsal used ordinary chat and event ingress, a frozen tool plan and deterministic model replies. it proved singleton admission, delayed results, invocation replay and preserved receipts on a fenced tool start. a controlled partial reply also survived restart with both its successful gmail read and its unexplained read error intact. the model decides the substance of each turn.
- authenticated gmail returned a complete plain-text message in one call and the private viewer reopened it under the original grant. the sheets run dispatched a value write and a row insertion, independently observed both effects and replayed the original receipt without another google request. the workbook was owner-only. its original empty tab remains. [cleanup record](../issues/sheets-qualification-workbook-cleanup.md)
- real stock app-servers exposed the same main callback names and native tools on both eligible routes. the gate probes the selected process before a main opening. a process with apps enabled or any separately configured mcp server fails qualification. the release pins stock and its native tools. a binary upgrade requires a new wire inventory on each route. the release mapping owns the socket and launcher configuration. admission costs two local rpc reads per selected route.
- chromium exercised control replay, a lost reply and narrow-screen chat. android debug kotlin compiled. physical handset behavior and a free-running personal catch-up were outside this qualification. the release uses the existing database schema and journals.
