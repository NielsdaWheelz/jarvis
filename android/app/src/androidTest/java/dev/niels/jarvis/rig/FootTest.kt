package dev.niels.jarvis.rig

import android.app.Activity
import android.os.SystemClock
import android.view.Choreographer
import android.view.InputDevice
import android.view.KeyEvent
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.node.RootForTest
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getAllSemanticsNodes
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.text.AnnotatedString
import androidx.core.view.ViewCompat
import androidx.core.view.WindowCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.lifecycle.ActivityLifecycleMonitorRegistry
import androidx.test.runner.lifecycle.Stage
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test

/**
 * docs/issues/page-and-foot.md §10: 7, 8, 10 and 11 whole; the tail's half of 14 and the conversation's half of
 * 18. gate [A]. everything is found as copy.md says it is spoken or shown, in the unmerged tree, so a row's
 * words and the field's words are each one node.
 *
 * the app is read and pressed only on its main thread and through the input system, never by a call that waits for its
 * main looper to idle: the rule's reads and presses, espresso, ActivityScenario's onActivity and recreate. in the rig a
 * composed text field redraws at every frame, so on a loaded host that wait can outlast espresso's 60 s, and
 * Instrumentation's has no limit (docs/issues/rig-idle-waits.md).
 */
class FootTest {
    @get:Rule val rig = Rig()
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val density = instrumentation.targetContext.resources.displayMetrics.density

    // test 7: a send whose PUT the server holds 2 s, seen at every frame from the press. the crossing is read as the row's
    // distance below the reply above it, from their bounds (conversation/copy.md, added by the tests): the stream
    // scrolling and the keyboard rising, which a focused field turning editable at the receipt does, move both.

    @Test fun theWordsStayInTheFieldReadOnlyWhileThePutIsHeld() {
        val send = sendWithThePutHeldTwoSeconds()
        val held = send.looks.filter { it.atMillis in send.put.atMillis..send.put.atMillis + 1_800 }
        assertTrue("frames while the PUT was held: ${held.size}", held.size >= 10)
        for (look in held) {
            val at = "at +${look.atMillis - send.put.atMillis} ms"
            assertEquals("the field's words $at", send.words, look.field)
            assertTrue("the field is editable $at", look.readOnly)
            // copy: the state is spoken `sending` all through the flight; only the visible `sending…` waits 400 ms.
            assertEquals("the field's state $at", "sending", look.state)
        }
    }

    @Test fun noOwnerRowExistsWhileThePutIsHeld() {
        val send = sendWithThePutHeldTwoSeconds()
        for (look in send.looks.filter { it.atMillis <= send.put.atMillis + 1_800 }) {
            assertEquals("rows showing the words at +${look.atMillis - send.put.atMillis} ms, the PUT held", 0, look.rows.size)
        }
    }

    @Test fun atTheReceiptOneRowExistsAndTheFieldIsEmpty() {
        val send = sendWithThePutHeldTwoSeconds()
        for (look in send.looks) {
            val places = (if (send.words in look.field) 1 else 0) + look.rows.size
            assertEquals("places holding the words at +${look.atMillis - send.put.atMillis} ms (spec §4: never both, never neither)", 1, places)
        }
        val crossed = send.looks.firstOrNull { it.rows.isNotEmpty() }?.let { it.atMillis - send.put.atMillis }
        assertTrue("the row appeared $crossed ms after the PUT; its receipt left at 2000 ms", crossed != null && crossed <= 3_000)
        // the window runs past one presence read after the receipt, which brings the page with the row in it.
        assertEquals("rows showing the words at the end", 1, send.looks.last().rows.size)
        assertEquals("the field at the end", "", send.looks.last().field)
    }

    @Test fun theRowIsPlacedByOneTranslation() {
        val send = sendWithThePutHeldTwoSeconds()
        val drawn = send.looks.filter { it.rows.size == 1 }
        assertTrue("no row showed the words after the receipt", drawn.isNotEmpty())
        val gaps = drawn.map { it.gap() }
        val place = gaps.last()
        assertTrue(
            "the row was first drawn ${gaps.first()} px below the reply above it and rests $place px below it: it did not translate in from the foot",
            gaps.first() > place + 4 * density,
        )
        for ((before, after) in gaps.zipWithNext()) {
            assertTrue("the row moved down from the reply above it, $before px to $after px: more than one translation ($gaps)", after <= before + 1)
        }
        val rest = gaps.indexOfLast { abs(it - place) > 1 } + 1
        val took = drawn[rest].atMillis - drawn.first().atMillis
        // the spec's 300 ms, plus three of the longest frame seen while the row moved: the move may start a frame after
        // the row is first drawn, its end is seen up to a frame late, and one more as margin.
        val frame = (1..rest).maxOf { drawn[it].atMillis - drawn[it - 1].atMillis }
        assertTrue("the translation took $took ms, with frames up to $frame ms apart ($gaps)", took <= 300 + 3 * frame)
    }

