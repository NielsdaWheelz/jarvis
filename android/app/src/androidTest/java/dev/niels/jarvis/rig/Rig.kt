package dev.niels.jarvis.rig

import android.Manifest
import android.animation.ValueAnimator
import android.app.Activity
import android.app.Instrumentation
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.content.res.Configuration
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.WindowInsetsAnimation
import android.view.inspector.WindowInspector
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.layout.boundsInParent
import androidx.compose.ui.layout.findRootCoordinates
import androidx.compose.ui.layout.positionInRoot
import androidx.compose.ui.platform.AndroidUiDispatcher
import androidx.compose.ui.platform.ViewRootForTest
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getAllSemanticsNodes
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.text.AnnotatedString
import androidx.core.content.FileProvider
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.core.view.children
import androidx.lifecycle.Lifecycle
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.intent.IntentCallback
import androidx.test.runner.intent.IntentMonitorRegistry
import androidx.test.runner.intent.IntentStubberRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleCallback
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import com.google.firebase.FirebaseApp
import dev.niels.jarvis.Access
import dev.niels.jarvis.CoverActivity
import dev.niels.jarvis.FloatingCoverActivity
import dev.niels.jarvis.MainActivity
import dev.niels.jarvis.ShareActivity
import dev.niels.jarvis.SpecimenActivity
import java.security.KeyStore
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.ZoneOffset
import java.util.concurrent.ExecutionException
import java.util.concurrent.FutureTask
import java.util.concurrent.TimeUnit
import java.util.concurrent.TimeoutException
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import kotlin.math.abs
import kotlin.math.sign
import kotlinx.coroutines.runBlocking
import kotlinx.coroutines.withTimeout
import okhttp3.HttpUrl.Companion.toHttpUrl
import org.json.JSONObject
import org.junit.rules.TestRule
import org.junit.runner.Description
import org.junit.runners.model.MultipleFailureException
import org.junit.runners.model.Statement

/** the phone's display for one test. the rig puts the defaults back afterwards. */
data class Display(val fontScale: Float = 1f, val dark: Boolean = false, val animatorScale: Float = 1f)

/** the point [x] of the way across this and [y] of the way down it. */
fun Rect.at(x: Float, y: Float) = Offset(left + width * x, top + height * y)

/** whole layout bounds, including a lazy item's current placement transform. in a [Rig.look]. */
val SemanticsNode.unclippedInRoot: Rect
    get() = layoutInfo.coordinates.let { it.findRootCoordinates().localBoundingBoxOf(it, clipBounds = false) }

/** placed, as every node around it is, with some of it inside its window. in a [Rig.look]. */
fun SemanticsNode.isDisplayed() = generateSequence(layoutInfo) { it.parentInfo }.all { it.isPlaced } && !boundsInRoot.isEmpty

/**
 * the rig for one test (docs/issues/page-and-foot.md §9). [start] serves one scenario on the app's loopback origin,
 * seeds the phone, sets its clock to the scenario's now and launches the real activity; [serve] and [after] change the
 * server under it. the app then runs as it is installed: its own recomposer, the display's frames, the device's clock.
 *
 * nothing here waits for the app's main looper to go quiet, since a page that keeps drawing never lets it. the tree is
 * read in a [look], a step taken on the app's main thread between its frames; a finger and the keys go through
 * android's input system; a wait is a fact looked at until its deadline.
 *
 * when the test ends the rig finishes the app's activities, stops the server and restores the display; a request the
 * rig refused then fails the test.
 */
class Rig : TestRule {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private val main = Handler(Looper.getMainLooper())
    private val fixtures = Fixtures(bearer)
    private var started = false

    // guarded by itself: android reports an intent on the app's main thread. the rig's own covers are not the app's.
    private val sent = mutableListOf<Intent>()
    private val record = IntentCallback { intent -> if (intent.component?.className !in covers) synchronized(sent) { sent += intent } }

    // the finger that is down: when it went down and when it last moved, on the uptime clock, and where it is.
    private class Finger(val down: Long, var moved: Long, var at: Offset)

