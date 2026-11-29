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
import android.security.keystore.KeyGenParameterSpec
import android.security.keystore.KeyProperties
import android.util.AtomicFile
import android.view.Choreographer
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

/** The phone's display for one test. The rig puts the defaults back afterwards. */
data class Display(val fontScale: Float = 1f, val dark: Boolean = false, val animatorScale: Float = 1f)

/**
 * The rig for one test (docs/issues/page-and-foot.md §9). [start] serves one scenario
 * on the app's loopback origin, seeds the phone and launches the real activity.
 * When the test ends the rig closes the activity, stops the server and restores the
 * display; a request that no fixture answered then fails the test.
 */
class Rig : TestRule {
    val compose = createEmptyComposeRule()
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val app = instrumentation.targetContext
    private var fixtures: Fixtures? = null
    private var activity: ActivityScenario<MainActivity>? = null
    private var recording = false

    // the rule recomposes every window, the app's too, on its own clock: left alone,
    // the app's frames, delays and polls move only while a test waits. the rig drives
    // that clock from the display's vsync instead, so the app keeps real time. main thread only.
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

    /** Every request the app has made so far, in arrival order. */
    val journal: List<Request> get() = checkNotNull(fixtures) { "start a scenario first" }.journal

    /**
     * Serves [scenario] (`unit/name`, from `content/unit/scenarios/name/`) and launches
     * [MainActivity]: as the launcher does, or with [link], a path on the jarvis origin
     * such as `/m/<id>`. [session] false leaves the phone signed out. [notifications]
     * false leaves android's notification permission ungranted.
     */
    fun start(
        scenario: String,
        link: String? = null,
        session: Boolean = true,
        notifications: Boolean = true,
        display: Display = Display(),
    ): ActivityScenario<MainActivity> {
        check(fixtures == null) { "one scenario per test" }
        // Routes.origin is a constant, inlined into this test apk when it was compiled.
        // the installed app's own origin is what it will call, so read that one.
        val address = Class.forName("dev.niels.jarvis.BuildConfig").getField("JARVIS_ORIGIN").get(null) as String
        val origin = address.toHttpUrl()
        check(origin.scheme == "http" && origin.host == "127.0.0.1") { "the installed app calls $address; run it with android/rig test" }
        check(FirebaseApp.getApps(app).isEmpty()) { "the installed app configures firebase; android/rig builds it without" }
        check(app.noBackupFilesDir.list().isNullOrEmpty()) { "app data survived an earlier test; run it with android/rig test" }
        val served = Fixtures(scenario)
        fixtures = served
        val skew = Duration.between(served.now, Instant.now()).abs()
        check(skew <= Duration.ofMinutes(30)) {
            "the device clock reads ${Instant.now()}, ${skew.toMinutes()} minutes from the scenario's ${served.now}; run android/rig up"
        }
        check(ZoneId.systemDefault().normalized() == ZoneOffset.UTC) { "the device runs in ${ZoneId.systemDefault()}, not utc; run android/rig up" }
        served.start(origin.port)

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
            Intent(Intent.ACTION_VIEW, Uri.parse(address + link))
        }
        val launched = ActivityScenario.launch<MainActivity>(intent.setClassName(app, MainActivity::class.java.name))
        activity = launched
        // a window session takes the animator scale; wait until this process holds it.
        await("animator scale ${display.animatorScale}") { ValueAnimator.getDurationScale() == display.animatorScale }
        return launched
    }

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
                    { fixtures?.close() },
                    { show(Display()) },
                )
                for (step in steps) {
                    try {
                        step()
                    } catch (failure: Throwable) {
                        failures += failure
                    }
                }
                fixtures?.unanswered?.takeIf { it.isNotEmpty() }?.let {
                    failures += AssertionError("no fixture answers ${it.distinct().joinToString()}")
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

    private fun shell(command: String) {
        ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command)).use { it.readBytes() }
    }

    private fun await(what: String, fact: () -> Boolean) {
        val deadline = SystemClock.elapsedRealtime() + 10_000
        while (!fact()) {
            check(SystemClock.elapsedRealtime() < deadline) { "the device did not take $what" }
            SystemClock.sleep(50)
        }
    }

    companion object {
        /** The bearer of the seeded session. */
        const val bearer = "rig-bearer"
    }
}
