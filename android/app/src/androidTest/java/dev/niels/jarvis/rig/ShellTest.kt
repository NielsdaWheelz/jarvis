package dev.niels.jarvis.rig

import android.os.SystemClock
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasAnyAncestor
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isHeading
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.espresso.intent.Intents
import dev.niels.jarvis.AccessLoginActivity
import dev.niels.jarvis.MainActivity
import java.time.Instant
import java.time.ZoneId
import java.time.format.DateTimeFormatter
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * the shell's share of docs/issues/page-and-foot.md §10: tests 1, 2, 13, 20 and 22, the head's half of 14 and
 * the page and trail of 18. each finds what copy.md says is shown or spoken, and nothing else.
 */
class ShellTest {
    @get:Rule val rig = Rig()

    // §10.1: cold start is the conversation; the three index nodes are labelled hours, conversation, shelf; no
    // node says back or refresh.

    @Test fun coldStartIsTheConversation() {
        rig.start("shell/cold-start")
        awaitConversation()
    }

    @Test fun theIndexIsHoursConversationShelf() {
        rig.start("shell/cold-start")
        rig.compose.waitUntil("the index shows its tabs", 10_000) { nodes(isTab).size >= 3 }
        assertEquals(listOf("hours", "conversation", "shelf"), nodes(isTab).sortedBy { it.boundsInRoot.left }.map(::label))
    }

    @Test fun noNodeSaysBackOrRefresh() {
        rig.start("shell/cold-start")
        rig.compose.waitUntil("the first conversation and presence reads", 10_000) {
            rig.journal.any { it.toString() == "GET /api/messages" && it.served?.status == 200 } &&
                rig.journal.any { it.toString() == "GET /api/presence" && it.served != null }
        }
        // what the first reads drew, and past one presence poll (3s) what it redrew. the head is always there, so an
        // empty tree does not pass.
        during(4_000) {
            assertTrue("the head says jarvis", nodes(shows("jarvis")).isNotEmpty())
            assertEquals(emptyList<String>(), sayings(Regex("""\b(back|refresh)\b""", RegexOption.IGNORE_CASE)))
        }
    }

    // §10.2: hours → shelf → back is conversation; back again leaves.

    @Test fun hoursThenShelfThenBackIsTheConversation() {
        rig.start("shell/leaves-and-back")
        leafTo("hours")
        leafTo("shelf")
        Espresso.pressBack()
        awaitConversation()
    }

    @Test fun backAgainLeaves() {
        val scenario = rig.start("shell/leaves-and-back")
        leafTo("hours")
        leafTo("shelf")
        Espresso.pressBack()
        awaitConversation()
        Espresso.pressBackUnconditionally()
        awaitLeft(scenario)
    }

    // §10.13: three failed presence reads show "last heard"; a success clears it. stale-presence answers 200,
    // 503, 503, 503, then a 304 held 1.5s, repeating.

    @Test fun threeFailedPresenceReadsShowLastHeard() {
        rig.start("shell/stale-presence")
        rig.compose.waitUntil("two failed presence reads", 15_000) { failedPresenceReads() >= 2 }
        // the tree is read before the journal, so a tree read while the journal still shows two failures was
        // drawn before the third arrived.
        rig.compose.waitUntil("the third failed presence read", 10_000) {
            val stale = sayings(lastHeard)
            val legend = nodes(hasText("from mail · reading mail")).isNotEmpty()
            if (failedPresenceReads() >= 3) return@waitUntil true
            assertEquals("after two failed reads", emptyList<String>(), stale)
            assertTrue("after two failed reads the head still reads from mail · reading mail", legend)
            false
        }
        val heard = clockAt(presenceReads().first { it.served?.status == 200 }.atMillis)
        awaitHead("jarvis, last heard $heard", legend = "last heard $heard")
    }

