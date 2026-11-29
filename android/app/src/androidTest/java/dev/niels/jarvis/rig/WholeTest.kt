package dev.niels.jarvis.rig

import android.content.Intent
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.view.View
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.layout.wrapContentWidth
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.test.junit4.ComposeTestRule
import androidx.compose.ui.test.junit4.v2.createEmptyComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.toSize
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.core.app.ActivityScenario
import androidx.test.espresso.Espresso
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.SpecimenActivity
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.fail
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * spec §10 test 17 [all]: at font scale 1.0, 1.3 and 2.0, light and dark, nothing clipped, every pressable node at
 * least 48dp and labelled, the foot at most 40% of the window above the keyboard. a case is one display and one
 * surface, a unit's dense scenario walked whole: the head's longest legend and the index counting 11 new
 * (shell/dense-head-index); hours with its rows unfolded, then a message plate (hours/hours-dense-day); the
 * conversation with the foot full (conversation/full-foot); the shelf, then a work's plate (shelf/shelf-full). the
 * four claims are read at every station of the walk, every screenful of a leaf or plate included, and each claim's
 * offences are reported apart, each named once, with where it was first seen. dark moves no node; it is walked
 * because the spec names it.
 *
 * nothing clipped, as the tree shows it: no node is drawn smaller than it is laid out (its bounds in the window with
 * clipping against its position and size without), unless a container that scrolls along that axis cuts it, so the
 * rest is a scroll away. the page does not excuse a cut at the sides: its neighbours are other leaves. no text runs
 * past its own box unless its last line ends in an ellipsis. and at the end of each leaf its last words stand clear
 * of the foot, since nothing scrolls them out from under it.
 *
 * what the tree cannot show: a pressable thing is one node whose insides are cleared (Paper's Pressable), and the head
 * is one heading node, so words cut inside either leave no trace. text runs past its box only as compose's layout for
 * speech says, and that is the drawn layout for annotated text and fields alone: for a plain string compose lays the
 * words out again in a default style, smaller than any of Paper's, so a plain string's overflow goes unseen. for
 * these, in light, the walk saves the screen at every station as `whole-{surface}-{scale}-{n}-{station}.png`, which
 * `android/rig shots N whole` pulls. a person looks at them; this test does not.
 *
 * pressable is a click, a long click or a field; at least 48dp is the node's laid-out size both ways (not compose's
 * enlarged touch bounds); labelled is a content description that is not blank. the foot is spec §3's frame read from
 * the page down: every node outside the page (shell/copy.md, added by the tests) and below its top. it must end above
 * the keyboard. its height, from its highest node or the page's end, whichever is higher, down to the keyboard's top
 * or the navigation bar's, is at most 40% of the window above the keyboard. under a plate it is not read, since there
 * it is the leaf's foot less the index; nor on hours or the shelf with the keyboard up, since §3's foot differs
 * between leaves only by the docket, the conversation's, and the full foot is read there both ways.
 */
@RunWith(Parameterized::class)
class WholeTest(private val name: String, private val surface: String, private val display: Display) {
    @get:Rule val rig = Rig()
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val density = instrumentation.targetContext.resources.displayMetrics.density
    private lateinit var decor: View

    // for each claim, its offences, each named once with where it was first seen.
    private val found = Claim.entries.associateWith { linkedMapOf<String, String>() }
    private var stations = 0

    private fun note(claim: Claim, offence: Offence, where: String) {
        found.getValue(claim).putIfAbsent(offence.what, if (offence.measure.isEmpty()) where else "${offence.measure}; $where")
    }

    @Test fun layoutHolds() {
        try {
            when (surface) {
                "head" -> head()
                "hours" -> hours()
                "conversation" -> conversation()
                "shelf" -> shelf()
                else -> error("no surface $surface")
            }
        } catch (stop: Throwable) {
            // what was seen before the walk stopped is kept with the reason it stopped.
            if (found.values.all { it.isEmpty() }) throw stop
            throw AssertionError("$name: the walk stopped after $stations stations, having seen\n${report()}", stop)
        }
        if (found.values.any { it.isNotEmpty() }) fail("$name, over $stations stations\n${report()}")
    }

