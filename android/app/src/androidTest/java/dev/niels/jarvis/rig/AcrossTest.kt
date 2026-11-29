package dev.niels.jarvis.rig

import android.os.SystemClock
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.ComposeTimeoutException
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.SemanticsNodeInteraction
import androidx.compose.ui.test.assert
import androidx.compose.ui.test.getUnclippedBoundsInRoot
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasStateDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isDisplayed
import androidx.compose.ui.test.isSelected
import androidx.compose.ui.test.onRoot
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performScrollTo
import androidx.compose.ui.test.performTextInput
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.test.swipeUp
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.test.espresso.Espresso
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

/**
 * hours with the conversation and the foot, docs/issues/page-and-foot.md §10: 3 and 9. nodes are found by
 * content/hours/copy.md and content/conversation/copy.md; a check line and the bracket by their rows added by the
 * tests. deleted with the rig.
 */
class AcrossTest {
    @get:Rule val rig = Rig()

    // the owed 09:12 reply: its row on hours, by its spoken label, and its entry in the stream, by its words.
    private val owedRow = hasContentDescription("needs a reply, 09:12: two morning flights", substring = true)
    private val owedEntry = hasText("two morning flights reach friday", substring = true)

    // 3: an owed row on hours follows to its bracketed message; back restores hours at its scroll. after a
    // manual leaf change, back goes to conversation.

    @Test fun anOwedRowOnHoursFollowsToItsBracketedMessage() {
        rig.start("hours/owed-follows", link = "/todos")
        node(owedRow).performClick()
        shown("conversation")
        val onScreen = eventually(10_000) { exists(owedEntry) && rig.compose.onNode(owedEntry).isDisplayed() }
        assertTrue("the 09:12 reply is not on screen", onScreen)
        rig.compose.onNode(owedEntry).assert(isSelected())
        // its neighbours are not bracketed: the shown tab is the one other selected node.
        val selected = rig.compose.onAllNodes(isSelected() and !isTab).fetchSemanticsNodes()
        assertEquals("selected entries ${selected.map { it.config }}", 1, selected.size)
    }

    @Test fun backRestoresHoursAtItsScroll() {
        rig.start("hours/owed-follows", link = "/todos")
        val top = restingTop(owedRow)
        // a slow drag of 160 px that ends still, so the list does not fling.
        rig.compose.onRoot().performTouchInput {
            down(center)
            repeat(8) { moveBy(Offset(0f, -20f), 25) }
            moveBy(Offset.Zero, 200)
            up()
        }
        val scrolled = restingTop(owedRow)
        assertTrue("hours did not scroll: the row went from $top to $scrolled", top - scrolled >= 24.dp)
        node(owedRow).performClick()
        shown("conversation")
        assertTrue("the follow did not reach the 09:12 reply", eventually(10_000) { exists(owedEntry) })
        Espresso.pressBack()
        shown("hours")
        // a dp either way: the list's own position, not the pixel the row is drawn at.
        val restored = eventually(5_000) { exists(owedRow) && abs((top(owedRow) - scrolled).value) <= 1f }
        assertTrue("the row came back at ${if (exists(owedRow)) top(owedRow) else "none"}, not $scrolled", restored)
    }

    @Test fun afterAManualLeafChangeBackGoesToConversation() {
        rig.start("hours/owed-follows", link = "/todos")
        // follow, back, leaf, back: a leaf that appended to the trail would land on hours.
        node(owedRow).performClick()
        shown("conversation")
        assertTrue("the follow did not reach the 09:12 reply", eventually(10_000) { exists(owedEntry) })
        Espresso.pressBack()
        shown("hours")
        node(tab("shelf")).performClick()
        shown("shelf")
        Espresso.pressBack()
        shown("conversation")
        // follow, leaf, back: a leaf that replaced only the trail's top would land on hours.
        node(tab("hours")).performClick()
        shown("hours")
        node(owedRow).performClick()
        shown("conversation")
        assertTrue("the second follow did not reach the 09:12 reply", eventually(10_000) { exists(owedEntry) })
        node(tab("hours")).performClick()
        shown("hours")
        Espresso.pressBack()
        shown("conversation")
    }

    // 9: about on an unfolded todo binds it; leafing, unfolding another and the docket leave it; a second about
    // with words present asks.

    @Test fun aboutOnAnUnfoldedTodoBindsIt() {
        rig.start("hours/about-binds", link = "/todos")
        unfold("renew passport")
        // the unfold binds nothing; the about does.
        assertTrue("unfolding bound ${references()}", never(2_000) { references().isNotEmpty() })
        reveal(hasContentDescription("write to jarvis about renew passport")).performClick()
        node(hasContentDescription("stop writing about renew passport"))
    }

