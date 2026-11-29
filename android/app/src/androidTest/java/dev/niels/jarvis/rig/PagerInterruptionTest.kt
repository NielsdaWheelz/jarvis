package dev.niels.jarvis.rig

import android.os.SystemClock
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.isSelected
import org.junit.Rule
import org.junit.Test

class PagerInterruptionTest {
    @get:Rule val rig = Rig()

    @Test fun catchingAnIndexTurnLeavesSwipesInControlOfTheTrail() {
        rig.start("shell/recreation", display = Display(animatorScale = 4f))
        val span = SemanticsMatcher.keyIsDefined(SemanticsProperties.HorizontalScrollAxisRange)
        fun position() = rig.look {
            rig.nodes(span).maxByOrNull { it.size.height }?.config?.get(SemanticsProperties.HorizontalScrollAxisRange)?.value()
        }
        rig.waitUntil("the conversation at rest") { position()?.let { it > 0 } == true }
        val width = checkNotNull(position())
        val root = rig.root()
        val from = Offset(root.left + root.width * .16f, root.top + root.height * .42f)
        val to = from + Offset(root.width * .67f, 0f)
        rig.tap(hasContentDescription("shelf"))
        rig.waitUntil("the index turn visibly between the conversation and shelf") {
            position()?.let { it > width * 1.03f && it < width * 1.95f } == true
        }
        rig.down(from)
        repeat(12) { rig.moveBy((to - from) / 12f, 20) }
        rig.up()

        // Walk to the hard left edge; measure the real pager independently of the selected index tab.
        repeat(2) {
            SystemClock.sleep(1_000)
            rig.swipe(from, to, 300)
        }
        rig.waitUntil("the pager resting on hours") { position()?.let { it < 1f } == true }
        rig.waitUntil("the trail follows the caught turn to hours", 2_000) {
            rig.nodes(hasContentDescription("hours") and isSelected()).isNotEmpty()
        }
    }
}
