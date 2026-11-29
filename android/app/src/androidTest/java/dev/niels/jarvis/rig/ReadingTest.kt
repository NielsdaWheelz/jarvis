package dev.niels.jarvis.rig

import android.app.NotificationManager
import android.os.SystemClock
import android.text.Spanned
import android.text.style.ClickableSpan
import android.util.AtomicFile
import android.util.TypedValue
import android.view.ViewTreeObserver
import android.view.accessibility.AccessibilityNodeInfo
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.isSelected
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.PhoneNotices
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.UUID
import java.util.concurrent.atomic.AtomicInteger
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * spec §10 tests 4, 5, 6, 12, 15 and 19: what the conversation posts as
 * shown, what it notifies and re-reads, where it places itself and when it rests. scenarios are
 * content/conversation/scenarios.md's; labels are copy.md's.
 */
class ReadingTest {
    @get:Rule val rig = Rig()
    private val app = InstrumentationRegistry.getInstrumentation().targetContext

    // a dwell is counted in frame times, which can lead the wall clock by a frame or two.
    private val frame = 50L

    // one line of body text, 17sp at 1.5 (spec §4), at these tests' font scale of 1.0.
    private val line = TypedValue.applyDimension(TypedValue.COMPLEX_UNIT_SP, 25.5f, app.resources.displayMetrics)

    @Test fun aCitationExposesItsWordsAndOpensFromAccessibility() {
        val reply = "5698d8cf-f850-509b-b0e3-48303cfa7d74"
        val citation = "the passport office’s email · 24 nov"
        rig.start("conversation/sampling-waits-for-the-page", link = "/m/$reply")
        waitFor("the citation on the page") { onScreen(citation) }
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        var open: ClickableSpan? = null
        fun descendants(n: AccessibilityNodeInfo): Sequence<AccessibilityNodeInfo> = sequence {
            yield(n)
            for (i in 0 until n.childCount) n.getChild(i)?.let { yieldAll(descendants(it)) }
        }
        val ready = rig.within(3_000) {
            val root = automation.rootInActiveWindow ?: return@within false
            val native = descendants(root).toList()
            open = native.mapNotNull { it.text as? Spanned }.flatMap { paragraph ->
                paragraph.getSpans(0, paragraph.length, ClickableSpan::class.java).filter { link ->
                    paragraph.subSequence(paragraph.getSpanStart(link), paragraph.getSpanEnd(link)).toString() == citation
                }
            }.firstOrNull()
            open != null
        }
        assertTrue("the citation is an accessibility action labelled by its exact words", ready)
        open!!.onClick(rig.look { rig.activity.window.decorView })
        waitFor("the source opened by the accessible citation") { plateIsUp("source") }
    }

    @Test fun aSendReportsOnlyWholeRepliesBeforeThePut() {
        prepareSendOnHours()
        val entered = rig.tap(sort("conversation"))
        waitFor("both short replies and the start of the tall reply") {
            isShown("conversation") && atRest(otherWords[0]) && otherWords.take(2).all(::onScreen) && startOnScreen(tallNewestStart)
        }
        assertTrue("the tall reply already fits", endOffScreen("the form is in drive as passport-form-filled.pdf"))
        sendBeforeDwell(entered, others.take(2).toSet())
    }

    @Test fun aRefusedShownFlushKeepsTheDraftAndStopsThePut() {
        prepareSendOnHours()
        fun draft() = JSONObject(AtomicFile(app.noBackupFilesDir.resolve("draft/draft.json")).readFully().decodeToString())
        waitFor("the edited draft on disk") { draft().getString("text") == "please let me know" }
        val before = draft()
        rig.tap(sort("conversation"))
        waitFor("the short replies before the send") { atRest(otherWords[0]) && otherWords.take(2).all(::onScreen) }
        rig.serve("rig/shown-refused")
        rig.tap(hasContentDescription("send") and placed)
        waitFor("shown refused at the preflush") { reports().any { it.served?.status == 426 } }
        waitFor("the refusal settled") { onScreen("update jarvis to continue") || rig.journal.any { it.method == "PUT" } }
        assertTrue("a draft was put after its shown flush was refused", rig.journal.none { it.method == "PUT" })
        val kept = draft()
        assertEquals(before.getString("id"), kept.getString("id"))
        assertEquals(before.getString("text"), kept.getString("text"))
        holdsUpdateAfterFailedHead(reports().first { it.served?.status == 426 })
    }

