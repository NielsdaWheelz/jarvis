# the page and the foot: android redesign

spec and plan. no code until the owner starts the build. boards:
https://claude.ai/artifact/U9jKtvSDZKuRWgRCUjFEi9 (private). where a board and
this text differ, this text wins; known differences: the boards still draw
"cancel request", a tick beside each consent choice, and no `again` sort.

close this file when the cut is installed on the handset and §10 has passed.

## 1. rulings (owner, 2026-11-28)

1. conversation is the default leaf.
2. literata in every pane. cormorant and the sage green are deleted.
3. controls are icons ("sorts"). words remain only as content: the server's
   consent choices, and the two answers to a costly confirmation (keep /
   discard; move / keep for alerts).
4. haptics: 0127's list, plus one tick when a leaf settles.
5. the crossing: at a receipt the owner's row moves from foot to page.
6. a published home is a line on hours. it never opens a browser by itself.
7. android only. web keeps its chrome.
8. tests are fixtures on an emulator plus one owner-run handset pass. tests
   and rig are deleted after the cut. none are kept.
9. stale older rows: client re-read when presence changes. the server defect
   is `chat-token-row-changes.md`.
10. alerts post as today unless the conversation itself is on screen.
11. copying a link is a long-press on a title.
12. no word-controls for rare acts. sign-in starts by itself. alert setup
    starts by itself. "cancel request" is deleted. "stop waiting" becomes the
    `remove` sort.

### 1b. what these amend in the record

- 0097, 0105:13: todos as home; "the app icon resolves the published home".
- 0127: chat-only typography; words as controls; "`refresh` stays"
  (373, 548); "android: no page advance" (352, 563); the per-message stamp
  row; cormorant as the interface's hand (now literata italic, faded).
- 0126: the mark as a button and the legend reveal (76, 99, 152, 443): the
  head is read-only, owner-work words live only in the tail, owed is reached
  by the docket, hours and the consent line. green as "for you" (85):
  owner work is full ink, quiet work faded and smaller.
- 0125:55-63: the ledge's "N new above / below" words: the counts move to the
  conversation sort and its spoken label; the walk to older new replies stays.
- 0122:45, 59-64 and 0105:52: the alert offer on home only; a tap before the
  permission prompt and before claiming an empty slot; chat kept free of
  setup prompts. replacing another phone still needs the owner's word.
- 0118: dismissing the question no longer cancels; "cancel request" goes
  (it posts the same denial as the server's own "deny" choice,
  `workspace_mcp.py:1983`).
- Artifacts.kt:149: an opened artifact no longer launches a browser.

## 2. goal and non-goals

goal: one hard cut of the android view layer. no api change, no
viewer-contract bump, no server release.

non-goals: web; the mail viewer and artifact pages (browser tabs still);
todo editing; native artifact rendering; assist-role capture, notification
bodies, inline reply, widgets; landscape and tablet design (must not crash);
a talkback walk (labels are required and asserted; the walk is waived, as
for 0116 and 0127); the five `get(context)` singletons (model layer).

## 3. target behaviour

**frame.** head (read-only) · page (three leaves on a horizontal pager) ·
foot (everything pressed that is not content).

**head.** wordmark, the 0126 mark, the 0126 legend on one line, ellipsized;
min height 40dp. marks, beats, stale rule, legend words and the live-region
announcer are 0126's. nothing here is pressable.

**leaves.** hours · conversation · shelf, by swipe or by the index sorts.
leafing makes no history.

- hours: owed rows (presence's `owed`; each follows to its message; its
  title as for the docket, from `history.rows` when loaded, else one
  `GET /api/messages/{id}` cached by id, "a reply" until it answers); the
  published home as one line with `exit`; todos by the server's sections, a
  row unfolding in place (0117); colophon: "checked HH:mm" and the alert
  line, when there is one (below).
- conversation: the stream as now. no stamp row: time ends the last line;
  "new", speaker and time are the entry's spoken prefix; owed is the rubric
  `¶` in the gutter. when the keyboard shrinks the page, a pinned stream
  holds its bottom and a placed one does not move (0127:336, standing).
