# architecture

jarvis serves one owner through a private web home and an android client. each
distinct event gets a turn with the same main tool plan. main decides whether
to act or answer. the host identifies the caller and event, enforces permissions
at dispatch, and records what happened. [product contract](../README.md#repo-law)

## from event to turn

both clients submit to `/api/messages/{submission_id}`. if the reply is lost,
the client can look up that submission or repeat it. the same id and payload
return the original message. changed content under that id is a conflict.
jarvis assigns the message its own uuid. the producer's source and source id
identify redelivery. owner speech and observations from a connector, timer or
worker retain their respective authorship. [home api](../src/jarvis/home_http.py)
· [message store](../src/jarvis/messages.py)

explicit pause and resume are ordered controls scoped to the conversation.
pause interrupts active reasoning and holds model work. entered effects still
require settlement. ordinary chat,
including “stop”, goes to the model. control order comes from a positive
database sequence. the decimal conversation scope and the discord-shaped
archive key are installation identities inherited from earlier messages.
changing either can orphan a conversation or republish its archive.
[controls](../src/jarvis/messages.py) · [installation identities](../src/jarvis/settings.py)

the service recovers outstanding work and selects one eligible input. on a
normal main turn the runner freezes a ready memory prefix and tool plan, then
opens a native session on a qualified route. new events wait for their own
turn. the optional personal chat route records its selection with the owner's
submission and uses the main plan. provider-runtime owns the provider protocol,
the agent kernel supervises the turn, and jarvis owns admission and persistence.
[service](../src/jarvis/service.py) · [main runner](../src/jarvis/native_runtime.py)
· [personal chat](../src/jarvis/antigravity_personal.py)

## dispatch and recovery

postgres session locks give the main and memory writers independent ownership.
a writer serializes transactions on the connection that holds its lock. loss
of that connection fences the writer. conversation transactions also take a
scoped lock so pause, input admission and effect entry observe a consistent
order. [ownership](../src/jarvis/ownership.py) · [admission](../src/jarvis/admission.py)

| durable identity | question it answers |
| --- | --- |
| `message.id` | which request or observation entered the conversation? |
| `native_attempt.id` and `native_input_delivery` | which provider attempt ran and what input reached it? |
| `native_invocation.id` | what did the model call, under which contract, and what reply was recorded? |
| `read_position.position` | did this read enter dispatch and is its result available for replay? |
| `action.id` | which write did jarvis accept, for which request, and what evidence settled it? |

the journal commits the invocation before tool execution and the original
callback reply before delivery to the provider. it reopens the recorded terminal
locally. settlement checks current input authority and publishes the outcome in the
same transaction. progress can enter the conversation while its request stays open.
[schema](../src/jarvis/db.py) · [journal](../src/jarvis/native_journal.py)
· [settlement](../src/jarvis/native_settlement.py) · [publication](../src/jarvis/native_publication.py)

a lost reply and a failed effect are different outcomes. a read with an
unknown charge can block another billed read. an interrupted workspace write
uses its recorded acknowledgement when available and otherwise settles as uncertain.
recovery reuses this evidence without repeating the write. the model can choose a fresh action, which can duplicate an
external effect. local work and event mutations can settle from their own
transactions. [read positions](../src/jarvis/read_positions.py)
· [action recovery](../src/jarvis/write_dispatch.py) · [workspace contract](decisions/0134-google-workspace-catchup.md)

## external authority

jarvis binds the main tool catalog and validates google calls against the
enrolled account and supported operation. foreground workspace calls can
present a choice requested by google. gmail arrival polling uses the
unattended endpoint. [tool composition](../src/jarvis/tool_composition.py)
· [google transport](../src/jarvis/workspace_mcp.py)

workspace writes retain each grant’s verified google subject. during stopped maintenance,
`jarvis workspace-identify-grant` lists unidentified grants with unresolved writes in
the owner scope. pass one grant uuid to inspect its subject, provenance and scoped
action count. the command records a matching connected enrollment or verified original
when available. when both are missing, pass `--subject` with the exact subject the
owner identifies for that grant. contradictory evidence refuses the change. the mapping
only informs overlap admission; old effects retain their original status and private
sources retain their issuing grant checks. [stopped identification](../src/jarvis/workspace_grants.py)

sending mail requires the owner's input in the mail editor. the owner reviews
a specific draft version and approves an expiring token bound to it. an
interrupted send holds that draft as `send_unknown`. the agent may create
eligible solo calendar events. an existing event can acquire a guest between
a read and a write, so agent update and delete are withheld until the provider
can enforce the participant condition at mutation time.
[mail editor](../src/jarvis/mail_editor.py) · [agent permissions](../src/jarvis/workspace_permissions.py)
· [calendar race](issues/calendar-participant-race.md)

old proposal links resolve through the tool name and revision recorded on the
original action. this lets the home show what was proposed under a retired
contract. the current catalog determines callable operations.
[archived revisions](../src/jarvis/workspace_history.py) · [home reads](../src/jarvis/home_reads.py)

## where state lives

- **work and events.** a work row owns its optional wake schedule. publishing
  a due occurrence inserts the host input and advances the schedule in one
  transaction. gmail polling advances its cursor with the observed events.
  skid owns delegated jobs. jarvis persists their registration and observes
  their outcomes by job id. [work](../src/jarvis/work.py) · [events](../src/jarvis/events.py)
  · [delegations](../src/jarvis/delegation.py)
- **side chats and waits.** a side chat forks the settled parent in its own
  environment. a later input can cite a thread selected from the scoped catalog.
  jarvis retains the original action id across reply loss. delegation to an
  existing session waits for that input’s sealed result and acknowledges it
  once. [caller](../src/jarvis/agent_control.py) · [wait](../src/jarvis/delegation.py)
- **worker status.** `agent.list` and `agent.info` read activity, pending
  interaction and optional account attention from skid. an unavailable status
  carries its observation cause. account attention can include a reported
  usage reset. settled launch records retain any original terminal snapshot
  and use its capture identity when read back. [agent tools](../src/jarvis/agent_tools.py)
- **memory.** admitted messages, calls and replies project into the archive
  after canonical commit. stable source ids let publication resume after a
  crash. native collectors retain their own source identities and checkpoints.
  the shared tree orders arrivals, retains source dates and exposes a bounded
  ready prefix. archived material is evidence. current permissions govern actions. idle compaction and dreaming derive summaries and notes.
  [projection](../src/jarvis/memory_service.py) · [memory contract](universal-memory.md)
- **files.** an upload's submission id and slot identify its private spool
  entry. postgres records its digest and custody. filing associates the drive
  account subject and file id with the upload and verifies the bytes before
  releasing the staged original. a gmail download reopens a recorded read with
  its agent grant and checks the observed part, length and digest. revision
  `cf7a13a` contains the historical custody migration and transfer commands. [uploads](../src/jarvis/attachments.py)
  · [gmail downloads](../src/jarvis/home_gmail.py) · [custody schema](../migrations/schema_0030.sql)
- **published pages.** the private notes checkout owns the source. its export
  catalog identifies each published edition by slug and git revision, so a
  reference can reopen the edition that was discussed. [page catalog](../src/jarvis/home_pages.py)
- **releases and backups.** systemd runs the home and memory services from
  `/opt/jarvis/current`. activation checks the selected commit and schema.
  schema changes use hand-authored alembic revisions. runtime table mappings
  serve queries and credential restaging. `alembic revision --autogenerate`
  and `alembic check` are disabled. the backup job encrypts a postgres dump.
  recovery uses a qualified reader for the corresponding release. filed document bytes live in drive and have
  a separate recovery boundary. [activation](../deploy/activate-release)
  · [database backup](../deploy/memory-backup) · [restore](../deploy/memory-restore)
  · [document recovery](issues/drive-document-backup.md)