    @Test fun aRefusedClearRequiresAnUpdateThroughAFailedHead() {
        rig.start("conversation/clear-and-undo")
        waitFor("the boundary offers clear") { visible(clearSort).isNotEmpty() }
        rig.tap(clearSort and placed)
        waitFor("a clear pending") { visible(undoSort).isNotEmpty() }
        rig.serve("rig/shown-refused")
        waitFor("clear refused", 8_000) { clears().any { it.served?.status == 426 } }
        holdsUpdateAfterFailedHead(clears().first { it.served?.status == 426 })
    }

    @Test fun aRefusedStartupNoticeCursorRequiresAnUpdateAndKeepsTheAlert() {
        val retained = "00000000-0000-4000-8000-000000000001"
        val held = app.getSharedPreferences("held-chat-notices", android.content.Context.MODE_PRIVATE)
        assertTrue(held.edit().putString(retained, "reply").commit())
        rig.start("rig/startup-cursor-refused", link = "/todos")
        waitFor("the startup notice scan met a refused cursor") {
            rig.journal.any { it.path.startsWith("/api/messages?before=") && it.served?.status == 426 }
        }
        val refused = rig.journal.single { it.path.startsWith("/api/messages?before=") }
        assertTrue("cold hours read no conversation head", headPageRead())
        waitFor("the unresolved alert was preserved on hours") { posted(retained) }
        holdsUpdateAfterFailedHead(refused)
    }

    private fun holdsUpdateAfterFailedHead(refused: Request) {
        waitFor("the refused request requires a viewer update", 2_000) { onScreen("update jarvis to continue") }
        rig.stop()
        rig.resume()
        waitFor("a failed head after the request was refused") {
            rig.journal.any { it.path == "/api/messages" && it.atMillis > refused.atMillis && it.served?.status == 503 }
        }
        throughout("the failed head preserves the update requirement", 500) {
            onScreen("update jarvis to continue") && visible(hasContentDescription("send")).isEmpty()
        }
    }

    @Test fun aSendAfterANoticeReportsOnlyThatWholeReply() {
        prepareSendOnHours()
        val entered = SystemClock.elapsedRealtime()
        tapItsNoticeFromHours(others[1])
        waitFor("the selected reply and its neighbour") { isShown("conversation") && atRest(otherWords[0]) && otherWords.take(2).all(::onScreen) }
        sendBeforeDwell(entered, setOf(others[1]))
    }

    @Test fun aSendFromHoursReportsNothing() {
        prepareSendOnHours()
        sendBeforeDwell(SystemClock.elapsedRealtime(), emptySet())
    }

    private fun prepareSendOnHours() {
        rig.start("rig/direct-send", link = "/todos")
        val field = hasContentDescription("to jarvis") and hasSetTextAction() and placed
        waitFor("hours, its editable composer and the first chat projection") {
            isShown("hours") && headPageRead() && visible(field).size == 1
        }
        rig.type(field, "please let me know")
        rig.waitUntil("the keyboard up") { rig.keyboardUp() }
        rig.keyboardDown()
        waitFor("send enabled") { visible(hasContentDescription("send")).singleOrNull()?.let { SemanticsProperties.Disabled !in it.config } == true }
        assertTrue(reports().isEmpty())
    }

    private fun sendBeforeDwell(entered: Long, expected: Set<String>) {
        val sent = rig.tap(hasContentDescription("send") and placed)
        assertTrue("a dwell could have elapsed before send (${sent - entered}ms)", sent - entered < 950)
        waitFor("the draft PUT") { rig.journal.any { it.method == "PUT" } }
        val before = rig.journal.takeWhile { it.method != "PUT" }.filter { it.toString() == "POST /api/shown" }
        assertEquals("shown before the PUT", expected, before.flatMap { it.ids() }.toSet())
    }

    @Test fun aQuietConversationRestsForASecond() {
        rig.start("rig/smoke-sent")
        val reply = "the boiler service is booked for tuesday"
        waitFor("the reply is visible") { onScreen(reply) }
        waitFor("the unchanged presence read") { rig.journal.any { it.served?.status == 304 } }
        val draws = AtomicInteger()
        rig.look {
            rig.activity.window.decorView.viewTreeObserver.addOnDrawListener(
                ViewTreeObserver.OnDrawListener { draws.incrementAndGet() },
            )
        }
        // a poll or a placement can draw. between them a settled page rests.
        var seen = 0
        var since = SystemClock.elapsedRealtime()
        val rested = rig.within(5_000) {
            assertTrue("the reply left the screen", onScreen(reply))
            if (draws.get() != seen) {
                seen = draws.get()
                since = SystemClock.elapsedRealtime()
            }
            SystemClock.elapsedRealtime() - since >= 1_000
        }
        assertTrue("the visible conversation drew ${draws.get()} times without resting a second", rested)
    }