- shelf: works (catalog; editions unfold), then files: pending uploads and
  one listing (my drive, recent, or a find).

**plates.** a sheet inside the app window over the current leaf: source,
table, a drive item or upload (a folder's plate is its listing, ancestors as
its heading), a work (title, description, editions, its chat message as a
line), and a message that is not loaded. its sorts sit at its own foot. back,
or a tap above it, dismisses; no drag-down. the pager is locked under it, and
the leaf it covers is not offered to a screen reader. whoever calls `Plate`
names its kind; the shell's host does so from the route until a unit's own
plate knows better (a drive item is a file until it reads as a folder).

**back**, in order: a foot question answers "keep"; an open consent panel
collapses; the trail pops (§5.2); a side leaf returns to conversation; the
system leaves the app. predictive back scrubs only a plate.

**foot**, bottom up:

1. index: hours · conversation · shelf. hidden (absent, not faded) while the
   keyboard is up or a plate is open. the shown leaf's sort is drawn in ink with its stems; the
   others in faded hairline. the conversation sort is a lozenge, filled with
   `new_total` beside it when anything is new; on the conversation leaf a tap
   goes to the next new reply (paging older as today), else to the live edge,
   and the same act is a custom accessibility action (a selected tab has no
   click for a screen reader).
2. composer: the dash, the field, `add`, `send`. sending: field read-only in
   faded ink; after 10s `remove` appears, spoken "stop waiting". held: the
   status words, `send` (enabled only when the receipt check says missing),
   `remove`, then the question "discard these words?" with keep / discard.
   protocol unchanged.
3. slips, and one "§ title" row with `remove`.
4. docket, on the conversation leaf only, when an owed row is wholly off
   screen and the keyboard is down: "¶ title". tap goes to it; taps cycle. title: a
   reply's first line; a workspace block's "product · operation: words";
   "a reply" until it is read. spoken "needs a reply, {stamp}: {title}".
   while the consent line shows, the round's own block is not an owed row,
   here or on hours: the line is the round.
5. consent, on every leaf: "¶ google is waiting". open shows product ·
   operation, "expires HH:mm", the prompt and the server's choices as rows.
   keyboard-up or back collapses it. nothing but a choice posts.
6. status words: "could not save shown messages", a failed hand-off outside.

the foot never exceeds 40% of the window above the keyboard. slips share one
row and scroll sideways. the field takes what the rows leave, between one
line and six, and then scrolls; only when the rows and one line of the field
already pass 40% (large type) is the bound passed. an open consent panel is
the owner's act and outside the bound: it shows whole, and scrolls within
itself only if it would pass the window.

**reference.** set only by `about` (§) on an unfolded todo, a work plate, a
file plate or a pdf page. never by leafing, unfolding, opening or the docket.
`about` is not a toggle and shows no bound state; the foot's reference row is
the one statement of what is bound. `about` focuses the field, as today.
a second reference with words present asks, as now. a locked draft refuses,
as now.

**sign-in and update.** when `ChatHistory` loses authority to sign-in, the
login activity starts once for the current `Access.revision`, and never while
it is already in front. finishing it without a new revision is "abandoned"
(saveable): the page reads "signed out" with one `exit` sort, spoken "sign
in". only a new revision resets this. a 426 shows "update jarvis to continue"
and nothing pressable. the foot stays in both.

**alerts.** on a signed-in resume with this phone not enrolled and the slot
empty or already this installation's, enrolment runs by itself: android's
permission prompt at most once per installation, then the phone route; other
failures retry on the next resume. a denial is final: hours reads "alerts are
off for this phone" with `exit` to settings. if another installation holds
the slot, hours reads "alerts go to another phone"; the row unfolds to
move / keep.

**freshness.** no refresh control. §5.4. stale is 0126's: wordmark at 65%,
"last heard HH:mm"; the poll is the retry. a failed read that is not polled
shows its words with the `again` sort; for a stale drive cursor `again`
restarts the listing with no cursor. `again` is offered only where a retry
can succeed (no answer, a 5xx, a stale cursor), never on a definitive answer.

