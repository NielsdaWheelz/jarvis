# the rig

fixtures on an emulator for docs/issues/page-and-foot.md §10. deleted after the cut.

**script.** `android/rig up N` boots and prepares instance N (0 to 5); `test N
[Class[#method]]` resets its display, builds both apks with `-Pjarvis.rigPort=47100`
(one build at a time, into `app/build/rig/gradle` with a task history of their own, so a
plain build neither replaces nor deletes them), installs them there only and runs them
through the orchestrator, clearing app data before each test; `down N` stops it. `shots N`
runs ShotsTest (the seven board states, light and dark), `shots N specimen` SpecimenTest
(the paper unit), `shots N whole` WholeTest (test 17, a picture of every station in light);
each pulls its `<set>-*.png` to `app/build/rig/shots/` and exits as its tests did. `gates`
is test 23, on the source alone: it names each offence and exits 1 on any. a
parameterized case runs alone as `test N 'WholeTest#layoutHolds[hours-light-2.0]'`; a
bare `#method` of a parameterized class runs nothing (the runner strips only numeric
cases), so run the class. instance N is the read-only avd `jarvis-rig` at
`emulator-<5570+2N>`: 1080 × 2340 at 450 dpi (384 dp), gesture navigation, utc, a
24-hour clock in the status bar, adb without root. a short name means `dev.niels.jarvis.rig.Name`; logcat lands in
`app/build/rig/instance-N/`. an instance takes one command at a time; a second refuses
with lockf's "already locked". `test` and every launch reset its display and clock, so
agents may take turns on one. install nothing else on it: a debug apk built without the
property names the real host, and play services fetches it to verify app links.

`test` exits 0 only when at least one test ran and every one passed; otherwise its
last lines say why. it builds nothing while a test source names a call that waits for
an idle main looper (below): it prints the lines and exits 1. "rig: the tests did not pass" (1) is red: a test failed, the rig
refused a request, or none ran. "no verdict" is void, not red: the instrument call
ended before the tests did, with the status it gives. "already locked" (75) is a busy
instance. a build error is gradle's own; a failed adb call reads "rig: adb … exited N",
or "rig: adb lost emulator-N during adb …" when the emulator came back on a new
transport. adb loses an emulator now and then (its server log, `$TMPDIR/adb.$UID.log`,
shows it for every emulator on this host): the call fails having printed nothing, 255
for a shell. rerun a void or lost run. once the tests start, their output is printed
and logcat saved however the run ends; a loss during the dump says the logcat is
incomplete.