    // 4, the scroll: notice-opens-tall-newest. three new replies, each taller than the stream:
    // the boundary's placement shows the oldest of them, the bottom only the newest's end.
    private val tallNewest = "77e8817c-de2c-5414-b870-da5d6da45b29"
    private val tallNewestStart = "the passport renewal, step by step"

    @Test fun aNoticeTapOpensTheConversationAtItsReply() {
        rig.start("conversation/notice-opens-tall-newest", link = "/m/$tallNewest")
        opensAtTheTallNewest()
    }

    @Test fun aNoticeTappedFromHoursOpensAtItsReply() {
        rig.start("conversation/notice-opens-tall-newest", link = "/todos")
        tapItsNoticeFromHours(tallNewest)
        opensAtTheTallNewest()
    }

    private fun opensAtTheTallNewest() {
        waitFor("the conversation is the page") { isShown("conversation") }
        waitFor("the tapped reply's first line is on screen") { startOnScreen(tallNewestStart) }
        holdsAcrossARead("the tapped reply's first line stays on screen") { startOnScreen(tallNewestStart) }
        assertTrue("a plate rose over the conversation", visible(SemanticsMatcher.keyIsDefined(SemanticsProperties.PaneTitle)).isEmpty())
    }

    // 4, what posts: notice-opens-newest. the newest reply, then the other three, oldest first.
    private val newest = "945ed8f4-de0e-5af8-984a-f4d1a78265bb"
    private val others = listOf(
        "146ee37c-31f2-5a42-9d6e-5d352abae75b",
        "c4bdb3aa-ca28-5d85-a8de-502ab697fccb",
        "4f6e7eeb-8af2-53b3-8434-96145c774320",
    )
    private val otherWords = listOf("thursday after two works for her too", "the passport office opens monday at 08:30", "cite the replication")

    @Test fun aNoticeTapPostsOnlyItsReplyAsShown() {
        openTheNewestFromItsNotice()
        postsOnlyTheNewestBeforeADrag()
    }

    @Test fun aNoticeTappedFromHoursPostsOnlyItsReply() {
        rig.after("POST /api/shown", "conversation/notice-opens-newest-followed")
        rig.start("conversation/notice-opens-newest", link = "/todos")
        tapItsNoticeFromHours(newest)
        postsOnlyTheNewestBeforeADrag()
    }

    // the warm tap: on hours the reply's notice is posted, and its tap reaches the running
    // activity as a new intent (Push.kt `post`), not as a launch.
    private fun tapItsNoticeFromHours(id: String) {
        waitFor("hours is the page") { isShown("hours") }
        waitFor("the head page is read") { headPageRead() }
        PhoneNotices.get(app).receive(id, "reply")
        waitFor("the reply's notice is posted") { posted(id) }
        notifications.activeNotifications.first { it.tag == noticeTag(id) }.notification.contentIntent.send()
    }

    @Test fun theOtherNewRepliesPostASecondAfterADrag() {
        openTheNewestFromItsNotice()
        waitFor("a reply is posted as shown") { reports().isNotEmpty() }
        waitFor("the other new replies are on screen") { otherWords.all(::onScreen) }
        rig.after("POST /api/shown", "conversation/notice-opens-newest-shown")
        val dragged = SystemClock.elapsedRealtime()
        // a short drag toward older rows, held still before release so nothing flings off screen.
        rig.down(rig.look { rig.onScreen(nodes(pageWords(otherWords[1])).first()).center })
        repeat(6) { rig.moveBy(Offset(0f, 20f), 32) }
        SystemClock.sleep(200)
        rig.up()
        waitFor("the other three are posted as shown after the drag") {
            reports().filter { it.atMillis > dragged }.flatMap { it.ids() }.toSet() == others.toSet()
        }
        val after = reports().first { it.atMillis > dragged }.atMillis - dragged
        assertTrue("posted $after ms after the drag began; a reply posts after a second on screen", after >= 1_000 - frame)
    }

    // the notice's tap is an ACTION_VIEW of /m/{id} at MainActivity (Push.kt `post`); from a
    // cold start that is the rig's launch with the link.
    private fun openTheNewestFromItsNotice() {
        rig.after("POST /api/shown", "conversation/notice-opens-newest-followed")
        rig.start("conversation/notice-opens-newest", link = "/m/$newest")
    }

    private fun postsOnlyTheNewestBeforeADrag() {
        waitFor("a reply is posted as shown") { reports().isNotEmpty() }
        assertEquals("the first report", listOf(newest), reports().first().ids())
        // the others share the screen with it: without the follow they would post as well.
        waitFor("the other new replies are on screen") { otherWords.all(::onScreen) }
        throughout("no other reply is posted before a drag", 3_000) { reports().none { report -> report.ids().any(others::contains) } }
    }

