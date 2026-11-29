package dev.niels.jarvis.rig

import android.os.SystemClock
import android.view.ViewConfiguration
import android.view.ViewGroup
import android.view.ViewTreeObserver
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.input.rememberTextFieldState
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.produceState
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.platform.ComposeView
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.AccessLoginActivity
import dev.niels.jarvis.HomeApi
import java.util.UUID
import java.util.concurrent.atomic.AtomicInteger
import java.util.concurrent.atomic.AtomicReference
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.async
import kotlinx.coroutines.runBlocking
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/** the rig's own proof, on the conversation and on small pages in a real window. */
class SmokeTest {
    @get:Rule val rig = Rig()
    private val reply = "the boiler service is booked for tuesday at 09:00."
    private val field = hasContentDescription("to jarvis")

    @Test fun coldStartShowsTheReply() {
        rig.start("rig/smoke")
        rig.waitUntil("the reply") { rig.nodes(hasText(reply, substring = true)).isNotEmpty() }
        val read = rig.journal.first { it.toString() == "GET /api/messages" }
        assertEquals("Bearer ${Rig.bearer}", read.headers["Authorization"])
        assertEquals(Served("rig/smoke", "GET /api/messages", 0, 200, "messages.json"), read.served)
    }

    @Test fun signedOutShowsNoReply() {
        rig.start("rig/smoke", session = false)
        rig.waitUntil("the login starts") { rig.intents.any { it.component?.className == AccessLoginActivity::class.java.name } }
        rig.stop()
        rig.resume()
        rig.waitUntil("the page says signed out") { rig.nodes(hasText("signed out")).isNotEmpty() }
        assertEquals(0, rig.look { rig.nodes(hasText(reply, substring = true)).size })
        assertEquals(emptyList<String>(), rig.journal.map { it.toString() })
    }

    @Test fun theServerChangesUnderTheApp() {
        rig.start("rig/base")
        rig.waitUntil("the conversation read") { rig.journal.any { it.toString() == "GET /api/messages" } }
        rig.serve("rig/smoke")
        rig.waitUntil("the conversation read from the next scenario") { rig.journal.any { it.toString() == "GET /api/messages" && it.served?.scenario == "rig/smoke" } }
        assertEquals(200, rig.journal.first { it.toString() == "GET /api/presence" && it.served?.scenario == "rig/smoke" }.served?.status)
    }

    @Test fun aWriteTurnsTheServerAsItIsAnswered() = runBlocking {
        rig.after("PUT /api/messages/*", "rig/smoke-sent")
        rig.start("rig/smoke")
        val api = HomeApi(InstrumentationRegistry.getInstrumentation().targetContext)
        val sent = async(Dispatchers.IO) { api.submit(UUID.randomUUID().toString(), "{}".toRequestBody("application/json".toMediaType())) }
        rig.waitUntil("the PUT in the journal", 5_000) { rig.journal.any { it.method == "PUT" } }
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
        val (_, frames) = tween(Display(animatorScale = 0f))
        assertEquals("the first frame must complete the tween at animator scale 0", listOf(1f), frames)
    }

    @Test fun animatorScaleOneRunsThemWhole() {
        val (millis, frames) = tween(Display(animatorScale = 1f))
        assertTrue("a real tween must interpolate", frames.any { it > 0f && it < 1f })
        assertTrue("a two-second tween took $millis ms at animator scale 1", millis >= 1_950)
    }

    // the rig keeps no page busy: looked at every 10 ms, a page that has nothing to do draws nothing.
    @Test fun aStillPageWithAFieldDrawsNothingInASecondOfLooks() {
        rig.blank()
        val draws = draw { BasicTextField(rememberTextFieldState("words"), Modifier.fillMaxWidth().semantics { contentDescription = "to jarvis" }) }
        rig.waitUntil("the window in and the field drawn") { (rig.activity as ComponentActivity).hasWindowFocus() && draws.get() > 0 && rig.nodes(field).size == 1 }
        var seen = -1
        var since = 0L
        rig.waitUntil("the first frames to end") {
            if (draws.get() != seen) {
                seen = draws.get()
                since = SystemClock.elapsedRealtime()
            }
            SystemClock.elapsedRealtime() - since >= 500
        }
        var looks = 0
        rig.within(1_000) {
            looks += rig.nodes().size.coerceAtMost(1)
            false
        }
        assertTrue("looks at the page in a second: $looks", looks >= 30)
        assertEquals("draws in that second", seen, draws.get())
    }

    // and no page keeps the rig waiting: one that draws at every frame is read, pressed, covered and closed all the same.
    @Test fun aPageThatDrawsAtEveryFrameStarvesNothing() {
        rig.blank()
        val draws = draw {
            val frame by produceState(0L) { while (true) withFrameNanos { value = it } }
            Column(Modifier.windowInsetsPadding(WindowInsets.safeDrawing)) {
                BasicText("frame $frame")
                BasicTextField(rememberTextFieldState(), Modifier.fillMaxWidth().semantics { contentDescription = "to jarvis" })
            }
        }
        rig.waitUntil("the field") { rig.nodes(field).size == 1 }
        val before = draws.get()
        var looks = 0
        rig.within(1_000) {
            looks += rig.nodes().size.coerceAtMost(1)
            false
        }
        assertTrue("the page drew ${draws.get() - before} times in a second: it is not busy", draws.get() - before >= 30)
        assertTrue("looks at the busy page in a second: $looks", looks >= 30)
        rig.tap(field)
        rig.waitUntil("the keyboard up", 15_000) { rig.keyboardUp() }
        rig.type(field, "words")
        rig.waitUntil("the typed words in the field") { typed() == "words" }
        rig.back()
        rig.waitUntil("back taking the keyboard down", 15_000) { !rig.keyboardUp() }
        rig.stop()
        rig.resume()
        assertEquals(Lifecycle.State.RESUMED, rig.state)
    }

