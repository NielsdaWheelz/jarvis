package dev.niels.jarvis.rig

import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.performClick
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

/** The rig's own proof against the app as it stands before the cut. */
class SmokeTest {
    @get:Rule val rig = Rig()
    private val reply = "the boiler service is booked for tuesday at 09:00."

    @Test fun coldStartShowsTheReply() {
        rig.start("rig/smoke")
        // before the cut the conversation sits behind the chat button.
        rig.compose.onNodeWithContentDescription("open chat", substring = true).performClick()
        rig.compose.waitUntil(10_000) { rig.compose.onAllNodesWithText(reply, substring = true).fetchSemanticsNodes().isNotEmpty() }
        val read = rig.journal.first { it.method == "GET" && it.path == "/api/messages" }
        assertEquals("Bearer ${Rig.bearer}", read.headers["Authorization"])
    }

    @Test fun signedOutShowsNoReply() {
        rig.start("rig/smoke", session = false)
        rig.compose.onNodeWithContentDescription("open chat", substring = true).performClick()
        rig.compose.waitUntil(10_000) { rig.compose.onAllNodesWithText("sign in", substring = true).fetchSemanticsNodes().isNotEmpty() }
        rig.compose.onAllNodesWithText(reply, substring = true).assertCountEquals(0)
        assertEquals(emptyList<String>(), rig.journal.map { it.toString() })
    }
}
