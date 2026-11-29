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
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.provider.Settings
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import android.view.Choreographer
import androidx.compose.ui.MotionDurationScale
import androidx.compose.ui.test.junit4.v2.createEmptyComposeRule
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.intent.Intents
import androidx.test.espresso.intent.matcher.ComponentNameMatchers.hasClassName
import androidx.test.espresso.intent.matcher.IntentMatchers.hasComponent
import androidx.test.platform.app.InstrumentationRegistry
import com.google.firebase.FirebaseApp
import dev.niels.jarvis.Access
import dev.niels.jarvis.MainActivity
import dev.niels.jarvis.ShareActivity
import java.security.KeyStore
import java.time.Duration
import java.time.Instant
import java.time.ZoneId
import java.time.ZoneOffset
import javax.crypto.Cipher
import javax.crypto.KeyGenerator
import javax.crypto.SecretKey
import okhttp3.HttpUrl.Companion.toHttpUrl
import org.hamcrest.CoreMatchers.anyOf
import org.hamcrest.CoreMatchers.not
import org.hamcrest.CoreMatchers.startsWith
import org.json.JSONObject
import org.junit.rules.TestRule
import org.junit.runner.Description
import org.junit.runners.model.MultipleFailureException
import org.junit.runners.model.Statement

/** the phone's display for one test. the rig puts the defaults back afterwards. */
data class Display(val fontScale: Float = 1f, val dark: Boolean = false, val animatorScale: Float = 1f)

/**
 * the rig for one test (docs/issues/page-and-foot.md §9). [start] serves one scenario on
 * the app's loopback origin, seeds the phone, sets its clock to the scenario's now and
 * launches the real activity; [serve] and [after] change the server under it. when the
 * test ends the rig closes the activity, stops the server and restores the display; a
 * request the rig refused then fails the test.
 */
class Rig : TestRule {
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext

    // the rule's recomposer replaces the window's, and with it the MotionDurationScale that
    // makes compose's animations follow the animator scale. this one reads the setting as
    // the window's does.
    val compose = createEmptyComposeRule(
        object : MotionDurationScale {
            override val scaleFactor get() = Settings.Global.getFloat(app.contentResolver, Settings.Global.ANIMATOR_DURATION_SCALE, 1f)
        },
    )
    private val fixtures = Fixtures(bearer)
    private var activity: ActivityScenario<MainActivity>? = null
    private var recording = false

    // the rule also puts that recomposer on its own clock: left alone, the app's frames,
    // delays and polls move only while a test waits. the rig drives that clock from the
    // display's vsync instead, so the app keeps real time. main thread only.
    private var pumping = false
    private val pump = object : Choreographer.FrameCallback {
        private var epoch = -1L

        override fun doFrame(frameTimeNanos: Long) {
            if (!pumping) return
            val now = frameTimeNanos / 1_000_000
            if (epoch < 0) epoch = now - compose.mainClock.currentTime
            val behind = now - epoch - compose.mainClock.currentTime
            if (behind > 0) compose.mainClock.advanceTimeBy(behind, ignoreFrameDuration = true)
            Choreographer.getInstance().postFrameCallback(this)
        }
    }

    /** every request the app has made so far, in arrival order, with the answer each got. */
    val journal: List<Request> get() = fixtures.journal

    /**
     * serves [scenario] (`unit/name`, from `content/unit/scenarios/name/`) and launches
     * [MainActivity]: as the launcher does, or with [link], a path on the jarvis origin
     * such as `/m/<id>`. [session] false leaves the phone signed out. [notifications]
     * false leaves android's notification permission ungranted. once per test.
     */
    fun start(
        scenario: String,
        link: String? = null,
        session: Boolean = true,
        notifications: Boolean = true,
        display: Display = Display(),
    ): ActivityScenario<MainActivity> {
        check(activity == null) { "one start per test" }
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

        Intents.init()
        recording = true
        // the login activity would call the real issuer; browsers, settings and the
        // permission prompt leave the app. each is recorded and answered as cancelled.
        Intents.intending(
            not(
                anyOf(
                    hasComponent(MainActivity::class.java.name),
                    hasComponent(ShareActivity::class.java.name),
                    hasComponent(hasClassName(startsWith("androidx.test."))),
                ),
            ),
        ).respondWith(Instrumentation.ActivityResult(Activity.RESULT_CANCELED, null))

        instrumentation.runOnMainSync {
            compose.mainClock.autoAdvance = false
            pumping = true
            Choreographer.getInstance().postFrameCallback(pump)
        }
        val intent = if (link == null) {
            Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER)
        } else {
            require(link.startsWith("/")) { "a link is a path on the jarvis origin, not $link" }
            Intent(Intent.ACTION_VIEW, Uri.parse(origin + link))
        }
        // fixture instants, such as an approval's expiry, are read against the device clock:
        // it is the scenario's now at launch. automatic time would move it.
        shell("settings put global auto_time 0")
        val set = shell("cmd alarm set-time ${fixtures.now.toEpochMilli()}")
        check(Duration.between(fixtures.now, Instant.now()).abs() <= Duration.ofSeconds(2)) {
            "the device clock reads ${Instant.now()}, not the scenario's ${fixtures.now}: $set"
        }
        val launched = ActivityScenario.launch<MainActivity>(intent.setClassName(app, MainActivity::class.java.name))
        activity = launched
        // a window session takes the animator scale; wait until this process holds it.
        await("animator scale ${display.animatorScale}") { ValueAnimator.getDurationScale() == display.animatorScale }
        return launched
    }

    /** from now on [scenario] answers over the base, each of its routes from its first answer. */
    fun serve(scenario: String) {
        check(activity != null) { "start first" }
        fixtures.serve(scenario)
    }

    /**
     * the next request matching [on] (written as a route's `on`) that a fixture answers
     * then serves [scenario], once that answer is sent: a held answer is the
     * server taking its time, and its write commits as it answers. before [start] too, for a
     * write the launch itself makes. each call turns the server once, in the order made.
     */
    fun after(on: String, scenario: String) = fixtures.after(on, scenario)

    override fun apply(base: Statement, description: Description): Statement = compose.apply(
        object : Statement() {
            override fun evaluate() {
                val failures = mutableListOf<Throwable>()
                try {
                    base.evaluate()
                } catch (failure: Throwable) {
                    failures += failure
                }
                val steps = listOf(
                    { instrumentation.runOnMainSync { pumping = false } },
                    { activity?.close() },
                    { if (recording) Intents.release() },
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
        },
        description,
    )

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
        await("font scale ${display.fontScale}, dark ${display.dark}") {
            val configuration = app.resources.configuration
            configuration.fontScale == display.fontScale &&
                (configuration.uiMode and Configuration.UI_MODE_NIGHT_MASK == Configuration.UI_MODE_NIGHT_YES) == display.dark
        }
    }

    // runs as the shell user and returns what it printed.
    private fun shell(command: String): String =
        ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command)).use { it.readBytes().decodeToString() }

    private fun await(what: String, fact: () -> Boolean) {
        val deadline = SystemClock.elapsedRealtime() + 10_000
        while (!fact()) {
            check(SystemClock.elapsedRealtime() < deadline) { "the device did not take $what" }
            SystemClock.sleep(50)
        }
    }

    companion object {
        /** the bearer of the seeded session. */
        const val bearer = "rig-bearer"
    }
}
