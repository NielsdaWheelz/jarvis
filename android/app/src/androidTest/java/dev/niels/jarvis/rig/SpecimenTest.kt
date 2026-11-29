package dev.niels.jarvis.rig

import android.os.ParcelFileDescriptor
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.toArgb
import androidx.compose.ui.test.hasText
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.dp
import androidx.test.platform.app.InstrumentationRegistry
import java.util.concurrent.atomic.AtomicBoolean
import dev.niels.jarvis.Gutter
import dev.niels.jarvis.Hanging
import dev.niels.jarvis.LeafSort
import dev.niels.jarvis.Line
import dev.niels.jarvis.Mark
import dev.niels.jarvis.MarkGlyph
import dev.niels.jarvis.Paper
import dev.niels.jarvis.Sort
import dev.niels.jarvis.SortButton
import dev.niels.jarvis.SortGlyph
import dev.niels.jarvis.SortSize
import dev.niels.jarvis.SortState
import dev.niels.jarvis.SpecimenActivity
import dev.niels.jarvis.Time
import dev.niels.jarvis.WordButton
import dev.niels.jarvis.inks
import dev.niels.jarvis.type
import org.junit.Rule
import org.junit.Test

/**
 * the paper unit (spec §9, unit 1) drawn whole, for the lead to look at: every sort at both sizes and in each state,
 * every mark, each type role, each ink, the leaves shown and not shown with and without a count, sort buttons armed
 * and disabled, and pressable words at rest; light and dark at font scales 1.0, 1.3 and 2.0. it asserts nothing. each page
 * is saved on the device as `specimen-{page}-{scheme}-{scale}.png`; `android/rig shots N specimen` pulls them.
 */
class SpecimenTest {
    @get:Rule val rig = Rig()

    @Test fun lightAtOne() = draw(fontScale = 1f, dark = false)

    @Test fun darkAtOne() = draw(fontScale = 1f, dark = true)

    @Test fun lightAtOnePointThree() = draw(fontScale = 1.3f, dark = false)

    @Test fun darkAtOnePointThree() = draw(fontScale = 1.3f, dark = true)

    @Test fun lightAtTwo() = draw(fontScale = 2f, dark = false)

    @Test fun darkAtTwo() = draw(fontScale = 2f, dark = true)

    // the device's own font scale and night mode, so font scaling is the system's own.
    private fun draw(fontScale: Float, dark: Boolean) {
        rig.blank(Display(fontScale = fontScale, dark = dark))
        for (page in pages) {
            rig.look {
                (rig.activity as SpecimenActivity).run {
                    enableEdgeToEdge()
                    setContent { Paper { Page(page) } }
                }
            }
            // the window has animated in and the page's own first line is composed; then a frame drawn after
            // that has reached the screen.
            rig.waitUntil("the window in and the $page page composed") { (rig.activity as SpecimenActivity).entered && rig.nodes(hasText(page)).isNotEmpty() }
            val committed = AtomicBoolean(false)
            rig.look {
                rig.activity.window.decorView.run {
                    viewTreeObserver.registerFrameCommitCallback { committed.set(true) }
                    invalidate()
                }
            }
            rig.waitUntil("a frame of the $page page on the screen") { committed.get() }
            val path = "$kept/specimen-$page-${if (dark) "dark" else "light"}-$fontScale.png"
            shell("screencap -p $path")
            check(shell("stat -c %s $path").trim().toLongOrNull()?.let { it > 0 } == true) { "screencap saved nothing at $path" }
        }
    }
}

// where screenshots wait on the device for `android/rig shots` to pull them.
private const val kept = "/data/local/tmp/rig-shots"

// as the shell user, in the folder the shots wait in; returns once the command has ended, with what it printed.
private fun shell(command: String): String {
    val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
    fun run(line: String) = ParcelFileDescriptor.AutoCloseInputStream(automation.executeShellCommand(line)).use { it.readBytes().decodeToString() }
    run("mkdir -p $kept")
    return run(command)
}

private val sortPages = Sort.entries.chunked(5).mapIndexed { i, sorts -> "sorts-${i + 1}" to sorts }.toMap()
private val pages = sortPages.keys + listOf("leaves", "buttons", "marks", "type-1", "type-2", "type-3", "inks", "grounds-page", "grounds-plate")

private val leaves = listOf(Sort.Hours, Sort.Conversation, Sort.Shelf)

private val roles = listOf(
    "wordmark" to "jarvis",
    "masthead" to "saturday 28 november",
    "head" to "saturday 28 november",
    "title" to "the seminar, autumn term",
    "body" to "thursday is free after two. i moved the seminar to 14:30 in room 204.",
    "owner" to "can you move thursday’s seminar and tell marta?",
    "unfolded" to "renew passport",
    "row" to "file · passport-photo.jpg · 840 kb",
    "murmur" to "checked 14:30 · last heard 14:11",
    "caps" to "owed · new since 13:58",
    "code" to "rt = trials[\"rt\"].fillna(2.5)",
)

@Composable
private fun Page(page: String) {
    Column(Modifier.windowInsetsPadding(WindowInsets.safeDrawing).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Caption(page)
        when (page) {
            in sortPages -> Sorts(sortPages.getValue(page))
            "leaves" -> Leaves()
            "buttons" -> Buttons()
            "marks" -> Marks()
            "type-1" -> Roles(roles.subList(0, 4))
            "type-2" -> Roles(roles.subList(4, 8))
            "type-3" -> Roles(roles.subList(8, 11))
            "inks" -> Inks()
            "grounds-page" -> Grounds(listOf("paper" to inks.paper, "stock" to inks.stock))
            "grounds-plate" -> Grounds(listOf("leaf" to inks.leaf, "wash" to inks.wash))
        }
    }
}

