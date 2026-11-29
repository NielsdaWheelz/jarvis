# the rig

fixtures on an emulator for docs/issues/page-and-foot.md §10. deleted after the cut.

**script.** `android/rig up N` boots and prepares instance N (0 to 5); `test N
[Class[#method]]` resets its clock, builds both apks with `-Pjarvis.rigPort=47100` (one
build at a time), installs them there only and runs them through the orchestrator,
clearing app data before each test; `down N` stops it; `shots`, `gates` are not written.
instance N is the read-only avd `jarvis-rig` at `emulator-<5570+2N>`: 1080 × 2340 at
450 dpi (384 dp), gesture navigation, utc, clock `2026-11-28T14:30:00Z`, automatic
time off. a short name means `dev.niels.jarvis.rig.Name`; logcat lands in
`app/build/rig/instance-N/`. an instance serves one agent at a time: `up` and `test`
reset its clock and display. install nothing else on it: a debug apk built without the
property names the real host, and play services fetches it to verify app links.

**a test** lives in `dev.niels.jarvis.rig` (a test's top-level class in
`dev.niels.jarvis` replaces the app's class of that name). `SmokeTest` is this, plus
the tap on today's chat button that the cut removes:

```kotlin
class ReplyTest {
    @get:Rule val rig = Rig()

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
returns the `ActivityScenario`; one per test. `session = false` is signed out;
`notifications = false` leaves android's permission ungranted;
`Display(fontScale, dark, animatorScale)` is set before launch and restored after.

**time is real.** the compose rule recomposes every window on its own clock; the rig
turns `autoAdvance` off and drives it from vsync. never advance `mainClock` and never
read idle as done: `waitUntil` a fact. measured: `start` returns in about 1.8 s with
the first frame drawn; presence polls every 3 s, consent every 1.5 s; a new row in
view posts `/api/shown` about 1.5 s later; the first keyboard takes about 5 s.

**the journal.** `rig.journal`: a snapshot list of `Request(method, path, headers,
body, atMillis)` in arrival order. `path` keeps its query, encoded as sent; `headers`
is `okhttp3.Headers`; `body` an okio `ByteString` (`.utf8()`); `atMillis` is
`elapsedRealtime()` once the whole request had arrived.

**scenarios** follow §8 strictly: an unknown key, a missing file or a `now` unlike the
base's makes `start` throw. `on` is `METHOD /path?query` as sent; `*` is one path
segment, for ids the app makes up (`PUT /api/messages/*`); an exact route wins and
overlapping wildcards are refused. an answer has `status` and optionally `body` (a file
beside `scenario.json`; `../../../rig/scenarios/base/todos.json` reaches the base),
`etag` (bare; served quoted; a matching `If-None-Match` gets 304) and `holdMillis`; the
body's extension gives its type. never 401, 403 or 3xx: the app answers those by
refreshing its bearer at the real issuer. the test's routes answer first, then the
base's; any other request gets 500 and fails the test, by name, when it ends.

**the base** is signed in (bearer `rig-bearer`, expiring 2100), notifications granted,
and this phone enrolled: the rig seeds installation
`28cbd3b6-4bc0-47d5-a66f-d7a55c5b7cdb` and address `rig-firebase-installation`, and
`phone.json` is their slot. it answers `GET /api/presence` (idle, etag `idle`), `GET
/api/messages` (empty), `POST /api/shown` and `/api/shown/clear` (204), `GET
/api/workspace/approvals` (`[]`), `GET /api/push/phone`, `GET /api/todos?all=true`
(none, zone `UTC`), `GET /api/home` (no view), `GET /api/artifacts` (none), `GET
/api/drive/files?folder=root` and `?recent=true` (empty) and `GET /api/drive/pending`
(`[]`), in the shapes of `src/jarvis/home_http.py` and the modules it reads.

**the phone.** every intent is recorded (`intended(...)`); all but `MainActivity`,
`ShareActivity` and androidx.test's own are stubbed and answered cancelled: the login
activity (it would call the issuer), browsers, settings and the permission prompt,
which so reads as a denial. a stub never covers the app; return from one with
`moveToState(STARTED)` then `RESUMED`, a real pause and resume. notices:
`PhoneNotices.get(context).receive(id, "reply")`, then
`NotificationManager.activeNotifications`; a tap is `contentIntent.send()`. back is
`Espresso.pressBack()`, or `pressBackUnconditionally()` when it leaves. the keyboard
rises on `performClick()` of the field, falls on `Espresso.closeSoftKeyboard()`, reads
as `ViewCompat.getRootWindowInsets(decor).isVisible(ime())`. `scenario.recreate()` is
recreation, not process death. firebase is absent: no push arrives and
`FirebaseInstallations.getInstance()` throws `IllegalStateException`.