    // 5: sampling-waits-for-the-page. one new reply. each test ends with its report after a
    // sampled second, which keeps the negative honest: the reply was there to post.
    private val photo = "5698d8cf-f850-509b-b0e3-48303cfa7d74"
    private val photoWords = "the photo must be 50 by 70 mm"

    @Test fun nothingPostsWhileHoursIsSettled() {
        rig.after("POST /api/shown", "conversation/sampling-waits-for-the-page-shown")
        // the pager's settle at five times its length. at one it ends within the slack of the
        // one-second batch, and a reply sampled from the tap would pass for one sampled from
        // the settle.
        rig.start("conversation/sampling-waits-for-the-page", link = "/todos", display = Display(animatorScale = 5f))
        waitFor("hours is the page") { isShown("hours") }
        waitFor("the head page is read") { headPageRead() }
        throughout("nothing is posted while hours is settled", 3_000) { reports().isEmpty() }
        rig.tap(sort("conversation") and placed)
        waitFor("the pager settled on the conversation") { isShown("conversation") && atRest(photoWords) }
        postsTheReplyASecondAfter(SystemClock.elapsedRealtime())
    }

    @Test fun nothingPostsUnderAPlate() {
        rig.after("POST /api/shown", "conversation/sampling-waits-for-the-page-shown")
        rig.start("conversation/sampling-waits-for-the-page", link = "/m/$photo/source/1")
        waitFor("the source plate is up") { plateIsUp("source") }
        waitFor("the head page is read") { headPageRead() }
        throughout("the composer and shown evidence stay out of a plate", 3_000) {
            visible(hasContentDescription("send")).isEmpty() && reports().isEmpty()
        }
        val dismissed = SystemClock.elapsedRealtime()
        rig.back()
        waitFor("the plate fell to the conversation") { !plateIsUp("source") && isShown("conversation") }
        postsTheReplyASecondAfter(dismissed)
    }

    @Test fun nothingPostsMidSwipe() {
        rig.after("POST /api/shown", "conversation/sampling-waits-for-the-page-shown")
        rig.start("conversation/sampling-waits-for-the-page", link = "/todos")
        waitFor("hours is the page") { isShown("hours") }
        waitFor("the head page is read") { headPageRead() }
        // seven tenths of the way toward the conversation, in the page band below the head
        // and above the foot, clear of the edges' back gesture. the finger stays down.
        val root = rig.root()
        rig.down(root.at(.85f, .35f))
        repeat(10) { rig.moveBy(Offset(-root.width * .07f, 0f), 46) }
        waitFor("the conversation is on screen mid-swipe") { onScreen(photoWords) }
        throughout("nothing is posted mid-swipe", 3_000) { reports().isEmpty() }
        val released = SystemClock.elapsedRealtime()
        rig.up()
        waitFor("the pager settled on the conversation") { isShown("conversation") }
        postsTheReplyASecondAfter(released)
    }

    private fun postsTheReplyASecondAfter(began: Long) {
        waitFor("the reply is posted as shown", 6_000) { reports().isNotEmpty() }
        val report = reports().first()
        assertEquals("the report", listOf(photo), report.ids())
        val after = report.atMillis - began
        assertTrue("posted $after ms after sampling could begin; a reply posts after a second of sampling", after >= 1_000 - frame)
    }

    // 6: notice-held-while-reading. r1 is on screen at launch; r2 lands while hours is the page.
    private val r1 = "36e25a22-bf67-5b6d-b426-a90a44e990f3"
    private val r2 = "d9ba5b31-ab2c-5447-a5e5-a580c4ef9027"
    private val notifications = app.getSystemService(NotificationManager::class.java)

    @Test fun aNoticeOnTheConversationIsNotPosted() {
        receiveR1OnTheConversation()
        throughout("r1's notice is not in the notification manager", 3_000) { !posted(r1) }
    }

    @Test fun aNoticeOnHoursIsPosted() {
        receiveR1OnTheConversation()
        waitFor("r1 is posted as shown") { reports().any { r1 in it.ids() } }
        waitFor("a read follows the report") { readFrom("conversation/notice-held-while-reading-shown", after = 0) }
        rig.tap(sort("hours") and placed)
        waitFor("hours is the page") { isShown("hours") }
        rig.serve("conversation/notice-held-while-reading-landed")
        val received = SystemClock.elapsedRealtime()
        PhoneNotices.get(app).receive(r2, "reply")
        waitFor("r2's notice is in the notification manager", 3_000) { posted(r2) }
        // r2 is new on the server, so a read's sweep keeps it: posted, not flickered.
        throughout("r2's notice stays in the notification manager", 4_000) { posted(r2) }
        assertTrue("no read followed the notice", readFrom("conversation/notice-held-while-reading-landed", after = received))
    }

