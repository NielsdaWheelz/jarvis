package dev.niels.jarvis.rig

import android.content.Intent
import android.os.SystemClock
import android.view.View
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isRoot
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.toSize
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.espresso.Espresso
import androidx.test.platform.app.InstrumentationRegistry
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * spec §10 test 17 [all]: at font scale 1.0, 1.3 and 2.0, light and dark, nothing clipped, every pressable node at
 * least 48dp and labelled, the foot at most 40% of the window above the keyboard. each claim is a method; each runs
 * once per display and per surface, a unit's dense scenario walked whole: the head's longest legend and the index
 * counting 11 new (shell/dense-head-index); hours with its rows unfolded, then a message plate
 * (hours/hours-dense-day); the conversation with the foot full (conversation/full-foot); the shelf, then a work's
 * plate (shelf/shelf-full). a claim is read at every station of the walk, every screenful of a leaf or plate
 * included, and its offences are reported together, each with the first station it was seen at.
 *
 * nothing clipped, as observed: no node of the semantics tree is drawn smaller than it is laid out (its bounds in
 * the window with clipping against its position and size without), unless a container that scrolls along that axis
 * cuts it, so the rest is a scroll away. the pager does not excuse a cut at the sides: its neighbours are other
 * leaves. and no text in the tree runs past its own box unless its last line ends in an ellipsis. words inside a
 * pressable thing are cleared from the tree (Paper's Pressable), so they count only through that node's bounds.
 *
 * pressable is a click, a long click or a field; at least 48dp is the node's laid-out size both ways (not compose's
 * enlarged touch bounds); labelled is a content description that is not blank. the foot is everything outside the
 * head and the page: the nodes neither in the pager nor holding it nor above it. its share is its height over the
 * window's above the keyboard; under a plate it is not read, since there it is the leaf's foot less the index.
 */
@RunWith(Parameterized::class)
class WholeTest(private val name: String, private val surface: String, private val display: Display) {
    @get:Rule val rig = Rig()
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val density = instrumentation.targetContext.resources.displayMetrics.density
    private lateinit var decor: View

    @Test fun nothingIsClipped() = everywhere { _, nodes -> clipped(nodes) }

    @Test fun everyPressableNodeIsAtLeast48dp() = everywhere { _, nodes -> small(nodes, density) }

    @Test fun everyPressableNodeIsLabelled() = everywhere { _, nodes -> unlabelled(nodes) }

    @Test fun theFootIsAtMostFortyPercentOfTheWindowAboveTheKeyboard() =
        everywhere { plate, nodes -> if (plate) emptyList() else tallFoot(nodes, decor) }

    // walks the surface; at each station, once the screen holds still, reads [offences] over the shown nodes; then
    // asserts there were none.
    private fun everywhere(offences: (plate: Boolean, nodes: Shown) -> List<String>) {
        val found = linkedMapOf<String, String>()
        val stations = mutableListOf<String>()
        walk { station, plate ->
            steady()
            stations += station
            val unmerged = roots(merged = false)
            val merged = roots(merged = true)
            val seen = rig.compose.runOnUiThread { offences(plate, Shown(unmerged.flatMap(::shown), merged.flatMap(::shown))) }
            for (offence in seen) found.putIfAbsent(offence, station)
        }
        assertEquals(
            "$name, over ${stations.size} stations: offence (first station)",
            emptyList<String>(),
            found.map { (offence, station) -> "$offence ($station)" },
        )
    }

    private fun walk(station: (String, Boolean) -> Unit) = when (surface) {
        "head" -> head(station)
        "hours" -> hours(station)
        "conversation" -> conversation(station)
        "shelf" -> shelf(station)
        else -> error("no surface $surface")
    }

    // shell scenarios.md: the longest legend this server gives, and `11` beside the conversation sort, held on hours.
    private fun head(station: (String, Boolean) -> Unit) {
        start("shell/dense-head-index", link = "/todos")
        await("hours to be the shown leaf") { shownLeaf() == "hours" }
        await("the head to say out of quota") {
            exists(hasText("out of quota", substring = true) or hasContentDescription("out of quota", substring = true))
        }
        await("the index to count 11 new") { exists(isTab and hasContentDescription("conversation, 11 new")) }
        station("hours under the longest legend, the index counting 11 new", false)
    }

    // hours scenarios.md: every section, six owed rows, three todos unfolded (one paging its results) and the alerts
    // line unfolded, scrolled through; then the 22 oct owed row's message, a plate over the conversation.
    private fun hours(station: (String, Boolean) -> Unit) {
        start("hours/hours-dense-day")
        leaf("hours")
        await("hours to list its owed rows") { exists(labelled("needs a reply")) }
        val unfold = listOf(
            "expense claim for the october conference", "write to the council about the parking permit",
            "send the morning briefing at 07:00", "alerts go to another phone",
        )
        walkLeaf("hours", station, unfold)
        val tuners = hasContentDescription("two tuners nearby take january bookings", substring = true)
        reveal(tuners)
        press(tuners)
        await("the message's plate to rise") { exists(hasContentDescription("close message")) }
        await("the plate to show the message") { exists(hasText("evenings or saturday mornings?", substring = true)) }
        walkPlate("the 22 oct message's plate", station)
    }