    private fun report() = found.entries.joinToString("\n") { (claim, offences) ->
        claim.words + ": " + if (offences.isEmpty()) "none seen" else offences.entries.joinToString("") { (what, first) -> "\n  $what ($first)" }
    }

    // shell scenarios.md: the longest legend this server gives, and `11` beside the conversation sort, held on hours.
    private fun head() {
        start("shell/dense-head-index", link = "/todos")
        await("hours to be the shown leaf") { shownLeaf() == "hours" }
        await("the head to say out of quota") {
            exists(hasText("out of quota", substring = true) or hasContentDescription("out of quota", substring = true))
        }
        await("the index to count 11 new") { exists(isTab and hasContentDescription("conversation, 11 new")) }
        station("hours under the longest legend, the index counting 11 new", plate = false)
    }

    // hours scenarios.md: every section, six owed rows, three todos unfolded (one paging its results) and the alerts
    // line unfolded, scrolled through; then the 22 oct owed row's message, a plate over the conversation.
    private fun hours() {
        start("hours/hours-dense-day")
        leaf("hours")
        await("hours to list its owed rows") { exists(labelled("needs a reply")) }
        val unfold = listOf(
            "expense claim for the october conference", "write to the council about the parking permit",
            "send the morning briefing at 07:00", "alerts go to another phone",
        )
        walkLeaf("hours", unfold)
        // the briefing's results past the first fifty, which load as the fiftieth comes into view (hours copy.md).
        reveal(labelled("result, four meetings today, the first at 08:30, 6 oct"))
        val tuners = hasContentDescription("two tuners nearby take january bookings", substring = true)
        reveal(tuners)
        press(tuners)
        await("the message's plate to rise") { exists(hasContentDescription("close message")) }
        await("the plate to show the message") { exists(hasText("evenings or saturday mornings?", substring = true)) }
        walkPlate("the 22 oct message's plate")
    }

    // conversation scenarios.md, 17: the round's consent line, the docket, § renew passport, two shared files and a
    // six-line draft, read with the keyboard up, down and with google's question open, then the conversation
    // scrolled through. the round expires 107 s after launch, so its stations come first.
    private fun conversation() {
        rig.after("POST /api/shown", "conversation/full-foot-shown")
        start("conversation/full-foot")
        await("the conversation to be the shown leaf") { shownLeaf() == "conversation" }
        leaf("hours")
        unfold("renew passport")
        press(hasContentDescription("write to jarvis about renew passport"))
        await("the foot to read § renew passport") { exists(hasContentDescription("about renew passport")) }
        share("passport-photo.jpg", "referee-report-draft.pdf")
        // a slip is read, not pressed: found by its words, or by its spoken `{name}, {size}` where they are cleared.
        // the share lands with the field focused (spec §6), so the keyboard may rise, and §3 hides the index under
        // it: the leaf it landed on is read below, once the keyboard is down.
        await("both files to stand in the foot") { exists(slip("passport-photo.jpg")) && exists(slip("referee-report-draft.pdf")) }
        val field = rig.compose.onNode(hasSetTextAction() and hasContentDescription("to jarvis"))
        field.performClick()
        field.performTextInput(asset("conversation/scenarios/full-foot/typed.txt"))
        await("the keyboard to rise") { keyboardUp() }
        val consent = hasContentDescription("google is waiting")
        await("google's question to wait in the foot") { exists(consent) }
        station("the foot full, keyboard up", plate = false)
        Espresso.closeSoftKeyboard()
        await("the keyboard to fall") { !keyboardUp() }
        await("the share to have landed on the conversation") { shownLeaf() == "conversation" }
        await("the docket to show") { exists(labelled("needs a reply")) }
        station("the foot full, keyboard down", plate = false)
        press(consent)
        await("google's question to open") { exists(consent and stated("expanded")) }
        station("the foot full, google's question open", plate = false)
        press(consent)
        await("google's question to close") { exists(consent and stated("collapsed")) }
        walkLeaf("the conversation")
    }

