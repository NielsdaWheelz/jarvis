package dev.niels.jarvis.rig

import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertEquals
import org.junit.Test

/**
 * every scenario under `content/<unit>/scenarios/`, read from the test apk's assets, as the
 * rig's own loader takes it. an etag must name one body on its route across everything a
 * test serves; one server that serves them all holds every family a test may serve in
 * sequence, across units too, without a list of families to keep.
 */
class ScenariosTest {
    private val assets = InstrumentationRegistry.getInstrumentation().context.assets

    // the assets are `content/` (app/build.gradle.kts). framework entries have no scenarios.
    private val scenarios = assets.list("").orEmpty().sorted().flatMap { unit ->
        assets.list("$unit/scenarios").orEmpty().sorted().map { "$unit/$it" }
    }

    @Test fun eachLoadsOverTheBase() {
        // the units of spec §9 that write content; a directory packaging dropped would pass unseen.
        val required = setOf("conversation", "hours", "rig", "shelf", "shell")
        assertEquals("missing scenario units", emptySet<String>(), required - scenarios.map { it.substringBefore('/') }.toSet())
        val refused = scenarios.mapNotNull { name -> refusal { Fixtures(Rig.bearer).use { it.serve(name) } }?.let { "$name: $it" } }
        assertEquals("of ${scenarios.size} scenarios", emptyList<String>(), refused)
    }

    @Test fun allLoadInOneServer() {
        val refused = Fixtures(Rig.bearer).use { fixtures -> scenarios.mapNotNull { name -> refusal { fixtures.serve(name) }?.let { "$name: $it" } } }
        assertEquals("of ${scenarios.size} scenarios", emptyList<String>(), refused)
    }

    // the loader throws as it reads: a require, a `now` it cannot parse, or a json key, whose
    // org.json JSONException is checked on android, so this catches Exception, not RuntimeException.
    private fun refusal(load: () -> Unit): String? = try {
        load()
        null
    } catch (failure: Exception) {
        failure.toString()
    }
}
