package dev.niels.jarvis.rig

import android.content.Intent
import android.graphics.Bitmap
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.view.View
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsNode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.test.onFirst
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performSemanticsAction
import androidx.compose.ui.test.performTextInput
import androidx.core.content.FileProvider
import androidx.core.view.ViewCompat
import androidx.core.view.WindowInsetsCompat
import androidx.test.espresso.Espresso
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/**
 * the owner's look (spec §10, "owner looks, before install"): the seven board states, each reached on its board
 * scenario as content/{unit}/scenarios.md tells it, saved light and dark as `boards-{state}-{scheme}.png` for
 * `android/rig shots N` to pull beside the boards. a test asserts only that its state was reached, inside the time
 * its scenario allows, and that its picture was saved.
 */
@RunWith(Parameterized::class)
class ShotsTest(private val scheme: String) {
    @get:Rule val rig = Rig()
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private lateinit var decor: View

    // hours scenarios.md: the hours sort, renew passport unfolded, its about pressed.
    @Test fun hours() {
        start("hours/hours-board")
        leaf("hours")
        press(labelled("renew passport") and stated("collapsed"))
        await("renew passport to unfold") { exists(labelled("renew passport") and stated("expanded")) }
        press(hasContentDescription("write to jarvis about renew passport"))
        await("the foot to read § renew passport") { exists(hasContentDescription("about renew passport")) }
        shot("hours")
    }

    // conversation scenarios.md, the main board: the head page learned on hours, so both replies' marks draw filled.
    @Test fun conversation() {
        start("conversation/board-main", link = "/todos")
        afterTheHeadPage()
        leaf("conversation")
        shot("conversation", withinASecond = true)
    }

    // shelf scenarios.md: the shelf opens on my drive, and the board draws recent.
    @Test fun shelf() {
        start("shelf/board-shelf")
        leaf("shelf")
        press(hasContentDescription("recent files"))
        await("recent to list its two files") { exists(labelled("passport form, filled.pdf")) && exists(labelled("referee report, draft")) }
        shot("shelf")
    }

    // conversation scenarios.md, the writing board: renew passport bound, the photo shared, the words typed.
    @Test fun writing() {
        start("conversation/board-writing", link = "/t/ecb53fad-4170-5164-bdac-b2cf8d3cf5fe")
        val about = hasContentDescription("write to jarvis about renew passport")
        await("renew passport to stand unfolded on hours") { shownLeaf() == "hours" && exists(about) }
        press(about)
        await("the foot to read § renew passport") { exists(hasContentDescription("about renew passport")) }
        share("passport-photo.jpg")
        // a slip is read, not pressed: found by its words, or by its spoken `{name}, {size}` where they are cleared.
        await("the photo to stand in the foot") { exists(hasText("passport-photo.jpg") or labelled("passport-photo.jpg")) }
        val field = rig.compose.onNode(hasSetTextAction() and hasContentDescription("to jarvis"))
        field.performClick()
        field.performTextInput(asset("conversation/scenarios/board-writing/typed.txt"))
        await("the keyboard to rise") { keyboardUp() }
        // §3 hides the index while the keyboard is up, so the leaf the share landed on is read with it down.
        Espresso.closeSoftKeyboard()
        await("the keyboard to fall") { !keyboardUp() }
        await("the share to have landed on the conversation") { shownLeaf() == "conversation" }
        field.performClick()
        await("the keyboard to rise again") { keyboardUp() }
        shot("writing")
    }

    // shelf scenarios.md, the plate board: the mail behind the 14:05 reply's citation, a plate over the conversation.
    @Test fun plate() {
        start("shelf/board-plate-source", link = "/m/2e2267b6-208a-52c9-a9df-3893196afa22/source/1")
        await("the source's plate to rise") { exists(hasContentDescription("close source")) }
        await("the plate to show the mail") { exists(hasText("re: seminar room", substring = true)) }
        shot("plate")
    }

    // conversation scenarios.md, the night board: the round's block reported and dried, google's question open. the
    // mark dries over 700 ms once the report turns the server: the turn is first read, then 700 ms, 100 over.
    @Test fun night() {
        rig.after("POST /api/shown", "conversation/board-night-shown")
        start("conversation/board-night", link = "/todos")
        afterTheHeadPage()
        leaf("conversation")
        await("the block's report to post") { rig.journal.any { it.toString() == "POST /api/shown" } }
        val turned = { request: Request -> request.toString() == "GET /api/messages" && request.served?.scenario == "conversation/board-night-shown" }
        await("the reported block to be read") { rig.journal.any(turned) }
        val read = rig.journal.first(turned).atMillis
        await("the block's mark to dry") { SystemClock.elapsedRealtime() >= read + 800 }
        val consent = hasContentDescription("google is waiting")
        press(consent)
        await("google's question to open") { exists(consent and stated("expanded")) }
        shot("night")
    }

    // conversation scenarios.md, the play board's first state: the head page learned on hours, then the conversation.
    @Test fun play() {
        start("conversation/board-play", link = "/todos")
        afterTheHeadPage()
        leaf("conversation")
        shot("play", withinASecond = true)
    }

    private fun start(scenario: String, link: String? = null) {
        rig.start(scenario, link = link, display = Display(dark = scheme == "dark")).onActivity { decor = it.window.decorView }
    }

