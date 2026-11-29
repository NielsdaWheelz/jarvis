package dev.niels.jarvis.rig

import android.content.ActivityNotFoundException
import android.content.Intent
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.test.runner.intent.IntentStubberRegistry
import dev.niels.jarvis.MainActivity
import dev.niels.jarvis.Route
import dev.niels.jarvis.Routes
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test

class PlateRefusalTest {
    @get:Rule val rig = Rig()
    private val work = Route.Artifact("seminar-autumn-term", "a41f09939304f0d8ea972b4c7f164313b5b67171")
    private val field = hasContentDescription("to jarvis")
    private val about = hasContentDescription("write to jarvis about this edition")

    @Test fun aLockedReferenceIsRefusedOnTheIssuingPlate() {
        rig.start("rig/held-on-work")
        rig.tap(field)
        rig.type(field, "keep this held submission")
        rig.keyboardDown()
        rig.tap(hasContentDescription("send"))
        rig.waitUntil("the held submission") { rig.nodes(hasContentDescription("send again")).any { it.isDisplayed() } }
        rig.look { rig.activity.let { it.startActivity(Intent(Intent.ACTION_VIEW, Routes.url(work)).setClass(it, MainActivity::class.java)) } }
        rig.tap(about)
        assertRefusal("settle the earlier message first.")
        rig.waitUntil("the original held send on return") { rig.nodes(hasContentDescription("send again")).any { it.isDisplayed() } }
        assertEquals(1, rig.journal.count { it.method == "PUT" })
    }

    @Test fun aFailedHandOffStaysWithItsWorkPlate() {
        rig.start("rig/held-on-work", link = Routes.url(work).path)
        rig.look {
            val prior = IntentStubberRegistry.getInstance()
            IntentStubberRegistry.reset()
            IntentStubberRegistry.load { intent ->
                if (intent.action == Intent.ACTION_VIEW && intent.data == Routes.url(work)) throw ActivityNotFoundException()
                prior.getActivityResultForIntent(intent)
            }
        }
        rig.tap(hasContentDescription("open this edition in the browser"))
        assertRefusal("could not open the browser")
    }

    private fun assertRefusal(words: String) {
        val status = hasText(words) and SemanticsMatcher.expectValue(SemanticsProperties.LiveRegion, LiveRegionMode.Polite)
        rig.waitUntil("the work plate speaks its refusal: $words", 3_000) {
            rig.nodes(about).any { it.isDisplayed() } && rig.nodes(status).any { it.isDisplayed() } && rig.nodes(field).isEmpty()
        }
        rig.back()
        rig.waitUntil("the dismissed plate takes its refusal with it") {
            rig.nodes(field).any { it.isDisplayed() } && rig.nodes(hasText(words)).isEmpty()
        }
    }
}