**links.** a long-press on a todo, edition, file or page title copies its
link; the title carries the long-click label "copy link". `exit` opens
gmail, calendar, drive or a browser tab.

**receipts.** §5.3. a followed message is the only row sampled until the
first drag (0125 acceptance 6).

**clear.** the boundary row ends in `clear`; then "N cleared" and `undo` for
the existing 5s. never "seen" (0125:41). no cascade.

**motion and haptics.** fact-caused only: no loops, spinners, clock-driven
motion or animated text (0126, 0127). allowed: the crossing (the row
translates in once from the foot, ≤300ms, only if on screen); tail to reply;
lozenge emptying; the 0126 beats; pager settle; plate rise and fall. press:
a sort's stems thicken; a pressable word rests on a hairline that thickens
to a stem; no ripple, no change of ink. animator scale 0:
no transforms, and nothing commits on an animation's end. haptics, by
`LocalHapticFeedback`: `Confirm` at a receipt; one tick at reply handoff
while the conversation is the page; one tick when a user's leaf change
settles.

**words.** first load is words. re-reads keep old content. errors are words
where they happened, with "checked HH:mm": the device clock at the last read
that succeeded. times are 24-hour everywhere and take one of the shell's
named forms (clock, at, stamp, due; `content/shell/copy.md`). a plate's
dismissal is spoken "close {kind}". no toast.

## 4. rules

- unmoved contracts: the drafts protocol; the shown rule, visits, boundary,
  clear; presence pairing and handoff; push and notice custody; routes and
  urls; bearer only to the jarvis origin; no webview.
- "no client composes a row" (0127): in-flight words stay in the foot until
  the receipt; never in both places or neither.
- one red: rubric means owed. state is shape and words, never colour alone.
- every pressable thing is ≥48dp and has a spoken label. a link inside
  running prose (a citation, a url) is exempt from the size, as in wcag
  2.5.8, and is labelled by its words. body 17sp/1.5.
  layouts hold at font scale 1.0, 1.3, 2.0, light and dark. faded ink ≥4.5:1,
  measured on both grounds.
- one sort, one meaning (§8). no sort is added without a row there.
- at merge: no material3; none of `TextButton`, `AlertDialog`,
  `CircularProgressIndicator`, `OutlinedTextField`, `Toast`; no cormorant; no
  flag, fallback or legacy composable. inside the branch every commit builds
  and runs; old view code is deleted by the unit that replaces it.
- nothing for the rig lives in `src/main`.
- `LazyListState.layoutInfo` is never read in composition.
- code: minimal, direct, explicit; inline what is used once.

## 5. architecture

### 5.1 composition

`MainActivity` builds the model, runs `ObservePresence`, owns the trail and
calls `Shell`. `Shell` lays out head, pager, plate and foot, owns back, the
predicates of §5.3, the sign-in and alert starts (and the permission
launcher), and the `Talk` state.
`Paper` supplies inks, type, sorts, marks and the press indication over
compose `foundation` and `ui`.

### 5.2 places and the trail

routes and urls are unchanged. `enum Page { Hours, Conversation, Shelf }`.

| route | shown as |
|---|---|
| Home | conversation |
| Message | conversation: scrolled to and bracketed; a plate over it when not in `history.rows` (no paging) |
| Todos; Todo | hours; hours with that row unfolded and in view |
| Artifacts; Files | shelf at that section |
| Source, Table, Artifact, DriveFile, File | plate |
| Mail | browser tab, as now |

the trail is the existing saveable list of urls.

- the page is a function of the trail's routes alone, never of loaded data
  and never saved: the leaf of the last entry that names one (Home, Message,
  Todos, Todo, Artifacts, Files). every other route is a plate over that
  page.
- `leaf(p)`: an index tap or a user's swipe settling. trail = `[root(p)]`.
  a page change made by code never calls it and never ticks.
- `follow(route)`: a tap in content, a deep link, a notification. appends.
  exception: on the conversation, a link in content to a loaded row only
  scrolls and brackets nothing. a notification or deep link always appends.
  a followed message is bracketed for as long as it is the trail's top. a
  message opened cold shows no plate before the first page is read.