    @Test fun withAnimatorScaleZeroTheRowIsNotTranslated() {
        val send = sendWithThePutHeldTwoSeconds(Display(animatorScale = 0f))
        val gaps = send.looks.filter { it.rows.size == 1 }.map { it.gap() }
        assertTrue("no row showed the words after the receipt", gaps.isNotEmpty())
        for (gap in gaps) assertEquals("the row's distance below the reply above it at animator scale 0, against its rest ($gaps)", gaps.last(), gap, 1f)
        assertEquals("the field at the end, at animator scale 0", "", send.looks.last().field)
    }

    // test 8: the PUT is held 50 s, past okhttp's 45 s read timeout (HomeApi.kt:166): a true io failure.

    @Test fun anIoFailureHoldsTheDraft() {
        val (words, put) = sendIntoAPutThatNeverAnswers()
        waitFor("the held draft's send, spoken send again, before the fixture's answer at 50 s", until = put.atMillis + 49_000) {
            find(spoken("send again")).size == 1
        }
        val field = one(spoken("to jarvis"))
        assertEquals("the held field's words", words, field.typed())
        assertTrue("the held field is editable", field.readOnly())
        assertEquals("the held field's state", "not confirmed", field.state())
        one(spoken("discard these words"))
    }

    @Test fun sendEnablesOnlyAfterA404ReceiptCheck() {
        sendIntoAPutThatNeverAnswers()
        waitForTheHeldDraft()
        waitFor("a receipt check answered 404", millis = 20_000) {
            // the node before the journal: the app can enable only after the 404 has arrived.
            val enabled = SemanticsProperties.Disabled !in one(spoken("send again")).config
            val missing = rig.journal.any { it.path.startsWith("/api/submissions/") && it.served?.status == 404 }
            assertFalse("send again was enabled before any receipt check answered 404", enabled && !missing)
            missing
        }
        waitFor("send again enabled after the 404", millis = 5_000) { SemanticsProperties.Disabled !in one(spoken("send again")).config }
    }

    @Test fun removeAsksKeepOrDiscard() {
        val (words, _) = sendIntoAPutThatNeverAnswers()
        waitForTheHeldDraft()
        val question = showing("discard these words?")
        click(spoken("discard these words"))
        waitFor("the question with keep and discard") { find(question).size == 1 && find(spoken("keep")).size == 1 && find(spoken("discard")).size == 1 }
        assertEquals("the field while asking", words, one(spoken("to jarvis")).typed())
        click(spoken("keep"))
        waitFor("the question gone after keep") { find(question).isEmpty() }
        assertEquals("the field after keep", words, one(spoken("to jarvis")).typed())
        one(spoken("send again"))
        click(spoken("discard these words"))
        waitFor("the question again") { find(question).size == 1 }
        click(spoken("discard"))
        waitFor("the field empty after discard") { one(spoken("to jarvis")).typed() == "" }
        assertEquals("a held send after discard", 0, find(spoken("send again")).size)
    }

    @Test fun aSendHeldTenSecondsShowsRemove() {
        val (_, put) = sendIntoAPutThatNeverAnswers()
        // the client's clock starts at the press, a little before the PUT arrives: 1 s either side.
        holds(until = put.atMillis + 9_000) { assertEquals("remove, spoken stop waiting, before 10 s", 0, find(spoken("stop waiting")).size) }
        waitFor("remove, spoken stop waiting, by 11 s into the send", until = put.atMillis + 11_000) { find(spoken("stop waiting")).size == 1 }
    }

    // test 10 (conversation/docket-cycles-owed: the owed 14:11 reply on screen; two owed blocks above it).

    @Test fun theDocketNamesOnlyAnOwedRowOffScreen() {
        startOnTheOwedReply()
        holds(until = SystemClock.elapsedRealtime() + 3_000) {
            val row = docketRow()
            assertFalse("the docket names an owed row that is on screen: $row", onScreen(row))
        }
    }