    private var finger: Finger? = null

    /** every request the app has made so far, in arrival order, with the answer each got. */
    val journal: List<Request> get() = fixtures.journal

    /**
     * every intent sent from the app's process so far, in order, the launch among them. all but those for
     * [MainActivity], [ShareActivity] and the rig's own [SpecimenActivity] were answered as cancelled and started nothing.
     */
    val intents: List<Intent> get() = synchronized(sent) { sent.toList() }

    /**
     * serves [scenario] (`unit/name`, from `content/unit/scenarios/name/`) and launches [MainActivity]: as the launcher
     * does, or with [link], a path on the jarvis origin such as `/m/<id>`. [session] false leaves the phone signed out.
     * [notifications] false leaves android's notification permission ungranted. returns with the activity in front.
     * once per test.
     */
    fun start(
        scenario: String,
        link: String? = null,
        session: Boolean = true,
        notifications: Boolean = true,
        display: Display = Display(),
    ) {
        check(!started) { "one start per test" }
        // Routes.origin is a constant, inlined into this test apk when it was compiled.
        // the installed app's own origin is what it will call, so read that one.
        val origin = Class.forName("dev.niels.jarvis.BuildConfig").getField("JARVIS_ORIGIN").get(null) as String
        check(origin.toHttpUrl().let { it.scheme == "http" && it.host == "127.0.0.1" }) {
            "the installed app calls $origin; run it with android/rig test"
        }
        check(FirebaseApp.getApps(app).isEmpty()) { "the installed app configures firebase; android/rig builds it without" }
        check(app.noBackupFilesDir.list().isNullOrEmpty()) { "app data survived an earlier test; run it with android/rig test" }
        check(ZoneId.systemDefault().normalized() == ZoneOffset.UTC) { "the device runs in ${ZoneId.systemDefault()}, not utc; run android/rig up" }
        fixtures.serve(scenario)
        fixtures.start(origin)

        if (session) seedSession()
        // base/phone.json names this installation and the hash of this address.
        check(
            app.getSharedPreferences("phone-alerts", Context.MODE_PRIVATE).edit()
                .putString("installation", "28cbd3b6-4bc0-47d5-a66f-d7a55c5b7cdb")
                .putString("registered", "rig-firebase-installation").commit(),
        )
        if (notifications) instrumentation.uiAutomation.grantRuntimePermission(app.packageName, Manifest.permission.POST_NOTIFICATIONS)
        check((app.checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) == notifications) {
            "android's notification permission is not ${if (notifications) "granted" else "ungranted"}; run it with android/rig test"
        }
        show(display)

        val intent = if (link == null) {
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        } else {
            require(link.startsWith("/")) { "a link is a path on the jarvis origin, not $link" }
            Intent(Intent.ACTION_VIEW, Uri.parse(origin + link))
        }
        // fixture instants, such as a quota reset, are read against the device clock:
        // it is the scenario's now at launch. automatic time would move it.
        shell("settings put global auto_time 0")
        val set = shell("cmd alarm set-time ${fixtures.now.toEpochMilli()}")
        check(Duration.between(fixtures.now, Instant.now()).abs() <= Duration.ofSeconds(2)) {
            "the device clock reads ${Instant.now()}, not the scenario's ${fixtures.now}: $set"
        }
        launch(intent.setClassName(app, MainActivity::class.java.name), display)
    }

    /** launches [SpecimenActivity], an empty window of the rig's own, with no server behind it. instead of [start]. */
    fun blank(display: Display = Display()) {
        show(display)
        launch(Intent(app, SpecimenActivity::class.java), display)
    }