    @Test fun leafingLeavesTheReference() {
        rig.start("hours/about-binds", link = "/todos")
        about("renew passport")
        for (leaf in listOf("conversation", "shelf", "hours")) {
            node(tab(leaf)).performClick()
            shown(leaf)
            // two seconds on each leaf, after it is shown.
            assertTrue("leafing to $leaf left ${references()}", never(2_000) { references() != listOf("stop writing about renew passport") })
        }
    }

    @Test fun unfoldingAnotherTodoLeavesTheReference() {
        rig.start("hours/about-binds", link = "/todos")
        about("renew passport")
        unfold("reply to the referee")
        reveal(hasText("next check 29 nov 18:00"))
        assertTrue("unfolding left ${references()}", never(2_000) { references() != listOf("stop writing about renew passport") })
    }

    @Test fun theDocketLeavesTheReference() {
        rig.start("hours/about-binds", link = "/todos")
        about("renew passport")
        node(tab("conversation")).performClick()
        shown("conversation")
        node(docket).performClick()
        assertTrue("the docket left ${references()}", never(2_000) { references() != listOf("stop writing about renew passport") })
    }

    @Test fun aSecondAboutWithWordsPresentAsks() {
        rig.start("hours/about-binds", link = "/todos")
        about("renew passport")
        unfold("reply to the referee")
        val words = "can the booth do it before 16:00?"
        node(hasSetTextAction() and (hasContentDescription("to jarvis") or hasText("to jarvis"))).performTextInput(words)
        Espresso.closeSoftKeyboard()
        reveal(hasContentDescription("write to jarvis about reply to the referee")).performClick()
        val question = hasText("move these words from renew passport to reply to the referee?")
        node(question)
        node(hasContentDescription("move"))
        // asking binds nothing. whether the reference row stands beside the question is open (today's composer swaps
        // it for the question, and the spec says "as now"), so only a second binding is ruled out here.
        assertEquals(emptyList<String>(), references() - "stop writing about renew passport")
        // keep answers the question; the reference and the words stand as they were.
        node(hasContentDescription("keep")).performClick()
        assertTrue("keep left the question", eventually(5_000) { !exists(question) })
        assertTrue("keep left ${references()}", eventually(5_000) { references() == listOf("stop writing about renew passport") })
        node(hasSetTextAction() and hasText(words))
    }

    private val isTab = SemanticsMatcher.expectValue(SemanticsProperties.Role, Role.Tab)

    // a docket row: its spoken label opens with the owed form, `needs a reply`.
    private val docket = SemanticsMatcher("a docket row") { node ->
        SemanticsActions.OnClick in node.config &&
            node.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { it.startsWith("needs a reply") }
    }

    // every bound reference's `remove`, by its spoken label.
    private fun references() = rig.compose.onAllNodes(hasContentDescription("stop writing about ", substring = true))
        .fetchSemanticsNodes().flatMap { it.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty() }

    // unfolds [title], presses its about and waits until the foot binds it. whether about focuses the field is open
    // (spec §3 says nothing), and the index hides under the keyboard, so the keyboard is put down either way.
    private fun about(title: String) {
        unfold(title)
        reveal(hasContentDescription("write to jarvis about $title")).performClick()
        node(hasContentDescription("stop writing about $title"))
        Espresso.closeSoftKeyboard()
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
        reveal(todo(title)).performClick()
        node(todo(title) and hasStateDescription("expanded"))
    }

    private fun shown(name: String) {
        val selected = eventually(10_000) { exists(tab(name) and isSelected()) }
        val tabs = rig.compose.onAllNodes(isTab and isSelected()).fetchSemanticsNodes()
            .map { it.config.getOrNull(SemanticsProperties.ContentDescription) }
        assertTrue("the index does not show $name; selected: $tabs", selected)
    }

    private fun top(matcher: SemanticsMatcher): Dp = rig.compose.onNode(matcher).getUnclippedBoundsInRoot().top

    // the row's top once it has held still for 300 ms.
    private fun restingTop(matcher: SemanticsMatcher): Dp {
        node(matcher)
        var last = top(matcher)
        var since = SystemClock.elapsedRealtime()
        val still = eventually(5_000) {
            val now = top(matcher)
            if (now != last) {
                last = now
                since = SystemClock.elapsedRealtime()
            }
            SystemClock.elapsedRealtime() - since >= 300
        }
        assertTrue("${matcher.description} never held still", still)
        return last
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