    // the notice arrives before r1's one-second dwell ends, so a hold is the foreground
    // rule's, not a sweep of a reply already shown.
    private fun receiveR1OnTheConversation() {
        rig.after("POST /api/shown", "conversation/notice-held-while-reading-shown")
        rig.start("conversation/notice-held-while-reading")
        assertTrue("android's notifications are off", notifications.areNotificationsEnabled())
        waitFor("the conversation is the page") { isShown("conversation") }
        waitFor("r1 is on screen") { onScreen("3 of them test the effect directly") }
        PhoneNotices.get(app).receive(r1, "reply")
    }

    // 12, presence half: presence-rereads-older-page. two retained pages; the older holds
    // friday's google block, which the turn closes without moving the chat token.
    private val olderPage = "GET /api/messages?before=2026-11-27T10%3A06%3A30.912045%2B00%3A00~message~7fb8c62a-6c40-5c2e-895c-94d1fd010a0a"
    private val superseded = "conversation/presence-rereads-older-page-superseded"

    @Test fun aPresenceChangeRereadsEveryRetainedPage() {
        rig.start("conversation/presence-rereads-older-page")
        waitFor("both pages are read") { headPageRead() && rig.journal.any { it.toString() == olderPage && it.served?.status == 200 } }
        waitFor("a presence read answers 304") { rig.journal.any { it.toString() == "GET /api/presence" && it.served?.status == 304 } }
        rig.serve(superseded)
        waitFor("presence answers 200 from the changed server") { changedPresence() != null }
        val changed = checkNotNull(changedPresence()).atMillis
        waitFor("every retained page is read again after that 200") {
            listOf("GET /api/messages", olderPage).all { page ->
                rig.journal.any { it.toString() == page && it.atMillis > changed && it.served?.scenario == superseded }
            }
        }
    }

    @Test fun aChangedOlderRowUpdatesOnScreen() {
        val expired = "the approval request expired"
        val replaced = "this operation was resolved"
        rig.start("conversation/presence-rereads-older-page")
        waitFor("the older page's block is on screen with its words") { onScreenExactly(expired) }
        waitFor("a presence read answers 304") { rig.journal.any { it.toString() == "GET /api/presence" && it.served?.status == 304 } }
        rig.serve(superseded)
        waitFor("the block's new words are on screen") { onScreenExactly(replaced) }
        assertTrue("the block's old words remain", visible(says(expired)).isEmpty())
    }

    private fun changedPresence() =
        rig.journal.firstOrNull { it.toString() == "GET /api/presence" && it.served?.scenario == superseded && it.served.status == 200 }

    // 15: clear-and-undo. three new replies, each taller than the screen, so none is shown.
    private val clearSort = hasContentDescription("clear 3 new replies")
    private val undoSort = hasContentDescription("undo the clear")

    @Test fun clearShowsTheCountAndUndo() {
        offerTheClear()
        rig.tap(clearSort and placed)
        waitFor("the caption counts the cleared replies and undo is offered") { onScreenExactly("3 cleared") && visible(undoSort).isNotEmpty() }
        val seen = SemanticsMatcher("says seen") { node ->
            val text = node.config.getOrNull(SemanticsProperties.Text).orEmpty().map { it.text }
            val spoken = node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty() +
                listOfNotNull(node.config.getOrNull(SemanticsProperties.StateDescription))
            (text + spoken).any { Regex("\\bseen\\b").containsMatchIn(it) }
        }
        assertTrue("a node says seen", visible(seen).isEmpty())
    }

    @Test fun undoRestoresTheNewReplies() {
        offerTheClear()
        val cleared = rig.tap(clearSort and placed)
        waitFor("undo is offered") { visible(undoSort).isNotEmpty() }
        rig.tap(undoSort and placed)
        waitFor("the three replies are new again") {
            visible(clearSort).isNotEmpty() && visible(says("3 cleared")).isEmpty() && visible(hasContentDescription("conversation, 3 new")).isNotEmpty()
        }
        throughout("no clear is posted after undo", cleared + 6_500 - SystemClock.elapsedRealtime()) { clears().isEmpty() }
    }