    @Test fun aDocketTapGoesToItsRow() {
        startOnTheOwedReply()
        val row = docketRow()
        click(docket)
        waitFor("the docket's row on screen: $row", millis = 5_000) { onScreen(row) }
    }

    // conversation/copy.md, added by the tests: a reached row is not named again until the others have been reached.
    // docket-cycles-owed's three owed rows are far apart, so three taps must reach all three.
    @Test fun docketTapsCycleThroughTheOwedRows() {
        startOnTheOwedReply()
        val reached = mutableListOf<String>()
        repeat(owed.size) {
            waitFor("the docket naming an owed row off screen") { find(docket).size == 1 && !onScreen(docketRow()) }
            val row = docketRow()
            click(docket)
            waitFor("tap ${reached.size + 1} reaching $row", millis = 5_000) { onScreen(row) }
            reached += row
        }
        assertEquals("the owed rows ${owed.size} taps reached: $reached", owed.keys, reached.toSet())
    }

    // shell/recreation: its one owed row, the 14:05 reply, is on screen at the first placement.
    @Test fun theDocketIsAbsentWhileNoOwedRowIsOffScreen() {
        rig.start("shell/recreation")
        waitFor("the conversation showing the owed 14:05 reply") { onScreen(recreationReply) && onScreen(recreationReplyEnd) }
        settle("the first placement") { layout() }
        // two presence reads, so a docket worked out on the next read is seen too.
        holds(until = SystemClock.elapsedRealtime() + 6_000) {
            assertEquals("docket rows with the one owed row on screen", emptyList<String>(), find(docket).map { it.label() })
        }
        dragTowardOlder()
        settle("the drag") { layout() }
        assertFalse("the owed reply's end on screen after the drag", onScreen(recreationReplyEnd))
        waitFor("the docket naming the owed reply, off screen", millis = 5_000) {
            find(docket).singleOrNull()?.label()?.contains(recreationReply) == true
        }
    }

    @Test fun theDocketIsAbsentWithTheKeyboardUp() {
        startOnTheOwedReply()
        click(spoken("to jarvis"))
        waitFor("the keyboard up", millis = 15_000) { keyboardUp() }
        holds(until = SystemClock.elapsedRealtime() + 3_000) {
            assertTrue("the keyboard fell", keyboardUp())
            assertEquals("docket rows with the keyboard up", 0, find(docket).size)
        }
        keyboardDown()
        waitFor("the docket back with the keyboard down", millis = 5_000) { find(docket).size == 1 }
    }

    @Test fun theDocketIsAbsentOnHours() {
        startOnTheOwedReply()
        leaf("hours")
        // hours speaks each owed row once, in the docket's form (hours/copy.md): a docket here is one row too many.
        waitFor("hours' owed rows") { owed.values.all { title -> find(docket).any { title in it.label() } } }
        holds(until = SystemClock.elapsedRealtime() + 3_000) {
            val labels = find(docket).map { it.label() }
            assertEquals("rows on hours spoken needs a reply, one per owed row: $labels", owed.size, labels.size)
            for (title in owed.values) assertEquals("rows on hours naming $title: $labels", 1, labels.count { title in it })
        }
    }

    @Test fun theDocketIsAbsentOnShelf() {
        startOnTheOwedReply()
        leaf("shelf")
        holds(until = SystemClock.elapsedRealtime() + 3_000) {
            assertEquals("rows spoken needs a reply on shelf", emptyList<String>(), find(docket).map { it.label() })
        }
    }

    // test 11 (conversation/google-asks-on-every-leaf: google's round is open for 118 s from launch).

    @Test fun consentIsOneLineOnEachLeaf() {
        startTheRound()
        for (name in listOf("conversation", "hours", "shelf")) {
            if (name == "conversation") waitFor("the conversation, the page at cold start") { selected(name) } else leaf(name)
            waitFor("the consent line on $name") { find(consentLine).size == 1 }
            // one consent read (1.5 s).
            holds(until = SystemClock.elapsedRealtime() + 1_500) {
                assertEquals("consent lines on $name", 1, find(consentLine).size)
                assertEquals("the consent line's state on $name", "collapsed", one(consentLine).state())
                assertEquals("google's prompt on $name with the line collapsed", 0, find(showing("Allow Jarvis to create this event?")).size)
                assertEquals("google's choices on $name with the line collapsed", 0, find(spoken("Allow once")).size)
            }
        }
    }