    // shelf scenarios.md: ten works (two unfolded, one titled at the service's 160 characters), four pending
    // uploads, my drive's 37 rows; then recent's fifty and its next page; then a work's plate.
    private fun shelf() {
        start("shelf/shelf-full")
        leaf("shelf")
        await("the shelf to list its works") { exists(labelled("travel for the conference, 9–11 december")) }
        walkLeaf("the shelf on my drive", listOf("the seminar, autumn term", "a comparison of the three proposals"))
        val recent = hasContentDescription("recent files")
        reveal(recent)
        press(recent)
        await("recent to list") { exists(hasContentDescription("my drive, folder")) }
        walkLeaf("the shelf on recent")
        // recent's next page, asked for as its fiftieth row comes into view (shelf copy.md).
        reveal(labelled("read me first.txt"))
        val work = labelled("notes for the referee")
        reveal(work)
        press(work)
        await("the work's plate to rise") { exists(hasContentDescription("close work")) }
        walkPlate("a work's plate")
    }

    private fun start(scenario: String, link: String? = null) {
        rig.start(scenario, link = link, display = display).onActivity { decor = it.window.decorView }
    }

    // once the screen holds still: every claim read over what is shown, and in light the screen saved for the eye.
    private fun station(where: String, plate: Boolean) {
        steady(rig.compose)
        stations++
        val unmerged = roots(merged = false)
        val merged = roots(merged = true)
        val seen = rig.compose.runOnUiThread {
            val shown = Shown(unmerged.flatMap(::shown), merged.flatMap(::shown))
            mapOf(
                Claim.Clipped to clipped(shown),
                Claim.Small to small(shown, density),
                Claim.Unlabelled to unlabelled(shown),
                Claim.Foot to if (plate) emptyList() else tallFoot(shown, Window(decor)),
            )
        }
        for ((claim, offences) in seen) for (offence in offences) note(claim, offence, where)
        if (!display.dark) save(where)
    }

    // the leaf from its top: a station per screenful, scrolled by 80% of the leaf's height so each row is seen whole
    // once; a row named in [unfold] is unfolded where it shows, and read again. every one of them must be found
    // folded, or what it holds goes unread. at the end, the leaf's last words must stand clear of the foot.
    private fun walkLeaf(where: String, unfold: List<String> = emptyList()) {
        while (scroll(inPlate = false, down = false)) Unit
        val unfolded = mutableListOf<String>()
        var screen = 0
        do {
            station("$where, screen $screen", plate = false)
            // one at a time, looking again after each: an unfolded row can push the next one off the screen, where
            // the list lets it go. it is then found on a later screen.
            while (true) {
                val title = unfold.firstOrNull { it !in unfolded && exists(labelled(it) and stated("collapsed")) } ?: break
                unfold(title)
                unfolded += title
                station("$where, $title unfolded", plate = false)
            }
            check(++screen < 200) { "$where kept growing" }
        } while (scroll(inPlate = false, down = true))
        check(unfolded.size == unfold.size) {
            "$where: never found folded (a label beginning with the title, state collapsed): ${unfold - unfolded.toSet()}"
        }
        val unmerged = roots(merged = false)
        val buried = rig.compose.runOnUiThread { buried(unmerged.flatMap(::shown), Window(decor).above) }
        for (offence in buried) note(Claim.Clipped, offence, "$where, at its end")
    }

    private fun walkPlate(where: String) {
        var screen = 0
        do {
            station("$where, screen $screen", plate = true)
            check(++screen < 200) { "$where kept growing" }
        } while (scroll(inPlate = true, down = true))
    }

    // from the leaf's top down, until [matcher] has a node.
    private fun reveal(matcher: SemanticsMatcher) {
        while (scroll(inPlate = false, down = false)) Unit
        while (!exists(matcher)) check(scroll(inPlate = false, down = true)) { "the leaf has no $matcher" }
    }

