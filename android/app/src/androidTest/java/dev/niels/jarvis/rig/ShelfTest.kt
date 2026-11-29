package dev.niels.jarvis.rig

import android.content.Intent
import android.net.Uri
import android.os.SystemClock
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.ExperimentalTestApi
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipe
import androidx.compose.ui.test.swipeUp
import androidx.lifecycle.Lifecycle
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.espresso.intent.Intents
import dev.niels.jarvis.MainActivity
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * docs/issues/page-and-foot.md §10, the shelf and plates unit's share: 16 but its home line,
 * 12 for the shelf, 18 for a plate's page. written against content/shelf and the copy rows
 * of content/shell and content/shelf, before the unit.
 */
@OptIn(ExperimentalTestApi::class)
class ShelfTest {
    @get:Rule val rig = Rig()

    /** 16: each plate opens over the current leaf: it rises as a sheet with the leaf above it, and the leaf stays the page. */
    @Test fun eachPlateOpensOverTheLeafItWasRaisedFrom() {
        val app = rig.start(platesOverLeaves, link = tableLink)
        for (plate in plates(app)) {
            plate.raise()
            awaitPlate(plate)
            // the area above a plate is the leaf it rose over; a tap there dismisses (spec §3).
            rig.compose.onNode(hasContentDescription(plate.close)).performSemanticsAction(SemanticsActions.OnClick)
            rig.compose.waitUntil("the ${plate.kind} plate falls", 5_000) { !plateUp(plate.kind) }
            awaitLeaf(plate.leaf)
            plate.row?.let { rig.compose.waitUntilAtLeastOneExists(hasContentDescription(it), 5_000) }
        }
    }

    /** 16: each plate locks the pager: a swipe across a plate leafs nothing under it. */
    @Test fun eachPlateLocksThePager() {
        val app = rig.start(platesOverLeaves, link = tableLink)
        for (plate in plates(app)) {
            plate.raise()
            awaitPlate(plate)
            // across a line of the plate's own, so the swipe presses nothing on it. the line's own
            // node, not a container merged over it, gives the height.
            rig.compose.waitUntil("one ${plate.line.description} on the ${plate.kind} plate", 10_000) {
                rig.compose.onAllNodes(plate.line, useUnmergedTree = true).fetchSemanticsNodes().size == 1
            }
            // the plate may still be rising (spec §3), and with the rig's clock (Rig.kt) no wait
            // waits on an animation. measured mid-rise, the swipe would cross a lower line, which
            // may be pressable. so the height is taken once two reads 300 ms apart agree.
            val lineBounds = { rig.compose.onAllNodes(plate.line, useUnmergedTree = true).fetchSemanticsNodes().single().boundsInRoot }
            val deadline = SystemClock.elapsedRealtime() + 5_000
            var before: Rect
            var after = lineBounds()
            do {
                before = after
                hold(300)
                after = lineBounds()
            } while (after != before && SystemClock.elapsedRealtime() < deadline)
            assertEquals("the ${plate.kind} plate's ${plate.line.description} at rest", before, after)
            val y = after.center.y
            val window = rig.compose.onRoot().fetchSemanticsNode().boundsInRoot
            assertTrue("the ${plate.kind} plate's ${plate.line.description} is on screen", y > window.top && y < window.bottom)
            rig.compose.onRoot().performTouchInput {
                swipe(Offset(width * 0.8f, y), Offset(width * 0.2f, y), 300)
                swipe(Offset(width * 0.2f, y), Offset(width * 0.8f, y), 300)
            }
            // twice the longest pager settle the rig measured (467 ms).
            hold(1_000)
            assertTrue("a swipe across the ${plate.kind} plate took it away", plateUp(plate.kind))
            Espresso.pressBackUnconditionally()
            rig.compose.waitUntil("the ${plate.kind} plate falls and the index returns", 5_000) {
                !plateUp(plate.kind) && shownLeaf() != null
            }
            assertEquals("the leaf under the ${plate.kind} plate after two swipes", plate.leaf, shownLeaf())
        }
        // a swipe across the shelf with no plate up leafs: there is a pager the swipes above could have moved.
        leaf("shelf")
        // the tab is selected at the tap, and the pager may then move from hours (spec §3, pager
        // settle); a drag that lands on a moving pager catches it. so wait out a settle, as above.
        hold(1_000)
        rig.compose.onRoot().performTouchInput { swipe(Offset(width * 0.2f, centerY), Offset(width * 0.8f, centerY), 300) }
        awaitLeaf("conversation")
    }