    @Test fun aChoicePostsItsValue() {
        startTheRound()
        // scenarios.md: the choice's turn waits for the block's shown report, so the two turns land in that order. the
        // round opens after it, since the open panel takes room from the stream and the report needs the block on screen.
        waitFor("the shown report carrying the round's block") { rig.journal.any { it.path == "/api/shown" && roundBlock in it.body.utf8() } }
        rig.after("POST $round", "conversation/google-asks-on-every-leaf-answered")
        openTheRound()
        click(spoken("Allow once"))
        waitFor("the choice posted") { posts().isNotEmpty() }
        holds(until = SystemClock.elapsedRealtime() + 3_000) { assertEquals("posts to google's round", 1, posts().size) }
        assertEquals("the posted choice", "ALLOW_ONCE", JSONObject(posts().single().body.utf8()).getString("choice"))
    }

    @Test fun backCollapsesConsentAndPostsNothing() {
        startTheRound()
        for (name in listOf("conversation", "hours")) {
            if (name == "hours") leaf(name)
            openTheRound()
            pressBack()
            waitFor("back collapsing the consent line on $name", millis = 5_000) {
                one(consentLine).state() == "collapsed" && find(spoken("Allow once")).isEmpty()
            }
            assertTrue("back left $name", selected(name))
            // two consent reads.
            holds(until = SystemClock.elapsedRealtime() + 3_000) { assertEquals("posts to google after back on $name", 0, posts().size) }
        }
    }

    @Test fun noNodeSaysCancel() {
        startTheRound()
        for (name in listOf("conversation", "hours", "shelf")) {
            if (name != "conversation") leaf(name)
            waitFor("the consent line on $name") { find(consentLine).size == 1 }
            assertEquals("nodes saying cancel on $name, the line collapsed", emptyList<String>(), sayingCancel())
            openTheRound()
            holds(until = SystemClock.elapsedRealtime() + 1_500) {
                assertEquals("nodes saying cancel on $name, google's question open", emptyList<String>(), sayingCancel())
            }
            click(consentLine)
            waitFor("the consent line collapsed again on $name", millis = 5_000) { one(consentLine).state() == "collapsed" }
        }
    }

    // test 14, the tail's half (conversation/tail-says-owner-work: presence reads received, mail, mail, calendar).

    @Test fun ownerWorkWordsAppearOnlyInTheTail() {
        rig.start("conversation/tail-says-owner-work")
        val request = "check my mail for the journal’s reply and put the new deadline in my calendar"
        val seen = mutableSetOf<String>()
        // at every look: owner-work words show once at most, and below the owner's pending request, where the tail ends
        // the stream. the head sits above the stream, so this is also never in the head.
        waitFor("the tail saying reading mail, then updating the calendar", millis = 15_000) {
            for (words in ownerWork) {
                val (tops, requestEnds) = look { activity ->
                    val nodes = nodes(activity)
                    nodes.filter { words in it.words() }.map { it.positionInRoot.y } to
                        nodes.filter { request in it.words() }.map { it.positionInRoot.y + it.size.height }
                }
                if (tops.isEmpty()) continue
                assertEquals("nodes showing $words", 1, tops.size)
                assertEquals("nodes showing the owner's pending request", 1, requestEnds.size)
                assertTrue("$words is not below the owner's pending request", tops.single() >= requestEnds.single())
                seen += words
            }
            seen.size == ownerWork.size
        }
    }

    @Test fun ownerWorkWordsAppearOnNoOtherLeaf() {
        rig.start("conversation/tail-says-owner-work")
        waitFor("the head spoken jarvis is reading mail for you", millis = 12_000) { find(spoken("jarvis is reading mail for you")).size == 1 }
        leaf("hours")
        var calendarAt = 0L
        waitFor("the head spoken jarvis is updating the calendar for you, and 3 s more", millis = 15_000) {
            showsNoOwnerWork("hours")
            if (calendarAt == 0L && find(spoken("jarvis is updating the calendar for you")).isNotEmpty()) calendarAt = SystemClock.elapsedRealtime()
            calendarAt != 0L && SystemClock.elapsedRealtime() >= calendarAt + 3_000
        }
        leaf("shelf")
        holds(until = SystemClock.elapsedRealtime() + 3_000) {
            assertEquals("the head on shelf spoken jarvis is updating the calendar for you", 1, find(spoken("jarvis is updating the calendar for you")).size)
            showsNoOwnerWork("shelf")
        }
    }

