package dev.niels.jarvis.rig

import android.os.SystemClock
import android.view.ViewGroup
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.performClick
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.HomeApi
import java.util.UUID
import java.util.concurrent.atomic.AtomicLong
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/** the rig's own proof against the app as it stands before the cut. */
class SmokeTest {
    @get:Rule val rig = Rig()
    private val reply = "the boiler service is booked for tuesday at 09:00."

    @Test fun coldStartShowsTheReply() {
        rig.start("rig/smoke")
        // before the cut the conversation sits behind the chat button.
        rig.compose.onNodeWithContentDescription("open chat", substring = true).performClick()
        rig.compose.waitUntil(10_000) { rig.compose.onAllNodesWithText(reply, substring = true).fetchSemanticsNodes().isNotEmpty() }
        val read = rig.journal.first { it.toString() == "GET /api/messages" }
        assertEquals("Bearer ${Rig.bearer}", read.headers["Authorization"])
        assertEquals(Served("rig/smoke", "GET /api/messages", 0, 200, "messages.json"), read.served)
    }

    @Test fun signedOutShowsNoReply() {
        rig.start("rig/smoke", session = false)
        rig.compose.onNodeWithContentDescription("open chat", substring = true).performClick()
        rig.compose.waitUntil(10_000) { rig.compose.onAllNodesWithText("sign in", substring = true).fetchSemanticsNodes().isNotEmpty() }
        rig.compose.onAllNodesWithText(reply, substring = true).assertCountEquals(0)
        assertEquals(emptyList<String>(), rig.journal.map { it.toString() })
    }

    @Test fun theServerChangesUnderTheApp() {
        rig.start("rig/base")
        rig.compose.waitUntil(10_000) { rig.journal.any { it.toString() == "GET /api/messages" } }
        rig.serve("rig/smoke")
        rig.compose.waitUntil(10_000) { rig.journal.any { it.toString() == "GET /api/messages" && it.served?.scenario == "rig/smoke" } }
        assertEquals(200, rig.journal.first { it.toString() == "GET /api/presence" && it.served?.scenario == "rig/smoke" }.served?.status)
    }

    @Test fun aWriteTurnsTheServerAsItIsAnswered() = runBlocking {
        rig.after("PUT /api/messages/*", "rig/smoke-sent")
        rig.start("rig/smoke")
        val api = HomeApi(InstrumentationRegistry.getInstrumentation().targetContext)
        val sent = async(Dispatchers.IO) { api.submit(UUID.randomUUID().toString(), "{}".toRequestBody("application/json".toMediaType())) }
        rig.compose.waitUntil(5_000) { rig.journal.any { it.method == "PUT" } }
        val during = api.read("/api/messages")
        val (status, receipt) = sent.await()
        val afterwards = api.read("/api/messages")
        assertEquals(1, during?.getJSONArray("items")?.length())
        assertEquals(201, status)
        assertEquals("5d0f8a2e-3b1c-4e6f-9a7d-2c8b1e4f6a03", receipt?.message?.id)
        assertEquals(2, afterwards?.getJSONArray("items")?.length())
        assertEquals(Served("rig/smoke", "PUT /api/messages/*", 0, 201, "receipt.json"), rig.journal.single { it.method == "PUT" }.served)
        assertEquals("rig/smoke-sent", rig.journal.last { it.toString() == "GET /api/messages" }.served?.scenario)
    }

    @Test fun animatorScaleZeroEndsComposeAnimationsAtOnce() {
        val millis = tweenMillis(Display(animatorScale = 0f))
        assertTrue("a two-second tween took $millis ms at animator scale 0", millis < 250)
    }

    @Test fun animatorScaleOneRunsThemWhole() {
        val millis = tweenMillis(Display(animatorScale = 1f))
        assertTrue("a two-second tween took $millis ms at animator scale 1", millis >= 1_950)
    }

    // a two-second tween in the app's window, measured on the wall.
    private fun tweenMillis(display: Display): Long {
        val elapsed = AtomicLong(-1)
        rig.start("rig/smoke", display = display).onActivity { activity ->
            val probe = ComposeView(activity).apply {
                setContent {
                    LaunchedEffect(Unit) {
                        val began = SystemClock.elapsedRealtime()
                        Animatable(0f).animateTo(1f, tween(2_000, easing = LinearEasing))
                        elapsed.set(SystemClock.elapsedRealtime() - began)
                    }
                }
            }
            activity.addContentView(probe, ViewGroup.LayoutParams(1, 1))
        }
        rig.compose.waitUntil(10_000) { elapsed.get() >= 0 }
        return elapsed.get()
    }
}
