package dev.niels.jarvis

import android.app.Activity

/** covers the app for the rig (src/androidTest), as its own login activity would: what it covers stops. deleted with src/debug. */
open class CoverActivity : Activity()

/** a cover the app shows through, as it does through android's permission prompt: what it covers only pauses. */
class FloatingCoverActivity : CoverActivity()