- `resolve(route)`: replaces the top, as now.
- `back()`: pops while size > 1; else `leaf(Conversation)`; else exit.
- cold start: `[root]`, then the route if it is not a root; a source or table
  opens as `[Home, Message(reply), it]` (0124:65).
- roots: Home; Todos; Artifacts. unfolding is local state, not a place.

saved state: one `SaveableStateProvider` per page, keyed by the page; one per
plate, keyed by depth and url, removed when the trail drops it.

`Talk` (Shell owns; conversation, foot and hours share):
`onScreen: Set<String>` (conversation writes) · `goTo: String?` ·
`nextNew: Int` · `sent: Int` (requests; conversation consumes) ·
`entered: String?` (set after an appended `follow(Message)`, cleared by the
first drag or the next trail change; saveable).

### 5.3 three predicates

- settled, for a leaf = resumed ∧ pager at rest on that leaf ∧ top is not a
  plate. it is what `Hours` and `Shelf` are passed, and what §5.4 polls by.
- attend = resumed ∧ window focused. unchanged; it drives visits.
- foreground = resumed ∧ page is conversation ∧ top is not a plate. passed to
  `PhoneNotices.foreground` (today: resumed ∧ chat).
- sampling = attend ∧ pager settled on conversation and at rest ∧ top is not
  a plate (Shell computes these and passes them) ∧ no crossing in flight
  (the conversation adds this). a new parameter of `ChatViewport.Observe`.
  the pager composes no off-screen page.

a message plate samples its one row in the existing detached mode.

### 5.4 reading

- presence and the chat head: the existing 3s loop.
- new: any presence read that returns 200 re-reads every retained chat page.
- `Read(key, reload, poll)`: with `poll`, re-reads on settle and every 3s
  while its leaf is settled and resumed. polled: todos, home, an unfolded
  todo and its results; the artifact catalog; drive pending. never polled:
  drive listings, finds, previews, sources.
- a refused read reports to `ChatHistory.rejectAccess`, the one source of
  "signed out" and "update".
- consent: the existing 1.5s loop, mounted in the foot.
- a plate keeps its downloaded preview across resume.

## 6. files (final, `android/app/src/main/java/dev/niels/jarvis/`)

| file | holds |
|---|---|
| Paper.kt | inks, type, marks, `Line`, press indication |
| Sorts.kt | `Sort`, its drawing, `SortButton` |
| Shell.kt | `Shell`, `Talk`, head, `PresencePoint`, `rememberPresenceTransition`, `PresenceMotionTime`, pager, plate host, back, predicates, sign-in and alert starts |
| Reads.kt | `ReadState`, `Read`, every time format, `copyLink`, `openOutside` (the one `ACTION_VIEW` helper; `Routes.openInBrowser` stays for jarvis's own pages) |
| Foot.kt | composer, slips, reference, docket, consent, status, index |
| Conversation.kt | stream, entry, apparatus, tail, block entry, message plate, the scroll effect |
| MessageMarkdown.kt | markdown; `MarkdownTable` internal |
| Hours.kt | owed, home line, todos, colophon, `TodoReads` |
| Shelf.kt | works, files |
| Plates.kt | source, table, work, drive item, upload; `VerifiedFileProvider`, `folderMime`, `originStatus`, `driveProblem`, previews |
| MainActivity.kt, Routes.kt | wiring, trail rules |
| AccessLoginActivity.kt, ShareActivity.kt | restyled; a share lands on the conversation with the field focused |
| ChatShown.kt, Presence.kt, Push.kt, Workspace.kt | model |
| Access.kt, Drafts.kt, HomeApi.kt, MessageDocument.kt | untouched |

deleted: Home.kt, Composer.kt, TodoViewer.kt, Artifacts.kt, DriveList.kt,
FilePane.kt, SourcePane.kt; `MessageDetail`, `Pane`, `Section`,
`MessageStamp`, `ChatWord`, `Heading`, `BodyStatus`, `PresenceDivider`,
`PresenceWordmark`, `PhoneSetupAction`, `WorkspaceApprovalDialog`,
`DriveRetry`; the `Route.Mail` pane branch; `WorkspaceTapActivity`, its
manifest entry, `retireUnsupportedChecks`, the `workspace_check` channel and
the occurrence read; every `signIn` parameter; the per-entry `HomeApi` in the
block entry; the second "update" wording; the 12-hour formatter; cormorant's
fonts and licence; the material3 dependency.

## 7. contracts (unit 2 fixes these in its first commit; then only the lead
edits a signature)

