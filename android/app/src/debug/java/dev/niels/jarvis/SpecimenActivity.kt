package dev.niels.jarvis

import androidx.activity.ComponentActivity

/** an empty window for the rig's paper specimen and WholeTest's readers (src/androidTest). deleted with src/debug. */
class SpecimenActivity : ComponentActivity() {
    /** true once the window has animated in: a screenshot before then shows the starting window, not the page. */
    @Volatile var entered = false
        private set

    override fun onEnterAnimationComplete() {
        super.onEnterAnimationComplete()
        entered = true
    }
}
