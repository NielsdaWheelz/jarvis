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
`emulator-<5570+2N>`: 1080 × 2340 at 450 dpi (384 dp), gesture navigation, utc, adb
without root. a short name means `dev.niels.jarvis.rig.Name`; logcat lands in
`app/build/rig/instance-N/`. an instance takes one command at a time; a second refuses
with lockf's "already locked". `test` and every launch reset its display and clock, so
agents may take turns on one. install nothing else on it: a debug apk built without the
property names the real host, and play services fetches it to verify app links.

`test` exits 0 only when at least one test ran and every one passed; otherwise its
last lines say why. "rig: the tests did not pass" (1) is red: a test failed, the rig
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
`dev.niels.jarvis` replaces the app's class of that name). `SmokeTest` is this, plus
the tap on today's chat button that the cut removes:

```kotlin
class ReplyTest {
    @get:Rule val rig = Rig()
    private val reply = "the boiler service is booked for tuesday at 09:00."

    @Test fun coldStartShowsTheReply() {
        rig.start("rig/smoke")
        rig.compose.waitUntil(10_000) { rig.compose.onAllNodesWithText(reply, substring = true).fetchSemanticsNodes().isNotEmpty() }
        assertEquals("Bearer ${Rig.bearer}", rig.journal.first { it.toString() == "GET /api/messages" }.headers["Authorization"])
    }
}
```

`start(scenario, link = null, session = true, notifications = true, display = Display())`
serves `content/<unit>/scenarios/<name>/` and launches `MainActivity`, from the launcher
or with `link`, a path like `/m/<id>` that the rig puts on the loopback origin. it
returns the `ActivityScenario`; once per test. `session = false` is signed out;
`notifications = false` leaves android's permission ungranted;
`Display(fontScale, dark, animatorScale)` is set before launch and restored after.

**time is real, from the scenario's now.** just before launch the rig sets the device
clock to the scenario's `now` (automatic time off), and it runs from there: a fixture
instant read against the clock, such as an approval's expiry, must lie beyond the test's
length. the orchestrator's `Time:` line goes negative for it. the compose rule recomposes
every window on its own clock; the rig turns `autoAdvance` off and drives that clock from
vsync. so:

- never advance `mainClock`, and never read idle as settled: `waitUntil` a fact.
- a stalled main thread makes the clock catch up in a burst.
- the rule no longer cancels infinite animations.
- `performTouchInput` moves the clock ahead by the gesture's length and the pump waits
  for vsync to catch up. measured: `swipeLeft()` on a pager settled in 264 ms; a held drag
  (`down`, `moveBy`, no `up`) stayed in progress over 1.5 s; its release settled in 467 ms.
- compose's animations follow the animator scale, read from the setting as compose reads
  it: at 0 a two-second tween ends at once, at 1 it takes two seconds.

measured: `start` returns in about 1.8 s with the first frame drawn; presence polls every
3 s, consent every 1.5 s; a new row in view posts `/api/shown` about 1.5 s later; the
first keyboard takes about 5 s.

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
`Bearer rig-bearer`; any `/api/mail/`; a write whose `Origin` is not the app's; a write,
or a read of messages, submissions, home, artifacts or shown, without the viewer
contract header. a held answer ends when the test does.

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
(204), `GET /api/workspace/approvals` (`[]`), `GET /api/push/phone`, `GET
/api/todos?all=true` (none, zone `UTC`), `GET /api/home` (no view), `GET /api/artifacts`
(none), `GET /api/drive/files?folder=root` and `?recent=true` (empty) and `GET
/api/drive/pending` (`[]`), in the shapes of `src/jarvis/home_http.py` and the modules
it reads. `rig/smoke` adds one new reply and a held `PUT /api/messages/*`;
`rig/smoke-sent` is the conversation after that send.

**the phone.** every intent is recorded (`intended(...)`); all but `MainActivity`,
`ShareActivity` and androidx.test's own are stubbed and answered cancelled: the login
activity (it would call the issuer), browsers, settings and the permission prompt, which
so reads as a denial (measured: `RequestPermission` answers false and `Intents` records
`android.content.pm.action.REQUEST_PERMISSIONS`). a stub a test adds after
`start` wins over the rig's. a stub never covers the app; return from one with
`moveToState(CREATED)` then `RESUMED`: an opaque activity stops the one beneath it,
so the return is a stop and a start, not only a pause and resume. notices:
`PhoneNotices.get(context).receive(id, "reply")`, then
`NotificationManager.activeNotifications`; a tap is `contentIntent.send()`. back is
`Espresso.pressBack()`, `pressBackUnconditionally()` when it leaves, or the system
gesture, `input swipe 2 1170 500 1170 250` through `uiAutomation`. the keyboard rises on
`performClick()` of the field, falls on `Espresso.closeSoftKeyboard()`, reads as
`ViewCompat.getRootWindowInsets(decor).isVisible(ime())`. `scenario.recreate()` is
recreation, not process death. firebase is absent: no push arrives. cleartext reaches
`127.0.0.1` only.

**what it cannot say.** a dropped connection (a 503 stands in; Drafts.kt holds both
alike); response headers such as `Retry-After`; an answer that echoes an id the app made
up (a receipt names the fixture's id, which the app does not compare); a request whose
body is cancelled mid-upload (the server dispatches only whole requests); a write the
server would answer 422, such as `/api/shown` with ids outside 1 to 200 canonical uuids
(a fixture answers any body: assert the journal's).