**a test** lives in `dev.niels.jarvis.rig` (a test's top-level class in
`dev.niels.jarvis` replaces the app's class of that name). `SmokeTest` reads a reply
on the conversation at cold start:

```kotlin
class ReplyTest {
    @get:Rule val rig = Rig()
    private val reply = "the boiler service is booked for tuesday at 09:00."

    @Test fun coldStartShowsTheReply() {
        rig.start("rig/smoke")
        rig.waitUntil("the reply") { rig.nodes(hasText(reply, substring = true)).isNotEmpty() }
        assertEquals("Bearer ${Rig.bearer}", rig.journal.first { it.toString() == "GET /api/messages" }.headers["Authorization"])
    }
}
```

`start(scenario, link = null, session = true, notifications = true, display = Display())`
serves `content/<unit>/scenarios/<name>/` and launches `MainActivity` in a task of its
own, from the launcher or with `link`, a path like `/m/<id>` that the rig puts on the
loopback origin. it returns with the activity in front; once per test.
`session = false` is signed out; `notifications = false` leaves android's permission
ungranted; `Display(fontScale, dark, animatorScale)` is set before launch and restored
after. `blank(display)` launches the rig's own empty `SpecimenActivity` instead, with no
server: a test draws in it with `rig.look { (rig.activity as SpecimenActivity).setContent { … } }`.

**the app runs as installed.** its window's own recomposer, the display's frames, the
device's clock. just before launch the rig sets that clock to the scenario's `now`
(automatic time off), and it runs from there: a fixture instant read against the clock,
such as the quota reset, must lie beyond the test's length. the orchestrator's
`Time:` line goes negative for it. compose's animations follow the animator scale as
they do on a handset: at 0 its first animation callback holds the final value; at 1 a two-second tween visits intermediate values and runs its duration
(SmokeTest). there is no compose test rule, no test clock and no espresso.

**nothing waits for the main looper to idle.** a page that keeps drawing keeps its
looper busy for as long as it likes, and a wait for idle then never ends: espresso gives
up after 60 s, `Instrumentation.waitForIdleSync` (under every `ActivityScenario` call and
`startActivitySync`) has no limit. the conversation at fb58cee was such a page, and a
real animation is one for as long as it runs. so the rig knows three things only:

- **a look.** `rig.look { … }` runs its block on the app's main thread, between frames,
  and returns its value; a throw comes back to the test. the tree is read nowhere else:
  `rig.nodes(matcher, merged = true)` is every matching node of every compose root in
  every window of the app whose activity is in front (a dialog's or a popup's too), as a
  screen reader merges them, or unmerged, and it refuses to run outside a look. a node's
  place and a merged node's `config` are computed from the live tree when asked, so read
  them in the look and let values leave it, not nodes. `rig.activity` is the app's
  activity in front, also for a look only. a look that the main thread does not take in
  30 s fails with that thread's stack.
- **a wait.** `rig.waitUntil(what, millis = 10_000) { fact }` looks at `fact` every 10 ms,
  each look whole on the main thread, and fails naming `what`; `rig.within(millis) { fact }`
  is the same and answers false. a fact is reads and assertions: no wait inside one, and
  nothing slow. never read idle as settled, there is no idle: wait for the fact.
- **a finger and the keys**, through android's input system in real time, so each lands
  on whatever is drawn there, the keyboard or a plate included. `rig.tap(matcher)` waits
  for exactly one node whose visible part has lain still for 200 ms and taps its middle.
  `rig.down(at)`, `rig.moveBy(delta, afterMillis = 16)`, `rig.up()` and
  `rig.swipe(from, to, millis)` take screen px: `rig.root()` is the app's one compose
  root there, `rig.onScreen(node)` a node whole, `rig.shownOnScreen(node)` what shows of
  it, and `rect.at(x, y)` a point by fractions. a gesture takes the time it names; a
  finger left down is lifted when the test ends. `rig.back()` is the key: to the
  keyboard if it is up. the system gesture is `input swipe 2 1170 500 1170 250` through
  `uiAutomation`. `rig.type(matcher, words)` focuses the one field and inserts at its
  cursor, as a keyboard commits text. the keyboard rises on `rig.tap` of a field, reads
  as `rig.keyboardUp()` on the first displayed ime frame, and falls on `rig.keyboardDown()`.
  during an animation the rig reads the insets android delivers for each frame. its window
  already reports the final state before that state has reached the screen.

what is not a finger: a node's own action, `rig.look { rig.nodes(m).single().config[SemanticsActions.OnClick].action!!() }`,
and `rig.scrollTo(matcher)`, which brings one composed node whole into view by its
nearest scrolling ancestor's scroll action. `rig.scrollToKey(key)` uses the displayed list's own
key-to-index mapping to place a row even when it is outside composition.

the activity's life: `rig.recreate()` (recreation, not process death); `rig.stop()` and
`rig.pause()` cover the app with an opaque or a see-through activity of the rig's own,
and `rig.resume()` takes the cover away; `rig.state` is RESUMED, STARTED (paused),
CREATED (stopped) or DESTROYED. back at the launcher's root does not finish the
activity, as on a handset: it stops it.

measured (instance 0, alone, 2026-11-29): `start` returns in about 0.55 s and the first
page is readable 30 ms later; presence polls every 3 s; a new row
in view posts `/api/shown` about 1.5 s later; a wait takes about 80 looks a second, on
a still page and on the conversation at fb58cee alike, and looking draws nothing (SmokeTest);
the keyboard is up 0.4 s after a tap on a field begins; android takes about 30 ms over
each touch it is handed, so a 200 ms swipe is some six moves and returns after 280 ms.
on a pager of the rig's own, that swipe across 0.6 of the page settled 440 ms after the
lift; a drag of 0.3 page held 1.5 s stayed where it was held and settled back in
400 ms; a drag of 0.6 page released at rest settled forward in 420 ms.

**the conversation at fb58cee drew at every frame**, with or without the rig: 60 draws a
second on an empty conversation, with rows, with a new reply. its `Conversation` reads
`list.layoutInfo` in composition and builds its rows from what it read; each measure
writes `layoutInfo`, so each frame recomposes, hands the list rows it has not seen and
measures again. a compose text field alone was still. the replacement passed
`ReadingTest.aQuietConversationRestsForASecond`: a full second without a draw within
five seconds after an unchanged presence poll on the visible conversation.

**the journal.** `rig.journal`: a snapshot list of `Request(method, path, headers, body,
atMillis, served)` in arrival order. `path` keeps its query, encoded as sent; `headers`
is `okhttp3.Headers`; `body` an okio `ByteString` (`.utf8()`); `atMillis` is
`elapsedRealtime()` once the whole request had arrived. `served` is chosen on arrival:
`Served(scenario, on, index, status, body)`, the answer at `index` of that route's
`then`, `status` as sent (304 when the request named its etag) and `body` the file as
the scenario names it; null when the rig refused the request.

**changing the server.** `rig.serve("unit/next")` makes `next` the scenario that answers
over the base, each of its routes from its first answer; the earlier one stops answering.
`rig.after("PUT /api/messages/*", "unit/next")` does the same when the next request
matching that route is answered: once its answer is sent, after any `holdMillis`, as a
server commits a write and answers. a test that wants the write visible before the
answer calls `serve` while the journal shows the request held. `after` may precede
`start`, for a write the launch makes; each call turns the server once, in the order
made, and one that never fires fails nothing.

**scenarios** follow §8 strictly: an unknown key, a value of the wrong type, a missing
file or a `now` unlike the base's makes `start` or `serve` throw. `on` is `METHOD
/path?query` as sent, with `GET`, `HEAD`, `POST` or `PUT`; `*` is one path segment, for
ids the app makes up; an exact route wins and overlapping wildcards are refused. an
answer has `status` and optionally `body` (a file beside `scenario.json`;
`../../../rig/scenarios/base/todos.json` reaches the base), `etag` (bare; served quoted;
a matching `If-None-Match` gets 304 on `GET /api/presence` alone, as on the server) and
`holdMillis`; the body's extension gives its
type. statuses are 2xx and 4xx/5xx, never 401 or 403: the app answers those and 3xx by
refreshing its bearer at the real issuer. only a 200 carries an etag; a 204 carries no
body; an etag names one body on its route across every scenario a test serves. a test's
routes answer first, then the base's.

**refused** requests get 500 and fail the test, by name, when it ends: one no fixture
answers, and one the real server or its edge would refuse (home_http.py `private`): no
`Bearer rig-bearer`, any `/api/mail/`, or a write whose `Origin` differs from the app's.
the gated reads and writes in `home_http.private` answer 426 with the server's json
body when the header differs from `one-main-v2`. a held answer ends when the test does.

**the base** is signed in (bearer `rig-bearer`, expiring 2100) with notifications
granted. it seeds this phone's alert identity (installation
`28cbd3b6-4bc0-47d5-a66f-d7a55c5b7cdb`, address `rig-firebase-installation`) and
`phone.json` names them as the slot's holder. that is the server's half of enrolled. the
phone's half needs firebase, which is absent: `FirebaseInstallations.getInstance()`
throws `IllegalStateException`, so the app can never confirm the address or reach a
`PUT /api/push/phone`. today that throw lands in `failed(RETRY)` with no pending repair,
which is why the base shows no setup control. a slot held elsewhere or empty is a
scenario's `phone.json`; the seed has no knob. it answers `GET /api/presence` (idle,
etag `idle`), `GET /api/messages` (empty), `POST /api/shown` and `/api/shown/clear`
(204), `GET /api/push/phone`, `GET
/api/todos?all=true` (none, zone `UTC`), `GET /api/home` (no view), `GET /api/artifacts`
(none), `GET /api/drive/files?folder=root` and `?recent=true` (empty) and `GET
/api/drive/pending` (`[]`), in the shapes of `src/jarvis/home_http.py` and the modules
it reads. `rig/smoke` adds one new reply and a held `PUT /api/messages/*`;
`rig/smoke-sent` is the conversation after that send.

**the phone.** every intent sent from the app's process is recorded in `rig.intents`,
the launch among them; all but `MainActivity`, `ShareActivity` and the rig's own
activities are answered cancelled and start nothing: the login activity (it would call
the issuer), browsers, settings and the permission prompt, which so reads as a denial
(measured: `RequestPermission` answers false and the record holds
`android.content.pm.action.REQUEST_PERMISSIONS`). the answer never covers the app;
return from one with `rig.stop()` then `rig.resume()`: an opaque activity stops the one
beneath it, so the return is a stop and a start, not only a pause and resume. notices:
`PhoneNotices.get(context).receive(id, "reply")`, then
`NotificationManager.activeNotifications`; a tap is `contentIntent.send()`. firebase is
absent: no push arrives. cleartext reaches `127.0.0.1` only.

**what it cannot say.** a dropped connection (a 503 stands in; Drafts.kt holds both
alike); response headers such as `Retry-After`; an answer that echoes an id the app made
up (a receipt names the fixture's id, which the app does not compare); a request whose
body is cancelled mid-upload (the server dispatches only whole requests); a write the
server would answer 422, such as `/api/shown` with ids outside 1 to 200 canonical uuids
(a fixture answers any body: assert the journal's).
