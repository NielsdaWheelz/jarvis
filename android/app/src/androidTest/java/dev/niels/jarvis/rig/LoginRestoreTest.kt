package dev.niels.jarvis.rig

import androidx.compose.ui.test.hasContentDescription
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.Access
import dev.niels.jarvis.AccessLoginActivity
import kotlinx.coroutines.flow.MutableStateFlow
import org.junit.Assert.assertFalse
import org.junit.Rule
import org.junit.Test

class LoginRestoreTest {
    @get:Rule val rig = Rig()

    @Test fun abandonedLoginSurvivesAFreshAccessRevisionSequence() {
        val context = InstrumentationRegistry.getInstrumentation().targetContext
        val changes = Access::class.java.getDeclaredField("changes").apply { isAccessible = true }
        @Suppress("UNCHECKED_CAST")
        fun revision() = changes.get(Access.get(context)) as MutableStateFlow<Int>
        fun logins() = rig.intents.count { it.component?.className == AccessLoginActivity::class.java.name }

        // After several access changes, sign in is abandoned. The real activity result and saved state are used.
        revision().value = 7
        rig.start("shell/signed-out", session = false)
        rig.waitUntil("one login at revision seven") { logins() == 1 }
        rig.stop()
        rig.resume()
        rig.waitUntil("an abandoned login") { rig.nodes(hasContentDescription("sign in")).size == 1 }

        // A new process starts its private revision counter at zero. Replace just that process-local singleton
        // before Android saves and restores the activity, so the fixture server and intent recorder survive.
        Access::class.java.getDeclaredField("instance").apply { isAccessible = true }.set(null, null)
        rig.recreate()
        rig.waitUntil("the restored signed-out page") { rig.nodes(hasContentDescription("sign in")).size == 1 }
        assertFalse("restoring the activity reopened an abandoned login", rig.within(4_000) { logins() > 1 })

        revision().value = 1
        rig.waitUntil("a new revision starts login") { logins() == 2 }
        assertFalse("the new revision started login twice", rig.within(4_000) { logins() > 2 })
    }
}