    @Test fun theClearCommitsAfterFiveSeconds() {
        offerTheClear()
        val cleared = rig.tap(clearSort and placed)
        waitFor("undo is offered", 2_000) { visible(undoSort).isNotEmpty() }
        throughout("undo stays for five seconds", cleared + 4_500 - SystemClock.elapsedRealtime()) { visible(undoSort).isNotEmpty() }
        waitFor("the clear is posted", 3_000) { clears().isNotEmpty() }
        assertEquals("clears posted", 1, clears().size)
        val clear = clears().first()
        assertEquals("the clear's through", "77e8817c-de2c-5414-b870-da5d6da45b29", JSONObject(clear.body.utf8()).getString("through"))
        val after = clear.atMillis - cleared
        assertTrue("posted $after ms after the press; the clear commits at five seconds", after in 5_000 - frame..6_500)
        val anyClear = SemanticsMatcher("a clear sort") { node ->
            node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { Regex("clear \\d+ new repl(y|ies)").matches(it) }
        }
        waitFor("the boundary keeps its caption and offers nothing") {
            onScreenExactly("new since 11:20") && visible(undoSort).isEmpty() && visible(anyClear).isEmpty()
        }
    }

    private fun offerTheClear() {
        rig.after("POST /api/shown/clear", "conversation/clear-and-undo-cleared")
        rig.start("conversation/clear-and-undo")
        waitFor("the boundary offers clear") { visible(clearSort).isNotEmpty() }
    }

    private fun clears() = rig.journal.filter { it.toString() == "POST /api/shown/clear" }

    // 19: placement-arrival-send. a boundary before a reply far taller than the stream; an
    // arrival as tall; a send. 0125's inset is about 4.5 lines of the preceding row.
    private val tall = "b7774950-0a5d-59b0-8ec0-3ed35ec6946b"
    private val tallStart = "the seminar on thursday 3 december is now"
    private val tallEnd = "change the invite again before anyone plans around it"
    private val arrivalStart = "14 papers; 3 of them test the effect directly"
    private val arrivalEnd = "is on the shelf as the december reading list"
    private val caption = "new since 13:58"

    @Test fun firstPlacementIsAtTheBoundaryInset() {
        rig.after("POST /api/shown", "conversation/placement-arrival-send-shown")
        rig.start("conversation/placement-arrival-send")
        waitFor("the boundary is at the inset") { linesBelowTheTop(caption) in inset }
        holdsAcrossARead("the boundary stays at the inset") { linesBelowTheTop(caption) in inset }
        assertTrue("the row before the boundary is off screen", onScreen("can you move thursday"))
        assertTrue("the tall reply's start is off screen", startOnScreen(tallStart))
        assertTrue("the tall reply's end is on screen: the view did not stop at the boundary", endOffScreen(tallEnd))
    }

    @Test fun anArrivalWhilePinnedMovesOnlyToItsTop() {
        arriveWhilePinned()
    }

    @Test fun aBoundaryClampedAtTheBottomStaysThereWhenTheKeyboardOpens() {
        val last = "the photo must be 50 by 70 mm"
        rig.start("conversation/board-writing")
        waitFor("the new 11:20 reply's boundary is placed at the actual bottom") {
            onScreen("new since 11:19") && atBottom(last)
        }
        val (stream, height) = rig.look { checkNotNull(entry(last)).second.let { it.id to it.boundsInRoot.height } }
        rig.tap(hasContentDescription("to jarvis") and placed)
        waitFor("the keyboard has shortened the stream") {
            rig.keyboardUp() && rig.look { rig.nodes(SemanticsMatcher("the stream") { it.id == stream }).single().boundsInRoot.height < height * .8f }
        }
        waitFor("the 11:20 reply still at the bottom above the keyboard", 2_000) { atBottom(last) }
    }

    @Test fun aSendGoesToTheBottom() {
        arriveWhilePinned()
        rig.after("PUT /api/messages/*", "conversation/placement-arrival-send-sent")
        val field = hasContentDescription("to jarvis") and placed
        rig.tap(field)
        waitFor("the keyboard is up") { rig.keyboardUp() }
        val typed = InstrumentationRegistry.getInstrumentation().context.assets
            .open("conversation/scenarios/placement-arrival-send-arrived/typed.txt").use { it.readBytes().decodeToString() }
        rig.type(field, typed)
        waitFor("the field holds the typed words") { nodes(field).single().config.getOrNull(SemanticsProperties.EditableText)?.text == typed }
        // the keyboard's rise must not move the view (§11), or the send below proves nothing.
        val lines = linesBelowTheTop(arrivalStart)
        assertTrue("with the keyboard up the arrival's top is $lines lines down, or the stream is at its bottom", lines in inset && !atBottom(arrivalEnd))
        // in flight the typed words are the foot's (§4), which may scroll too: only the
        // stream's own row counts.
        val stream = checkNotNull(entry(arrivalStart)).second.id
        rig.after("POST /api/shown", "conversation/placement-arrival-send-settled")
        rig.tap(hasContentDescription("send") and placed)
        waitFor("the sent row is in the stream and the stream at its bottom") { entry(typed)?.second?.id == stream && atBottom(typed) }
    }