    // scrolls the leaf's (or the plate's) list by 80% of its height; true if it moved. the list is the largest
    // shown node that scrolls vertically, in a plate (a pane) or out of one.
    private fun scroll(inPlate: Boolean, down: Boolean): Boolean {
        fun list(): SemanticsNode? {
            val roots = roots(merged = false)
            return rig.compose.runOnUiThread {
                roots.flatMap(::shown).filter {
                    SemanticsProperties.VerticalScrollAxisRange in it.config && SemanticsActions.ScrollBy in it.config &&
                        inPlate(it) == inPlate
                }.maxByOrNull { it.size.width.toLong() * it.size.height }
            }
        }
        fun at(node: SemanticsNode) = rig.compose.runOnUiThread { node.config[SemanticsProperties.VerticalScrollAxisRange].value() }
        val before = list() ?: return false
        val from = at(before)
        rig.compose.runOnUiThread { before.config[SemanticsActions.ScrollBy].action?.invoke(0f, (if (down) .8f else -.8f) * before.size.height) }
        steady(rig.compose)
        val after = list() ?: return false
        return abs(at(after) - from) > .5f
    }

    // the whole display, keyboard included, where `android/rig shots N whole` collects it.
    private fun save(where: String) {
        val station = where.lowercase().replace(Regex("[^a-z0-9]+"), "-").trim('-').take(60)
        val path = "$kept/whole-$surface-${display.fontScale}-${"%03d".format(stations)}-$station.png"
        shell("mkdir -p $kept")
        shell("screencap -p $path")
        check(shell("stat -c %s $path").trim().toLongOrNull()?.let { it > 0 } == true) { "screencap saved nothing at $path" }
    }

    private fun shell(command: String) =
        ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command)).use { it.readBytes().decodeToString() }

    private fun roots(merged: Boolean) = rig.compose.onAllNodes(isRoot(), useUnmergedTree = !merged).fetchSemanticsNodes()

    private fun exists(matcher: SemanticsMatcher) = rig.compose.onAllNodes(matcher).fetchSemanticsNodes().isNotEmpty()

    private fun await(what: String, fact: () -> Boolean) = rig.compose.waitUntil(what, 10_000, fact)

    // through the node's click action, not a touch: a station's claims are about the nodes, not the route to them.
    private fun press(matcher: SemanticsMatcher) {
        await("a node to press: ${matcher.description}") { exists(matcher) }
        rig.compose.onAllNodes(matcher).onFirst().performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun leaf(name: String) {
        await("the index to offer $name") { exists(isTab and labelled(name)) }
        press(isTab and labelled(name))
        await("$name to be the shown leaf") { shownLeaf() == name }
    }

    private fun unfold(title: String) {
        press(labelled(title) and stated("collapsed"))
        await("$title to unfold") { exists(labelled(title) and stated("expanded")) }
    }

    // the index's one selected tab names the leaf shown: `hours`, `conversation` (with its count), `shelf`.
    private fun shownLeaf(): String? = rig.compose.onAllNodes(isTab and isSelected()).fetchSemanticsNodes()
        .singleOrNull()?.config?.getOrNull(SemanticsProperties.ContentDescription)?.firstOrNull()?.substringBefore(',')

    private fun keyboardUp() = rig.compose.runOnUiThread {
        ViewCompat.getRootWindowInsets(decor)?.isVisible(WindowInsetsCompat.Type.ime()) == true
    }

    // a share from another app: the files, from the test apk's assets, through the app's own provider (the cache's
    // verified/ folder), so ShareActivity reads them as content the app can read. the rig has no share of its own.
    private fun share(vararg files: String) {
        val app = instrumentation.targetContext
        val folder = app.cacheDir.resolve("verified").apply { mkdirs() }
        val streams = ArrayList(files.map { file ->
            val copy = folder.resolve(file)
            instrumentation.context.assets.open("conversation/files/$file").use { from -> copy.outputStream().use { from.copyTo(it) } }
            FileProvider.getUriForFile(app, "dev.niels.jarvis.files", copy)
        })
        app.startActivity(
            Intent(Intent.ACTION_SEND_MULTIPLE).setClassName(app, "dev.niels.jarvis.ShareActivity").setType("*/*")
                .putParcelableArrayListExtra(Intent.EXTRA_STREAM, streams)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_GRANT_READ_URI_PERMISSION),
        )
    }

    private fun asset(path: String) = instrumentation.context.assets.open(path).use { it.readBytes().decodeToString() }

    companion object {
        @JvmStatic
        @Parameterized.Parameters(name = "{0}")
        fun cases(): List<Array<Any>> = listOf(1f, 1.3f, 2f).flatMap { scale ->
            listOf(false, true).flatMap { dark ->
                listOf("head", "hours", "conversation", "shelf").map { surface ->
                    arrayOf("$surface-${if (dark) "dark" else "light"}-$scale", surface, Display(fontScale = scale, dark = dark))
                }
            }
        }
    }
}