@Composable
private fun Caption(words: String) {
    BasicText(words, style = type.caps)
}

// each sort alone (24dp) and in a row (20dp): inert, at rest, pressed. inert is faded, as a disabled sort is.
@Composable
private fun Sorts(sorts: List<Sort>) {
    Caption("alone, in a row: inert · rest · pressed")
    for (sort in sorts) {
        Column {
            Caption(sort.name.lowercase())
            Row {
                for (size in SortSize.entries) for (state in SortState.entries) {
                    Box(Modifier.size(44.dp), contentAlignment = Alignment.Center) {
                        SortGlyph(sort, if (state == SortState.Inert) inks.faded else inks.ink, size = size, state = state)
                    }
                }
            }
        }
    }
}

@Composable
private fun Leaves() {
    Caption("shown, not shown; with 3 new, shown, not shown")
    for (leaf in leaves) {
        Column {
            Caption(leaf.name.lowercase())
            Row(verticalAlignment = Alignment.CenterVertically) {
                LeafSort(leaf, leaf.name.lowercase(), shown = true, onClick = {})
                LeafSort(leaf, leaf.name.lowercase(), shown = false, onClick = {})
                if (leaf == Sort.Conversation) {
                    LeafSort(leaf, "conversation, 3 new", shown = true, onClick = {}, new = 3)
                    LeafSort(leaf, "conversation, 3 new", shown = false, onClick = {}, new = 3)
                }
            }
        }
    }
}

@Composable
private fun Buttons() {
    for (enabled in listOf(true, false)) {
        Caption(if (enabled) "sort buttons, armed" else "sort buttons, disabled")
        for (row in (Sort.entries - leaves).chunked(6)) {
            Row { for (sort in row) SortButton(sort, sort.name.lowercase(), onClick = {}, enabled = enabled) }
        }
    }
    Caption("pressable words at rest")
    Row(horizontalArrangement = Arrangement.spacedBy(24.dp)) {
        WordButton("keep", onClick = {})
        WordButton("discard", onClick = {})
    }
}

// each mark beside a body line and a row, then hung in the gutter.
@Composable
private fun Marks() {
    val marks = listOf(
        "owed" to Mark.Owed, "about" to Mark.About, "new" to Mark.New(1f), "drying" to Mark.New(.5f),
        "seen" to Mark.New(0f), "todo" to Mark.Todo,
    )
    Caption("beside body, then beside a row")
    for (line in listOf(type.body, type.row)) {
        Row(horizontalArrangement = Arrangement.spacedBy(16.dp), verticalAlignment = Alignment.CenterVertically) {
            for ((_, mark) in marks) MarkGlyph(mark, line)
        }
    }
    Caption("hung in the gutter")
    Column(Modifier.padding(start = Gutter), verticalArrangement = Arrangement.spacedBy(4.dp)) {
        for ((name, mark) in marks) {
            Hanging(mark, type.body) { BasicText(name, style = type.body) }
        }
        Hanging(Mark.Owed, type.row) { BasicText("owed, in a row", style = type.row) }
    }
}

@Composable
private fun Roles(shown: List<Pair<String, String>>) {
    for ((name, words) in shown) {
        Column {
            Caption(name)
            BasicText(words, style = style(name))
        }
    }
    if (shown.last() == roles.last()) {
        Column {
            Caption("time, in caps and in a row")
            Time("14:05")
            Time("27 nov 23:58", style = type.row)
        }
    }
}

@Composable
private fun style(role: String): TextStyle = when (role) {
    "wordmark" -> type.wordmark
    "masthead" -> type.masthead
    "head" -> type.head
    "title" -> type.title
    "body" -> type.body
    "owner" -> type.owner
    "unfolded" -> type.unfolded
    "row" -> type.row
    "murmur" -> type.murmur
    "caps" -> type.caps
    "code" -> type.code
    else -> error("no role $role")
}

@Composable
private fun Inks() {
    val all = listOf(
        "paper" to inks.paper, "ink" to inks.ink, "faded" to inks.faded, "rule" to inks.rule, "rubric" to inks.rubric,
        "leaf" to inks.leaf, "wash" to inks.wash, "scrim" to inks.scrim, "hand" to inks.hand, "stock" to inks.stock,
    )
    for ((name, ink) in all) {
        Row(horizontalArrangement = Arrangement.spacedBy(12.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(40.dp).border(1.dp, inks.faded).background(ink))
            BasicText("$name  #%08X".format(ink.toArgb()), style = type.row)
        }
    }
    Line()
}

@Composable
private fun Grounds(grounds: List<Pair<String, Color>>) {
    for ((ground, color) in grounds) {
        Column(Modifier.background(color).padding(8.dp)) {
            BasicText("faded on $ground", style = type.row.copy(color = inks.faded))
            BasicText("¶ rubric on $ground", style = type.row.copy(color = inks.rubric))
            BasicText("ink on $ground", style = type.row.copy(color = inks.ink))
            BasicText("hand on $ground", style = type.owner.copy(color = inks.hand))
        }
    }
}