    // conversation scenarios.md, 17: the round's consent line, the docket, § renew passport, two shared files and a
    // six-line draft, read with the keyboard up, down and with google's question open, then the conversation
    // scrolled through. the round expires 107 s after launch, so its stations come first.
    private fun conversation(station: (String, Boolean) -> Unit) {
        rig.after("POST /api/shown", "conversation/full-foot-shown")
        start("conversation/full-foot")
        await("the conversation to be the shown leaf") { shownLeaf() == "conversation" }
        leaf("hours")
        unfold("renew passport")
        press(hasContentDescription("write to jarvis about renew passport"))
        await("the foot to read § renew passport") { exists(hasContentDescription("about renew passport")) }
        share("passport-photo.jpg", "referee-report-draft.pdf")
        await("the share to land on the conversation") { shownLeaf() == "conversation" }
        await("both files to stand in the foot") { exists(labelled("passport-photo.jpg")) && exists(labelled("referee-report-draft.pdf")) }
        val field = rig.compose.onNode(hasSetTextAction() and hasContentDescription("to jarvis"))
        field.performClick()
        field.performTextInput(asset("conversation/scenarios/full-foot/typed.txt"))
        await("the keyboard to rise") { keyboardUp() }
        val consent = hasContentDescription("google is waiting")
        await("google's question to wait in the foot") { exists(consent) }
        station("the foot full, keyboard up", false)
        Espresso.closeSoftKeyboard()
        await("the keyboard to fall") { !keyboardUp() }
        await("the docket to show") { exists(labelled("needs a reply")) }
        station("the foot full, keyboard down", false)
        press(consent)
        await("google's question to open") { exists(consent and stated("expanded")) }
        station("the foot full, google's question open", false)
        press(consent)
        await("google's question to close") { exists(consent and stated("collapsed")) }
        walkLeaf("the conversation", station)
    }

    // shelf scenarios.md: ten works (two unfolded, one titled at the service's 160 characters), four pending
    // uploads, my drive's 37 rows; then recent's fifty and its next page; then a work's plate.
    private fun shelf(station: (String, Boolean) -> Unit) {
        start("shelf/shelf-full")
        leaf("shelf")
        await("the shelf to list its works") { exists(labelled("travel for the conference, 9–11 december")) }
        walkLeaf("the shelf on my drive", station, listOf("the seminar, autumn term", "a comparison of the three proposals"))
        val recent = hasContentDescription("recent files")
        reveal(recent)
        press(recent)
        await("recent to list") { exists(hasContentDescription("my drive, folder")) }
        walkLeaf("the shelf on recent", station)
        val work = labelled("notes for the referee")
        reveal(work)
        press(work)
        await("the work's plate to rise") { exists(hasContentDescription("close work")) }
        walkPlate("a work's plate", station)
    }

    private fun start(scenario: String, link: String? = null) {
        rig.start(scenario, link = link, display = display).onActivity { decor = it.window.decorView }
    }

    // the leaf from its top: a station per screenful, scrolled by 80% of the leaf's height so each row is seen whole
    // once; a row named in [unfold] is unfolded where it shows, and read again.
    private fun walkLeaf(where: String, station: (String, Boolean) -> Unit, unfold: List<String> = emptyList()) {
        while (scroll(inPlate = false, down = false)) Unit
        var screen = 0
        do {
            station("$where, screen $screen", false)
            for (title in unfold.filter { exists(labelled(it) and stated("collapsed")) }) {
                unfold(title)
                station("$where, $title unfolded", false)
            }
            check(++screen < 200) { "$where kept growing" }
        } while (scroll(inPlate = false, down = true))
    }

    private fun walkPlate(where: String, station: (String, Boolean) -> Unit) {
        var screen = 0
        do {
            station("$where, screen $screen", true)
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
                        lineage(it).any { node -> SemanticsProperties.PaneTitle in node.config } == inPlate
                }.maxByOrNull { it.size.width.toLong() * it.size.height }
            }
        }
        fun at(node: SemanticsNode) = rig.compose.runOnUiThread { node.config[SemanticsProperties.VerticalScrollAxisRange].value() }
        val before = list() ?: return false
        val from = at(before)
        rig.compose.runOnUiThread { before.config[SemanticsActions.ScrollBy].action?.invoke(0f, (if (down) .8f else -.8f) * before.size.height) }
        steady()
        val after = list() ?: return false
        return abs(at(after) - from) > .5f
    }

    // the screen as the tree has it: every shown node's place, words and state. a station is read once this has held
    // still for 300 ms, longer than a scroll's or a plate's settle and shorter than the tail's one-second tick.
    private fun steady() {
        var last: List<String>? = null
        var since = 0L
        rig.compose.waitUntil("the screen to hold still for 300 ms", 15_000) {
            val roots = roots(merged = false)
            val now = rig.compose.runOnUiThread {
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

// the nodes on show at one station, depth first: the unmerged tree for bounds and words, the merged one for what a
// screen reader takes as one pressable thing.
private class Shown(val unmerged: List<SemanticsNode>, val merged: List<SemanticsNode>)

private val isTab = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)

private fun labelled(prefix: String) = SemanticsMatcher("a label beginning \"$prefix\"") { node ->
    node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it.startsWith(prefix) }
}

private fun stated(state: String) = SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, state)