/**
 * WholeTest's readers on a frame drawn here, since the app's own does not exist yet: a head, a pager whose first leaf
 * is a list, and a foot with a field. faulty, the frame plants each offence the readers name; sound, it plants none,
 * and the readers must say nothing. it shows that the readers bite and hold their tongue; it says nothing of the app.
 */
class WholeReadersTest {
    @get:Rule val compose = createEmptyComposeRule()
    private val density = InstrumentationRegistry.getInstrumentation().targetContext.resources.displayMetrics.density

    @Test fun aFaultyFrameShowsEveryPlantedOffence() {
        val seen = read(faulty = true)
        val planted = listOf(
            "\"a line far wider than its box\" is cut",
            "\"a sentence too long for one line\" runs past its box without an ellipsis",
            "\"small\" is 24.2 × 24.2 dp",
            "has no spoken label",
            "of the window above the keyboard",
            "\"row 39\", the leaf's last, ends under the foot",
            "under the keyboard",
        )
        assertEquals("planted and not seen, among $seen", emptyList<String>(), planted.filter { fragment -> seen.none { fragment in it } })
    }

    @Test fun aSoundFrameShowsNone() = assertEquals(emptyList<String>(), read(faulty = false))

    // the frame read as a walk reads a leaf: at its top, at its end, with the keyboard up and with it down again.
    private fun read(faulty: Boolean): List<String> = ActivityScenario.launch(SpecimenActivity::class.java).use { scenario ->
        lateinit var decor: View
        scenario.onActivity {
            it.enableEdgeToEdge()
            it.setContent { Frame(faulty) }
            decor = it.window.decorView
        }
        compose.waitUntil(10_000) { compose.onAllNodesWithText("row 0").fetchSemanticsNodes().isNotEmpty() }
        val seen = mutableListOf<String>()
        fun station(readers: (Shown, Window) -> List<Offence>) {
            steady(compose)
            val unmerged = compose.onAllNodes(isRoot(), useUnmergedTree = true).fetchSemanticsNodes()
            val merged = compose.onAllNodes(isRoot()).fetchSemanticsNodes()
            val offences = compose.runOnUiThread { readers(Shown(unmerged.flatMap(::shown), merged.flatMap(::shown)), Window(decor)) }
            seen += offences.map { "${it.what}: ${it.measure}" }
        }
        fun keyboardUp() = compose.runOnUiThread { ViewCompat.getRootWindowInsets(decor)?.isVisible(WindowInsetsCompat.Type.ime()) == true }
        station { shown, window -> clipped(shown) + small(shown, density) + unlabelled(shown) + tallFoot(shown, window) }
        val list = compose.onNode(SemanticsMatcher.keyIsDefined(SemanticsProperties.VerticalScrollAxisRange))
        list.performSemanticsAction(SemanticsActions.ScrollToIndex) { it(40) }
        station { shown, window -> buried(shown.unmerged, window.above) }
        compose.onNode(hasSetTextAction()).performClick()
        compose.waitUntil(15_000) { keyboardUp() }
        station { shown, window -> tallFoot(shown, window) }
        // as the walk lowers it before reading the foot with the keyboard down.
        Espresso.closeSoftKeyboard()
        compose.waitUntil(10_000) { !keyboardUp() }
        station { shown, window -> tallFoot(shown, window) }
        seen
    }
}

