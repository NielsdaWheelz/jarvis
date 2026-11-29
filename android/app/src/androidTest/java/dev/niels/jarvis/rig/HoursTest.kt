package dev.niels.jarvis.rig

import android.content.Intent
import android.os.SystemClock
import android.provider.Settings
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasStateDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isSelected
import dev.niels.jarvis.MainActivity
import dev.niels.jarvis.ShareActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * hours, docs/issues/page-and-foot.md §10: 12 (hours' half), 16 (the home line), 21, 18 (the unfolded todo).
 * nodes are found by content/hours/copy.md: a pressable thing by its spoken label, content by its words (a check line
 * whole, by the row added by the tests), a row's fold by its state description. requests are the rig's journal.
 * deleted with the rig.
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
        val leafPolled = eventually(15_000) { leaf.all { polls(it, 0).size >= 3 } }
        assertTrue("polls in the 15 s after launch: ${leaf.map { "$it × ${polls(it, 0).size}" }}", leafPolled)
        for (route in leaf) assertEvery3s(route, polls(route, 0))
        // timed from before the tap, so the unfold's own first read is the one polls() sets aside.
        val unfolding = SystemClock.elapsedRealtime()
        unfold("renew passport")
        val todoPolled = eventually(15_000) { unfolded.all { polls(it, unfolding).size >= 3 } }
        assertTrue("polls in the 15 s after the unfold: ${unfolded.map { "$it × ${polls(it, unfolding).size}" }}", todoPolled)
        for (route in unfolded) assertEvery3s(route, polls(route, unfolding))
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
        val left = rig.tap(tab("conversation"))
        shown("conversation")
        // a second for a read already on its way, then seven more: two polls and part of a third.
        val quiet = never(8_000) { hoursReads(left + 1_000).isNotEmpty() }
        assertTrue("hours read while the conversation was settled: ${hoursReads(left + 1_000)}", quiet)
        val back = rig.tap(tab("hours"))
        shown("hours")
        // §5.4: on settle. the pager settles within half a second of the tap, and a poll would wait 3 s more.
        eventually(4_000) { reads(index, back).isNotEmpty() }
        val settleRead = reads(index, back).firstOrNull()?.let { it.atMillis - back }
        assertTrue("hours' first index read came $settleRead ms after the tap, not on settle", settleRead != null && settleRead <= 2_000)
        // then the poll again, a poll's length after the read on settle.
        val polledAgain = eventually(6_000) { reads(index, back).let { it.size >= 2 && it.last().atMillis - it.first().atMillis >= 2_500 } }
        assertTrue("hours did not poll after it settled again: ${reads(index, back).map { it.atMillis - back }}", polledAgain)
    }

    // 16, the home line: a published home is one line on hours and opens nothing by itself.

    @Test fun aPublishedHomeIsOneLineOnHours() {
        rig.start("hours/home-line", link = "/todos")
        node(homeLine)
        val (click, longClick) = rig.look {
            rig.nodes(homeLine).single().config.let { it.getOrNull(SemanticsActions.OnClick)?.label to it.getOrNull(SemanticsActions.OnLongClick)?.label }
        }
        assertEquals("open the work", click)
        assertEquals("copy link", longClick)
        node(hasContentDescription("open the week ahead in the browser"))
    }

    @Test fun aRecoveredViewerKeepsPollingAfterATransientHomeFailure() {
        rig.start("rig/base")
        rig.waitUntil("authorized initial history") { rig.journal.any { it.path == "/api/messages" && it.served?.status == 200 } }
        rig.serve("rig/secondary-read-recovers")
        rig.tap(tab("hours"))
        rig.waitUntil("the home read requires a viewer update") { rig.nodes(hasText("update jarvis to continue")).isNotEmpty() }
        check(eventually(10_000) { rig.journal.count { it.path == "/api/home" } >= 2 }) { "the restored hours never read home again" }
        val second = rig.journal.filter { it.path == "/api/home" }[1]
        val transient = eventually(3_000) { exists(hasText("jarvis did not answer", substring = true)) }
        val recovered = eventually(8_000) { exists(homeLine) }
        val home = rig.journal.filter { it.path == "/api/home" }.map { it.served?.status }
        val authorized = rig.journal.filter { it.path == "/api/messages" && it.atMillis > second.atMillis }.map { it.served?.status }
        android.util.Log.i("home-recovery", "home=$home history after 503=$authorized transient=$transient")
        assertEquals("home statuses, with later history reads $authorized", listOf(426, 503, 200), home.take(3))
        assertTrue("the restored leaf did not show the transient home failure", transient)
        assertTrue("the third home response did not become the published home line", recovered)
    }

    @Test fun aPublishedHomeOpensNothingByItself() {
        rig.start("hours/home-line")
        assertTrue("the conversation was never read", eventually(10_000) { rig.journal.any { it.toString() == "GET /api/messages" } })
        // six seconds from the first page, two presence polls: time for the home to be read and opened.
        val still = never(6_000) { opened().isNotEmpty() || exists(hasContentDescription("close work")) }
        assertTrue("at cold start it opened ${opened().map { "${it.action} ${it.data}" }} or a work plate", still)
        rig.tap(tab("hours"))
        shown("hours")
        node(homeLine)
        val stillOnHours = never(3_000) { opened().isNotEmpty() || exists(hasContentDescription("close work")) }
        assertTrue("on hours it opened ${opened().map { "${it.action} ${it.data}" }} or a work plate", stillOnHours)
        // exit is the one way out, and it shows that the recorder would have seen one.
        rig.tap(hasContentDescription("open the week ahead in the browser"))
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
        rig.tap(tab("hours"))
        shown("hours")
        node(hasText("no active todos"))
        assertTrue("on hours: ${alertWords()}", never(3_000) { alertWords().isNotEmpty() })
    }

    // with the base's empty todo list the alert line stands in the first screen of hours, so nothing is scrolled.

    @Test fun aSlotHeldElsewhereShowsTheRowOnHours() {
        rig.start("hours/alerts-elsewhere", link = "/todos")
        node(elsewhere)
        assertIs(elsewhere, hasStateDescription("collapsed"))
    }

    @Test fun aSlotHeldElsewherePutsNothingUntilMove() {
        rig.start("hours/alerts-elsewhere", link = "/todos")
        rig.tap(elsewhere)
        node(elsewhere and hasStateDescription("expanded"))
        node(hasText("moving alerts here stops them on the other phone."))
        assertTrue("unfolding took the move: ${moved()}", never(3_000) { moved().isNotEmpty() })
        rig.tap(hasContentDescription("keep alerts on the other phone"))
        node(elsewhere and hasStateDescription("collapsed"))
        assertTrue("keep took the move: ${moved()}", never(3_000) { moved().isNotEmpty() })
        rig.tap(elsewhere)
        rig.tap(hasContentDescription("move alerts to this phone"))
        node(hasText("could not move alerts"))
    }

    // §3 alerts, the denial path scenarios.md gives alerts-unclaimed. beyond 21's sentence; the lead may drop it.

    @Test fun withoutPermissionThePromptIsAskedByItselfOnce() {
        rig.start("hours/alerts-unclaimed", notifications = false)
        assertTrue("android's prompt was not asked without a tap", eventually(10_000) { prompts().isNotEmpty() })
        rig.pause()
        rig.resume()
        // five seconds after the resume: a resume's enrolment runs at once.
        assertTrue("asked ${prompts().size} times", never(5_000) { prompts().size > 1 })
    }

    @Test fun aDeniedPromptLeavesHoursSayingAlertsAreOff() {
        rig.start("hours/alerts-unclaimed", notifications = false)
        assertTrue("android's prompt was not asked without a tap", eventually(10_000) { prompts().isNotEmpty() })
        rig.tap(tab("hours"))
        shown("hours")
        reveal(hasText("alerts are off for this phone"))
        rig.tap(reveal(hasContentDescription("open notification settings")))
        val settings = eventually(5_000) { opened().any { it.action == Settings.ACTION_APP_NOTIFICATION_SETTINGS } }
        assertTrue("exit opened ${opened().map { it.action }}", settings)
    }

    // 18, the unfolded todo: recreation restores it.

    @Test fun recreationRestoresTheUnfoldedTodo() {
        rig.start("hours/todo-unfolded-survives", link = "/todos")
        val expense = todo("expense claim for the october conference")
        unfold("expense claim for the october conference")
        reveal(hasText("next check 30 nov 09:00"))
        rig.recreate()
        shown("hours")
        assertIs(reveal(expense), hasStateDescription("expanded"))
        val check = reveal(hasText("next check 30 nov 09:00"))
        assertTrue("${check.description} is not displayed", rig.look { rig.nodes(check).single().isDisplayed() })
    }

    private fun reads(route: String, after: Long) = rig.journal.filter { it.toString() == route && it.atMillis > after }

    // a route's reads after [after] that a poll made. a first read may come with others, on settle and on resume
    // (§5.4), so the first and every read within a second of it are the opening, not polls.
    private fun polls(route: String, after: Long): List<Request> {
        val reads = reads(route, after)
        val first = reads.firstOrNull()?.atMillis ?: return emptyList()
        return reads.filter { it.atMillis - first > 1_000 }
    }

    // 3 s, less half a second or more by one, for the read's own time and the frame clock.
    private fun assertEvery3s(route: String, polls: List<Request>) {
        val gaps = polls.zipWithNext { a, b -> b.atMillis - a.atMillis }
        assertTrue("$route came at gaps of $gaps ms", gaps.isNotEmpty() && gaps.all { it in 2_500..4_000 })
    }

    private fun hoursReads(after: Long) = rig.journal.filter {
        it.method == "GET" && (it.path.startsWith("/api/todos") || it.path == "/api/home") && it.atMillis > after
    }

    private fun slotRead() = rig.journal.any { it.toString() == "GET /api/push/phone" && it.served?.scenario == "hours/alerts-unclaimed" }

    // what would show a move was taken. the debug build has no firebase, so a move fails before its PUT and the
    // journal can never hold one here; the move's own words are what can show it.
    private fun moved(): List<String> =
        rig.journal.filter { it.toString() == "PUT /api/push/phone" }.map { it.toString() } +
            listOf("moving alerts to this phone", "could not move alerts").filter { exists(hasText(it)) }

    // intents that leave the app: the rig stubs and records every one.
    private fun opened(): List<Intent> = rig.intents.filter { intent ->
        val name = intent.component?.className.orEmpty()
        name != MainActivity::class.java.name && name != ShareActivity::class.java.name && !name.startsWith("androidx.test.")
    }

    private fun prompts() = opened().filter { it.action == "android.content.pm.action.REQUEST_PERMISSIONS" }

    // what any alert line or setup control would say, shown or spoken.
    private fun alertWords(): List<String> = rig.look {
        rig.nodes().flatMap { node ->
            node.config.getOrNull(SemanticsProperties.Text).orEmpty().map { it.text } +
                node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty()
        }.filter { it.contains("alert", ignoreCase = true) || it.contains("notification", ignoreCase = true) }
    }

    private fun tab(name: String) = SemanticsMatcher("the $name tab") { node ->
        node.config.getOrNull(SemanticsProperties.Role) == Role.Tab &&
            node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it == name || it.startsWith("$name, ") }
    }

    // a todo row: its spoken label is the title, then what its section lacks.
    private fun todo(title: String) = SemanticsMatcher("the todo $title") { node ->
        node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it == title || it.startsWith("$title, ") }
    }

    private fun unfold(title: String) {
        rig.tap(reveal(todo(title)))
        node(todo(title) and hasStateDescription("expanded"))
    }

    // waits until the index shows [name].
    private fun shown(name: String) {
        val selected = eventually(10_000) { exists(tab(name) and isSelected()) }
        val tabs = rig.look { rig.nodes(isSelected()).map { it.config.getOrNull(SemanticsProperties.ContentDescription) } }
        assertTrue("the index does not show $name; selected: $tabs", selected)
    }

    private fun exists(matcher: SemanticsMatcher) = rig.look { rig.nodes(matcher).isNotEmpty() }

    // waits for a node [matcher] matches.
    private fun node(matcher: SemanticsMatcher) = assertTrue("no node ${matcher.description}", eventually(10_000) { exists(matcher) })

    // the one node [matcher] matches is, now, also what [also] says.
    private fun assertIs(matcher: SemanticsMatcher, also: SemanticsMatcher) =
        assertTrue("${matcher.description} is not ${also.description}", rig.look { also.matches(rig.nodes(matcher).single()) })

    // scrolls hours a fifth of the window at a time, as a thumb would, until [matcher] is composed, then brings it
    // whole into view. it swipes only once the index shows hours: swiping today's todo pane stalled the rig.
    private fun reveal(matcher: SemanticsMatcher): SemanticsMatcher {
        shown("hours")
        repeat(12) {
            if (eventually(1_000) { exists(matcher) }) {
                rig.scrollTo(matcher)
                return matcher
            }
            rig.root().let { rig.swipe(it.at(.5f, .6f), it.at(.5f, .4f), 600) }
        }
        throw AssertionError("no node ${matcher.description} after twelve swipes")
    }

    private fun eventually(millis: Long, fact: () -> Boolean): Boolean = rig.within(millis, fact)

    // true when [fact] never held over the next [millis]: the window a negative claim is asserted over.
    private fun never(millis: Long, fact: () -> Boolean): Boolean {
        val end = SystemClock.elapsedRealtime() + millis
        var held = false
        rig.waitUntil("$millis ms to pass", millis + 10_000) {
            held = held || fact()
            held || SystemClock.elapsedRealtime() >= end
        }
        return !held
    }
}
