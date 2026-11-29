package dev.niels.jarvis.rig

import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.test.platform.app.InstrumentationRegistry
import java.util.UUID
import kotlin.math.abs
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class WorkspaceContractTest {
    @get:Rule val rig = Rig()
    private val field = hasContentDescription("to jarvis")
    private val density = InstrumentationRegistry.getInstrumentation().targetContext.resources.displayMetrics.density

    @Test fun theControlStaysAtTheFieldWithTheKeyboardOnEveryLeaf() {
        rig.start("rig/control-ambiguous")
        for (leaf in listOf("conversation", "hours", "shelf")) {
            if (leaf != "conversation") {
                rig.keyboardDown()
                rig.tap(SemanticsMatcher("the $leaf tab") {
                    SemanticsProperties.Selected in it.config &&
                        it.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { label -> label.substringBefore(",") == leaf }
                })
            }
            for (keyboard in listOf(false, true)) {
                if (keyboard) rig.tap(field)
                rig.waitUntil("keyboard shown = $keyboard") { rig.keyboardUp() == keyboard }
                rig.waitUntil("48dp pause at the leading edge of the field on $leaf") {
                    val input = rig.nodes(field).singleOrNull()?.let(rig::shownOnScreen)
                    val button = rig.nodes(hasContentDescription("pause")).singleOrNull()?.let(rig::shownOnScreen)
                    input != null && button != null && button.width >= 48 * density - 1 &&
                        button.height >= 48 * density - 1 && abs(button.center.x - 24 * density) <= 1 &&
                        button.right <= input.left + 1 && button.center.y in input.top..input.bottom
                }
            }
        }
        assertTrue(writes().isEmpty())
    }

    @Test fun anAmbiguousPauseSurvivesRecreationAndOnlyAnExplicitRetryReplaysIt() {
        rig.start("rig/control-ambiguous", link = "/t/ecb53fad-4170-5164-bdac-b2cf8d3cf5fe")
        press("write to jarvis about renew passport")
        rig.share("passport-photo.jpg")
        rig.waitUntil("the attached photo") { draftFile() }
        rig.tap(field)
        rig.type(field, "keep these words")
        press("pause")
        rig.waitUntil("pause in flight") { writes().size == 1 && rig.nodes(hasText("sending pause…")).isNotEmpty() }
        val button = rig.look { rig.nodes(hasContentDescription("pause")).single().boundsInWindow.center }
        rig.tap(button)
        rig.waitUntil("the ambiguous pause") { writes().size == 1 && shown("retry pause") }
        val first = writes().single()
        assertControl(first, "pause")
        rig.serve("rig/control-offline")
        rig.waitUntil("stale presence keeps the ambiguous pause", 20_000) {
            rig.nodes(hasContentDescription("last heard", substring = true)).isNotEmpty() && shown("retry pause")
        }
        assertDraft()
        rig.serve("rig/control-replayed")
        rig.recreate()
        rig.waitUntil("retry pause survives a fresh paused reading") {
            rig.journal.any { it.served?.scenario == "rig/control-replayed" && it.path == "/api/presence" } && shown("retry pause")
        }
        assertEquals(1, writes().size)
        rig.after("PUT /api/messages/*", "rig/control-paused")
        press("retry pause")
        rig.waitUntil("the retry accepted, and resume offered") { writes().size == 2 && shown("resume") }
        val retry = writes().last()
        assertEquals(first.path, retry.path)
        assertEquals(first.body, retry.body)
        assertEquals(200, retry.served?.status)
        rig.after("PUT /api/messages/*", "rig/control-resumed")
        press("resume")
        rig.waitUntil("resume accepted and idle again") { writes().size == 3 && shown("pause") }
        val resume = writes().last()
        assertControl(resume, "resume")
        assertFalse("resume reused pause's id", first.path == resume.path)
        assertEquals(201, resume.served?.status)
        for (write in writes()) android.util.Log.i("owner-control", "${write.method} ${write.path} ${write.body.utf8()} -> ${write.served?.status}")
        assertDraft()
    }

    @Test fun aDefinitiveRefusalLeavesTheNextPauseANewSubmission() {
        rig.start("rig/control-refused")
        press("pause")
        rig.waitUntil("pause refused") { rig.nodes(hasText("pause was refused.", substring = true)).isNotEmpty() }
        press("pause")
        rig.waitUntil("two explicitly issued controls") { writes().size == 2 }
        writes().forEach { assertControl(it, "pause") }
        assertFalse(writes().first().path == writes().last().path)
    }

    @Test fun anUnknownOrStalePresenceOffersNoFreshControl() {
        rig.start("rig/control-offline")
        rig.waitUntil("unavailable reading") { rig.journal.any { it.path == "/api/presence" && it.served?.status == 503 } }
        assertTrue(rig.look { !shown("pause") && !shown("resume") })
        rig.serve("rig/base")
        rig.waitUntil("the fresh reading") { shown("pause") }
        rig.serve("rig/control-offline")
        rig.waitUntil("the stale reading", 20_000) { rig.nodes(hasContentDescription("last heard", substring = true)).isNotEmpty() }
        assertTrue(rig.look { !shown("pause") && !shown("resume") })
        assertTrue(writes().isEmpty())
    }

    @Test fun thePlateExcludesTheFootAndDismissalIsReadOnly() {
        rig.start("shelf/board-plate-source", link = "/m/2e2267b6-208a-52c9-a9df-3893196afa22/source/1")
        rig.waitUntil("the source plate") { shown("close source") }
        for (label in listOf("pause", "resume", "retry pause", "retry resume", "to jarvis")) {
            assertTrue("under the plate: $label", rig.look { rig.nodes(hasContentDescription(label), merged = false).isEmpty() })
        }
        rig.back()
        rig.waitUntil("back raising the foot") { shown("pause") }
        assertTrue(writes().isEmpty())
    }

    @Test fun anUnsupportedControlReceiptShowsTheViewerUpdate() {
        rig.start("rig/control-update")
        press("pause")
        rig.waitUntil("viewer update") { rig.nodes(hasText("update jarvis to continue")).isNotEmpty() }
        assertTrue(rig.look { !shown("pause") && !shown("retry pause") })
        assertControl(writes().single(), "pause")
    }

    @Test fun aDatedBlockPrintsTheServersAccount() {
        rig.start("rig/dated-block")
        rig.waitUntil("dated history as the server writes it") {
            rig.nodes(hasText("the intended state was visible. the original change was unconfirmed", substring = true)).any { it.isDisplayed() }
        }
        assertTrue(rig.look { rig.nodes(hasText("calendar · update event", substring = true)).any { it.isDisplayed() } })
        assertTrue(rig.look { rig.nodes(hasContentDescription("needs a reply", substring = true)).isEmpty() })
        assertTrue(rig.look { rig.nodes(hasContentDescription("try again")).isEmpty() })
    }

    private fun draftFile() = rig.nodes(hasText("passport-photo.jpg") or hasContentDescription("passport-photo.jpg", substring = true)).isNotEmpty()

    private fun assertDraft() {
        rig.waitUntil("the untouched words, reference and file") {
            rig.nodes(field).singleOrNull()?.config?.getOrNull(SemanticsProperties.EditableText)?.text == "keep these words" &&
                shown("about renew passport") && draftFile()
        }
    }

    private fun shown(words: String) = rig.nodes(hasContentDescription(words)).any { it.isDisplayed() }

    private fun press(words: String) {
        rig.waitUntil("the $words control") { shown(words) }
        rig.tap(hasContentDescription(words))
    }

    private fun writes() = rig.journal.filter { it.method == "PUT" }

    private fun assertControl(write: Request, action: String) {
        val id = UUID.fromString(write.path.substringAfterLast('/'))
        assertEquals("/api/messages/$id", write.path)
        val body = JSONObject(write.body.utf8())
        assertEquals(setOf("control"), body.keys().asSequence().toSet())
        assertEquals(action, body.getString("control"))
    }
}