// faulty: a line cut at the side inside the page, annotated words cut without an ellipsis (a plain string's would
// go unseen), a 24dp pressable, an unlabelled one, and a foot half the window tall laid over the page and under the
// keyboard. sound: none of these.
@Composable
private fun Frame(faulty: Boolean) {
    var words by remember { mutableStateOf("") }
    val leaf = @Composable {
        LazyColumn(Modifier.fillMaxSize()) {
            item {
                Box(Modifier.width(if (faulty) 120.dp else 360.dp).clipToBounds()) {
                    BasicText("a line far wider than its box", Modifier.wrapContentWidth(Alignment.Start, unbounded = true), softWrap = false)
                }
            }
            item {
                BasicText(
                    AnnotatedString("a sentence too long for one line"), Modifier.width(120.dp), maxLines = 1,
                    overflow = if (faulty) TextOverflow.Clip else TextOverflow.Ellipsis,
                )
            }
            items(40) { BasicText("row $it", Modifier.height(48.dp)) }
        }
    }
    val field = @Composable {
        BasicTextField(words, { words = it }, Modifier.fillMaxWidth().heightIn(min = 48.dp).semantics { contentDescription = "to jarvis" })
    }
    val pager = @Composable { modifier: Modifier ->
        HorizontalPager(rememberPagerState { 3 }, modifier) { page -> if (page == 0) leaf() else BasicText("leaf $page") }
    }
    if (faulty) {
        Box(Modifier.fillMaxSize().background(Color.White)) {
            Column(Modifier.fillMaxSize()) {
                BasicText("jarvis", Modifier.height(40.dp))
                pager(Modifier.fillMaxSize())
            }
            Column(Modifier.align(Alignment.BottomCenter).fillMaxWidth().fillMaxHeight(.5f).background(Color.White)) {
                Box(Modifier.size(24.dp).clickable {}.semantics { contentDescription = "small" })
                Spacer(Modifier.weight(1f))
                Box(Modifier.size(48.dp).clickable {})
                field()
            }
        }
    } else {
        Column(Modifier.fillMaxSize().background(Color.White).windowInsetsPadding(WindowInsets.safeDrawing)) {
            BasicText("jarvis", Modifier.height(40.dp))
            pager(Modifier.weight(1f))
            Box(Modifier.size(48.dp).clickable {}.semantics { contentDescription = "send" })
            field()
        }
    }
}

private enum class Claim(val words: String) {
    Clipped("nothing clipped"),
    Small("every pressable node at least 48dp"),
    Unlabelled("every pressable node labelled"),
    Foot("the foot at most 40% of the window above the keyboard"),
}

// what is wrong, in words that stay the same however far the leaf is scrolled, so it is named once; and the
// measurements of the first sighting.
private class Offence(val what: String, val measure: String = "")

// the window in px from its top: above, the keyboard's top, or the window's foot when it is down; floor, where the
// app's own drawing ends, the keyboard's top or the navigation bar's. main thread.
private class Window(decor: View) {
    private val insets = ViewCompat.getRootWindowInsets(decor)
    val above = decor.height - (insets?.getInsets(WindowInsetsCompat.Type.ime())?.bottom ?: 0)
    val floor = minOf(above, decor.height - (insets?.getInsets(WindowInsetsCompat.Type.navigationBars())?.bottom ?: 0))
}

// where screenshots wait on the device for `android/rig shots` to pull them.
private const val kept = "/data/local/tmp/rig-shots"

// the screen as the tree has it: every shown node's place, words and state. a station is read once this has held
// still for 300 ms, longer than a scroll's, a plate's or the keyboard's settle and shorter than the tail's
// one-second tick.
private fun steady(compose: ComposeTestRule) {
    var last: List<String>? = null
    var since = 0L
    compose.waitUntil("the screen to hold still for 300 ms", 15_000) {
        val roots = compose.onAllNodes(isRoot(), useUnmergedTree = true).fetchSemanticsNodes()
        val now = compose.runOnUiThread {
            roots.flatMap(::shown).map {
                "${it.id} ${it.boundsInWindow} ${words(it)} ${it.config.getOrNull(SemanticsProperties.StateDescription)}"
            }
        }
        val time = SystemClock.elapsedRealtime()
        if (now != last) {
            last = now
            since = time
        }
        time - since >= 300
    }
}