    // opens at the boundary, reads the tall reply to its end (pinning the view), lets its
    // report turn the server, then lands the arrival and asserts where the view went.
    private fun arriveWhilePinned() {
        rig.after("POST /api/shown", "conversation/placement-arrival-send-shown")
        rig.start("conversation/placement-arrival-send")
        waitFor("the tall reply's start is on screen") { startOnScreen(tallStart) }
        // a tall row is shown once each end has had a second on screen (0125, both ends). the
        // dwell drops long frames, so the start gets three.
        elapse(3_000)
        val stream = checkNotNull(entry(tallStart)).second.id
        repeat(8) {
            if (!atBottom(tallEnd)) {
                val across = rig.look { rig.onScreen(rig.nodes(SemanticsMatcher("the stream") { it.id == stream }).single()) }
                rig.swipe(across.at(.5f, .8f), across.at(.5f, .2f), 150)
            }
        }
        waitFor("the stream is at its bottom", 3_000) { atBottom(tallEnd) }
        waitFor("the tall reply is posted as shown, each end having had a second on screen", 6_000) { reports().any { tall in it.ids() } }
        rig.serve("conversation/placement-arrival-send-arrived")
        waitFor("the arrival is on screen") { onScreen(arrivalStart) }
        waitFor("the view follows to the arrival's top less the inset", 3_000) { linesBelowTheTop(arrivalStart) in inset }
        // a poll later it has neither moved on to the bottom nor back.
        throughout("the view stays at the arrival's top, short of the bottom", 3_500) {
            linesBelowTheTop(arrivalStart) in inset && !atBottom(arrivalEnd)
        }
    }

    // 0125: "about 4.5 line-heights" above the row's top. the row's words sit below its top by
    // its own padding and half-leading, more than a line in some builds.
    private val inset = 3f..7f

    // the stream: the entries' nearest vertically scrolling ancestor (content/conversation/copy.md,
    // added by the tests).

    // the visible node showing [words] in the stream, and the stream.
    private fun entry(words: String): Pair<SemanticsNode, SemanticsNode>? = rig.look {
        visible(pageWords(words)).firstNotNullOfOrNull { node ->
            generateSequence(node.parent) { it.parent }.firstOrNull { SemanticsProperties.VerticalScrollAxisRange in it.config }?.let { node to it }
        }
    }

    // [last] is the stream's last row: at the bottom it is on screen and the range is at its end.
    private fun atBottom(last: String): Boolean = rig.look {
        val range = entry(last)?.second?.config?.get(SemanticsProperties.VerticalScrollAxisRange) ?: return@look false
        if (range.reverseScrolling) range.value() <= 0f else range.value() >= range.maxValue()
    }

    // lines of body text between the stream's top and the top of the row showing [words].
    private fun linesBelowTheTop(words: String): Float = rig.look {
        val (node, stream) = entry(words) ?: return@look Float.NaN
        (node.unclippedInRoot.top - stream.boundsInRoot.top) / line
    }

    // the first line of the row showing [words] lies inside the stream's viewport, however the
    // row splits into nodes: a node's top is its first line.
    private fun startOnScreen(words: String): Boolean = rig.look {
        val (node, stream) = entry(words) ?: return@look false
        val top = node.unclippedInRoot.top
        top >= stream.boundsInRoot.top - 1 && top + line <= stream.boundsInRoot.bottom + 1
    }

    private fun endOffScreen(words: String) = rig.look {
        nodes(pageWords(words)).all { it.boundsInRoot.isEmpty || it.boundsInRoot.bottom < it.unclippedInRoot.bottom - 1 }
    }

    // at rest the stream lies wholly in the window; a page the pager is moving crosses its
    // edge. measured unclipped, so a pager that does not clip its pages is measured too.
    private fun atRest(words: String): Boolean = rig.look {
        val stream = entry(words)?.second ?: return@look false
        val left = stream.unclippedInRoot.left
        left >= -1 && left + stream.size.width <= rig.nodes(isRoot()).single().size.width + 1
    }

    // the shared vocabulary: copy.md's labels and the journal.

    // a lazy list composes rows ahead without placing them, and their bounds are then stale.
    private val placed = SemanticsMatcher("placed") { it.layoutInfo.isPlaced }