    // the server holds the send for two seconds while the rig observes the conversation.
    @Test fun aSendIsTypedPressedAndReadOnTheConversation() {
        val words = "thanks. i'll clear the cupboard on monday."
        rig.after("PUT /api/messages/*", "rig/smoke-sent")
        rig.start("rig/smoke")
        rig.tap(field)
        rig.waitUntil("the keyboard up", 15_000) { rig.keyboardUp() }
        rig.type(field, words)
        rig.waitUntil("the typed words in the field") { typed() == words }
        rig.keyboardDown()
        rig.tap(hasContentDescription("send") and hasClickAction())
        rig.waitUntil("the PUT in the journal") { rig.journal.any { it.method == "PUT" } }
        var looks = 0
        rig.within(1_500) {
            looks += rig.nodes().size.coerceAtMost(1)
            false
        }
        assertTrue("looks in 1.5 s of the 2 s the PUT is held: $looks", looks >= 45)
        rig.waitUntil("the sent row in the conversation and the field empty") {
            rig.nodes(hasText(words, substring = true) and !SemanticsMatcher.keyIsDefined(SemanticsProperties.EditableText)).isNotEmpty() && typed() == ""
        }
    }

    // the finger moves in real time and in screen px, and a row is brought whole into view by its list's own action.
    @Test fun aFingerDragsAListAndItsScrollActionBringsARowWhole() {
        rig.blank()
        draw { LazyColumn(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing)) { items(60) { BasicText("row $it", Modifier.height(48.dp)) } } }
        val top = { words: String -> rig.look { rig.nodes(hasText(words)).single().positionInRoot.y } }
        rig.waitUntil("the list") { rig.nodes(hasText("row 3")).size == 1 }
        val before = top("row 3")
        val row = top("row 4") - before
        val root = rig.root()
        // 200 px up, slowly, and held still before the lift so nothing flings: the list follows, less android's touch slop.
        rig.down(root.at(.5f, .6f))
        repeat(10) { rig.moveBy(Offset(0f, -20f), 30) }
        SystemClock.sleep(300)
        val dragged = before - top("row 3")
        rig.up()
        val slop = ViewConfiguration.get(InstrumentationRegistry.getInstrumentation().targetContext).scaledTouchSlop
        assertTrue("a 200 px drag moved the list $dragged px, with a touch slop of $slop px", dragged in 200f - slop - 1..200f)
        // the drag left the list's first shown row cut at its top.
        val cut = hasText("row ${(dragged / row).toInt()}")
        rig.scrollTo(cut)
        val (whole, shown) = rig.look { rig.nodes(cut).single().let { rig.onScreen(it) to rig.shownOnScreen(it) } }
        assertEquals("${cut.description} after its list scrolled to it", whole, shown)
        rig.swipe(root.at(.5f, .7f), root.at(.5f, .3f), 150)
        rig.waitUntil("a quick swipe flinging row 3 away") { rig.nodes(hasText("row 3")).none { it.isDisplayed() } }
    }

    @Test fun theAppIsRecreatedPausedAndStopped() {
        rig.start("rig/smoke")
        val first = rig.look { rig.activity }
        rig.recreate()
        assertTrue("the activity in front after recreation is the one before it", rig.look { rig.activity !== first })
        rig.waitUntil("the recreated conversation") { rig.nodes(hasText(reply, substring = true)).isNotEmpty() }
        rig.pause()
        assertEquals(Lifecycle.State.STARTED, rig.state)
        assertEquals("nodes read from under a cover", 0, rig.look { rig.nodes().size })
        rig.resume()
        rig.stop()
        assertEquals(Lifecycle.State.CREATED, rig.state)
        rig.resume()
        assertEquals(Lifecycle.State.RESUMED, rig.state)
        rig.waitUntil("the conversation again") { rig.nodes(hasText(reply, substring = true)).isNotEmpty() }
    }

    private fun typed() = rig.nodes(field).single().config.getOrNull(SemanticsProperties.EditableText)?.text

    // [content] in the rig's own window, and a count of every time that window draws.
    private fun draw(content: @androidx.compose.runtime.Composable () -> Unit): AtomicInteger {
        val draws = AtomicInteger()
        rig.look {
            val activity = rig.activity as ComponentActivity
            activity.setContent(content = content)
            activity.window.decorView.viewTreeObserver.addOnDrawListener(ViewTreeObserver.OnDrawListener { draws.incrementAndGet() })
        }
        return draws
    }

    // The animation callback sees exactly what Compose drew, even when the emulator scheduled its first frame late.
    private fun tween(display: Display): Pair<Long, List<Float>> {
        val result = AtomicReference<Pair<Long, List<Float>>>()
        rig.start("rig/smoke", display = display)
        rig.look {
            val probe = ComposeView(rig.activity).apply {
                setContent {
                    LaunchedEffect(Unit) {
                        val began = SystemClock.elapsedRealtime()
                        val frames = mutableListOf<Float>()
                        Animatable(0f).animateTo(1f, tween(2_000, easing = LinearEasing)) { frames.add(value) }
                        result.set(SystemClock.elapsedRealtime() - began to frames)
                    }
                }
            }
            rig.activity.addContentView(probe, ViewGroup.LayoutParams(1, 1))
        }
        rig.waitUntil("the tween to end") { result.get() != null }
        return result.get()
    }
}