// the nodes on show at one station, depth first: the unmerged tree for bounds and words, the merged one for what a
// screen reader takes as one pressable thing.
private class Shown(val unmerged: List<SemanticsNode>, val merged: List<SemanticsNode>)

private val isTab = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)

private fun labelled(prefix: String) = SemanticsMatcher("a label beginning \"$prefix\"") { node ->
    node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it.startsWith(prefix) }
}

private fun stated(state: String) = SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, state)

private fun slip(name: String) = hasText(name) or labelled(name)

// [root] and what it holds, less any subtree hidden from speech (the leaf under a plate) and anything not placed.
@Suppress("DEPRECATION")
private fun shown(root: SemanticsNode): List<SemanticsNode> {
    if (SemanticsProperties.HideFromAccessibility in root.config || SemanticsProperties.InvisibleToUser in root.config) return emptyList()
    return listOfNotNull(root.takeIf { it.layoutInfo.isPlaced }) + root.children.flatMap(::shown)
}

private fun lineage(node: SemanticsNode) = generateSequence(node) { it.parent }

private fun inPlate(node: SemanticsNode) = lineage(node).any { SemanticsProperties.PaneTitle in it.config }

private fun words(node: SemanticsNode): String = node.config.getOrNull(SemanticsProperties.ContentDescription)?.joinToString()
    ?: node.config.getOrNull(SemanticsProperties.Text)?.joinToString()
    ?: node.config.getOrNull(SemanticsProperties.EditableText)?.text
    ?: ""

// a node without words of its own is named by those of the nearest node around it that has some.
private fun describe(node: SemanticsNode): String {
    val words = words(node).replace('\n', ' ')
    if (words.isNotBlank()) return "\"${words.take(60)}\""
    val around = lineage(node).drop(1).map(::words).firstOrNull(String::isNotBlank)?.replace('\n', ' ')
    return "a node without words" + (around?.let { " inside \"${it.take(40)}\"" } ?: "")
}

private fun pressable(node: SemanticsNode) = SemanticsActions.OnClick in node.config ||
    SemanticsActions.OnLongClick in node.config || SemanticsActions.SetText in node.config

// the page (shell/copy.md, added by the tests): of the nodes that scroll sideways inside no other such node and
// outside any plate, the one nearest the top. spec §3's frame puts only the head above it.
private fun pager(nodes: List<SemanticsNode>): SemanticsNode? = nodes.filter { node ->
    SemanticsProperties.HorizontalScrollAxisRange in node.config && !inPlate(node) &&
        lineage(node).drop(1).none { SemanticsProperties.HorizontalScrollAxisRange in it.config }
}.minByOrNull { it.boundsInWindow.top }

// what stands outside the page, neither holding it nor wholly above it: spec §3's foot.
private fun foot(nodes: List<SemanticsNode>, pager: SemanticsNode): List<SemanticsNode> = nodes.filter { node ->
    val bounds = node.boundsInWindow
    lineage(node).none { it.id == pager.id } && lineage(pager).none { it.id == node.id } &&
        bounds.width > 0 && bounds.height > 0 && bounds.bottom > pager.boundsInWindow.top + 1
}