    @Test fun aPresenceSuccessClearsLastHeard() {
        rig.start("shell/stale-presence")
        rig.compose.waitUntil("the head reads last heard", 20_000) { sayings(lastHeard).isNotEmpty() }
        // only the fifth read's answer can clear it, and the rig sends that answer 1.5s after the read arrives. the tree
        // is read before the journal and the clock, so a clear seen here was drawn no later than the clock reads.
        rig.compose.waitUntil("last heard clears", 10_000) {
            if (sayings(lastHeard).isNotEmpty()) return@waitUntil false
            val fifth = presenceReads().firstOrNull { it.served?.index == 4 }
            assertTrue(
                "last heard cleared before the fifth read was answered",
                fifth != null && SystemClock.elapsedRealtime() >= fifth.atMillis + 1_500,
            )
            true
        }
        awaitHead("from mail, jarvis is reading mail", legend = "from mail · reading mail")
        // past one more poll: the 304s that follow keep it clear.
        during(3_500) { assertEquals(emptyList<String>(), sayings(lastHeard)) }
    }

    // §10.14, the head's half: each 0126 mark and legend renders from its fixture; idle shows no mark. the mark
    // is drawn; what the tree holds of it is the head's spoken sentence (shell/copy.md, head).

    @Test fun idleShowsNoMark() {
        rig.start("shell/presence-idle")
        rig.compose.waitUntil("the first presence read", 10_000) { presenceReads().any { it.served?.status == 200 } }
        // idle reads as before any read, so the claim is that the answer changes nothing: watched past one poll.
        during(4_000) { assertHead("jarvis", legend = null) }
    }

    @Test fun receivedShowsItsMarkAndNoLegend() =
        head("presence-received", "jarvis has received your message", legend = null)

    @Test fun ownerReadingMailShowsItsMarkAndNoLegend() =
        head("presence-owner-working", "jarvis is reading mail for you", legend = null)

    @Test fun ownerThinkingShowsItsMarkAndNoLegend() =
        head("presence-owner-thinking", "jarvis is thinking about your message", legend = null)

    @Test fun ownerOtherWorkShowsItsMarkAndNoLegend() =
        head("presence-owner-other", "jarvis is working on your message", legend = null)

    @Test fun quietMailShowsItsMarkAndLegend() =
        head("presence-quiet-mail", "from mail, jarvis is reading mail", legend = "from mail · reading mail")

    @Test fun quietThinkingShowsItsMarkAndLegend() =
        head("presence-quiet-thinking", "from mail, jarvis is thinking", legend = "from mail · thinking")

    @Test fun quietTodoShowsItsMarkAndLegend() =
        head("presence-quiet-todo", "from your todos, jarvis is updating todos", legend = "from your todos · updating todos")

    @Test fun quietResultShowsItsMarkAndLegend() = head(
        "presence-quiet-result", "after a result came back, jarvis is writing to drive",
        legend = "a result came back · writing to drive",
    )

    @Test fun quietUntriggeredShowsItsMarkAndLegend() =
        head("presence-quiet-untriggered", "jarvis is checking the calendar, unprompted", legend = "checking the calendar")

    @Test fun workersShowTheirMarkAndLegend() =
        head("presence-workers", "jarvis has 2 workers running", legend = "2 workers running")

    @Test fun oneWorkerShowsItsMarkAndLegend() =
        head("presence-one-worker", "jarvis has 1 worker running", legend = "1 worker running")

    @Test fun owedShowsItsMarkAndLegend() =
        head("presence-owed", "jarvis is waiting on you", legend = "waiting on you")

    @Test fun owedToGoogleShowsTheOwedMarkAndLegend() =
        head("presence-owed-google", "jarvis is waiting on you", legend = "waiting on you")

    @Test fun outOfQuotaShowsItsMarkAndReset() = head(
        "presence-standby-quota", "jarvis is out of quota, reset reported 1 december 09:00",
        legend = "out of quota · reset reported 1 dec 09:00",
    )

    @Test fun outOfQuotaWithNoResetShowsItsMarkAndLegend() =
        head("presence-standby-quota-unknown", "jarvis is out of quota", legend = "out of quota")

    @Test fun unreachableModelShowsItsMarkAndLegend() =
        head("presence-standby-unavailable", "jarvis can't reach the model", legend = "can't reach the model")

    @Test fun retryingShowsItsMarkAndNextTry() =
        head("presence-retrying", "jarvis is retrying, next try 14:41", legend = "next try 14:41")

    @Test fun pausedShowsItsMarkAndLegend() =
        head("presence-paused", "jarvis is paused", legend = "paused")

    // stale with a time is test 13's; stale never heard is the signed-out phone's head.
    @Test fun staleNeverHeardSaysNotHeardYet() {
        rig.start("shell/signed-out", session = false)
        awaitHead("jarvis, not heard yet", legend = "not heard yet")
    }