    /** 16: each plate leaves by back: one back takes it away, the app stays, and the leaf it rose over is the page. */
    @Test fun eachPlateLeavesByBack() {
        val app = rig.start(platesOverLeaves, link = tableLink)
        for (plate in plates(app)) {
            plate.raise()
            awaitPlate(plate)
            Espresso.pressBackUnconditionally()
            rig.compose.waitUntil("back takes the ${plate.kind} plate away", 5_000) {
                app.state != Lifecycle.State.RESUMED || !plateUp(plate.kind)
            }
            assertEquals("the app after one back on the ${plate.kind} plate", Lifecycle.State.RESUMED, app.state)
            awaitLeaf(plate.leaf)
            plate.row?.let { rig.compose.waitUntilAtLeastOneExists(hasContentDescription(it), 5_000) }
        }
    }

    /** 16: an artifact launches no browser until `exit`; `exit` hands off its edition once. */
    @Test fun anArtifactLaunchesNoBrowserUntilExit() {
        rig.start(platesOverLeaves)
        leaf("shelf")
        press("notes for the referee, 26 november")
        rig.compose.waitUntil("the work plate rises", 10_000) { plateUp("work") }
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("open this edition in the browser"), 10_000)
        // a presence period with the plate up and read.
        hold(3_000)
        assertEquals("browsers launched before exit", emptyList<Uri>(), browsers())
        press("open this edition in the browser")
        rig.compose.waitUntil("exit hands the edition to a browser", 5_000) { browsers().isNotEmpty() }
        hold(1_000)
        assertEquals(listOf(Uri.parse("$origin/artifacts/referee-notes/0c2e77815ace2197d80b68d5381a5d19840de712")), browsers())
    }

    /** 16: a folder's plate lists the folder. */
    @Test fun aFolderPlateListsItsFolder() {
        rig.start(platesOverLeaves)
        leaf("shelf")
        press("teaching, folder")
        rig.compose.waitUntil("the folder plate rises", 10_000) { plateUp("folder") }
        // not on my drive, which the shelf lists under the plate.
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("seminar, autumn term, folder"), 10_000)
        press("seminar, autumn term, folder")
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("photocopies, folder"), 10_000)
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("attendance, weeks 1–8, sheet, changed 25 november"), 5_000)
    }

    /** 12: the catalog is re-read every 3s while the shelf is the settled leaf, and what it reads is shown. */
    @Test fun theCatalogIsReReadEvery3sWhileTheShelfIsSettled() {
        rig.start(shelfRereadsWhileSettled)
        val entered = SystemClock.elapsedRealtime()
        leaf("shelf")
        rig.compose.waitUntil("five catalog reads on the shelf", 20_000) { reads(catalog, since = entered).size >= 5 }
        assertEvery3s("the catalog", reads(catalog, since = entered))
        // the third answer publishes a sixth edition (shelf/scenarios.md, sequences).
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription(sixthEdition), 5_000)
    }

    /** 12: pending uploads are re-read every 3s while the shelf is the settled leaf, and what they read is shown. */
    @Test fun pendingUploadsAreReReadEvery3sWhileTheShelfIsSettled() {
        rig.start(shelfRereadsWhileSettled)
        val entered = SystemClock.elapsedRealtime()
        leaf("shelf")
        // staged, then created, then filed and gone from pending (shelf/scenarios.md, sequences).
        // the first load may be followed at once by the settle re-read (spec §5.4), so staged
        // may never be drawn and is not awaited.
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("scan-0412.pdf, pdf, in drive, unverified"), 10_000)
        rig.compose.waitUntil("the filed upload leaves the shelf", 6_000) { !exists(describedFrom("scan-0412.pdf, ")) }
        rig.compose.waitUntil("five pending reads on the shelf", 12_000) { reads(pending, since = entered).size >= 5 }
        assertEvery3s("pending uploads", reads(pending, since = entered))
    }

    /** 12: only while settled: neither the catalog nor pending uploads is read while another leaf is settled. */
    @Test fun neitherIsReadWhileAnotherLeafIsSettled() {
        rig.start(shelfRereadsWhileSettled)
        awaitLeaf("conversation")
        // windows of more than two poll periods.
        hold(7_000)
        assertEquals("read while the conversation was settled", emptyList<String>(), shelfReads(since = 0))
        leaf("shelf")
        rig.compose.waitUntil("two reads of each on the shelf", 10_000) { reads(catalog).size >= 2 && reads(pending).size >= 2 }
        leaf("hours")
        val left = SystemClock.elapsedRealtime()
        hold(7_000)
        assertEquals("read while hours was settled", emptyList<String>(), shelfReads(since = left))
        val returned = SystemClock.elapsedRealtime()
        leaf("shelf")
        // back on the shelf the catalog is read again, and its change shows.
        rig.compose.waitUntil("the catalog is read on the shelf again", 5_000) { reads(catalog, since = returned).isNotEmpty() }
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription(sixthEdition), 10_000)
    }

    /** 12: only while settled: neither is read while a swipe holds the shelf part way to the conversation. */
    @Test fun neitherIsReadMidSwipe() {
        rig.start(shelfRereadsWhileSettled)
        leaf("shelf")
        rig.compose.waitUntil("two reads of each on the shelf", 10_000) { reads(catalog).size >= 2 && reads(pending).size >= 2 }
        rig.compose.onRoot().performTouchInput {
            down(center)
            moveBy(Offset(width * 0.3f, 0f))
        }
        val held = SystemClock.elapsedRealtime()
        // the base conversation's empty words: the drag holds the pager between the two leaves.
        rig.compose.waitUntilAtLeastOneExists(hasText("no messages here"), 2_000)
        hold(7_000)
        val during = shelfReads(since = held)
        rig.compose.onRoot().performTouchInput {
            moveBy(Offset(-width * 0.3f, 0f))
            up()
        }
        awaitLeaf("shelf")
        assertEquals("read while a swipe held the pager", emptyList<String>(), during)
    }

    /**
     * 12: no drive listing is requested twice without a user act, while presence changes on
     * every read: on a settled shelf, under a folder plate, and after a switch to recent.
     */
    @Test fun noDriveListingIsRequestedTwiceWithoutAUserAct() {
        rig.start(shelfListingThroughPresence)
        // when each of the test's acts began: a listing may be asked for again only after one.
        val acts = mutableListOf<Long>()
        acts += SystemClock.elapsedRealtime()
        leaf("shelf")
        rig.compose.waitUntil("my drive is listed", 10_000) { reads(myDrive).isNotEmpty() }
        val settled = SystemClock.elapsedRealtime()
        // four poll periods.
        hold(12_000)
        assertTrue("presence moved while the shelf was settled", presenceChanges(since = settled) >= 2)
        assertEquals("listings asked twice on a settled shelf", emptyList<String>(), askedTwiceWithoutAnAct(acts))

        acts += SystemClock.elapsedRealtime()
        press("teaching, folder")
        rig.compose.waitUntil("the folder plate rises", 10_000) { plateUp("folder") }
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("seminar, autumn term, folder"), 10_000)
        val raised = SystemClock.elapsedRealtime()
        // three poll periods.
        hold(9_000)
        assertTrue("presence moved while the folder plate was up", presenceChanges(since = raised) >= 2)
        assertEquals("listings asked twice under a folder plate", emptyList<String>(), askedTwiceWithoutAnAct(acts))

        acts += SystemClock.elapsedRealtime()
        Espresso.pressBackUnconditionally()
        rig.compose.waitUntil("the folder plate falls", 5_000) { !plateUp("folder") }
        acts += SystemClock.elapsedRealtime()
        press("recent files")
        rig.compose.waitUntil("recent is listed", 10_000) { reads(recent).isNotEmpty() }
        val switched = SystemClock.elapsedRealtime()
        // three poll periods.
        hold(9_000)
        assertTrue("presence moved while recent was shown", presenceChanges(since = switched) >= 2)
        assertEquals("listings asked twice after the switch to recent", emptyList<String>(), askedTwiceWithoutAnAct(acts))
    }

    /** 18: recreation restores a plate's page: a pdf of five pages, turned to its third. */
    @Test fun recreationRestoresAPdfPlatesPage() {
        val app = rig.start(pdfPageSurvivesRecreation)
        leaf("shelf")
        press("recent files")
        press("syllabus, autumn term.pdf, pdf, changed 27 november")
        rig.compose.waitUntil("the file plate rises", 10_000) { plateUp("file") }
        // the page image is spoken so, and the page caps too, which a long-click makes pressable (shelf copy, drive file).
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("page 1 of 5"), 10_000)
        press("show page 2")
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("page 2 of 5"), 5_000)
        press("show page 3")
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("page 3 of 5"), 5_000)
        app.recreate()
        rig.compose.waitUntil("the file plate is up after recreation", 10_000) { plateUp("file") }
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("page 3 of 5"), 10_000)
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("show page 2"), 5_000)
        rig.compose.waitUntilAtLeastOneExists(hasContentDescription("show page 4"), 5_000)
        // and it stays there: a page put back and then lost when the pdf opens again is not restored.
        hold(1_000)
        assertTrue("page 3 of 5 a second after recreation", exists(hasContentDescription("page 3 of 5")))
        assertTrue("show page 4 a second after recreation", exists(hasContentDescription("show page 4")))
    }

    // a plate of spec §3 but the message's, as these tests raise it: its kind, the label of the
    // area above it, a line of its own that nothing on it presses (by its copy row), the leaf it
    // rises over, the row that raised it if a row did, and how a test raises it.
    private class RaisedPlate(
        val kind: String,
        val close: String,
        val line: SemanticsMatcher,
        val leaf: String,
        val row: String?,
        val raise: () -> Unit,
    )

    // in an order one start walks: the table is the start's own link, which opens as
    // [Home, Message(reply), table] (spec §5.2). a link that arrives while hours is shown
    // appends, so the source rises over hours.
    private fun plates(app: ActivityScenario<MainActivity>) = listOf(
        // the table's caps, from its message's name (shelf copy, table): 09:12 today.
        RaisedPlate("table 1", "close table", hasContentDescription("table 1, from jarvis, 09:12"), "conversation", null) {},
        // the work's first line, its description; the upload's long status.
        shelfPlate("work", hasText("what to say about the second revision"), "notes for the referee, 26 november"),
        shelfPlate("upload", hasText("only on jarvis; not in drive yet"), "scan-0412.pdf, pdf, only on jarvis"),
        // the drive file's caps.
        shelfPlate("file", hasContentDescription("pdf in drive"), "passport form, filled.pdf, pdf, changed 26 november"),
        // `teaching` has no ancestors and no line but its rows, its sorts and its title, whose one
        // act is a long-click: a swipe that reads as a tap on it does nothing.
        shelfPlate("folder", hasContentDescription("teaching"), "teaching, folder"),
        // the source's caps.
        RaisedPlate("source", "close source", hasContentDescription("source 1, mail"), "hours", null) {
            leaf("hours")
            follow(app, sourceLink)
        },
    )

    private fun shelfPlate(kind: String, line: SemanticsMatcher, row: String) = RaisedPlate(kind, "close $kind", line, "shelf", row) {
        leaf("shelf")
        press(row)
    }

    private fun awaitPlate(plate: RaisedPlate) {
        rig.compose.waitUntil("the ${plate.kind} plate rises", 10_000) { plateUp(plate.kind) }
        rig.compose.waitUntil("the area above the ${plate.kind} plate is spoken ${plate.close}", 5_000) {
            exists(hasContentDescription(plate.close))
        }
    }

    // a plate is announced as a pane: its kind, then the name its raising row showed (shell copy, plates).
    private fun paneOf(kind: String) = SemanticsMatcher("a pane announced as $kind") { node ->
        val title = node.config.getOrNull(SemanticsProperties.PaneTitle)
        title == kind || title?.startsWith("$kind, ") == true
    }

    private fun plateUp(kind: String) = rig.compose.onAllNodes(paneOf(kind), useUnmergedTree = true).fetchSemanticsNodes().isNotEmpty()

    // the index is three tabs, exactly one selected, naming the shown leaf (shell copy, index).
    private val tab = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)

    private fun shownLeaf(): String? = rig.compose.onAllNodes(tab and isSelected()).fetchSemanticsNodes().singleOrNull()
        ?.config?.getOrNull(SemanticsProperties.ContentDescription)?.singleOrNull()?.substringBefore(", ")

    private fun awaitLeaf(name: String) = rig.compose.waitUntil("the index shows $name", 5_000) { shownLeaf() == name }

    // hours or shelf by an index tap, unless it is shown already.
    private fun leaf(name: String) {
        if (shownLeaf() == name) return
        rig.compose.waitUntilExactlyOneExists(tab and hasContentDescription(name), 10_000)
        rig.compose.onNode(tab and hasContentDescription(name)).performSemanticsAction(SemanticsActions.OnClick)
        awaitLeaf(name)
    }

    private fun press(label: String) {
        val node = hasContentDescription(label)
        reveal(node)
        rig.compose.onNode(node).performSemanticsAction(SemanticsActions.OnClick)
    }

    // a lazy row off screen is not composed: drag the shown surface up, slowly, until it is. the
    // first wait is long enough for the read that fills a list, so a list still loading is not scrolled.
    private fun reveal(node: SemanticsMatcher) {
        repeat(8) { attempt ->
            if (within(if (attempt == 0) 5_000 else 1_500) { exists(node) }) return
            rig.compose.onRoot().performTouchInput { swipeUp(centerY + height / 6f, centerY - height / 6f, 800) }
        }
        rig.compose.waitUntil("${node.description} is on screen", 1_500) { exists(node) }
    }

    private fun exists(node: SemanticsMatcher) = rig.compose.onAllNodes(node).fetchSemanticsNodes().isNotEmpty()

    private fun within(millis: Long, fact: () -> Boolean) = try {
        rig.compose.waitUntil(millis, fact)
        true
    } catch (_: ComposeTimeoutException) {
        false
    }

    private fun describedFrom(prefix: String) = SemanticsMatcher("described from $prefix") { node ->
        node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it.startsWith(prefix) }
    }

    // a window for a negative claim: real time passes and the app runs; nothing is asserted meanwhile.
    private fun hold(millis: Long) {
        val end = SystemClock.elapsedRealtime() + millis
        rig.compose.waitUntil(millis + 5_000) { SystemClock.elapsedRealtime() >= end }
    }

    // a deep link while the app is in front: android hands it to the running singleTop
    // activity, which follows it (spec §5.2).
    private fun follow(app: ActivityScenario<MainActivity>, link: String) = app.onActivity {
        it.startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(origin + link)).setClass(it, MainActivity::class.java))
    }

    // what was handed to a browser: every view intent but this app's own activity's.
    private fun browsers() = Intents.getIntents()
        .filter { it.action == Intent.ACTION_VIEW && it.component?.className != MainActivity::class.java.name }
        .map { it.data }

    private fun reads(path: String, since: Long = 0) =
        rig.journal.filter { it.method == "GET" && it.path == path && it.atMillis > since }

    private fun shelfReads(since: Long) = rig.journal
        .filter { it.method == "GET" && (it.path == catalog || it.path == pending) && it.atMillis > since }.map { it.toString() }

    // drive listings asked for a second time with none of the test's acts since the ask before.
    private fun askedTwiceWithoutAnAct(acts: List<Long>) = rig.journal
        .filter { it.method == "GET" && it.path.startsWith("/api/drive/files?") }
        .groupBy { it.path }
        .filterValues { asks -> asks.zipWithNext().any { (before, again) -> acts.none { it > before.atMillis && it < again.atMillis } } }
        .keys.toList()

    private fun presenceChanges(since: Long) =
        rig.journal.count { it.path == "/api/presence" && it.atMillis > since && it.served?.status == 200 }

    // the spec's 3 s between re-reads, from the journal's arrival times, tolerance -500 ms and
    // +1500 ms, over the first five reads. the first is the leaf's first load and the second may
    // be its settle re-read close behind it (spec §5.4), and a timer may tick from either, so the
    // first two gaps have only the ceiling.
    private fun assertEvery3s(what: String, reads: List<Request>) {
        val gaps = reads.take(5).zipWithNext { earlier, later -> later.atMillis - earlier.atMillis }
        assertTrue("$what re-read after $gaps ms", gaps.all { it <= 4_500 } && gaps.drop(2).all { it >= 2_500 })
    }

    // the installed app's origin, as Rig.start reads it.
    private val origin = Class.forName("dev.niels.jarvis.BuildConfig").getField("JARVIS_ORIGIN").get(null) as String

    private companion object {
        const val platesOverLeaves = "shelf/plates-over-leaves"
        const val shelfRereadsWhileSettled = "shelf/shelf-rereads-while-settled"
        const val shelfListingThroughPresence = "shelf/shelf-listing-through-presence"
        const val pdfPageSurvivesRecreation = "shelf/pdf-page-survives-recreation"
        // the 09:12 reply's flight table and the 14:05 reply's first source (shelf/scenarios.md).
        const val tableLink = "/m/c024c98a-428d-5492-9b68-737c3e6ba381/table/1/b6a76f66ebe6f321914b0bad8accfcd7dc760d7ebe755a5b326591f3013806d0"
        const val sourceLink = "/m/2e2267b6-208a-52c9-a9df-3893196afa22/source/1"
        const val sixthEdition = "reading list, december, 6 editions, last 14:30"
        const val catalog = "/api/artifacts"
        const val pending = "/api/drive/pending"
        const val myDrive = "/api/drive/files?folder=root"
        const val recent = "/api/drive/files?recent=true"
    }
}