    // in a look wherever more than their number is read.
    private fun nodes(matcher: SemanticsMatcher): List<SemanticsNode> = rig.look { rig.nodes(matcher and placed) }

    // placed and not clipped away.
    private fun visible(matcher: SemanticsMatcher) = rig.look { nodes(matcher).filter { !it.boundsInRoot.isEmpty } }

    // a field holding words is not content.
    private val notEditable = !SemanticsMatcher.keyIsDefined(SemanticsProperties.EditableText)

    // content is found by its words, in its text or its spoken label.
    private fun pageWords(words: String) = (hasText(words, substring = true) or hasContentDescription(words, substring = true)) and notEditable

    // exactly [words]: a line of text that is them, or a spoken label that is them or ends with
    // them (copy.md: a spoken prefix, then the text). a reply quoting them inside a sentence,
    // as 7b790314 quotes the expired block, does not match.
    private fun says(words: String) = SemanticsMatcher("says \"$words\"") { node ->
        node.config.getOrNull(SemanticsProperties.Text).orEmpty().any { words in it.text.lines() } ||
            node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it == words || it.endsWith(", $words") }
    } and notEditable

    private fun onScreen(words: String) = visible(pageWords(words)).isNotEmpty()

    private fun onScreenExactly(words: String) = visible(says(words)).isNotEmpty()

    // an index sort: `hours`, `shelf`, `conversation` or `conversation, {N} new` (shell copy, index).
    private fun sort(leaf: String) = SemanticsMatcher("the $leaf sort") { node ->
        node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it == leaf || Regex("$leaf, \\d+ new").matches(it) }
    }

    private fun isShown(leaf: String) = visible(sort(leaf) and isSelected()).size == 1

    // a plate is announced as a pane, `{kind}` or `{kind}, {name}` (shell copy, plates).
    private fun plateIsUp(kind: String) = visible(
        SemanticsMatcher("a $kind plate") { it.config.getOrNull(SemanticsProperties.PaneTitle)?.startsWith(kind) == true },
    ).isNotEmpty()

    private fun headPageRead() = rig.journal.any { it.toString() == "GET /api/messages" && it.served?.status == 200 }

    private fun readFrom(scenario: String, after: Long) =
        rig.journal.any { it.toString() == "GET /api/messages" && it.served?.scenario == scenario && it.atMillis > after }

    private fun reports() = rig.journal.filter { it.toString() == "POST /api/shown" }

    private fun Request.ids(): List<String> = JSONObject(body.utf8()).getJSONArray("ids").let { ids -> List(ids.length(), ids::getString) }

    private fun posted(id: String) = notifications.activeNotifications.any { it.tag == noticeTag(id) }

    // Push.kt's tag for a reply's notice: the server's notice id, a name-based uuid of the message id.
    private fun noticeTag(id: String): String {
        val namespace = UUID.fromString(id)
        val bytes = MessageDigest.getInstance("SHA-1").apply {
            update(ByteBuffer.allocate(16).putLong(namespace.mostSignificantBits).putLong(namespace.leastSignificantBits).array())
        }.digest("jarvis-home-notice:reply".toByteArray())
        bytes[6] = (bytes[6].toInt() and 15 or 80).toByte()
        bytes[8] = (bytes[8].toInt() and 63 or 128).toByte()
        val hash = ByteBuffer.wrap(bytes)
        return UUID(hash.long, hash.long).toString()
    }

    private fun waitFor(what: String, millis: Long = 10_000, fact: () -> Boolean) {
        if (!rig.within(millis, fact)) throw AssertionError("not within $millis ms: $what")
    }

    // a claim that must hold for a window, such as nothing being posted.
    private fun throughout(what: String, millis: Long, fact: () -> Boolean) {
        val end = SystemClock.elapsedRealtime() + millis
        rig.waitUntil("$millis ms to pass", millis + 10_000) {
            if (!fact()) throw AssertionError("broken within $millis ms: $what")
            SystemClock.elapsedRealtime() >= end
        }
    }

    // only for a duration the spec names.
    private fun elapse(millis: Long) = throughout("", millis) { true }

    // a placement made on opening holds across the next head read and a second after it.
    // the jumps §11 fixes come there: the two-step bottom just after opening, a
    // height-triggered jump after a read.
    private fun holdsAcrossARead(what: String, fact: () -> Boolean) {
        val from = SystemClock.elapsedRealtime()
        waitFor("a head read while $what") {
            if (!fact()) throw AssertionError("broken before the next head read: $what")
            rig.journal.any { it.toString() == "GET /api/messages" && it.atMillis > from }
        }
        throughout("$what after the head read", 1_000, fact)
    }
}