    private val ownerWork = listOf("reading mail", "updating the calendar")

    private fun showsNoOwnerWork(leaf: String) {
        for (words in ownerWork) assertEquals("nodes on $leaf showing $words", 0, find(showing(words)).size)
    }

    // test 18, the conversation's half (shell/recreation: the owed day, placed at its boundary before 14:05).

    @Test fun recreationRestoresTheScrollAnchor() {
        rig.start("shell/recreation")
        waitFor("the conversation showing the 14:05 reply") { onScreen(recreationReply) }
        settle("the first placement") { layout() }
        val placed = tops()
        dragTowardOlder()
        settle("the drag") { layout() }
        val dragged = tops()
        val (anchor, top) = dragged.entries.firstOrNull { (words, y) -> placed[words]?.let { abs(it - y) > 100 } ?: true }
            ?: run { fail("the drag moved no row of the owed day: placed $placed, dragged $dragged"); return }
        recreate()
        waitFor("$anchor on screen after recreation") { onScreen(anchor) }
        settle("the restored conversation") { layout() }
        assertEquals("the y of \"$anchor\" after recreation", top, tops().getValue(anchor), 2 * density)
    }

    @Test fun recreationRestoresTheDraft() {
        rig.start("shell/recreation")
        val words = "ask marta whether the methods seminar can have room 204"
        type(words)
        recreate()
        waitFor("the field after recreation") { find(spoken("to jarvis")).size == 1 }
        waitFor("the draft in the field after recreation", millis = 5_000) { one(spoken("to jarvis")).typed() == words }
    }

    // the scenarios.

    private class Send(val words: String, val put: Request, val looks: List<Look>)

    // [rows]: the top of each node showing the sent words. [above]: the bottom of the one node showing the reply above the
    // owner's row, null when there is not exactly one.
    private class Look(
        val atMillis: Long, val fields: Int, val field: String, val readOnly: Boolean, val state: String?, val rows: List<Float>,
        val above: Float?,
    ) {
        fun gap(): Float {
            assertTrue("frame at $atMillis: the reply above the row is not shown once", above != null)
            return rows.single() - above!!
        }
    }

    // send-crosses-at-receipt's newest entry, the 14:11 reply: the owner's row lands directly below it.
    private val aboveTheSend = "the referee report is due monday, and nothing is written yet."

    private fun sendWithThePutHeldTwoSeconds(display: Display = Display()): Send {
        rig.after("PUT /api/messages/*", "conversation/send-crosses-at-receipt-sent")
        rig.start("conversation/send-crosses-at-receipt", display = display)
        val words = typed("send-crosses-at-receipt")
        type(words)
        keyboardDown()
        click(spoken("send"))
        // the receipt leaves 2 s after the PUT; the window runs past the presence read (3 s) that follows it.
        val looks = eachFrame(until = SystemClock.elapsedRealtime() + 6_500) { nodes ->
            val fields = nodes.filter { it.label() == "to jarvis" }
            val field = fields.singleOrNull()
            Look(SystemClock.elapsedRealtime(), fields.size, field?.typed() ?: "", field?.readOnly() == true, field?.state(),
                nodes.filter { words in it.words() }.map { it.positionInRoot.y },
                nodes.filter { aboveTheSend in it.words() }.singleOrNull()?.let { it.positionInRoot.y + it.size.height })
        }
        assertEquals("frames without exactly one field", emptyList<Long>(), looks.filter { it.fields != 1 }.map { it.atMillis })
        val puts = rig.journal.filter { it.method == "PUT" }
        assertEquals("PUTs for one send", 1, puts.size)
        return Send(words, puts.single(), looks)
    }

    private fun sendIntoAPutThatNeverAnswers(): Pair<String, Request> {
        rig.start("conversation/held-send-and-discard")
        val words = typed("held-send-and-discard")
        type(words)
        keyboardDown()
        click(spoken("send"))
        waitFor("the PUT in the journal") { rig.journal.any { it.method == "PUT" } }
        return words to rig.journal.first { it.method == "PUT" }
    }

    private fun waitForTheHeldDraft() = waitFor("the held draft's send, spoken send again", millis = 60_000) { find(spoken("send again")).size == 1 }

    private fun startOnTheOwedReply() {
        rig.start("conversation/docket-cycles-owed")
        waitFor("the conversation, the page at cold start, showing the owed 14:11 reply") { onScreen(referee) }
        assertEquals("owed rows on screen at the first placement; the scenario no longer puts two off screen", listOf(referee), owed.keys.filter(::onScreen))
        waitFor("the docket") { find(docket).size == 1 }
    }