```kotlin
class Nav(val follow: (Route) -> Unit, val resolve: (Route) -> Unit, val about: (DiscussionRef) -> Unit)

@Composable fun Conversation(nav, api, reload, history, presence, readPage, confirmReceipt, talk, sampling: Boolean)
@Composable fun MessagePlate(route: Route.Message, nav, api, reload, history, confirmReceipt)
@Composable fun Hours(nav, api, reload, settled: Boolean, todo: String?, reads: TodoReads, presence, history,
                      alerts: PhoneSetup?, moveAlerts: () -> Unit)
@Composable fun Shelf(nav, api, reload, settled: Boolean, section: Route)
@Composable fun PlateFor(route: Route, nav, api, reload)        // every plate but a message
@Composable fun Plate(kind: String, name: String?, onDismiss: () -> Unit, keys: @Composable RowScope.() -> Unit,
                      content: @Composable ColumnScope.() -> Unit)   // pane title "{kind}, {name}"; dismissal "close {kind}"
@Composable fun Foot(drafts, history, presence, api, authRevision, page: Page, onPage: (Page) -> Unit, talk,
                     pendingRef: DiscussionRef?, closeRef: () -> Unit, problem: String?, focus: Boolean,
                     focused: () -> Unit, keyboardUp: Boolean, plateOpen: Boolean)
```

## 8. schemas

**sort.** `name · spoken · strokes (24-grid path, heavy or hair) · meaning`.