    // §10.18, the shell's half: recreation restores page and trail; a saved page never disagrees with the trail.

    @Test fun recreationRestoresThePage() {
        val scenario = rig.start("shell/recreation")
        leafTo("hours")
        rig.compose.waitUntil("hours settles: the conversation leaves composition", 5_000) { !conversationComposed() }
        scenario.recreate()
        awaitShown("hours")
        // past the pager's settle (467ms measured) and a frame of restored state.
        during(2_000) {
            assertEquals("hours", shown())
            assertFalse("the conversation is composed under hours", conversationComposed())
        }
    }

    @Test fun recreationRestoresTheTrail() {
        // a cold link to the table opens as [Home, Message(reply), table] (§5.2); back leaves [Home, Message].
        // recreation from that trail, not from the launching link, raises no plate and leaves on the second back.
        val scenario = rig.start("shell/recreation", link = tableLink)
        // a plate is told by what the shell owns, not by its title, which is its unit's: the head is drawn and the
        // index is hidden (§3), and the plate read its reply.
        rig.compose.waitUntil("the link raises a plate", 10_000) {
            nodes(headInAnyState).isNotEmpty() && nodes(indexTab).isEmpty() &&
                rig.journal.any { it.toString() == "GET /api/messages/$tableReply" && it.served?.status == 200 }
        }
        // the reply is then a loaded row, so the message under the plate is the conversation, not a plate of its own.
        rig.compose.waitUntil("the conversation is read", 10_000) {
            rig.journal.any { it.toString() == "GET /api/messages" && it.served?.status == 200 }
        }
        Espresso.pressBack()
        awaitConversation()
        scenario.recreate()
        awaitConversation()
        // a plate raised again from the launching link would hide the index.
        during(2_000) { assertEquals("conversation", shown()) }
        Espresso.pressBackUnconditionally()
        during(1_500) {
            assertEquals("the first back after recreation", Lifecycle.State.RESUMED, scenario.state)
            assertEquals("conversation", shown())
        }
        Espresso.pressBackUnconditionally()
        awaitLeft(scenario)
    }

    @Test fun aSavedPageNeverDisagreesWithTheTrail() {
        val scenario = rig.start("shell/recreation")
        awaitConversation()
        val atRest = rowLefts()
        val pageWidth = rig.compose.onRoot().fetchSemanticsNode().size.width
        // held on a row of plain prose, so no wide block that scrolls sideways can take the drag from the pager.
        val prose = rows.filterNot(besideAWideBlock::contains).firstNotNullOfOrNull { nodes(shows(it)).firstOrNull(::inView) }
        checkNotNull(prose) { "no row of plain prose is in view" }
        // a swipe toward hours held past half a page: the pager's own page turns to hours, while the trail, which
        // changes only when a swipe settles, still names the conversation. recreation comes before any release.
        rig.compose.onRoot().performTouchInput {
            down(Offset(width * .2f, prose.boundsInRoot.center.y))
            repeat(10) { moveBy(Offset(width * .06f, 0f)) }
        }
        rig.compose.waitUntil("the drag carries the conversation more than half a page", 5_000) {
            rowLefts().any { (row, left) -> atRest[row]?.let { left - it > pageWidth / 2f } == true }
        }
        scenario.recreate()
        awaitConversation()
        // the trail's page, at rest: a pager left on its own saved page, or part way to it, moves every row.
        during(2_000) {
            assertEquals("conversation", shown())
            val lefts = rowLefts()
            assertTrue(
                "no row lies where it lay before the drag: $atRest, now $lefts",
                lefts.any { (row, left) -> atRest[row]?.let { abs(left - it) < 1f } == true },
            )
        }
    }

    // §10.20: with no session, one login intent without a tap; returned without a session, the page says signed
    // out with exit, and resuming records no second intent; exit records one. a 426 shows the update words and
    // no control.

    @Test fun noSessionStartsTheLoginOnceWithoutATap() {
        rig.start("shell/signed-out", session = false)
        rig.compose.waitUntil("the login activity starts by itself", 10_000) { logins() >= 1 }
        // past one presence poll (3s): the stub answered at once, so nothing is in front to wait for.
        during(4_000) { assertEquals("login intents", 1, logins()) }
    }