    private fun startTheRound() {
        rig.after("POST /api/shown", "conversation/google-asks-on-every-leaf-shown")
        rig.start("conversation/google-asks-on-every-leaf")
    }

    private fun openTheRound() {
        waitFor("the consent line") { find(consentLine).size == 1 }
        click(consentLine)
        waitFor("google's question open", millis = 5_000) { one(consentLine).state() == "expanded" && find(spoken("Allow once")).size == 1 }
    }

    // docket-cycles-owed's owed rows, by words only the stream shows for each (the docket may show its title as text),
    // and words of the title the docket gives it.
    private val referee = "should i draft the first section tonight, or wait for your notes?"
    private val owed = mapOf(
        referee to "the referee report is due monday, and nothing is written yet.",
        "gmail hit a problem checking for new mail." to "jarvis’s label is still on the message",
        "calendar operation blocked." to "google’s question expired before you answered",
    )
    private val round = "/api/workspace/approvals/badcddd1-5f99-5df9-b9ad-e94c12adbcbe"
    private val roundBlock = "3da08999-169a-5be9-ace6-79479806d52d"
    private val consentLine = spoken("google is waiting")
    private val docket = SemanticsMatcher("the docket's row") { it.label().startsWith("needs a reply") && SemanticsActions.OnClick in it.config }

    private fun docketRow(): String {
        val label = one(docket).label()
        return owed.entries.singleOrNull { label.contains(it.value) }?.key ?: run { fail("the docket names no owed row: $label"); "" }
    }

    private fun posts() = rig.journal.filter { it.method == "POST" && it.path.startsWith("/api/workspace/approvals/") }

    // the app.

    private fun leaf(name: String) {
        keyboardDown()
        click(tab(name))
        waitFor("the $name leaf selected") { selected(name) }
        settle("the $name leaf") { layout() }
    }

    private fun selected(name: String) = find(tab(name)).singleOrNull()?.config?.getOrNull(SemanticsProperties.Selected) == true

    // a press on the field, then the words as the keyboard would insert them.
    private fun type(words: String) {
        click(spoken("to jarvis"))
        look { activity ->
            val insert = nodes(activity).single { it.label() == "to jarvis" }.config.getOrNull(SemanticsActions.InsertTextAtCursor)
            checkNotNull(insert?.action) { "the field takes no typed words" }(AnnotatedString(words))
        }
        waitFor("the field holding the typed words") { one(spoken("to jarvis")).typed() == words }
    }

    // closes the keyboard and waits until the foot is still, so a press lands where it is aimed.
    private fun keyboardDown() {
        look { activity ->
            val window = checkNotNull(activity) { "no activity in front" }.window
            WindowCompat.getInsetsController(window, window.decorView).hide(WindowInsetsCompat.Type.ime())
        }
        waitFor("the keyboard down", millis = 15_000) { !keyboardUp() }
        settle("the foot") { layout() }
    }

    private fun keyboardUp() = look { activity ->
        activity?.let { ViewCompat.getRootWindowInsets(it.window.decorView)?.isVisible(WindowInsetsCompat.Type.ime()) } == true
    }

    private fun pressBack() {
        val down = SystemClock.uptimeMillis()
        for (action in listOf(KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP)) {
            val event = KeyEvent(down, SystemClock.uptimeMillis(), action, KeyEvent.KEYCODE_BACK, 0).apply { source = InputDevice.SOURCE_KEYBOARD }
            check(instrumentation.uiAutomation.injectInputEvent(event, true)) { "the input system refused back" }
        }
    }

    // the activity in front recreated, as for a configuration change, and the new one in front.
    private fun recreate() {
        val before = look { checkNotNull(it) { "no activity in front" }.also(Activity::recreate) }
        waitFor("the recreated activity in front") { look { it != null && it !== before } }
    }

    private fun typed(scenario: String) = instrumentation.context.assets
        .open("conversation/scenarios/$scenario/typed.txt").use { it.readBytes().decodeToString() }

    // the tree.

