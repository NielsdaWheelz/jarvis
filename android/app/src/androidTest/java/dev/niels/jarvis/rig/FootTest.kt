package dev.niels.jarvis.rig

import android.os.SystemClock
import android.view.Choreographer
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
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipe
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.MainActivity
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
 */
class FootTest {
    @get:Rule val rig = Rig()
    private lateinit var app: ActivityScenario<MainActivity>
    private val density = InstrumentationRegistry.getInstrumentation().targetContext.resources.displayMetrics.density

    // test 7: a send whose PUT the server holds 2 s, seen at every frame from the press.

    @Test fun theWordsStayInTheFieldReadOnlyWhileThePutIsHeld() {
        val send = sendWithThePutHeldTwoSeconds()
        val held = send.looks.filter { it.atMillis in send.put.atMillis..send.put.atMillis + 1_800 }
        assertTrue("frames while the PUT was held: ${held.size}", held.size >= 10)
        for (look in held) {
            val at = "at +${look.atMillis - send.put.atMillis} ms"
            assertEquals("the field's words $at", send.words, look.field)
            assertTrue("the field is editable $at", look.readOnly)
            // copy: the state is spoken `sending` in flight; the visible `sending…` waits 400 ms.
            if (look.atMillis > send.put.atMillis + 400) assertEquals("the field's state $at", "sending", look.state)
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
        val tops = drawn.map { it.rows.single() }
        val place = tops.last()
        assertTrue(
            "the row was first drawn at y ${tops.first()} and rests at y $place: it did not translate in from the foot",
            tops.first() > place + 4 * density,
        )
        for ((before, after) in tops.zipWithNext()) {
            assertTrue("the row moved down, from y $before to y $after: more than one translation ($tops)", after <= before + 1)
        }
        // the spec's 300 ms, plus 150 ms: three frames at the ~22 frames a second measured on this host.
        val took = drawn[tops.indexOfLast { abs(it - place) > 1 } + 1].atMillis - drawn.first().atMillis
        assertTrue("the translation took $took ms ($tops)", took <= 450)
    }

    @Test fun withAnimatorScaleZeroTheRowIsNotTranslated() {
        val send = sendWithThePutHeldTwoSeconds(Display(animatorScale = 0f))
        val tops = send.looks.filter { it.rows.size == 1 }.map { it.rows.single() }
        assertTrue("no row showed the words after the receipt", tops.isNotEmpty())
        for (top in tops) assertEquals("a y of the row at animator scale 0, against where it rests ($tops)", tops.last(), top, 1f)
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
        assertEquals("the first receipt check's answer", 503, rig.journal.first { it.path.startsWith("/api/submissions/") }.served?.status)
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

    @Test fun docketTapsCycleThroughTheOwedRowsOffScreen() {
        startOnTheOwedReply()
        val offScreen = owed.keys.filterNot(::onScreen).toSet()
        val reached = mutableListOf<String>()
        repeat(3) {
            waitFor("the docket naming an owed row off screen") { find(docket).size == 1 && !onScreen(docketRow()) }
            val row = docketRow()
            click(docket)
            waitFor("tap ${reached.size + 1} reaching $row", millis = 5_000) { onScreen(row) }
            reached += row
        }
        assertEquals("the rows the first two taps reached, of those off screen at the start: $reached", offScreen, reached.take(2).toSet())
    }

    @Test fun theDocketIsAbsentWithTheKeyboardUp() {
        startOnTheOwedReply()
        click(spoken("to jarvis"))
        waitFor("the keyboard up", millis = 15_000) { keyboardUp() }
        holds(until = SystemClock.elapsedRealtime() + 3_000) {
            assertTrue("the keyboard fell", keyboardUp())
            assertEquals("docket rows with the keyboard up", 0, find(docket).size)
        }
        Espresso.closeSoftKeyboard()
        waitFor("the docket back with the keyboard down", millis = 5_000) { find(docket).size == 1 }
    }

    @Test fun theDocketIsAbsentOnHours() {
        startOnTheOwedReply()
        leaf("hours")
        // hours' own owed rows are spoken in the docket's form (hours/copy.md). no copy row tells the two apart, so
        // the docket is caught by what hours cannot say: the several form, or a row that no todo follows (owed
        // rows come before the todos, spec §3; the foot comes after the page).
        val todos = SemanticsMatcher("a todo row") { node -> titles.any { node.label().startsWith("$it, ") } }
        holds(until = SystemClock.elapsedRealtime() + 3_000) {
            val lowest = find(todos).filter(::drawn).maxOfOrNull { it.positionInRoot.y }
            for (node in find(docket)) {
                assertFalse("a docket row on hours, in its several form: ${node.label()}", Regex("^needs a reply, \\d+ of \\d+").containsMatchIn(node.label()))
                assertTrue("a docket row on hours below every todo: ${node.label()}", lowest != null && node.positionInRoot.y < lowest)
            }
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
            Espresso.pressBack()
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

    @Test fun ownerWorkWordsAppearInTheTail() {
        app = rig.start("conversation/tail-says-owner-work")
        for (words in listOf("reading mail", "updating the calendar")) {
            waitFor("the tail saying $words", millis = 12_000) { find(showing(words)).isNotEmpty() }
            val shown = find(showing(words))
            assertEquals("nodes showing $words", 1, shown.size)
            // the tail ends the stream: it follows the owner's pending request.
            val request = one(showing("check my mail for the journal’s reply and put the new deadline in my calendar"))
            assertTrue("$words is not below the owner's pending request", shown.single().positionInRoot.y >= request.positionInRoot.y + request.size.height)
        }
    }

    @Test fun ownerWorkWordsNeverAppearInTheHead() {
        app = rig.start("conversation/tail-says-owner-work")
        waitFor("the head spoken jarvis is reading mail for you", millis = 12_000) { find(spoken("jarvis is reading mail for you")).size == 1 }
        val head = one(spoken("jarvis is reading mail for you")).boundsInRoot
        assertEquals("words reading mail inside the head", 0, find(showing("reading mail")).count { head.overlaps(it.boundsInRoot) })
        leaf("hours")
        var calendarAt = 0L
        waitFor("the head spoken jarvis is updating the calendar for you, and 3 s more", millis = 15_000) {
            assertEquals("nodes on hours showing reading mail", 0, find(showing("reading mail")).size)
            assertEquals("nodes on hours showing updating the calendar", 0, find(showing("updating the calendar")).size)
            if (calendarAt == 0L && find(spoken("jarvis is updating the calendar for you")).isNotEmpty()) calendarAt = SystemClock.elapsedRealtime()
            calendarAt != 0L && SystemClock.elapsedRealtime() >= calendarAt + 3_000
        }
    }

    // test 18, the conversation's half (shell/recreation: the owed day, placed at its boundary before 14:05).

    @Test fun recreationRestoresTheScrollAnchor() {
        app = rig.start("shell/recreation")
        val reply = "thursday is free after two."
        waitFor("the conversation showing the 14:05 reply") { onScreen(reply) }
        settle("the first placement") { layout() }
        val placed = tops()
        // from the 14:05 reply's words toward older rows.
        rig.compose.onNode(showing(reply), useUnmergedTree = true).performTouchInput { swipe(center, center + Offset(0f, 900f), 600) }
        settle("the drag") { layout() }
        val dragged = tops()
        val (anchor, top) = dragged.entries.firstOrNull { (words, y) -> placed[words]?.let { abs(it - y) > 100 } ?: true }
            ?: run { fail("the drag moved no row of the owed day: placed $placed, dragged $dragged"); return }
        app.recreate()
        waitFor("$anchor on screen after recreation") { onScreen(anchor) }
        settle("the restored conversation") { layout() }
        assertEquals("the y of \"$anchor\" after recreation", top, tops().getValue(anchor), 2 * density)
    }

    @Test fun recreationRestoresTheDraft() {
        app = rig.start("shell/recreation")
        val words = "ask marta whether the methods seminar can have room 204"
        type(words)
        app.recreate()
        waitFor("the field after recreation") { find(spoken("to jarvis")).size == 1 }
        waitFor("the draft in the field after recreation", millis = 5_000) { one(spoken("to jarvis")).typed() == words }
    }

    // the scenarios.

    private class Send(val words: String, val put: Request, val looks: List<Look>)

    private class Look(val atMillis: Long, val fields: Int, val field: String, val readOnly: Boolean, val state: String?, val rows: List<Float>)

    private fun sendWithThePutHeldTwoSeconds(display: Display = Display()): Send {
        rig.after("PUT /api/messages/*", "conversation/send-crosses-at-receipt-sent")
        app = rig.start("conversation/send-crosses-at-receipt", display = display)
        val words = typed("send-crosses-at-receipt")
        type(words)
        // a row is tracked only once nothing else moves: the keyboard down and still.
        Espresso.closeSoftKeyboard()
        waitFor("the keyboard down", millis = 15_000) { !keyboardUp() }
        settle("the foot") { layout() }
        click(spoken("send"))
        // the receipt leaves 2 s after the PUT; the window runs past the presence read (3 s) that follows it.
        val looks = eachFrame(until = SystemClock.elapsedRealtime() + 6_500) { nodes ->
            val fields = nodes.filter { it.label() == "to jarvis" }
            val field = fields.singleOrNull()
            Look(SystemClock.elapsedRealtime(), fields.size, field?.typed() ?: "", field?.readOnly() == true, field?.state(),
                nodes.filter { words in it.words() }.map { it.positionInRoot.y })
        }
        assertEquals("frames without exactly one field", emptyList<Long>(), looks.filter { it.fields != 1 }.map { it.atMillis })
        val puts = rig.journal.filter { it.method == "PUT" }
        assertEquals("PUTs for one send", 1, puts.size)
        return Send(words, puts.single(), looks)
    }

    private fun sendIntoAPutThatNeverAnswers(): Pair<String, Request> {
        app = rig.start("conversation/held-send-and-discard")
        val words = typed("held-send-and-discard")
        type(words)
        // with the keyboard up the rule's reads come about a second apart, too coarse for the 10 s bound.
        Espresso.closeSoftKeyboard()
        click(spoken("send"))
        waitFor("the PUT in the journal") { rig.journal.any { it.method == "PUT" } }
        return words to rig.journal.first { it.method == "PUT" }
    }

    private fun waitForTheHeldDraft() = waitFor("the held draft's send, spoken send again", millis = 60_000) { find(spoken("send again")).size == 1 }

    private fun startOnTheOwedReply() {
        app = rig.start("conversation/docket-cycles-owed")
        waitFor("the conversation, the page at cold start, showing the owed 14:11 reply") { onScreen(referee) }
        assertEquals("owed rows on screen at the first placement; the scenario no longer puts two off screen", listOf(referee), owed.keys.filter(::onScreen))
        waitFor("the docket") { find(docket).size == 1 }
    }

    private fun startTheRound() {
        rig.after("POST /api/shown", "conversation/google-asks-on-every-leaf-shown")
        rig.after("POST $round", "conversation/google-asks-on-every-leaf-answered")
        app = rig.start("conversation/google-asks-on-every-leaf")
    }

    private fun openTheRound() {
        waitFor("the consent line") { find(consentLine).size == 1 }
        click(consentLine)
        waitFor("google's question open", millis = 5_000) { one(consentLine).state() == "expanded" && find(spoken("Allow once")).size == 1 }
    }

    // docket-cycles-owed's owed rows, by words each shows in the stream, and words of the title the docket gives it.
    private val referee = "the referee report is due monday, and nothing is written yet."
    private val owed = mapOf(
        referee to "the referee report is due monday, and nothing is written yet.",
        "gmail hit a problem checking for new mail." to "jarvis’s label is still on the message",
        "calendar operation blocked." to "google’s question expired before you answered",
    )
    private val titles = listOf("renew passport", "reply to the referee", "summary of the three papers")
    private val round = "/api/workspace/approvals/badcddd1-5f99-5df9-b9ad-e94c12adbcbe"
    private val consentLine = spoken("google is waiting")
    private val docket = SemanticsMatcher("the docket's row") { it.label().startsWith("needs a reply") && SemanticsActions.OnClick in it.config }

    private fun docketRow(): String {
        val label = one(docket).label()
        return owed.entries.singleOrNull { label.contains(it.value) }?.key ?: run { fail("the docket names no owed row: $label"); "" }
    }

    private fun posts() = rig.journal.filter { it.method == "POST" && it.path.startsWith("/api/workspace/approvals/") }

    // the app.

    private fun leaf(name: String) {
        Espresso.closeSoftKeyboard()
        click(tab(name))
        waitFor("the $name leaf selected") { selected(name) }
        settle("the $name leaf") { layout() }
    }

    private fun selected(name: String) = find(tab(name)).singleOrNull()?.config?.getOrNull(SemanticsProperties.Selected) == true

    private fun type(words: String) {
        click(spoken("to jarvis"))
        rig.compose.onNode(spoken("to jarvis"), useUnmergedTree = true).performTextInput(words)
        waitFor("the field holding the typed words") { one(spoken("to jarvis")).typed() == words }
    }

    private fun keyboardUp(): Boolean {
        var up = false
        app.onActivity { up = ViewCompat.getRootWindowInsets(it.window.decorView)?.isVisible(WindowInsetsCompat.Type.ime()) == true }
        return up
    }

    private fun typed(scenario: String) = InstrumentationRegistry.getInstrumentation().context.assets
        .open("conversation/scenarios/$scenario/typed.txt").use { it.readBytes().decodeToString() }

    // the tree.

    // the rule's reads wait for an idle sync: 15 to 100 ms apart here, about a second apart with the keyboard up.
    // too coarse for a 300 ms crossing. this reads the app's own unmerged tree on the main thread at every frame until
    // [until], one whole read per frame, so a frame never falls between the field and the rows. [read] must not
    // throw: it runs on the app's thread.
    private fun <T> eachFrame(until: Long, read: (List<SemanticsNode>) -> T): List<T> {
        val seen = mutableListOf<T>()
        val done = CountDownLatch(1)
        app.onActivity { activity ->
            val root = checkNotNull(composeRoot(activity.window.decorView)) { "no compose root in the activity" }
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

    // the y of each of the owed day's owner rows and progress notes that is drawn.
    private fun tops(): Map<String, Float> = recreationRows.mapNotNull { words ->
        find(showing(words)).firstOrNull(::drawn)?.let { words to it.positionInRoot.y }
    }.toMap()

    private val recreationRows = listOf(
        "how long will the referee report take?",
        "pull the three papers into drive and summarise them for me tomorrow.",
        "copying the three papers into drive.",
        "why does fit_ddm.py crash on the new session data?",
        "find me a direct morning flight to lisbon for the workshop on 9 december.",
        "can you move thursday’s seminar and tell marta?",
        "checking thursday's calendar and marta's last note.",
        "thursday is free after two.",
    )

    // every drawn text and where it is: what moves while a leaf settles or a list scrolls.
    private fun layout() = find(SemanticsMatcher("any words") { it.words().isNotEmpty() }).filter(::drawn).map { it.words() to it.positionInRoot }

    private fun onScreen(words: String) = find(showing(words)).any(::drawn)

    private fun drawn(node: SemanticsNode) = node.layoutInfo.isPlaced && !node.boundsInRoot.isEmpty

    private fun sayingCancel(): List<String> = find(SemanticsMatcher("anything") { true }).flatMap { node ->
        val config = node.config
        listOfNotNull(
            node.words(), node.label(), config.getOrNull(SemanticsProperties.StateDescription),
            config.getOrNull(SemanticsActions.OnClick)?.label, config.getOrNull(SemanticsActions.OnLongClick)?.label,
        ) + config.getOrNull(SemanticsActions.CustomActions).orEmpty().map { it.label }
    }.filter { it.contains("cancel", ignoreCase = true) }

    private fun spoken(label: String) = SemanticsMatcher("spoken \"$label\"") { it.label() == label }

    private fun showing(words: String) = SemanticsMatcher("showing \"$words\"") { words in it.words() }

    // an index sort is a tab: its selected state is set, true or false.
    private fun tab(name: String) = SemanticsMatcher("the index's $name sort") {
        SemanticsProperties.Selected in it.config && (it.label() == name || it.label().startsWith("$name, "))
    }

    private fun find(matcher: SemanticsMatcher) = rig.compose.onAllNodes(matcher, useUnmergedTree = true).fetchSemanticsNodes()

    private fun one(matcher: SemanticsMatcher): SemanticsNode {
        val found = find(matcher)
        assertEquals("nodes ${matcher.description}", 1, found.size)
        return found.single()
    }

    private fun click(matcher: SemanticsMatcher) {
        waitFor(matcher.description) { find(matcher).size == 1 }
        rig.compose.onNode(matcher, useUnmergedTree = true).performClick()
    }

    // time.

    private fun waitFor(what: String, millis: Long = 10_000, until: Long? = null, fact: () -> Boolean) =
        rig.compose.waitUntil(what, until?.let { (it - SystemClock.elapsedRealtime()).coerceAtLeast(0) } ?: millis) { fact() }

    // [check] holds at every look until [until] on the elapsed clock; waitUntil paces the looks.
    private fun holds(until: Long, check: () -> Unit) =
        rig.compose.waitUntil("the window to close", until - SystemClock.elapsedRealtime() + 10_000) {
            check()
            SystemClock.elapsedRealtime() >= until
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

// no edit action and not editable: a read-only field, or words drawn in its place.
private fun SemanticsNode.readOnly() = SemanticsActions.SetText !in config && config.getOrNull(SemanticsProperties.IsEditable) != true
