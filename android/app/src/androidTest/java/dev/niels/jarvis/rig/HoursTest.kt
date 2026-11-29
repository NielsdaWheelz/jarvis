package dev.niels.jarvis.rig

import android.content.Intent
import android.os.SystemClock
import android.provider.Settings
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasStateDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeUp
import androidx.lifecycle.Lifecycle
import androidx.test.espresso.intent.Intents
import dev.niels.jarvis.MainActivity
import dev.niels.jarvis.ShareActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * hours, docs/issues/page-and-foot.md §10: 12 (hours' half), 16 (the home line), 21, 18 (the unfolded todo).
 * nodes are found by content/hours/copy.md: a pressable thing by its spoken label, content by its words, a row's
 * fold by its state description. requests are the rig's journal. deleted with the rig.
 */
class HoursTest {
    @get:Rule val rig = Rig()

    private val passport = "80648414-d738-4607-9db1-4359d758294e"
    private val index = "GET /api/todos?all=true"
    // §5.4: hours' polled reads. the record and its results are polled while renew passport is unfolded.
    private val leaf = listOf(index, "GET /api/home")
    private val unfolded = listOf("GET /api/todos/$passport", "GET /api/todos/$passport/results")
    private val homeLine = hasContentDescription("home page, the week ahead")
    private val elsewhere = hasContentDescription("alerts go to another phone")

    // 12: hours re-reads every 3 s only while it is the settled leaf.

    @Test fun hoursRereadsEvery3sWhileItIsTheSettledLeaf() {
        rig.start("hours/hours-polls", link = "/todos")
        // the gaps are counted from each route's second read: a first read and one on settle may come together.
        val leafRead = eventually(15_000) { leaf.all { reads(it, 0).size >= 4 } }
        assertTrue("reads in the 15 s after launch: ${leaf.map { "$it × ${reads(it, 0).size}" }}", leafRead)
        for (route in leaf) assertEvery3s(route, reads(route, 0).drop(1))
        unfold("renew passport")
        val opened = SystemClock.elapsedRealtime()
        val todoRead = eventually(15_000) { unfolded.all { reads(it, opened).size >= 4 } }
        assertTrue("reads in the 15 s after the unfold: ${unfolded.map { "$it × ${reads(it, opened).size}" }}", todoRead)
        for (route in unfolded) assertEvery3s(route, reads(route, opened).drop(1))
        // the second reads made renew passport blocked and moved its check; the page shows what was re-read.
        node(hasContentDescription("renew passport, due today, blocked") and hasStateDescription("expanded"))
        node(hasText("next check 15:30"))
    }

    @Test fun hoursReadsOnlyWhileItIsTheSettledLeaf() {
        rig.start("hours/hours-polls", link = "/todos")
        // settled on hours, it reads the index again a poll after the first read.
        val polled = eventually(8_000) { reads(index, 0).let { it.size >= 2 && it.last().atMillis - it.first().atMillis >= 2_500 } }
        assertTrue("hours did not re-read its index while settled: ${reads(index, 0).map { it.atMillis }}", polled)
        unfold("renew passport")
        node(tab("conversation")).performClick()
        val left = shown("conversation")
        // a second for a read already on its way, then seven more: two polls and part of a third.
        val quiet = never(8_000) { hoursReads(left + 1_000).isNotEmpty() }
        assertTrue("hours read while the conversation was settled: ${hoursReads(left + 1_000)}", quiet)
        node(tab("hours")).performClick()
        val back = shown("hours")
        // §5.4: on settle, so well inside the 3 s a poll would wait; then the poll again.
        assertTrue("no read of the index within 2 s of hours settling", eventually(2_000) { reads(index, back).isNotEmpty() })
        assertTrue("no second read of the index after hours settled", eventually(5_000) { reads(index, back).size >= 2 })
    }

    // 16, the home line: a published home is one line on hours and opens nothing by itself.

    @Test fun aPublishedHomeIsOneLineOnHours() {
        rig.start("hours/home-line", link = "/todos")
        val line = node(homeLine).fetchSemanticsNode().config
        assertEquals("open the work", line.getOrNull(SemanticsActions.OnClick)?.label)
        assertEquals("copy link", line.getOrNull(SemanticsActions.OnLongClick)?.label)
        node(hasContentDescription("open the week ahead in the browser"))
    }

    @Test fun aPublishedHomeOpensNothingByItself() {
        rig.start("hours/home-line")
        assertTrue("the conversation was never read", eventually(10_000) { rig.journal.any { it.toString() == "GET /api/messages" } })
        // six seconds from the first page, two presence polls: time for the home to be read and opened.
        val still = never(6_000) { opened().isNotEmpty() || exists(hasContentDescription("close work")) }
        assertTrue("at cold start it opened ${opened().map { "${it.action} ${it.data}" }} or a work plate", still)
        node(tab("hours")).performClick()
        shown("hours")
        node(homeLine)
        val stillOnHours = never(3_000) { opened().isNotEmpty() || exists(hasContentDescription("close work")) }
        assertTrue("on hours it opened ${opened().map { "${it.action} ${it.data}" }} or a work plate", stillOnHours)
        // exit is the one way out, and it shows that the recorder would have seen one.
        node(hasContentDescription("open the week ahead in the browser")).performClick()
        assertTrue("exit opened nothing", eventually(5_000) { opened().isNotEmpty() })
        val browser = opened().single()
        assertEquals(Intent.ACTION_VIEW, browser.action)
        assertTrue("exit opened ${browser.data}", browser.data?.path.orEmpty().startsWith("/artifacts/the-week-ahead/"))
    }

    // 21: not enrolled, slot empty: the slot is read without a tap and no setup control exists. slot held
    // elsewhere: hours shows the row, and nothing is put until move.

    @Test fun notEnrolledWithTheSlotEmptyReadsTheSlotWithoutATap() {
        rig.start("hours/alerts-unclaimed")
        val read = eventually(10_000) { slotRead() }
        assertTrue("no GET /api/push/phone without a tap: ${rig.journal}", read)
    }

    @Test fun notEnrolledWithTheSlotEmptyShowsNoSetupControl() {
        rig.start("hours/alerts-unclaimed")
        assertTrue("the slot was never read", eventually(10_000) { slotRead() })
        // from the slot's answer, where today's offer appears, five seconds: a presence poll and more.
        assertTrue("at cold start: ${alertWords()}", never(5_000) { alertWords().isNotEmpty() })
        node(tab("hours")).performClick()
        shown("hours")
        node(hasText("no active todos"))
        assertTrue("on hours: ${alertWords()}", never(3_000) { alertWords().isNotEmpty() })
    }

    // with the base's empty todo list the alert line stands in the first screen of hours, so nothing is scrolled.

    @Test fun aSlotHeldElsewhereShowsTheRowOnHours() {
        rig.start("hours/alerts-elsewhere", link = "/todos")
        node(elsewhere).assert(hasStateDescription("collapsed"))
    }

    @Test fun aSlotHeldElsewherePutsNothingUntilMove() {
        rig.start("hours/alerts-elsewhere", link = "/todos")
        node(elsewhere).performClick()
        node(elsewhere and hasStateDescription("expanded"))
        node(hasText("moving alerts here stops them on the other phone."))
        node(hasContentDescription("keep alerts on the other phone")).performClick()
        node(elsewhere and hasStateDescription("collapsed"))
        assertTrue("put before move: ${puts()}", never(3_000) { puts().isNotEmpty() })
        node(elsewhere).performClick()
        node(hasContentDescription("move alerts to this phone")).performClick()
        // the debug build has no firebase, so move fails before its PUT; its failure shows it was taken.
        node(hasText("could not move alerts"))
    }

    // §3 alerts, the denial path scenarios.md gives alerts-unclaimed. beyond 21's sentence; the lead may drop it.

    @Test fun withoutPermissionThePromptIsAskedByItselfOnce() {
        val activity = rig.start("hours/alerts-unclaimed", notifications = false)
        assertTrue("android's prompt was not asked without a tap", eventually(10_000) { prompts().isNotEmpty() })
        activity.moveToState(Lifecycle.State.STARTED)
        activity.moveToState(Lifecycle.State.RESUMED)
        // five seconds after the resume: a resume's enrolment runs at once.
        assertTrue("asked ${prompts().size} times", never(5_000) { prompts().size > 1 })
    }

    @Test fun aDeniedPromptLeavesHoursSayingAlertsAreOff() {
        rig.start("hours/alerts-unclaimed", notifications = false)
        assertTrue("android's prompt was not asked without a tap", eventually(10_000) { prompts().isNotEmpty() })
        node(tab("hours")).performClick()
        shown("hours")
        reveal(hasText("alerts are off for this phone"))
        reveal(hasContentDescription("open notification settings")).performClick()
        val settings = eventually(5_000) { opened().any { it.action == Settings.ACTION_APP_NOTIFICATION_SETTINGS } }
        assertTrue("exit opened ${opened().map { it.action }}", settings)
    }

    // 18, the unfolded todo: recreation restores it.

    @Test fun recreationRestoresTheUnfoldedTodo() {
        val activity = rig.start("hours/todo-unfolded-survives", link = "/todos")
        val expense = todo("expense claim for the october conference")
        unfold("expense claim for the october conference")
        reveal(hasText("next check 30 nov 09:00"))
        activity.recreate()
        shown("hours")
        reveal(expense).assert(hasStateDescription("expanded"))
        reveal(hasText("next check 30 nov 09:00")).assertIsDisplayed()
    }

    private fun reads(route: String, after: Long) = rig.journal.filter { it.toString() == route && it.atMillis > after }

    // 3 s, less half a second or more by one, for the read's own time and the frame clock.
    private fun assertEvery3s(route: String, polls: List<Request>) {
        val gaps = polls.zipWithNext { a, b -> b.atMillis - a.atMillis }
        assertTrue("$route came at gaps of $gaps ms", gaps.isNotEmpty() && gaps.all { it in 2_500..4_000 })
    }

    private fun hoursReads(after: Long) = rig.journal.filter {
        it.method == "GET" && (it.path.startsWith("/api/todos") || it.path == "/api/home") && it.atMillis > after
    }

    private fun slotRead() = rig.journal.any { it.toString() == "GET /api/push/phone" && it.served?.scenario == "hours/alerts-unclaimed" }

    private fun puts() = rig.journal.filter { it.toString() == "PUT /api/push/phone" }

    // intents that leave the app: the rig stubs and records every one.
    private fun opened(): List<Intent> = Intents.getIntents().filter { intent ->
        val name = intent.component?.className.orEmpty()
        name != MainActivity::class.java.name && name != ShareActivity::class.java.name && !name.startsWith("androidx.test.")
    }

    private fun prompts() = opened().filter { it.action == "android.content.pm.action.REQUEST_PERMISSIONS" }

    // what any alert line or setup control would say, shown or spoken.
    private fun alertWords(): List<String> = rig.compose.onAllNodes(SemanticsMatcher("anything") { true })
        .fetchSemanticsNodes()
        .flatMap { node ->
            node.config.getOrNull(SemanticsProperties.Text).orEmpty().map { it.text } +
                node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty()
        }
        .filter { it.contains("alert", ignoreCase = true) || it.contains("notification", ignoreCase = true) }

    private fun tab(name: String) = SemanticsMatcher("the $name tab") { node ->
        node.config.getOrNull(SemanticsProperties.Role) == Role.Tab &&
            node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it == name || it.startsWith("$name, ") }
    }

    // a todo row: its spoken label is the title, then what its section lacks.
    private fun todo(title: String) = SemanticsMatcher("the todo $title") { node ->
        node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it == title || it.startsWith("$title, ") }
    }

    private fun unfold(title: String) {
        reveal(todo(title)).performClick()
        node(todo(title) and hasStateDescription("expanded"))
    }

    // waits until the index shows [name]; returns the moment it saw that.
    private fun shown(name: String): Long {
        val selected = eventually(10_000) { exists(tab(name) and isSelected()) }
        val tabs = rig.compose.onAllNodes(isSelected()).fetchSemanticsNodes()
            .map { it.config.getOrNull(SemanticsProperties.ContentDescription) }
        assertTrue("the index does not show $name; selected: $tabs", selected)
        return SystemClock.elapsedRealtime()
    }

    private fun exists(matcher: SemanticsMatcher) = rig.compose.onAllNodes(matcher).fetchSemanticsNodes().isNotEmpty()

    private fun node(matcher: SemanticsMatcher): SemanticsNodeInteraction {
        assertTrue("no node ${matcher.description}", eventually(10_000) { exists(matcher) })
        return rig.compose.onNode(matcher)
    }

    // scrolls hours a fifth of the window at a time, as a thumb would, until [matcher] is composed, then brings it
    // whole into view. it swipes only once the index shows hours: swiping today's todo pane stalled the rig.
    private fun reveal(matcher: SemanticsMatcher): SemanticsNodeInteraction {
        shown("hours")
        repeat(12) {
            if (eventually(1_000) { exists(matcher) }) return rig.compose.onNode(matcher).performScrollTo()
            rig.compose.onRoot().performTouchInput { swipeUp(startY = height * 0.6f, endY = height * 0.4f, durationMillis = 600) }
        }
        throw AssertionError("no node ${matcher.description} after twelve swipes")
    }

    private fun eventually(millis: Long, fact: () -> Boolean): Boolean = try {
        rig.compose.waitUntil(millis, fact)
        true
    } catch (_: ComposeTimeoutException) {
        false
    }

    // true when [fact] never held over the next [millis]: the window a negative claim is asserted over.
    private fun never(millis: Long, fact: () -> Boolean): Boolean {
        val end = SystemClock.elapsedRealtime() + millis
        var held = false
        rig.compose.waitUntil(millis + 10_000) {
            held = held || fact()
            held || SystemClock.elapsedRealtime() >= end
        }
        return !held
    }
}