    @Test fun aReturnWithoutASessionSaysSignedOutWithExit() {
        val scenario = rig.start("shell/signed-out", session = false)
        returnFromLogin(scenario)
        awaitSignedOut()
    }

    @Test fun resumingAfterTheReturnRecordsNoSecondLogin() {
        val scenario = rig.start("shell/signed-out", session = false)
        returnFromLogin(scenario)
        awaitSignedOut()
        during(4_000) { assertEquals("login intents after the return", 1, logins()) }
        stopAndResume(scenario)
        during(4_000) { assertEquals("login intents after a second resume", 1, logins()) }
    }

    @Test fun exitRecordsOneLogin() {
        val scenario = rig.start("shell/signed-out", session = false)
        returnFromLogin(scenario)
        awaitSignedOut()
        rig.compose.onNode(signIn).performClick()
        rig.compose.waitUntil("exit starts the login", 5_000) { logins() >= 2 }
        during(4_000) { assertEquals("login intents after one exit", 2, logins()) }
    }

    @Test fun aViewerUpdateShowsTheUpdateWords() {
        rig.start("shell/update-required")
        rig.compose.waitUntil("the page says update jarvis to continue", 10_000) { nodes(hasText(updateWords)).isNotEmpty() }
    }

    @Test fun aViewerUpdateShowsNoControl() {
        rig.start("shell/update-required")
        rig.compose.waitUntil("the page says update jarvis to continue", 10_000) { nodes(hasText(updateWords)).isNotEmpty() }
        // the foot stays (§3): the index and the composer are its controls. head, page and the foot's upper rows
        // lie above the composer's field; in this scenario only the page could put a control there.
        during(4_000) { assertEquals("controls above the foot's field", emptyList<String>(), controlsAboveTheField()) }
    }

    // §10.22: a failed drive read shows its words and again; again re-reads. drive-fails-then-answers answers
    // my drive 502 drive_unavailable, then thirty rows.

    @Test fun aFailedDriveReadShowsItsWordsAndAgain() {
        rig.start("shelf/drive-fails-then-answers", link = "/files")
        awaitDriveFailure()
    }

    @Test fun againReReadsTheListing() {
        rig.start("shelf/drive-fails-then-answers", link = "/files")
        awaitDriveFailure()
        // a listing is never polled (§5.4): past one poll nothing reads it again unpressed, so the next read is the press's.
        during(4_000) { assertEquals("my drive reads before again", 1, myDriveReads().size) }
        val pressed = SystemClock.elapsedRealtime()
        rig.compose.onNode(tryAgain).performClick()
        rig.compose.waitUntil("again reads my drive again", 5_000) { myDriveReads().any { it.atMillis >= pressed } }
        rig.compose.waitUntil("the second answer replaces the failure", 10_000) {
            nodes(hasText(driveFailed)).isEmpty() && nodes(shows("expenses, november")).isNotEmpty()
        }
    }

    // a phrase from every row of the answered and owed days but the 14:05 reply's first line, which hours shows as
    // its owed row's title: wherever the conversation is scrolled, one of them is on it, and none is on hours.
    private val rows = listOf(
        "how long will the referee report take?",
        "about three hours. the manuscript is 31 pages",
        "pull the three papers into drive and summarise them",
        "copying the three papers into drive.",
        "done. the three papers are in",
        "why does fit_ddm.py crash on the new session data?",
        "the new sessions have 14 trials with no response.",
        "find me a direct morning flight to lisbon",
        "two direct morning flights on wednesday 9 december",
        "the 07:10 lands before the opening session",
        "i need one detail: which flight, the 07:10 or the 09:40?",
        "the 07:10, please.",
        "noted: tp 1351 at 07:10",
        "can you move thursday’s seminar and tell marta?",
        "checking thursday's calendar and marta's last note.",
        "i need one detail: should the note go to the whole reading group",
        "only marta.",
        "done. the note goes only to marta, and it waits in your gmail drafts.",
    )