    // a reply's mark draws filled only once it has been new for 1.5 s (0125). the head page is read on hours; the
    // 1.5 s run from the read's arrival in the journal, with 100 ms over for its answer.
    private fun afterTheHeadPage() {
        val head = { request: Request -> request.toString() == "GET /api/messages" && request.served != null }
        await("the head page to be read") { rig.journal.any(head) }
        val read = rig.journal.first(head).atMillis
        await("1.5 s to pass since the head page was read") { SystemClock.elapsedRealtime() >= read + 1_600 }
    }

    // once the screen holds still for 300 ms: a settled pager or plate. [withinASecond]: the main and play boards
    // draw their marks only in the second after the pager settles, before the dwell records them (conversation
    // scenarios.md), so the picture is taken in the process, where its moment is known, and one taken more than a
    // second after the page last moved fails. the page is found as shell/copy.md's row added by the tests says.
    private fun shot(state: String, withinASecond: Boolean = false) {
        var last: List<String>? = null
        var since = 0L
        var page: Float? = null
        var settled = 0L
        rig.compose.waitUntil("the screen to hold still for 300 ms", 15_000) {
            val nodes = rig.compose.onAllNodes(SemanticsMatcher("any node") { true }, useUnmergedTree = true).fetchSemanticsNodes()
            val (now, at) = rig.compose.runOnUiThread {
                nodes.map {
                    "${it.id} ${it.boundsInWindow} ${it.config.getOrNull(SemanticsProperties.ContentDescription)} ${it.config.getOrNull(SemanticsProperties.Text)}"
                } to pager(nodes)?.config?.get(SemanticsProperties.HorizontalScrollAxisRange)?.value()
            }
            val time = SystemClock.elapsedRealtime()
            if (now != last) {
                last = now
                since = time
            }
            if (at != page) {
                page = at
                settled = time
            }
            time - since >= 300
        }
        val picture = instrumentation.uiAutomation.takeScreenshot() ?: error("the screen could not be taken")
        if (withinASecond) {
            checkNotNull(page) { "no node holds the leaves sideways (spec §3), so the $state board cannot be timed" }
            val late = SystemClock.elapsedRealtime() - settled
            check(late <= 1_000) { "the $state board was taken $late ms after the page settled; its scenario allows 1000" }
        }
        val path = "/data/local/tmp/rig-shots/boards-$state-$scheme.png"
        shell("mkdir -p /data/local/tmp/rig-shots")
        // the shell user writes it: the app may not write where the rig pulls from.
        val (output, input) = instrumentation.uiAutomation.executeShellCommandRw("dd of=$path")
        ParcelFileDescriptor.AutoCloseOutputStream(input).use { picture.compress(Bitmap.CompressFormat.PNG, 100, it) }
        ParcelFileDescriptor.AutoCloseInputStream(output).use { it.readBytes() }
        check(shell("stat -c %s $path").trim().toLongOrNull()?.let { it > 0 } == true) { "nothing was saved at $path" }
    }

    // as the shell user; returns once the command has ended, with what it printed.
    private fun shell(command: String) =
        ParcelFileDescriptor.AutoCloseInputStream(instrumentation.uiAutomation.executeShellCommand(command)).use { it.readBytes().decodeToString() }

    private fun exists(matcher: SemanticsMatcher) = rig.compose.onAllNodes(matcher).fetchSemanticsNodes().isNotEmpty()

    private fun await(what: String, fact: () -> Boolean) = rig.compose.waitUntil(what, 10_000, fact)

    private fun press(matcher: SemanticsMatcher) {
        await("a node to press: ${matcher.description}") { exists(matcher) }
        rig.compose.onAllNodes(matcher).onFirst().performSemanticsAction(SemanticsActions.OnClick)
    }

    private fun leaf(name: String) {
        await("the index to offer $name") { exists(isTab and labelled(name)) }
        press(isTab and labelled(name))
        await("$name to be the shown leaf") { shownLeaf() == name }
    }

    // the index's one selected tab names the leaf shown.
    private fun shownLeaf(): String? = rig.compose.onAllNodes(isTab and isSelected()).fetchSemanticsNodes()
        .singleOrNull()?.config?.getOrNull(SemanticsProperties.ContentDescription)?.firstOrNull()?.substringBefore(',')

    private fun keyboardUp() = rig.compose.runOnUiThread {
        ViewCompat.getRootWindowInsets(decor)?.isVisible(WindowInsetsCompat.Type.ime()) == true
    }

    // a share from another app, through the app's own provider (the cache's verified/ folder); the rig has none.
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
        fun schemes() = listOf("light", "dark")
    }
}

private val isTab = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)

private fun labelled(prefix: String) = SemanticsMatcher("a label beginning \"$prefix\"") { node ->
    node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it.startsWith(prefix) }
}

private fun stated(state: String) = SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, state)

private fun lineage(node: SemanticsNode) = generateSequence(node) { it.parent }

// the page (shell/copy.md, added by the tests): of the nodes that scroll sideways inside no other such node and
// outside any plate, the one nearest the top.
private fun pager(nodes: List<SemanticsNode>): SemanticsNode? = nodes.filter { node ->
    SemanticsProperties.HorizontalScrollAxisRange in node.config &&
        lineage(node).none { SemanticsProperties.PaneTitle in it.config } &&
        lineage(node).drop(1).none { SemanticsProperties.HorizontalScrollAxisRange in it.config }
}.minByOrNull { it.boundsInWindow.top }