    // in a task of its own, as the launcher or a link gives the app. in front is a fact, waited for like any other.
    private fun launch(intent: Intent, display: Display) {
        check(!started) { "one start per test" }
        started = true
        app.startActivity(intent.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TASK))
        waitUntil("the app in front", 30_000) { state == Lifecycle.State.RESUMED }
        // a window session takes the animator scale; wait until this process holds it.
        waitUntil("animator scale ${display.animatorScale}") { ValueAnimator.getDurationScale() == display.animatorScale }
    }

    /** from now on [scenario] answers over the base, each of its routes from its first answer. */
    fun serve(scenario: String) {
        check(started) { "start first" }
        fixtures.serve(scenario)
    }

    /**
     * the next request matching [on] (written as a route's `on`) that a fixture answers
     * then serves [scenario], once that answer is sent: a held answer is the
     * server taking its time, and its write commits as it answers. before [start] too, for a
     * write the launch itself makes. each call turns the server once, in the order made.
     */
    fun after(on: String, scenario: String) = fixtures.after(on, scenario)

    // looking.

    /**
     * [read] on the app's main thread, between its frames, with nothing waited for. the tree is read nowhere else.
     * what [read] throws is thrown here, so an assertion never kills the app's thread. a look inside a look runs in
     * place.
     */
    fun <T> look(read: () -> T): T {
        if (Looper.myLooper() == Looper.getMainLooper()) return read()
        val task = FutureTask(read)
        main.post(task)
        try {
            return task.get(30, TimeUnit.SECONDS)
        } catch (failure: ExecutionException) {
            throw failure.cause ?: failure
        } catch (_: TimeoutException) {
            // a main thread that takes no step is the app's fault, and unbounded it would end the run with no verdict.
            throw AssertionError(
                "the app's main thread took no look in 30 s; it is in\n" +
                    Looper.getMainLooper().thread.stackTrace.joinToString("\n") { "    at $it" },
            )
        }
    }

    /**
     * the nodes [matcher] matches among all the app shows: every compose root in every window of this process whose
     * activity is in front, as a screen reader takes them, or unmerged. in a [look].
     */
    fun nodes(matcher: SemanticsMatcher = SemanticsMatcher("any node") { true }, merged: Boolean = true): List<SemanticsNode> {
        check(Looper.myLooper() == Looper.getMainLooper()) { "the tree is read in a look" }
        return WindowInspector.getGlobalWindowViews().flatMap(::roots).filter { it.isLifecycleInResumedState }
            .flatMap { it.semanticsOwner.getAllSemanticsNodes(mergingEnabled = merged) }.filter(matcher::matches)
    }

    private fun roots(view: View): List<ViewRootForTest> =
        listOfNotNull(view as? ViewRootForTest) + (view as? ViewGroup)?.children.orEmpty().flatMap(::roots)

    /** the app's activity in front. in a [look]. */
    val activity: Activity
        get() = checkNotNull(inStage(Stage.RESUMED).singleOrNull()) { "no one activity of the app is in front" }

    // the app's activities in [stage], the rig's covers aside. main thread.
    private fun inStage(stage: Stage) = ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(stage).filter { it !is CoverActivity }

    /** where the app stands with android: RESUMED in front, STARTED under a floating cover, CREATED stopped, DESTROYED gone. */
    val state: Lifecycle.State
        get() = look {
            val stages = Stage.values().filter { inStage(it).isNotEmpty() }
            when {
                Stage.RESUMED in stages -> Lifecycle.State.RESUMED
                Stage.STARTED in stages || Stage.PAUSED in stages -> Lifecycle.State.STARTED
                stages.any { it != Stage.DESTROYED } -> Lifecycle.State.CREATED
                else -> Lifecycle.State.DESTROYED
            }
        }

    /** where [node] lies on the screen in px, whole, however much of it shows. in a [look]. */
    fun onScreen(node: SemanticsNode) =
        node.unclippedInRoot.translate(node.layoutInfo.coordinates.findRootCoordinates().localToScreen(Offset.Zero))

    /** what shows of [node], on the screen in px: empty when nothing does. in a [look]. */
    fun shownOnScreen(node: SemanticsNode) = node.boundsInWindow.translate(node.positionOnScreen - node.positionInWindow)

    /** where the app's one compose root lies on the screen in px. */
    fun root(): Rect = look { onScreen(nodes(isRoot()).single()) }

    // waiting.

    /** looks at [fact] every 10 ms, each look whole on the app's main thread, until it holds: false if it has not in [millis]. */
    fun within(millis: Long, fact: () -> Boolean): Boolean {
        check(Looper.myLooper() != Looper.getMainLooper()) { "a wait inside a look" }
        val deadline = SystemClock.elapsedRealtime() + millis
        while (!look(fact)) {
            if (SystemClock.elapsedRealtime() >= deadline) return false
            SystemClock.sleep(10)
        }
        return true
    }

    /** waits until [fact] holds, as [within], and fails naming [what] if it has not in [millis]. */
    fun waitUntil(what: String, millis: Long = 10_000, fact: () -> Boolean) {
        if (!within(millis, fact)) throw AssertionError("still not so after $millis ms: $what")
    }

    // pressing: one finger and the keys, through android's input system, so each lands on whatever is drawn there.

    /**
     * a tap on the middle of what shows of the one node [matcher] matches, once there is exactly one and what shows of
     * it has lain in one place for 200 ms: a finger aimed at a thing still moving, as the foot does while the keyboard
     * falls, lands where the thing was.
     */
    fun tap(matcher: SemanticsMatcher, merged: Boolean = true): Long {
        var place: Rect? = null
        var since = 0L
        waitUntil("one node ${matcher.description}, on screen and at rest to tap") {
            val now = nodes(matcher, merged).singleOrNull()?.let(::shownOnScreen)?.takeUnless { it.isEmpty }
            if (now != place) {
                place = now
                since = SystemClock.elapsedRealtime()
            }
            now != null && SystemClock.elapsedRealtime() - since >= 200
        }
        return tap(checkNotNull(place).center)
    }

    /** taps [at] in screen px and returns when the finger lifted on the elapsed clock. */
    fun tap(at: Offset): Long {
        down(at)
        SystemClock.sleep(50)
        val lifted = SystemClock.elapsedRealtime()
        up()
        return lifted
    }

    /** puts the finger down at [at], a point on the screen in px. it stays down until [up]. */
    fun down(at: Offset) {
        check(finger == null) { "the finger is down already" }
        val now = SystemClock.uptimeMillis()
        check(touch(now, MotionEvent.ACTION_DOWN, at)) { "the input system refused a finger at $at" }
        finger = Finger(now, now, at)
    }

    /** moves the finger by [delta] px, [afterMillis] of real time after it last went down or moved. */
    fun moveBy(delta: Offset, afterMillis: Long = 16) {
        val finger = checkNotNull(finger) { "no finger is down" }
        SystemClock.sleep((finger.moved + afterMillis - SystemClock.uptimeMillis()).coerceAtLeast(0))
        finger.moved = SystemClock.uptimeMillis()
        finger.at += delta
        check(touch(finger.down, MotionEvent.ACTION_MOVE, finger.at)) { "the input system refused a move to ${finger.at}" }
    }

    /** lifts the finger where it is. */
    fun up() {
        val lifted = checkNotNull(finger) { "no finger is down" }
        finger = null
        check(touch(lifted.down, MotionEvent.ACTION_UP, lifted.at)) { "the input system refused the finger's lift at ${lifted.at}" }
    }

    /**
     * the finger down at [from], along the line to [to] in [millis] ms of real time, and up. each move puts the finger
     * where it is due at that moment, so the swipe keeps its time however long android takes over a move (about 30 ms).
     */
    fun swipe(from: Offset, to: Offset, millis: Long) {
        down(from)
        val finger = checkNotNull(finger)
        while (true) {
            val elapsed = maxOf(SystemClock.uptimeMillis(), finger.moved + 16) - finger.down
            if (elapsed >= millis) break
            moveBy(from + (to - from) * (elapsed.toFloat() / millis) - finger.at)
        }
        moveBy(to - finger.at, (finger.down + millis - finger.moved).coerceAtLeast(0))
        up()
    }

    // a move is not waited for, as a screen does not wait for the app; down and up return once the app has taken them.
    // false when the input system refused it.
    private fun touch(down: Long, action: Int, at: Offset): Boolean {
        val event = MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, at.x, at.y, 0).apply { source = InputDevice.SOURCE_TOUCHSCREEN }
        val taken = instrumentation.uiAutomation.injectInputEvent(event, action != MotionEvent.ACTION_MOVE)
        event.recycle()
        return taken
    }

    /** android's back, as the key: to the keyboard if it is up, else to the window in front. */
    fun back() {
        val down = SystemClock.uptimeMillis()
        for (action in listOf(KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP)) {
            val event = KeyEvent(down, SystemClock.uptimeMillis(), action, KeyEvent.KEYCODE_BACK, 0).apply { source = InputDevice.SOURCE_KEYBOARD }
            check(instrumentation.uiAutomation.injectInputEvent(event, true)) { "the input system refused back" }
        }
    }

    /** [words] into the one field [matcher] matches, as the keyboard inserts them at the cursor. the field takes focus first. */
    fun type(matcher: SemanticsMatcher, words: String, merged: Boolean = true) {
        look {
            val field = nodes(matcher, merged).single().config
            if (field.getOrNull(SemanticsProperties.Focused) != true) checkNotNull(field[SemanticsActions.RequestFocus].action)()
            checkNotNull(field[SemanticsActions.InsertTextAtCursor].action)(AnnotatedString(words))
        }
    }

    fun keyboardUp(): Boolean = look {
        val decor = activity.window.decorView as ViewGroup
        decor.children.filterIsInstance<KeyboardFrame>().single().visible
    }

    /** closes the keyboard and returns once it is down. */
    fun keyboardDown() {
        look { activity.window.let { WindowCompat.getInsetsController(it, it.decorView).hide(WindowInsetsCompat.Type.ime()) } }
        waitUntil("the keyboard down", 15_000) { !keyboardUp() }
    }

    /**
     * brings the one node [matcher] matches whole into view by its nearest scrolling ancestor's own scroll action, not
     * by a finger. wait for each scroll to finish before measuring again.
     */
    fun scrollTo(matcher: SemanticsMatcher, merged: Boolean = true) = runBlocking(AndroidUiDispatcher.Main) {
        withTimeout(10_000) {
            while (true) {
                val node = nodes(matcher, merged).singleOrNull() ?: throw AssertionError("not one node ${matcher.description} to scroll to")
                val scrolling = generateSequence(node.parent) { it.parent }.first { SemanticsActions.ScrollByOffset in it.config }
                val view = scrolling.layoutInfo.coordinates.let { it.boundsInParent().translate(it.parentLayoutCoordinates?.positionInRoot() ?: Offset.Zero) }
                val across = scrolling.config.getOrNull(SemanticsProperties.HorizontalScrollAxisRange)
                val along = scrolling.config.getOrNull(SemanticsProperties.VerticalScrollAxisRange)
                val at = node.unclippedInRoot
                // the least scroll that lines an edge up, none when the node already spans the view, turned for a reversed axis.
                fun least(a: Float, b: Float, reversed: Boolean?) = when {
                    reversed == null || sign(a) != sign(b) -> 0f
                    else -> (if (abs(a) < abs(b)) a else b) * if (reversed) -1 else 1
                }
                val x = least(at.left - view.left, at.right - view.right, across?.reverseScrolling)
                val y = least(at.top - view.top, at.bottom - view.bottom, along?.reverseScrolling)
                if (abs(x) < 1 && abs(y) < 1) break
                val consumed = scrolling.config[SemanticsActions.ScrollByOffset](Offset(x, y))
                check(consumed != Offset.Zero) { "${matcher.description} is clipped and its parent cannot scroll it into view" }
                withFrameNanos { }
            }
        }
    }

    /** place even an uncomposed row by the displayed lazy list's own key mapping. */
    fun scrollToKey(key: String) {
        val list = SemanticsMatcher("the displayed list containing $key") { node ->
            node.isDisplayed() && (node.config.getOrNull(SemanticsProperties.IndexForKey)?.invoke(key) ?: -1) >= 0
        }
        waitUntil("the list containing $key") { nodes(list, merged = false).size == 1 }
        look {
            val config = nodes(list, merged = false).single().config
            check(config[SemanticsActions.ScrollToIndex].action!!.invoke(config[SemanticsProperties.IndexForKey](key)))
        }
    }

    // the activity's life.

    fun share(vararg files: String) {
        val folder = app.cacheDir.resolve("verified").apply { mkdirs() }
        val streams = ArrayList(files.map { file ->
            val copy = folder.resolve(file)
            instrumentation.context.assets.open("conversation/files/$file").use { from -> copy.outputStream().use { from.copyTo(it) } }
            FileProvider.getUriForFile(app, "dev.niels.jarvis.files", copy)
        })
        app.startActivity(
            Intent(Intent.ACTION_SEND_MULTIPLE).setClassName(app, "dev.niels.jarvis.ShareActivity").setType("*/*")
                .putParcelableArrayListExtra(Intent.EXTRA_STREAM, streams)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION),
        )
    }

    /** recreates the activity in front, as a configuration change does, and returns with the new one in front. */
    fun recreate() {
        val before = look { activity.also(Activity::recreate) }
        waitUntil("the recreated activity in front") { state == Lifecycle.State.RESUMED && activity !== before }
    }

    /** covers the app with an opaque activity, as its own login would: the app stops. [resume] returns to it. */
    fun stop() = cover(CoverActivity::class.java, Lifecycle.State.CREATED)

    /** covers the app with an activity it shows through, as android's permission prompt is: the app pauses. [resume] returns to it. */
    fun pause() = cover(FloatingCoverActivity::class.java, Lifecycle.State.STARTED)

    /** takes the cover away and returns with the app in front. */
    fun resume() {
        look { covering().forEach(Activity::finish) }
        waitUntil("the app in front again") { state == Lifecycle.State.RESUMED }
    }

    // returns once the cover is up: only then can [resume] take it away.
    private fun cover(cover: Class<out CoverActivity>, under: Lifecycle.State) {
        app.startActivity(Intent(app, cover).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
        waitUntil("the app $under under its cover") { covering().isNotEmpty() && state == under }
    }

    private fun covering() = ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).filterIsInstance<CoverActivity>()

    override fun apply(base: Statement, description: Description): Statement = object : Statement() {
        override fun evaluate() {
            // the login activity would call the real issuer; browsers, settings and the permission prompt leave the
            // app. each is recorded and answered as cancelled.
            val keyboard = ActivityLifecycleCallback { screen, stage ->
                if (stage == Stage.CREATED && screen !is CoverActivity) {
                    val decor = screen.window.decorView as ViewGroup
                    decor.addView(KeyboardFrame(screen), 0, ViewGroup.LayoutParams(0, 0))
                }
            }
            ActivityLifecycleMonitorRegistry.getInstance().addLifecycleCallback(keyboard)
            IntentMonitorRegistry.getInstance().addIntentCallback(record)
            IntentStubberRegistry.load { intent ->
                if (intent.component?.className in stay + covers) null else Instrumentation.ActivityResult(Activity.RESULT_CANCELED, null)
            }
            val failures = mutableListOf<Throwable>()
            try {
                base.evaluate()
            } catch (failure: Throwable) {
                failures += failure
            }
            val steps = listOf(
                // a finger a test left down. the window under it may be gone, and then android has let go of it already.
                { finger?.let { touch(it.down, MotionEvent.ACTION_UP, it.at) } },
                {
                    look {
                        Stage.values().filter { it != Stage.DESTROYED }
                            .flatMap(ActivityLifecycleMonitorRegistry.getInstance()::getActivitiesInStage).forEach(Activity::finish)
                    }
                },
                {
                    ActivityLifecycleMonitorRegistry.getInstance().removeLifecycleCallback(keyboard)
                    IntentMonitorRegistry.getInstance().removeIntentCallback(record)
                    IntentStubberRegistry.reset()
                },
                { fixtures.close() },
                { show(Display()) },
            )
            for (step in steps) {
                try {
                    step()
                } catch (failure: Throwable) {
                    failures += failure
                }
            }
            fixtures.refused.takeIf { it.isNotEmpty() }?.let {
                failures += AssertionError("the rig refused ${it.distinct().joinToString("; ")}")
            }
            MultipleFailureException.assertEmpty(failures)
        }
    }

    // Access.writeSession's format. its trust check pins the issuer, so the rig reads
    // the issuer from Access instead of copying it.
    private fun seedSession() {
        val issuer = Access::class.java.getDeclaredField("issuer").apply { isAccessible = true }.get(null) as String
        val data = JSONObject()
            .put("token", bearer)
            .put("expires_at", Instant.parse("2100-01-01T00:00:00Z").toEpochMilli())
            .put("refresh", "rig-refresh")
            .put("authorization_endpoint", "$issuer/authorize")
            .put("token_endpoint", "$issuer/token")
        val store = KeyStore.getInstance("AndroidKeyStore").apply { load(null) }
        val key = store.getKey("jarvis-access", null) as SecretKey? ?: KeyGenerator
            .getInstance(KeyProperties.KEY_ALGORITHM_AES, "AndroidKeyStore")
            .apply {
                init(
                    KeyGenParameterSpec.Builder("jarvis-access", KeyProperties.PURPOSE_ENCRYPT or KeyProperties.PURPOSE_DECRYPT)
                        .setBlockModes(KeyProperties.BLOCK_MODE_GCM)
                        .setEncryptionPaddings(KeyProperties.ENCRYPTION_PADDING_NONE)
                        .setKeySize(256)
                        .build(),
                )
            }
            .generateKey()
        val cipher = Cipher.getInstance("AES/GCM/NoPadding").apply { init(Cipher.ENCRYPT_MODE, key) }
        val file = AtomicFile(app.noBackupFilesDir.resolve("access"))
        val output = file.startWrite()
        output.write(cipher.iv + cipher.doFinal(data.toString().toByteArray(Charsets.UTF_8)))
        file.finishWrite(output)
    }

    private fun show(display: Display) {
        shell("settings put system font_scale ${display.fontScale}")
        shell("cmd uimode night ${if (display.dark) "yes" else "no"}")
        shell("settings put global animator_duration_scale ${display.animatorScale}")
        waitUntil("the device to take font scale ${display.fontScale}, dark ${display.dark}") {
            val configuration = app.resources.configuration
            configuration.fontScale == display.fontScale &&
                (configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES) == display.dark
        }
    }

    // runs as the shell user and returns what it printed.
    private fun shell(command: String): String =
        ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command)).use { it.readBytes().decodeToString() }

    companion object {
        /** the bearer of the seeded session. */
        const val bearer = "rig-bearer"

        private val stay = setOf(MainActivity::class.java.name, ShareActivity::class.java.name, SpecimenActivity::class.java.name)
        private val covers = setOf(CoverActivity::class.java.name, FloatingCoverActivity::class.java.name)
    }
}

// During a transition rootWindowInsets already reports the destination. A zero-size sibling of the app's
// content receives the displayed frame without replacing its callbacks or consuming its insets.
private class KeyboardFrame(context: Context) : View(context) {
    private val ime = WindowInsets.Type.ime()
    private var transition: WindowInsetsAnimation? = null
    private var frameVisible = false
    val visible get() = if (transition == null) rootWindowInsets?.isVisible(ime) == true else frameVisible

    init {
        importantForAccessibility = IMPORTANT_FOR_ACCESSIBILITY_NO
        setWindowInsetsAnimationCallback(object : WindowInsetsAnimation.Callback(DISPATCH_MODE_STOP) {
            override fun onPrepare(animation: WindowInsetsAnimation) {
                if (animation.typeMask and ime != 0) {
                    frameVisible = visible
                    transition = animation
                }
            }

            override fun onProgress(insets: WindowInsets, running: MutableList<WindowInsetsAnimation>): WindowInsets {
                if (transition != null) frameVisible = insets.isVisible(ime)
                return insets
            }

            override fun onEnd(animation: WindowInsetsAnimation) {
                if (transition === animation) transition = null
            }
        })
    }
}