    // the 09:12 reply, and the flight table in it.
    private val tableReply = "601f6ea4-c1fa-55e6-aa1b-e01af6bd6c23"
    private val tableLink = "/m/$tableReply/table/1/d89045d2f5f156e7c46305b3284594501b9a1fc926efe093fa234e0cef952fed"
    private val updateWords = "update jarvis to continue"
    private val driveFailed = "google drive did not answer"
    private val lastHeard = Regex("last heard")
    private val isTab = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)
    private val pressable = hasClickAction() or SemanticsMatcher.keyIsDefined(SemanticsActions.OnLongClick) or
        SemanticsMatcher.keyIsDefined(SemanticsActions.CustomActions)
    private val signIn = hasContentDescription("sign in") and hasClickAction()
    private val tryAgain = hasContentDescription("try again") and hasClickAction()
    private val headInAnyState = isHeading() and hasContentDescription("jarvis", substring = true)
    private val indexTab = isTab and SemanticsMatcher("an index tab") { leafOf(label(it)) in setOf("hours", "conversation", "shelf") }

    // rows of messages that also hold a wide block (the code block, the flight table), which scrolls sideways under a drag.
    private val besideAWideBlock = setOf(
        "the new sessions have 14 trials with no response.",
        "two direct morning flights on wednesday 9 december",
        "the 07:10 lands before the opening session",
        "i need one detail: which flight, the 07:10 or the 09:40?",
    )

    private fun head(scenario: String, spoken: String, legend: String?) {
        rig.start("shell/$scenario")
        awaitHead(spoken, legend)
    }

    private fun headSaying(spoken: String) = hasContentDescription(spoken) and isHeading()

    private fun awaitHead(spoken: String, legend: String?) {
        rig.compose.waitUntil("the head is spoken \"$spoken\"", 10_000) { nodes(headSaying(spoken)).isNotEmpty() }
        assertHead(spoken, legend)
    }

    // the head is one read-only heading node spoken as its state's sentence; its words are the wordmark and the legend.
    private fun assertHead(spoken: String, legend: String?) {
        val heads = nodes(headSaying(spoken))
        assertEquals("heading nodes spoken \"$spoken\"", 1, heads.size)
        val words = heads.single().config.getOrNull(SemanticsProperties.Text).orEmpty().map { it.text }
            .filter { it.isNotBlank() && it != "jarvis" }
        if (legend == null) assertEquals("the head's words beside the wordmark", emptyList<String>(), words)
        else assertTrue("the head shows \"$legend\" among $words", legend in words)
        val inside = nodes(pressable and (headSaying(spoken) or hasAnyAncestor(headSaying(spoken))))
        assertEquals("pressable things in the head", emptyList<String>(), inside.map { said(it).joinToString(" / ") })
    }

    private fun tab(leaf: String) = isTab and SemanticsMatcher("the $leaf tab") { node -> label(node).let(::leafOf) == leaf }

    private fun label(node: SemanticsNode) = node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().joinToString()

    // `conversation, {n} new` is the conversation's tab while anything is new (shell/copy.md, index).
    private fun leafOf(label: String) = if (Regex("conversation(, [1-9][0-9]* new)?").matches(label)) "conversation" else label

    // the one selected index tab's leaf; null unless exactly one is selected.
    private fun shown(): String? =
        nodes(indexTab).filter { it.config.getOrNull(SemanticsProperties.Selected) == true }.singleOrNull()?.let { leafOf(label(it)) }

    private fun awaitShown(leaf: String) = rig.compose.waitUntil("$leaf is the one selected tab", 10_000) { shown() == leaf }

    private fun leafTo(leaf: String) {
        rig.compose.waitUntil("the index offers $leaf", 10_000) { nodes(tab(leaf)).isNotEmpty() }
        rig.compose.onNode(tab(leaf)).performClick()
        awaitShown(leaf)
    }

    // only the shown leaf is composed: a row of the conversation in the tree means the conversation is on the page.
    private fun conversationComposed() = nodes(rows.map(::shows).reduce { a, b -> a or b }).isNotEmpty()

    private fun awaitConversation() =
        rig.compose.waitUntil("the conversation is the shown leaf", 10_000) { shown() == "conversation" && conversationComposed() }

    // the left edge of each conversation row in view, its leftmost node found by its words: it moves only with the pager.
    private fun rowLefts(): Map<String, Float> = rows.mapNotNull { row ->
        nodes(shows(row)).filter(::inView).minOfOrNull { it.positionInRoot.x }?.let { row to it }
    }.toMap()

    // placed, and some of it inside the window: a row composed ahead of the scroll is neither.
    private fun inView(node: SemanticsNode) = node.layoutInfo.isPlaced && node.boundsInRoot.height > 0f

    private fun awaitLeft(scenario: ActivityScenario<MainActivity>) =
        rig.compose.waitUntil("back leaves the app", 5_000) { !scenario.state.isAtLeast(Lifecycle.State.STARTED) }

    private fun returnFromLogin(scenario: ActivityScenario<MainActivity>) {
        rig.compose.waitUntil("the login activity starts by itself", 10_000) { logins() >= 1 }
        stopAndResume(scenario)
    }

    // the stub answered at once and covered nothing. the real login is opaque and started by startActivity
    // (Access.kt), so leaving it, like leaving the app, stops this activity: onStop, then onStart and onResume.
    private fun stopAndResume(scenario: ActivityScenario<MainActivity>) {
        scenario.moveToState(Lifecycle.State.CREATED)
        scenario.moveToState(Lifecycle.State.RESUMED)
    }

    private fun awaitSignedOut() = rig.compose.waitUntil("the page says signed out, with one exit spoken sign in", 10_000) {
        nodes(hasText("signed out")).isNotEmpty() && nodes(signIn).size == 1
    }

    private fun awaitDriveFailure() = rig.compose.waitUntil("my drive's failure shows its words and one again", 10_000) {
        nodes(hasText(driveFailed)).isNotEmpty() && nodes(tryAgain).size == 1
    }

    // content read, not pressed, is found by its words; a pressed row speaks them in its label.
    private fun shows(words: String) = hasText(words, substring = true) or hasContentDescription(words, substring = true)

    private fun nodes(matcher: SemanticsMatcher) = rig.compose.onAllNodes(matcher).fetchSemanticsNodes(atLeastOneRootRequired = false)

    // everything a node says: its label, words, state, pane title and action labels.
    private fun said(node: SemanticsNode): List<String> = with(node.config) {
        getOrNull(SemanticsProperties.ContentDescription).orEmpty() +
            getOrNull(SemanticsProperties.Text).orEmpty().map { it.text } +
            listOfNotNull(
                getOrNull(SemanticsProperties.StateDescription), getOrNull(SemanticsProperties.PaneTitle),
                getOrNull(SemanticsActions.OnClick)?.label, getOrNull(SemanticsActions.OnLongClick)?.label,
            ) +
            getOrNull(SemanticsActions.CustomActions).orEmpty().map { it.label }
    }

    private fun sayings(words: Regex) = nodes(SemanticsMatcher("any node") { true }).flatMap(::said).filter { words.containsMatchIn(it) }

    // every pressable node whose bottom lies above the top of the foot's field, the lowest editable node; with no
    // field, every pressable node.
    private fun controlsAboveTheField(): List<String> {
        val top = nodes(SemanticsMatcher.keyIsDefined(SemanticsProperties.EditableText)).maxOfOrNull { it.boundsInRoot.top }
            ?: Float.POSITIVE_INFINITY
        return nodes(pressable).filter { it.boundsInRoot.bottom <= top }.map { said(it).joinToString(" / ") }
    }

    // [check] at every poll for [millis]: a negative claim over a window.
    private fun during(millis: Long, check: () -> Unit) {
        val end = SystemClock.elapsedRealtime() + millis
        rig.compose.waitUntil(millis + 10_000) {
            check()
            SystemClock.elapsedRealtime() >= end
        }
    }

    private fun logins() = Intents.getIntents().count { it.component?.className == AccessLoginActivity::class.java.name }

    private fun presenceReads() = rig.journal.filter { it.toString() == "GET /api/presence" }

    private fun failedPresenceReads() = presenceReads().count { it.served?.status == 503 }

    private fun myDriveReads() = rig.journal.filter { it.toString() == "GET /api/drive/files?folder=root" }

    // the device clock at a journal time, as `{at}` names a moment today (shell/copy.md, times).
    private fun clockAt(atMillis: Long): String = DateTimeFormatter.ofPattern("HH:mm").withZone(ZoneId.systemDefault())
        .format(Instant.ofEpochMilli(System.currentTimeMillis() - (SystemClock.elapsedRealtime() - atMillis)))
}