    // [read] on the app's main thread, between frames, with the activity in front (none while one is recreated) and
    // nothing waited for. a throw comes back here, so the app's thread never dies of a test's assertion.
    private fun <T> look(read: (Activity?) -> T): T {
        var result: Result<T>? = null
        instrumentation.runOnMainSync {
            result = runCatching { read(ActivityLifecycleMonitorRegistry.getInstance().getActivitiesInStage(Stage.RESUMED).singleOrNull()) }
        }
        return checkNotNull(result).getOrThrow()
    }

    // the activity's own unmerged tree. main thread only.
    private fun nodes(activity: Activity?): List<SemanticsNode> =
        activity?.window?.decorView?.let(::composeRoot)?.semanticsOwner?.getAllSemanticsNodes(mergingEnabled = false).orEmpty()

    // a look every 50 ms is too coarse for a 300 ms crossing. this reads the tree on the main thread at every frame
    // until [until], one whole read per frame, so a frame never falls between the field and the rows. [read] must not
    // throw: it runs on the app's thread.
    private fun <T> eachFrame(until: Long, read: (List<SemanticsNode>) -> T): List<T> {
        val seen = mutableListOf<T>()
        val done = CountDownLatch(1)
        look { activity ->
            val root = checkNotNull(activity?.window?.decorView?.let(::composeRoot)) { "no compose root in front" }
            Choreographer.getInstance().postFrameCallback(object : Choreographer.FrameCallback {
                override fun doFrame(frameTimeNanos: Long) {
                    seen += read(root.semanticsOwner.getAllSemanticsNodes(mergingEnabled = false))
                    if (SystemClock.elapsedRealtime() < until) Choreographer.getInstance().postFrameCallback(this) else done.countDown()
                }
            })
        }
        assertTrue("frames stopped before the window closed", done.await(until - SystemClock.elapsedRealtime() + 10_000, TimeUnit.MILLISECONDS))
        return seen
    }

    private fun composeRoot(view: View): RootForTest? = view as? RootForTest
        ?: (view as? ViewGroup)?.let { group -> (0 until group.childCount).firstNotNullOfOrNull { composeRoot(group.getChildAt(it)) } }

    // shell/recreation's owed 14:05 reply: words of its first line, which the docket may show too, and of its end,
    // which only the stream shows.
    private val recreationReply = "thursday is free after two."
    private val recreationReplyEnd = "should the note go to the whole reading group or only to marta"

    // the y of each of the owed day's owner rows and progress notes that is drawn.
    private fun tops(): Map<String, Float> = look { activity ->
        val nodes = nodes(activity)
        recreationRows.mapNotNull { words -> nodes.firstOrNull { words in it.words() && drawn(it) }?.let { words to it.positionInRoot.y } }.toMap()
    }

    // none is owed, so the docket never shows their words.
    private val recreationRows = listOf(
        "how long will the referee report take?",
        "pull the three papers into drive and summarise them for me tomorrow.",
        "copying the three papers into drive.",
        "why does fit_ddm.py crash on the new session data?",
        "find me a direct morning flight to lisbon for the workshop on 9 december.",
        "can you move thursday’s seminar and tell marta?",
        "checking thursday's calendar and marta's last note.",
    )

    // a drag down the stream, toward older rows, 900 px over 600 ms, from the newest of those rows that is drawn.
    private fun dragTowardOlder() {
        val from = recreationRows.lastOrNull(::onScreen) ?: run { fail("no row of the owed day is drawn to drag from"); return }
        val start = onScreenCentre(showing(from))
        val down = SystemClock.uptimeMillis()
        touch(down, MotionEvent.ACTION_DOWN, start)
        for (step in 1..30) {
            SystemClock.sleep(20)
            touch(down, MotionEvent.ACTION_MOVE, start + Offset(0f, 30f * step))
        }
        touch(down, MotionEvent.ACTION_UP, start + Offset(0f, 900f))
    }

    // every drawn text and where it is: what moves while a leaf settles or a list scrolls.
    private fun layout() = look { activity -> nodes(activity).filter { it.words().isNotEmpty() && drawn(it) }.map { it.words() to it.positionInRoot } }

    private fun onScreen(words: String) = look { activity -> nodes(activity).any { words in it.words() && drawn(it) } }

    private fun drawn(node: SemanticsNode) = node.layoutInfo.isPlaced && !node.boundsInRoot.isEmpty