private fun clipped(shown: Shown): List<Offence> {
    val page = pager(shown.unmerged)?.id
    fun scrolls(node: SemanticsNode, sideways: Boolean) = if (sideways) {
        SemanticsProperties.HorizontalScrollAxisRange in node.config && node.id != page
    } else {
        SemanticsProperties.VerticalScrollAxisRange in node.config
    }
    return shown.unmerged.flatMap { node ->
        val laid = Rect(node.positionInWindow, node.size.toSize())
        val drawn = node.boundsInWindow
        val offences = mutableListOf<Offence>()
        if (laid.width > 0 && laid.height > 0) {
            val gone = drawn.width <= 0 || drawn.height <= 0
            val sides = gone || abs(drawn.left - laid.left) > 1 || abs(drawn.right - laid.right) > 1
            val ends = gone || abs(drawn.top - laid.top) > 1 || abs(drawn.bottom - laid.bottom) > 1
            val ancestors = lineage(node).drop(1)
            val excused = if (gone) {
                ancestors.any { scrolls(it, sideways = true) || scrolls(it, sideways = false) }
            } else {
                (!sides || ancestors.any { scrolls(it, sideways = true) }) && (!ends || ancestors.any { scrolls(it, sideways = false) })
            }
            if (!excused) offences += Offence("${describe(node)} is cut", "drawn $drawn of $laid")
        }
        // a plain string's layout for speech is rebuilt, at the full width of its constraints and in a default style,
        // so only a layout as wide as its own box can describe what is drawn; for a plain string that fits it still
        // does not (see the class's comment). it can only under-report.
        val layouts = mutableListOf<TextLayoutResult>()
        node.config.getOrNull(SemanticsActions.GetTextLayoutResult)?.action?.invoke(layouts)
        for (layout in layouts.filter { abs(it.size.width - it.multiParagraph.width) <= 1 && it.lineCount > 0 }) {
            if (layout.didOverflowHeight && !layout.isLineEllipsized(layout.lineCount - 1)) {
                offences += Offence("${describe(node)} runs past its box without an ellipsis", "at ${node.boundsInWindow}")
            }
        }
        offences
    }
}

// at a leaf's end the page's lowest words or pressable thing ends above the foot and the keyboard: there no scroll
// brings out what lies under them.
private fun buried(nodes: List<SemanticsNode>, above: Int): List<Offence> {
    val pager = pager(nodes) ?: return emptyList()
    val floor = minOf(above.toFloat(), foot(nodes, pager).minOfOrNull { it.boundsInWindow.top } ?: Float.MAX_VALUE)
    val last = nodes.filter { node ->
        lineage(node).drop(1).any { it.id == pager.id } && (words(node).isNotBlank() || pressable(node)) && node.boundsInWindow.height > 0
    }.maxByOrNull { it.boundsInWindow.bottom } ?: return emptyList()
    if (last.boundsInWindow.bottom <= floor + 1) return emptyList()
    return listOf(Offence("${describe(last)}, the leaf's last, ends under the foot", "at %.0f px, the foot from %.0f".format(last.boundsInWindow.bottom, floor)))
}

private fun small(shown: Shown, density: Float): List<Offence> = shown.merged.filter(::pressable).mapNotNull { node ->
    val least = 48 * density - 1
    if (node.size.width >= least && node.size.height >= least) return@mapNotNull null
    Offence("${describe(node)} is %.1f × %.1f dp".format(node.size.width / density, node.size.height / density), "at ${node.boundsInWindow}")
}

private fun unlabelled(shown: Shown): List<Offence> = shown.merged.filter(::pressable)
    .filter { node -> node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().all(String::isBlank) }
    .map { Offence("${describe(it)} has no spoken label", "at ${it.boundsInWindow}") }

// the foot runs from the top of what stands below the page, or from the page's end when that is higher (the foot's
// own padding), down to the floor (the space under its last node is the foot's; the navigation bar is not).
private fun tallFoot(shown: Shown, window: Window): List<Offence> {
    val pager = pager(shown.unmerged) ?: return listOf(Offence("no node holds the leaves sideways (spec §3: three leaves on a horizontal pager)"))
    val foot = foot(shown.unmerged, pager)
    if (foot.isEmpty()) return listOf(Offence("nothing stands outside the head and the page"))
    val top = minOf(pager.boundsInWindow.bottom, foot.minOf { it.boundsInWindow.top })
    val bottom = foot.maxOf { it.boundsInWindow.bottom }
    val offences = mutableListOf<Offence>()
    if (bottom > window.above + 1) offences += Offence("the foot runs %.0f px under the keyboard".format(bottom - window.above))
    val height = window.floor - top
    if (height > .4f * window.above + 1) {
        offences += Offence(
            "the foot is %.0f%% of the window above the keyboard (%.0f of %d px)".format(100 * height / window.above, height, window.above),
        )
    }
    return offences
}
