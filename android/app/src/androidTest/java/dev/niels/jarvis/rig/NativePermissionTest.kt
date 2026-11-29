package dev.niels.jarvis.rig

import android.os.SystemClock
import android.view.accessibility.AccessibilityNodeInfo
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasClickAction
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.test.platform.app.InstrumentationRegistry
import org.json.JSONObject
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test

class NativePermissionTest {
    @get:Rule val rig = Rig()

    @Test fun anAuthorizedHistoryReadUsesTheCurrentViewerContract() {
        rig.start("rig/smoke")
        rig.waitUntil("the viewer reached gated history") { rig.journal.any { it.path == "/api/messages" } }
        val read = rig.journal.first { it.path == "/api/messages" }
        assertEquals("history answered ${read.served?.status}", listOf("one-main-v2"), read.headers.values("X-Jarvis-Viewer-Contract"))
        assertEquals(200, read.served?.status)
    }

    @Test fun queuedWorkAndItsNativePermissionBelongToTheConversation() {
        rig.start("rig/native-queued")
        rig.waitUntil("queued for agy") { visible("queued for agy") }
        leaf("hours")
        assertTrue(rig.look { !visible("queued for agy") })
        rig.serve("rig/native-permission")
        rig.waitUntil("the choice loaded under hours") {
            rig.journal.any { it.path == "/api/messages" && it.served?.scenario == "rig/native-permission" }
        }
        assertTrue(rig.look { !visible("Notes/Outline.md") && choices().isEmpty() })
        leaf("shelf")
        assertTrue(rig.look { !visible("Notes/Outline.md") && choices().isEmpty() })
        leaf("conversation")
        rig.waitUntil("literal action and target with the native choices") { visible("edit") && visible("Notes/Outline.md") && choices().size == 2 }
        assertTrue(posts().isEmpty())
        rig.after("POST $choicePath", "rig/native-settled")
        val deny = option("deny once")
        val at = rig.look { rig.onScreen(rig.nodes(deny).single()).center }
        rig.tap(deny)
        rig.waitUntil("the exact request arrived") { posts().isNotEmpty() }
        rig.tap(at)
        rig.waitUntil("the answered permission left the page") { choices().isEmpty() && !visible("Notes/Outline.md") }
        val write = posts().single()
        assertEquals(choicePath, write.path)
        assertEquals(200, write.served?.status)
        val body = JSONObject(write.body.utf8())
        assertEquals(listOf("option_id"), body.keys().asSequence().toList())
        assertEquals("no", body.getString("option_id"))
        android.util.Log.i("native-choice", "${write.method} ${write.path} ${write.body.utf8()} -> ${write.served?.status}")
    }

    @Test fun aStaleChoiceIsRetiredWithoutAnotherPost() {
        rig.start("rig/native-stale")
        rig.waitUntil("the native choice") { choices().size == 2 }
        rig.after("POST $choicePath", "rig/native-settled")
        rig.tap(option("allow once"))
        rig.waitUntil("the stale choice left the page") { posts().size == 1 && choices().isEmpty() && !visible("Notes/Outline.md") }
        rig.recreate()
        rig.waitUntil("fresh history after recreation") { rig.journal.any { it.path == "/api/messages" && it.served?.scenario == "rig/native-settled" } }
        assertTrue(rig.look { choices().isEmpty() })
        val write = posts().single()
        assertEquals(choicePath, write.path)
        assertEquals(409, write.served?.status)
        assertEquals("yes", JSONObject(write.body.utf8()).getString("option_id"))
    }

    @Test fun anActivePlateCoversAnOtherwisePendingPermission() {
        rig.start("rig/native-permission-plate", link = "/m/2e2267b6-208a-52c9-a9df-3893196afa22/source/1")
        rig.waitUntil("the source plate over a conversation with a pending choice") {
            visible("close source") && rig.journal.any { it.path == "/api/messages" && it.served?.status == 200 }
        }
        val automation = InstrumentationRegistry.getInstrumentation().uiAutomation
        fun words(node: AccessibilityNodeInfo): Sequence<String> = sequence {
            if (!node.isVisibleToUser) return@sequence
            listOfNotNull(node.text, node.contentDescription).forEach { yield(it.toString()) }
            for (i in 0 until node.childCount) node.getChild(i)?.let { yieldAll(words(it)) }
        }
        // Android asks the app's main thread for its virtual nodes. Read on the instrumentation thread.
        val deadline = SystemClock.elapsedRealtime() + 3_000
        var spoken = emptyList<String>()
        do {
            spoken = automation.rootInActiveWindow?.let { words(it).toList() }.orEmpty()
            if ("close source" in spoken) break
            SystemClock.sleep(30)
        } while (SystemClock.elapsedRealtime() < deadline)
        android.util.Log.i("native-plate", spoken.toString())
        assertTrue("no accessible close button on the source plate: $spoken", "close source" in spoken)
        assertTrue("underlying permission options remain accessible: $spoken", spoken.none { it == "allow once" || it == "deny once" })
        rig.back()
        rig.waitUntil("the still-pending choices on the exposed conversation") { choices().size == 2 }
        assertTrue(posts().isEmpty())
    }

    @Test fun losingViewerAuthorityClearsEveryPermissionChoice() {
        rig.start("rig/native-permission")
        rig.waitUntil("the offered choices") { choices().size == 2 }
        rig.serve("shell/update-required")
        rig.waitUntil("the viewer update replaces the permission") {
            visible("update jarvis to continue") && !visible("Notes/Outline.md") && choices().isEmpty()
        }
        rig.serve("rig/native-settled")
        rig.waitUntil("history authorized again") { visible("ask first") }
        assertTrue(rig.look { choices().isEmpty() })
        assertTrue(posts().isEmpty())
    }

    private val choicePath = "/api/submissions/c276b439-f29a-4333-812e-23db5e3a51a6/permissions/native-approval"

    private fun posts() = rig.journal.filter { it.method == "POST" && "/permissions/" in it.path }

    private fun option(label: String) = (hasText(label) or hasContentDescription(label)) and hasClickAction()

    private fun choices() = rig.nodes(option("allow once") or option("deny once")).filter { it.isDisplayed() }

    private fun visible(words: String) = rig.nodes(hasText(words, substring = true) or hasContentDescription(words, substring = true)).any { it.isDisplayed() }

    private fun leaf(name: String) {
        val tab = SemanticsMatcher("the $name tab") {
            SemanticsProperties.Selected in it.config &&
                it.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { label -> label.substringBefore(",") == name }
        }
        val began = SystemClock.elapsedRealtime()
        rig.tap(tab)
        rig.waitUntil("$name selected") { rig.nodes(tab).singleOrNull()?.config?.getOrNull(SemanticsProperties.Selected) == true }
        val route = when (name) {
            "hours" -> "/api/home"
            "shelf" -> "/api/drive/files?folder=root"
            else -> return
        }
        rig.waitUntil("the settled $name leaf reads its own content") {
            rig.journal.any { it.path == route && it.atMillis >= began }
        }
    }
}