    private fun sayingCancel(): List<String> = find(SemanticsMatcher("anything") { true }).flatMap { node ->
        val config = node.config
        listOfNotNull(
            node.words(), node.typed(), node.label(), config.getOrNull(SemanticsProperties.StateDescription),
            config.getOrNull(SemanticsProperties.PaneTitle),
            config.getOrNull(SemanticsActions.OnClick)?.label, config.getOrNull(SemanticsActions.OnLongClick)?.label,
        ) + config.getOrNull(SemanticsActions.CustomActions).orEmpty().map { it.label }
    }.filter { it.contains("cancel", ignoreCase = true) }

    private fun spoken(label: String) = SemanticsMatcher("spoken \"$label\"") { it.label() == label }

    private fun showing(words: String) = SemanticsMatcher("showing \"$words\"") { words in it.words() }

    // an index sort is a tab: its selected state is set, true or false.
    private fun tab(name: String) = SemanticsMatcher("the index's $name sort") {
        SemanticsProperties.Selected in it.config && (it.label() == name || it.label().startsWith("$name, "))
    }

    // a node's config is fixed when the node is read, so it can be read here; where a node is drawn is read in [look].
    private fun find(matcher: SemanticsMatcher) = look { activity -> nodes(activity).filter(matcher::matches) }

    private fun one(matcher: SemanticsMatcher): SemanticsNode {
        val found = find(matcher)
        assertEquals("nodes ${matcher.description}", 1, found.size)
        return found.single()
    }

    // a tap at the middle of the one node's visible part, as a finger: through the input system, so it lands on whatever
    // is drawn there.
    private fun click(matcher: SemanticsMatcher) {
        waitFor(matcher.description) { find(matcher).size == 1 }
        val at = onScreenCentre(matcher)
        val down = SystemClock.uptimeMillis()
        touch(down, MotionEvent.ACTION_DOWN, at)
        SystemClock.sleep(50)
        touch(down, MotionEvent.ACTION_UP, at)
    }

    private fun onScreenCentre(matcher: SemanticsMatcher): Offset = look { activity ->
        val bounds = nodes(activity).single(matcher::matches).boundsInWindow
        check(!bounds.isEmpty) { "${matcher.description} is not on screen" }
        val window = IntArray(2).also { checkNotNull(activity).window.decorView.getLocationOnScreen(it) }
        bounds.center + Offset(window[0].toFloat(), window[1].toFloat())
    }

    private fun touch(down: Long, action: Int, at: Offset) {
        val event = MotionEvent.obtain(down, SystemClock.uptimeMillis(), action, at.x, at.y, 0).apply { source = InputDevice.SOURCE_TOUCHSCREEN }
        check(instrumentation.uiAutomation.injectInputEvent(event, true)) { "the input system refused a touch at $at" }
        event.recycle()
    }

    // time.

    private fun waitFor(what: String, millis: Long = 10_000, until: Long? = null, fact: () -> Boolean) {
        val deadline = until ?: (SystemClock.elapsedRealtime() + millis)
        while (!fact()) {
            if (SystemClock.elapsedRealtime() >= deadline) fail("still not so after ${if (until == null) "$millis ms" else "the deadline"}: $what")
            SystemClock.sleep(50)
        }
    }

    // [check] holds at every look until [until] on the elapsed clock.
    private fun holds(until: Long, check: () -> Unit) {
        do {
            check()
            SystemClock.sleep(50)
        } while (SystemClock.elapsedRealtime() < until)
    }

    // waits until [where] reads the same for 500 ms.
    private fun settle(what: String, where: () -> Any?) {
        var last: Any? = null
        var since = SystemClock.elapsedRealtime()
        waitFor("$what to come to rest", millis = 15_000) {
            val now = where()
            if (now != last) {
                last = now
                since = SystemClock.elapsedRealtime()
            }
            SystemClock.elapsedRealtime() - since >= 500
        }
    }
}

private fun SemanticsNode.label() = config.getOrNull(SemanticsProperties.ContentDescription)?.joinToString() ?: ""

private fun SemanticsNode.words() = config.getOrNull(SemanticsProperties.Text)?.joinToString("\n") { it.text } ?: ""

private fun SemanticsNode.typed() = config.getOrNull(SemanticsProperties.EditableText)?.text ?: ""

private fun SemanticsNode.state() = config.getOrNull(SemanticsProperties.StateDescription)

// a read-only compose field, either kind, offers no SetText and is not editable (foundation 1.11.3). words drawn in the
// field's place are no field: they carry no EditableText, so `typed()` reads them as empty.
private fun SemanticsNode.readOnly() = SemanticsActions.SetText !in config && config.getOrNull(SemanticsProperties.IsEditable) != true