// [root] and what it holds, less any subtree hidden from speech (the leaf under a plate) and anything not placed.
@Suppress("DEPRECATION")
private fun shown(root: SemanticsNode): List<SemanticsNode> {
    if (SemanticsProperties.HideFromAccessibility in root.config || SemanticsProperties.InvisibleToUser in root.config) return emptyList()
    return listOfNotNull(root.takeIf { it.layoutInfo.isPlaced }) + root.children.flatMap(::shown)
}

private fun lineage(node: SemanticsNode) = generateSequence(node) { it.parent }

private fun words(node: SemanticsNode): String = node.config.getOrNull(SemanticsProperties.ContentDescription)?.joinToString()
    ?: node.config.getOrNull(SemanticsProperties.Text)?.joinToString()
    ?: node.config.getOrNull(SemanticsProperties.EditableText)?.text
    ?: ""

private fun describe(node: SemanticsNode): String {
    val words = words(node).replace('\n', ' ')
    return if (words.isBlank()) "a node at ${node.boundsInWindow.topLeft}" else "\"${words.take(60)}\""
}

private fun scrolls(node: SemanticsNode, sideways: Boolean): Boolean = if (sideways) {
    SemanticsProperties.HorizontalScrollAxisRange in node.config &&
        SemanticsActions.PageLeft !in node.config && SemanticsActions.PageRight !in node.config
} else {
    SemanticsProperties.VerticalScrollAxisRange in node.config
}

private fun clipped(shown: Shown): List<String> = shown.unmerged.flatMap { node ->
    val laid = Rect(node.positionInWindow, node.size.toSize())
    val drawn = node.boundsInWindow
    val offences = mutableListOf<String>()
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
        if (!excused) offences += "${describe(node)} is cut: drawn $drawn of $laid"
    }
    // compose rebuilds a plain string's layout for speech at the full width of its constraints, so only a layout as
    // wide as its own box describes what is drawn.
    val layouts = mutableListOf<TextLayoutResult>()
    node.config.getOrNull(SemanticsActions.GetTextLayoutResult)?.action?.invoke(layouts)
    for (layout in layouts.filter { abs(it.size.width - it.multiParagraph.width) <= 1 && it.lineCount > 0 }) {
        if (layout.didOverflowHeight && !layout.isLineEllipsized(layout.lineCount - 1)) {
            offences += "${describe(node)} runs past its box without an ellipsis"
        }
    }
    offences
}

private fun pressable(node: SemanticsNode) = SemanticsActions.OnClick in node.config ||
    SemanticsActions.OnLongClick in node.config || SemanticsActions.SetText in node.config

private fun small(shown: Shown, density: Float): List<String> = shown.merged.filter(::pressable).mapNotNull { node ->
    val least = 48 * density - 1
    if (node.size.width >= least && node.size.height >= least) return@mapNotNull null
    "${describe(node)} is %.1f × %.1f dp".format(node.size.width / density, node.size.height / density)
}

private fun unlabelled(shown: Shown): List<String> = shown.merged.filter(::pressable)
    .filter { node -> node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().all(String::isBlank) }
    .map { "${describe(it)} has no spoken label" }

private fun tallFoot(shown: Shown, decor: View): List<String> {
    val nodes = shown.unmerged
    val pager = nodes.firstOrNull { SemanticsActions.PageLeft in it.config || SemanticsActions.PageRight in it.config }
        ?: return listOf("no node pages the leaves (spec §3: three leaves on a horizontal pager)")
    val page = pager.boundsInWindow
    val foot = nodes.filter { node ->
        val bounds = node.boundsInWindow
        node.id != pager.id && lineage(node).none { it.id == pager.id } && lineage(pager).none { it.id == node.id } &&
            bounds.width > 0 && bounds.height > 0 && bounds.bottom > page.top + 1
    }
    if (foot.isEmpty()) return listOf("nothing stands outside the head and the page")
    val height = foot.maxOf { it.boundsInWindow.bottom } - foot.minOf { it.boundsInWindow.top }
    val above = decor.height - (ViewCompat.getRootWindowInsets(decor)?.getInsets(WindowInsetsCompat.Type.ime())?.bottom ?: 0)
    if (height <= .4f * above + 1) return emptyList()
    return listOf("the foot is %.0f%% of the window above the keyboard (%.0f of %d px)".format(100 * height / above, height, above))
}