| sort | meaning |
|---|---|
| send | send; send again when held |
| add | attach files |
| remove | take a local thing away: a slip, the reference, a held draft; stop waiting |
| clear, undo | clear the new replies; take the clear back |
| exit | open outside the app |
| again | try again: re-read after a failed read; retry a blocked google step |
| find | search the listing |
| save | keep a copy on the phone |
| before, after | pdf page |
| hours, conversation, shelf | the leaves |
| about | bind the composer to this (the face's `§`) |

paths come from the `Sorts` board; `again` is `undo` mirrored.

**copy row.** `where · words · spoken if different`. lowercase. no word names
a sort.

**fixture scenario.** `scenarios/<name>/scenario.json`:
`{ "now": iso, "routes": [ { "on": "GET /api/presence", "then": [ { "status":
200, "etag": "a", "body": "presence-1.json", "holdMillis": 0 } ] } ] }`.
`then` is consumed in order; the last repeats. the server keeps a journal of
requests; tests assert on it. bodies are the service's real shapes with
invented content.

## 9. work

roles per unit: a designer first (the unit's copy rows, its fixtures, and a
half-page `good.md` on what good content is there; all under
`src/androidTest/content/<unit>/`, deleted with the rig), a builder, an
adversarial reviewer (opus). the lead integrates.

| unit | owns | after |
|---|---|---|
| 0 rig | `src/androidTest`, `src/debug`, the debug block of `build.gradle.kts`, the emulator script, every test in §10 | none |
| 1 paper | Paper.kt (new parts), Sorts.kt | none |
| 2 shell | Shell.kt, Reads.kt, MainActivity.kt, Routes.kt, the manifest, the login and share activities; every move of an existing declaration to its §6 file, verbatim, and any visibility change a move needs (`MarkdownTable`); the §5 edits in ChatShown.kt, Presence.kt, Push.kt | 1 |
| A conversation and foot | Conversation.kt, Foot.kt, MessageMarkdown.kt, Workspace.kt | 2 |
| B hours | Hours.kt | 2 |
| C shelf and plates | Shelf.kt, Plates.kt | 2 |

0 ∥ 1 → 2 → (A ∥ B ∥ C) → integrate → refactor → handset → delete the rig →
release. after unit 2 the app runs: the new shell hosts the old pane code,
moved but not yet restyled. integrate removes material3, the old Paper
helpers and anything left without a user. one branch, `feat/page-and-foot`,
in a new worktree from `origin/main`; unit commits; one apk.

each test names the units it needs. a unit is done when the tests that need
only it and the shell pass; the rest are the integrate gate.

rig (no `src/main` change; the loopback fixture of 0126:469 and 0127:604 is
the precedent): a debug buildType sets `JARVIS_ORIGIN` and `jarvisHost` to
`127.0.0.1:port` from a gradle property; a `src/debug` manifest and network
security config permit loopback cleartext; `androidTest` writes the access
session file with a far expiry (fixtures never answer 401; "signed out" is
seeded as its absence); the test orchestrator clears package data between
tests; notices are driven through `PhoneNotices.receive`; activities are
launched by explicit component. a dedicated avd, or an existing one opened
read-only. the macbook builds and runs. the deletion commit removes all of
it, the debug block included.

## 10. acceptance

red first: every test is written and failing before its unit's code.

emulator, fixtures (units in brackets):

1. [2] cold start is the conversation; the three index nodes are labelled
   hours, conversation, shelf; no node says back or refresh.
2. [2] hours → shelf → back is conversation; back again leaves.
3. [A B] an owed row on hours follows to its bracketed message; back restores
   hours at its scroll. after a manual leaf change, back goes to conversation.
4. [A] a notice tap on the newest of several new replies scrolls to it; the
   journal shows only it posted as shown; the rest post only after a drag
   and 1s.
5. [A] nothing is posted as shown while hours is settled, under a plate, or
   mid-swipe; it posts after 1s of sampling.
6. [A] a notice received while the conversation is the page is not in the
   notification manager; received on hours it is.
7. [A] send with the PUT held 2s: the words stay in the field, read-only, and
   no owner row exists; at the receipt one row exists, placed by one
   translation, and the field is empty. with animator scale 0, no translation.
8. [A] an io failure holds the draft; `send` enables only after a 404 receipt
   check; `remove` asks keep / discard. a send held 10s shows `remove`.
9. [A B] `about` on an unfolded todo binds it; leafing, unfolding another and
   the docket leave it; a second `about` with words present asks.
10. [A] the docket shows only an owed row off screen, goes to it, cycles, is
    absent with the keyboard up and absent on hours and shelf.
11. [A] consent is one line on each leaf; a choice posts its value; back
    collapses and the journal shows no post; no node says cancel.
12. [B C] hours and shelf re-read every 3s only while settled; no drive
    listing is requested twice without a user act. [A] a presence 200 re-reads
    every retained page and a changed older row updates.
13. [2] three failed presence reads show "last heard"; a success clears it.
14. [2 A] each 0126 mark and legend renders from its fixture; idle shows no
    mark; owner-work words appear only in the tail.
15. [A] `clear` shows "N cleared" and `undo`; undo restores; 5s commits.
16. [C] each plate opens over the current leaf, locks the pager and leaves by
    back; an artifact launches no browser until `exit`; a folder's plate
    lists; a published home is a line on hours [B].
17. [all] at font scale 1.0, 1.3, 2.0, light and dark: nothing clipped, every
    pressable node ≥48dp and labelled, the foot ≤40% above the keyboard.
18. [2] recreation restores page, trail, scroll anchor, draft, unfolded todo
    and plate page; a saved page never disagrees with the trail.
19. [A] first placement at the boundary inset; an arrival while pinned moves
    forward only to the first new row; a send goes to the bottom.
20. [2] with no session, one intent for the login activity is recorded
    without a tap (the activity itself is stubbed; it would call the real
    issuer). returned without a session, the page says "signed out" with
    `exit`, and resuming records no second intent; `exit` records one. a 426
    shows the update words and no control.
21. [2 B] not enrolled, slot empty: `GET /api/push/phone` is journalled
    without a tap and no setup control exists (the debug build has no
    firebase, so the PUT cannot be reached). slot held elsewhere: hours shows
    the row, and nothing is PUT until "move".
22. [2] a failed drive read shows its words and `again`; `again` re-reads.
23. [all, at integrate] source gates: §4's names do not occur in `src/main`;
    cormorant and `WorkspaceTapActivity` are gone; every `Sort` has a §8 row.

haptics cannot be observed on an emulator; they are handset-only.

owner looks, before install: emulator screenshots of the seven board states,
light and dark, beside the boards.

handset (owner, s22+, after a same-signer upgrade):

1. sign-in, enrolment and the draft survived the upgrade.
2. on each leaf the edge swipe goes back and an inner swipe leafs.
3. a wide code block scrolls sideways without leafing.
4. a plate follows the back swipe.
5. the keyboard rises without the foot jumping, at font scale 1.3 too.
6. a real reply arrives by firebase; its notice opens the bracketed message
   and older new replies stay new.
7. a send buzzes once, at the receipt; a leaf change ticks once; a reply
   handoff ticks once.
8. a share from another app lands in the foot with the keyboard up.
9. dark mode: faded ink is legible.

then: one commit deletes `src/androidTest`, `src/debug`, the debug block and
the emulator script; rebuild; `android/check-release`; the owner approves the
install.

## 11. trade-offs taken

- web diverges: browser-tab hand-offs keep the old chrome.
- fixtures do not prove the wire. the api is unchanged; the handset is the
  live proof. sign-in refusal (a real 401) is not exercised.
- a change to an older row that changes no presence state (a file filed
  after the turn; an act from another device) stays stale until resume.
- no tests survive. the scroll effect is moved, not restructured: its
  placement logic is intricate, has a defect history and will be unguarded,
  so only its hazards are fixed (`layoutInfo` in composition, the two-step
  bottom, height-triggered jumps). the entanglement remains.
- hours and shelf pay one small read every 3s while on screen, rather than
  re-reading only on presence change; the latter misses changes with no
  presence change (an upload finishing).
- without material3 the app owns its field, indication and labels.
- no manual refresh: a wedged polled read recovers only by leaving and
  returning.
- a link is copied by long-press; nothing on screen says so.
- alerts post while the owner is on hours or shelf.
- a slow, still-moving upload can be stopped only by `remove` after 10s; a
  stalled one becomes held by itself after the transport's 45s.
- abandoning sign-in leaves a page whose only act is to sign in.
- automatic enrolment on a fresh install is exercised by no check: the rig
  has no firebase and the handset upgrades in place.
- ruling 12 is read narrowly for alerts: android's prompt is shown once, not
  on every open, and a denial is not asked again.
- lead's rulings during the build (2026-11-28), each a departure from the
  first text or a board: words in flight are faded, not 58% ink (58% is
  4.10:1 on paper); pressable words carry a hairline, since full-ink words
  had no rest state to snap from; the proposal clause of the owed title is
  gone (the server's presence sends no approval kind); the bound todo's `§`
  shows no pressed state, against the hours board; `checked` is the phone's
  clock, not the server's `as_of`; `again` also retries a blocked google
  step, since a block's remedy needs a control and ruling 3 allows no word;
  a live round's block is not listed as owed beside the consent line; todo
  results past the first fifty load as the last comes into view (0117 had a
  word for it).
- rulings made while the tests were written (2026-11-29): links in prose are
  exempt from 48dp; the 40% bound yields to one line of the field at large
  type and does not bind an open consent panel; `Plate` takes its kind and
  name (§7 changed); a leaf under a plate is neither polled nor sampled nor
  spoken; a notification always appends.
- the login activity shows Access.kt's own failure words and one general
  line for everything else; Access.kt and Drafts.kt keep their words (§6).

## 12. open

- one ui beside the back edge (handset 2, 3). if swipes misfire, swipe
  leafing goes and the index alone moves leaves; nothing else depends on it.
