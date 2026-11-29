package dev.niels.jarvis.rig

import android.app.Activity
import android.app.Instrumentation
import android.content.Intent
import android.net.Uri
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import android.view.ViewTreeObserver
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasSetTextAction
import androidx.compose.ui.test.hasText
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.unit.sp
import androidx.test.platform.app.InstrumentationRegistry
import androidx.test.runner.intent.IntentStubberRegistry
import dev.niels.jarvis.MainActivity
import dev.niels.jarvis.Route
import dev.niels.jarvis.Routes
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class HoursShelfPlatesTest {
    @get:Rule val rig = Rig()

    private val driveFile = Route.DriveFile("109876543210987654321", "1bTXUEuzUWbfLfrynUuRgftlVtrTbmRU8")
    private val field = hasContentDescription("to jarvis")
    private val update = hasText("update jarvis to continue")
    private val todo = Route.Todo("61c0861c-d1ec-41a8-b881-cce7ec8e85bf")
    private val todoTitle = hasContentDescription("send the morning briefing at 07:00", substring = true)
    private val expandedTodo = todoTitle and SemanticsMatcher.expectValue(SemanticsProperties.StateDescription, "expanded")

    @Test fun sameLeafTodoVisitsPlaceTheirTargetAndBackRestoresEachAnchor() {
        rig.start("abc/hours-visits", link = "/todos")
        rig.waitUntil("the original hours list") { anchor() != null }
        dragHours(-180f)
        val rootAnchor = stableAnchor()
        assertTrue("the target starts below the viewport", rig.look { !shown(todoTitle) })

        follow(todo)
        rig.waitUntil("a same-leaf exact link brings its expanded todo into view") { shown(expandedTodo) }
        rig.look {
            val action = rig.nodes(expandedTodo).first { it.isDisplayed() }
            check(action.config[SemanticsActions.OnClick].action!!())
        }
        rig.waitUntil("the owner collapses the first visit's todo") { shown(todoTitle) && !shown(expandedTodo) }
        repeat(3) {
            if (rig.look { shown(todoTitle) }) dragHours(450f)
        }
        assertTrue("the first exact visit has scrolled away from its todo", rig.look { !shown(todoTitle) })
        val firstVisitAnchor = stableAnchor()

        follow(todo)
        rig.waitUntil("a second visit to the same exact url places its todo again") { shown(expandedTodo) }
        rig.back()
        awaitAnchor(firstVisitAnchor)
        rig.back()
        awaitAnchor(rootAnchor)
    }

    @Test fun hoursDrawsTheDateAsOneTwoLineMasthead() {
        rig.start("abc/hours-visits", link = "/todos")
        val date = hasText("saturday", substring = true) and SemanticsMatcher.keyIsDefined(SemanticsProperties.Heading)
        rig.waitUntil("the hours date heading and loaded todo list") {
            shown(date) && shown(hasContentDescription("return the library books", substring = true))
        }
        val layout = rig.look {
            val result = mutableListOf<TextLayoutResult>()
            check(rig.nodes(date).single().config[SemanticsActions.GetTextLayoutResult].action!!(result))
            result.single()
        }
        assertEquals("two lines in the masthead", 2, layout.lineCount)
        assertEquals("saturday\n28 november", layout.layoutInput.text.text)
        assertEquals("masthead size", 34.sp, layout.layoutInput.style.fontSize)

        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        ParcelFileDescriptor.AutoCloseInputStream(
            automation.executeShellCommand("screencap -p /data/local/tmp/page-foot-abc-hours-masthead.png"),
        ).use { it.readBytes() }
    }

    @Test fun aNewPdfVersionNeverShowsTheOldPageUnderItsNewName() {
        rig.start("abc/pdf-version", link = "/files/${driveFile.subject}/${driveFile.id}",
            display = Display(animatorScale = 0f))
        val oldPage = hasContentDescription("page 1 of 5")
        val newTitle = hasContentDescription("revised syllabus.pdf")
        rig.waitUntil("the original five-page pdf") { shown(oldPage) }
        var mismatchedFrames = 0
        var newVersionFrames = 0
        val monitor = ViewTreeObserver.OnPreDrawListener {
            if (shown(newTitle)) {
                newVersionFrames++
                if (shown(oldPage)) mismatchedFrames++
            }
            true
        }
        val decor = rig.look { rig.activity.window.decorView.also { it.viewTreeObserver.addOnPreDrawListener(monitor) } }
        try {
            rig.stop()
            rig.resume()
            rig.waitUntil("the replacement bytes were requested and are still held") {
                rig.journal.any { it.path.endsWith("/content?version=38") && it.served?.status == 200 } &&
                    shown(newTitle) && shown(hasText("asking drive"))
            }
            rig.waitUntil("the replacement one-page pdf") { shown(hasContentDescription("page 1 of 1")) }
        } finally {
            rig.look { decor.viewTreeObserver.removeOnPreDrawListener(monitor) }
        }
        assertTrue("no rendered frame sampled the new version", rig.look { newVersionFrames > 0 })
        assertTrue("new metadata was drawn with the old pdf in $mismatchedFrames frame(s)", rig.look { mismatchedFrames == 0 })
    }

    @Test fun findFieldHasA48dpTargetAtDefaultScale() = assertFindTarget(1f)

    @Test fun findFieldHasA48dpTargetAtMiddleScale() = assertFindTarget(1.3f)

    @Test fun findFieldHasA48dpTargetAtLargestScale() = assertFindTarget(2f)

    @Test fun aDuplicateFileLocation426StopsTheViewer() {
        val path = "/api/drive/${driveFile.subject}/abc-parent"
        rig.after("GET $path", "abc/unavailable")
        rig.start("abc/refused", link = "/files")
        awaitUpdate(path)
    }

    @Test fun aPreview426StopsTheViewer() {
        val path = "/api/drive/${driveFile.subject}/${driveFile.id}/content?version=37"
        rig.after("GET $path", "abc/unavailable")
        rig.start("abc/preview-refused", link = "/files/${driveFile.subject}/${driveFile.id}")
        awaitUpdate(path)
    }

    @Test fun anUploadSave426StopsTheViewer() {
        val id = "385710ce-c8a2-5870-9674-f5f2a9722547"
        val path = "/api/drive/origin/$id/content"
        rig.after("GET $path", "abc/unavailable")
        rig.start("abc/upload-refused", link = "/f/$id", display = Display(animatorScale = 0f))
        rig.look {
            val prior = IntentStubberRegistry.getInstance()
            IntentStubberRegistry.reset()
            IntentStubberRegistry.load { intent ->
                if (intent.action == Intent.ACTION_CREATE_DOCUMENT) {
                    val destination = Uri.parse("content://dev.niels.jarvis.test/unused-after-refusal")
                    Instrumentation.ActivityResult(Activity.RESULT_OK, Intent().setData(destination))
                } else prior.getActivityResultForIntent(intent)
            }
        }
        val save = hasContentDescription("keep a copy")
        rig.waitUntil("the upload plate's save action") {
            rig.nodes(save and hasClickAction()).any { it.isDisplayed() && !rig.shownOnScreen(it).isEmpty }
        }
        rig.look {
            val action = rig.nodes(save and hasClickAction()).first { it.isDisplayed() && !rig.shownOnScreen(it).isEmpty }
            check(action.config[SemanticsActions.OnClick].action!!())
        }
        awaitUpdate(path)
    }

    private fun assertFindTarget(fontScale: Float) {
        rig.start("rig/base", link = "/files", display = Display(fontScale = fontScale))
        val field = hasContentDescription("find a file") and hasSetTextAction()
        rig.waitUntil("the find field at font scale $fontScale") { shown(field) }
        val density = InstrumentationRegistry.getInstrumentation().targetContext.resources.displayMetrics.density
        val bounds = rig.look { rig.onScreen(rig.nodes(field).single()) }
        assertTrue("find field target is ${bounds.height / density}dp at scale $fontScale",
            bounds.width >= 48 * density - 1 && bounds.height >= 48 * density - 1)
        rig.tap(Offset(bounds.center.x, bounds.bottom - 4 * density))
        rig.waitUntil("a tap inside the lower part of the field opens the keyboard") { rig.keyboardUp() }
    }

    private fun awaitUpdate(path: String) {
        rig.waitUntil("the auxiliary request received 426") {
            rig.journal.any { it.path == path && it.served?.status == 426 }
        }
        rig.waitUntil("the shared update state for the auxiliary refusal") { shown(update) }
        rig.waitUntil("the chat reread returned 503") {
            rig.journal.any { it.path == "/api/messages" && it.served?.status == 503 }
        }
        assertTrue("the 503 cleared update-required", rig.look { shown(update) })
        assertTrue("the foot was actionable after 426", rig.look {
            rig.nodes(field and hasSetTextAction()).isEmpty() &&
                rig.nodes(hasClickAction()).none { it.isDisplayed() && !rig.shownOnScreen(it).isEmpty }
        })
    }

    private fun follow(route: Route) = rig.look {
        val activity = rig.activity
        activity.startActivity(Intent(Intent.ACTION_VIEW, Routes.url(route)).setClass(activity, MainActivity::class.java))
    }

    private fun shown(matcher: SemanticsMatcher): Boolean =
        rig.nodes(matcher).any { it.isDisplayed() && !rig.shownOnScreen(it).isEmpty }

    private fun dragHours(distance: Float) {
        rig.down(rig.root().at(.50f, .42f))
        repeat(10) { rig.moveBy(Offset(0f, distance / 10), 24) }
        rig.moveBy(Offset.Zero, 180)
        rig.up()
    }

    private data class Anchor(val label: String, val top: Float)

    private fun anchor(): Anchor? = rig.nodes(SemanticsMatcher("a todo disclosure") {
        it.config.getOrNull(SemanticsProperties.StateDescription) in setOf("expanded", "collapsed")
    }).filter { it.isDisplayed() && !rig.shownOnScreen(it).isEmpty }
        .minByOrNull { rig.onScreen(it).top }
        ?.let { node ->
            node.config.getOrNull(SemanticsProperties.ContentDescription)?.firstOrNull()?.let {
                Anchor(it, rig.onScreen(node).top)
            }
        }

    private fun stableAnchor(): Anchor {
        var previous: Anchor? = null
        var changed = 0L
        rig.waitUntil("the hours viewport is steady") {
            val current = anchor()
            val now = SystemClock.elapsedRealtime()
            if (current != previous) {
                previous = current
                changed = now
            }
            current != null && now - changed >= 250
        }
        return checkNotNull(previous)
    }

    private fun awaitAnchor(expected: Anchor) {
        val restored = rig.within(5_000) {
            rig.nodes(hasContentDescription(expected.label)).any {
                it.isDisplayed() && !rig.shownOnScreen(it).isEmpty && abs(rig.onScreen(it).top - expected.top) <= 3f
            }
        }
        assertTrue("expected ${expected.label} at ${expected.top}; first visible todo is ${rig.look { anchor() }}", restored)
    }
}
