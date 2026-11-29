package dev.niels.jarvis.rig

import android.os.SystemClock
import android.util.AtomicFile
import android.view.KeyEvent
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
import androidx.lifecycle.Lifecycle
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import dev.niels.jarvis.AccessLoginActivity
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
        rig.waitUntil("the index shows its tabs") { nodes(isTab).size >= 3 }
        assertEquals(listOf("hours", "conversation", "shelf"), rig.look { nodes(isTab).sortedBy { it.boundsInRoot.left }.map(::label) })
    }

    @Test fun noNodeSaysBackOrRefresh() {
        rig.start("shell/cold-start")
        rig.waitUntil("the first conversation and presence reads") {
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
        rig.back()
        awaitConversation()
    }

    @Test fun backAgainLeaves() {
        rig.start("shell/leaves-and-back")
        leafTo("hours")
        leafTo("shelf")
        rig.back()
        awaitConversation()
        rig.back()
        awaitLeft()
    }

    // §10.13: three failed presence reads show "last heard"; a success clears it. stale-presence answers 200,
    // 503, 503, 503, then a 304 held 1.5s, repeating.

    @Test fun threeFailedPresenceReadsShowLastHeard() {
        rig.start("shell/stale-presence")
        rig.waitUntil("two failed presence reads", 15_000) { failedPresenceReads() >= 2 }
        // the tree is read before the journal, so a tree read while the journal still shows two failures was
        // drawn before the third arrived.
        rig.waitUntil("the third failed presence read") {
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
        rig.waitUntil("the head reads last heard", 20_000) { sayings(lastHeard).isNotEmpty() }
        // only the fifth read's answer can clear it, and the rig sends that answer 1.5s after the read arrives. the tree
        // is read before the journal and the clock, so a clear seen here was drawn no later than the clock reads.
        rig.waitUntil("last heard clears") {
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
        rig.waitUntil("the first presence read") { presenceReads().any { it.served?.status == 200 } }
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
        rig.start("shell/recreation")
        leafTo("hours")
        rig.waitUntil("hours settles: the conversation leaves composition", 5_000) { !conversationComposed() }
        rig.recreate()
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
        rig.start("shell/recreation", link = tableLink)
        // a plate is told by what the shell owns, not by its title, which is its unit's: the head is drawn and the
        // index is hidden (§3), and the plate read its reply.
        rig.waitUntil("the link raises a plate") {
            nodes(headInAnyState).isNotEmpty() && nodes(indexTab).isEmpty() &&
                rig.journal.any { it.toString() == "GET /api/messages/$tableReply" && it.served?.status == 200 }
        }
        // the reply is then a loaded row, so the message under the plate is the conversation, not a plate of its own.
        rig.waitUntil("the conversation is read") {
            rig.journal.any { it.toString() == "GET /api/messages" && it.served?.status == 200 }
        }
        rig.back()
        awaitConversation()
        rig.recreate()
        awaitConversation()
        // a plate raised again from the launching link would hide the index.
        during(2_000) { assertEquals("conversation", shown()) }
        rig.back()
        during(1_500) {
            assertEquals("the first back after recreation", Lifecycle.State.RESUMED, rig.state)
            assertEquals("conversation", shown())
        }
        rig.back()
        awaitLeft()
    }

    @Test fun aSavedPageNeverDisagreesWithTheTrail() {
        rig.start("shell/recreation")
        awaitConversation()
        val atRest = rowLefts()
        val root = rig.root()
        // held on a row of plain prose, so no wide block that scrolls sideways can take the drag from the pager.
        val prose = rig.look {
            rows.filterNot(besideAWideBlock::contains).firstNotNullOfOrNull { nodes(shows(it)).firstOrNull(::inView) }?.boundsInRoot?.center?.y
        }
        checkNotNull(prose) { "no row of plain prose is in view" }
        // a swipe toward hours held past half a page: the pager's own page turns to hours, while the trail, which
        // changes only when a swipe settles, still names the conversation. recreation comes before any release.
        rig.down(Offset(root.left + root.width * .2f, root.top + prose))
        repeat(10) { rig.moveBy(Offset(root.width * .06f, 0f)) }
        rig.waitUntil("the drag carries the conversation more than half a page", 5_000) {
            rowLefts().any { (row, left) -> atRest[row]?.let { left - it > root.width / 2f } == true }
        }
        rig.recreate()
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
        rig.waitUntil("the login activity starts by itself") { logins() >= 1 }
        // past one presence poll (3s): the stub answered at once, so nothing is in front to wait for.
        during(4_000) { assertEquals("login intents", 1, logins()) }
    }

    @Test fun aReturnWithoutASessionSaysSignedOutWithExit() {
        rig.start("shell/signed-out", session = false)
        returnFromLogin()
        awaitSignedOut()
        val field = hasContentDescription("to jarvis")
        rig.tap(field)
        rig.type(field, "write this while signed out")
        rig.waitUntil("signed-out words persist locally") {
            nodes(field).singleOrNull()?.config?.getOrNull(SemanticsProperties.EditableText)?.text == "write this while signed out" &&
                runCatching { JSONObject(savedDraft()).getString("text") }.getOrNull() == "write this while signed out"
        }
    }

    @Test fun resumingAfterTheReturnRecordsNoSecondLogin() {
        rig.start("shell/signed-out", session = false)
        returnFromLogin()
        awaitSignedOut()
        during(4_000) { assertEquals("login intents after the return", 1, logins()) }
        stopAndResume()
        during(4_000) { assertEquals("login intents after a second resume", 1, logins()) }
    }

    @Test fun exitRecordsOneLogin() {
        rig.start("shell/signed-out", session = false)
        returnFromLogin()
        awaitSignedOut()
        rig.tap(signIn)
        rig.waitUntil("exit starts the login", 5_000) { logins() >= 2 }
        during(4_000) { assertEquals("login intents after one exit", 2, logins()) }
    }

    @Test fun aViewerUpdateShowsTheUpdateWords() {
        rig.start("shell/update-required")
        rig.waitUntil("the page says update jarvis to continue") { nodes(hasText(updateWords)).isNotEmpty() }
    }

    @Test fun aViewerUpdateShowsNoControl() {
        val field = hasContentDescription("to jarvis")
        val words = "keep my passport renewal"
        rig.start("conversation/full-foot", link = "/t/ecb53fad-4170-5164-bdac-b2cf8d3cf5fe")
        rig.tap(hasContentDescription("write to jarvis about renew passport"))
        rig.share("passport-photo.jpg")
        rig.waitUntil("the attached photo") { nodes(shows("passport-photo.jpg")).any { it.isDisplayed() } }
        rig.tap(field)
        rig.type(field, words)
        rig.keyboardDown()
        rig.serve("shell/held-before-update")
        rig.tap(hasContentDescription("send"))
        val retry = hasContentDescription("send again")
        rig.waitUntil("the held draft can retry the original submission") {
            nodes(retry).any { SemanticsProperties.Disabled !in it.config }
        }
        val write = rig.journal.single { it.method == "PUT" }
        val id = write.path.substringAfterLast('/')
        assertTrue("the same submission's receipt was checked", rig.journal.any { it.path == "/api/submissions/$id" })
        val before = savedDraft()
        val persisted = JSONObject(before)
        assertEquals(id, persisted.getString("id"))
        assertTrue(persisted.getBoolean("held"))
        assertEquals("ecb53fad-4170-5164-bdac-b2cf8d3cf5fe", persisted.getJSONObject("ref").getString("id"))
        assertEquals("passport-photo.jpg", persisted.getJSONArray("files").getJSONObject(0).getString("name"))
        val positions = rig.look { listOf(retry, field).map { rig.shownOnScreen(nodes(it).single()).center } }

        rig.serve("shell/update-required")
        rig.waitUntil("the page says update jarvis to continue") { nodes(hasText(updateWords)).isNotEmpty() }
        for (position in positions) rig.tap(position)
        val instrumentation = InstrumentationRegistry.getInstrumentation()
        for (action in listOf(KeyEvent.ACTION_DOWN, KeyEvent.ACTION_UP)) {
            instrumentation.sendKeySync(KeyEvent(0, SystemClock.uptimeMillis(), action, KeyEvent.KEYCODE_ENTER, 0, KeyEvent.META_CTRL_ON))
        }
        during(3_500) {
            assertEquals("no tap or keyboard shortcut submits after a 426", listOf(write), rig.journal.filter { it.method == "PUT" })
            val actions = pressable or SemanticsMatcher.keyIsDefined(SemanticsActions.SetText) or
                SemanticsMatcher.keyIsDefined(SemanticsProperties.EditableText)
            assertEquals("controls on the page or foot", emptyList<String>(), rig.look {
                rig.nodes(actions, merged = false).map { said(it).joinToString(" / ") }
            })
            for (visible in listOf(words, "passport-photo.jpg", "no receipt yet")) {
                assertTrue("retained in the inert foot: $visible", nodes(shows(visible)).any { it.isDisplayed() })
            }
            assertTrue("the bound todo remains visible", nodes(hasContentDescription("about a todo") or hasContentDescription("about renew passport")).any { it.isDisplayed() })
        }
        assertEquals("preserved durable held draft, including the submission identity", before, savedDraft())
    }

    @Test fun anOrdinaryMessageRefusedOnRetryRequiresTheViewerUpdate() {
        val field = hasContentDescription("to jarvis")
        rig.start("shell/held-before-update")
        rig.tap(field)
        rig.type(field, "this submission keeps its identity")
        rig.keyboardDown()
        rig.tap(hasContentDescription("send"))
        val retry = hasContentDescription("send again")
        rig.waitUntil("missing receipt enables retry") { nodes(retry).any { SemanticsProperties.Disabled !in it.config } }
        val before = savedDraft()
        rig.tap(retry)
        rig.waitUntil("the server refused this retry") { rig.journal.any { it.method == "PUT" && it.served?.status == 426 } }
        rig.waitUntil("an ordinary PUT refusal stops the viewer") {
            nodes(hasText(updateWords)).isNotEmpty() && nodes(retry).isEmpty() && nodes(field).isEmpty()
        }
        assertEquals(before, savedDraft())
        assertEquals(listOf(503, 426), rig.journal.filter { it.method == "PUT" }.map { it.served?.status })
    }

    @Test fun transientHistoryFailuresKeepTheViewerUpdateUntilASuccess() {
        rig.start("shell/update-recovers")
        rig.waitUntil("the update requirement") { nodes(hasText(updateWords)).any { it.isDisplayed() } }
        rig.waitUntil("the two failed reads pass and history recovers", 25_000) {
            val reads = rig.journal.filter { it.path == "/api/messages" }
            if (reads.any { it.served?.status == 200 }) return@waitUntil true
            assertTrue("update requirement during the failed reads", nodes(hasText(updateWords)).any { it.isDisplayed() })
            false
        }
        rig.waitUntil("the first successful history read restores the conversation") {
            nodes(hasText(updateWords)).isEmpty() && nodes(hasContentDescription("to jarvis")).any { it.isDisplayed() }
        }
        assertEquals(listOf(426, 503, 503, 200), rig.journal.filter { it.path == "/api/messages" }.take(4).map { it.served?.status })
    }

    private fun savedDraft(): String {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        return AtomicFile(context.noBackupFilesDir.resolve("draft/draft.json")).readFully().decodeToString()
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
        val pressed = rig.tap(tryAgain)
        rig.waitUntil("again reads my drive again", 5_000) { myDriveReads().any { it.atMillis >= pressed } }
        rig.waitUntil("the second answer replaces the failure") {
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
        rig.waitUntil("the head is spoken \"$spoken\"") { nodes(headSaying(spoken)).isNotEmpty() }
        assertHead(spoken, legend)
    }

    // the head is one read-only heading node spoken as its state's sentence; its words are the wordmark and the legend.
    private fun assertHead(spoken: String, legend: String?) = rig.look {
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
    private fun shown(): String? = rig.look {
        nodes(indexTab).filter { it.config.getOrNull(SemanticsProperties.Selected) == true }.singleOrNull()?.let { leafOf(label(it)) }
    }

    private fun awaitShown(leaf: String) = rig.waitUntil("$leaf is the one selected tab") { shown() == leaf }

    private fun leafTo(leaf: String) {
        rig.waitUntil("the index offers $leaf") { nodes(tab(leaf)).isNotEmpty() }
        rig.tap(tab(leaf))
        awaitShown(leaf)
    }

    // only the shown leaf is composed: a row of the conversation in the tree means the conversation is on the page.
    private fun conversationComposed() = nodes(rows.map(::shows).reduce { a, b -> a or b }).isNotEmpty()

    private fun awaitConversation() =
        rig.waitUntil("the conversation is the shown leaf") { shown() == "conversation" && conversationComposed() }

    // the left edge of each conversation row in view, its leftmost node found by its words: it moves only with the pager.
    private fun rowLefts(): Map<String, Float> = rig.look {
        rows.mapNotNull { row -> nodes(shows(row)).filter(::inView).minOfOrNull { it.unclippedInRoot.left }?.let { row to it } }.toMap()
    }

    // placed, and some of it inside the window: a row composed ahead of the scroll is neither.
    private fun inView(node: SemanticsNode) = node.layoutInfo.isPlaced && node.boundsInRoot.height > 0f

    private fun awaitLeft() = rig.waitUntil("back leaves the app", 5_000) { !rig.state.isAtLeast(Lifecycle.State.STARTED) }

    private fun returnFromLogin() {
        rig.waitUntil("the login activity starts by itself") { logins() >= 1 }
        stopAndResume()
    }

    // the stub answered at once and covered nothing. the real login is opaque and started by startActivity
    // (Access.kt), so leaving it, like leaving the app, stops this activity: onStop, then onStart and onResume.
    private fun stopAndResume() {
        rig.stop()
        rig.resume()
    }

    private fun awaitSignedOut() = rig.waitUntil("the page says signed out, with one exit spoken sign in") {
        nodes(hasText("signed out")).isNotEmpty() && nodes(signIn).size == 1
    }

    private fun awaitDriveFailure() = rig.waitUntil("my drive's failure shows its words and one again") {
        nodes(hasText(driveFailed)).isNotEmpty() && nodes(tryAgain).size == 1
    }

    // content read, not pressed, is found by its words; a pressed row speaks them in its label.
    private fun shows(words: String) = hasText(words, substring = true) or hasContentDescription(words, substring = true)

    // in a look wherever more than their number is read.
    private fun nodes(matcher: SemanticsMatcher) = rig.look { rig.nodes(matcher) }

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

    private fun sayings(words: Regex) = rig.look { rig.nodes().flatMap(::said).filter { words.containsMatchIn(it) } }

    // [check] at every poll for [millis]: a negative claim over a window.
    private fun during(millis: Long, check: () -> Unit) {
        val end = SystemClock.elapsedRealtime() + millis
        rig.waitUntil("$millis ms to pass", millis + 10_000) {
            check()
            SystemClock.elapsedRealtime() >= end
        }
    }

    private fun logins() = rig.intents.count { it.component?.className == AccessLoginActivity::class.java.name }

    private fun presenceReads() = rig.journal.filter { it.toString() == "GET /api/presence" }

    private fun failedPresenceReads() = presenceReads().count { it.served?.status == 503 }

    private fun myDriveReads() = rig.journal.filter { it.toString() == "GET /api/drive/files?folder=root" }

    // the device clock at a journal time, as `{at}` names a moment today (shell/copy.md, times).
    private fun clockAt(atMillis: Long): String = DateTimeFormatter.ofPattern("HH:mm").withZone(ZoneId.systemDefault())
        .format(Instant.ofEpochMilli(System.currentTimeMillis() - (SystemClock.elapsedRealtime() - atMillis)))
}
