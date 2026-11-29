package dev.niels.jarvis.rig

import android.graphics.Bitmap
import android.os.ParcelFileDescriptor
import android.os.SystemClock
import androidx.compose.ui.geometry.Rect
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.semantics.SemanticsProperties
import androidx.compose.ui.semantics.getOrNull
import androidx.compose.ui.test.SemanticsMatcher
import androidx.compose.ui.test.hasContentDescription
import androidx.compose.ui.test.hasText
import androidx.compose.ui.text.TextLayoutResult
import androidx.test.platform.app.InstrumentationRegistry
import kotlin.math.abs
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.junit.runners.Parameterized

/** §10.24. measure placed text and sample the actual display of the antiphon fixture. */
@RunWith(Parameterized::class)
class AntiphonTest(private val scheme: String, private val scale: Float) {
    @get:Rule val rig = Rig()
    private val instrumentation = InstrumentationRegistry.getInstrumentation()
    private val density = instrumentation.targetContext.resources.displayMetrics.density
    private val dark = scheme == "dark"
    private val paper = if (dark) 0x141512 else 0xf6f3ea
    private val stock = if (dark) 0x000000 else 0xe8e3d6
    private val hand = if (dark) 0xadc0fa else 0x2b4fb0
    private val faded = if (dark) 0xa0a297 else 0x63655c
    private val ink = if (dark) 0xece9dd else 0x1b1c19
    private val field = SemanticsMatcher.keyIsDefined(SemanticsProperties.EditableText)

    private fun open(scenario: String = "antiphon") {
        rig.start("conversation/$scenario", display = Display(fontScale = scale, dark = dark))
        rig.waitUntil("the fixture messages are read") {
            val response = rig.journal.firstOrNull { it.toString() == "GET /api/messages" }?.served ?: return@waitUntil false
            assertEquals("$scenario message response", 200, response.status)
            true
        }
    }

    @Test fun theTurnAndFieldShareTheMeasuredAxisAndHand() {
        open()
        rig.scrollToKey("b71b0e04-6a2d-5de3-ab33-666742eebd2c")
        val edge = lines(hasText("filed both under passport", substring = true)).first.left
        rig.scrollToKey("aa2ac737-05c2-545b-b5cd-995acb6ad553")
        val turn = lines(hasText("try again, and keep it short this time please"))
        val (clock, baseline) = rig.look {
            val node = rig.nodes(hasText("09:14"), merged = false).single()
            val bounds = rig.onScreen(node)
            bounds to bounds.top + node.layoutInfo.coordinates[FirstBaseline]
        }
        val shot = picture("turn")
        assertEquals("time on the first baseline", turn.baseline, baseline, 1f)
        assertEquals("time at the text edge", edge, clock.left, 1f)
        assertEquals("axis = max(56dp, time + 12dp)", maxOf(dp(56), clock.width + dp(12)), turn.first.left - edge, 1.1f)
        assertTrue("no time drawn beside the first line", pixels(shot, Rect(edge, turn.first.top, clock.right, turn.first.bottom)).any { distance(it, paper) > 48 })
        val gap = Rect(clock.right, turn.first.top, turn.first.left - 1f, turn.first.bottom)
        assertTrue("ink between the clock and the owner's words", pixels(shot, gap).none { distance(it, paper) > 48 })
        val end = Rect(turn.last.right + dp(4), turn.last.top, shot.width - dp(8), turn.last.bottom)
        assertTrue("a stamp after the owner's last line", pixels(shot, end).none { distance(it, paper) > 48 })
        assertGlyphInk(shot, turn.first, hand)

        rig.type(field, "my note")
        rig.waitUntil("keyboard up") { rig.keyboardUp() }
        val typed = lines(field)
        assertEquals("the typed words land on the turn's axis", turn.first.left, typed.first.left, 1f)
        assertGlyphInk(picture("field"), typed.first, hand)
    }

    @Test fun theTraceNoticeHandlesAndLiteralMatter() {
        open()
        rig.scrollToKey("6ad74781-f7fa-5ece-88b3-b81b341e48c8")
        val trace = lines(hasText("checking the forecast."))
        val card = rig.look {
            val spoken = SemanticsMatcher("the trace's spoken speaker and time") {
                it.config.getOrNull(SemanticsProperties.ContentDescription).orEmpty().any { s -> "jarvis" in s && "09:11" in s }
            }
            rig.nodes(spoken, merged = false).single().let(rig::onScreen)
        }
        val shot = picture("trace")
        for (area in listOf(
            Rect(card.left, card.top, card.right, trace.first.top),
            Rect(trace.last.right + dp(4), trace.last.top, card.right, trace.last.bottom),
            Rect(card.left, trace.last.bottom, card.right, card.bottom),
        )) assertTrue("ink outside the spoken trace: $area", pixels(shot, area).none { distance(it, paper) > 48 })

        rig.scrollToKey("76e0109e-7a49-5348-a53b-3491b13545a1")
        val notice = lines(hasText("i couldn't deliver the final answer", substring = true))
        stockToEdges(picture("notice"), notice.first.center.y.toInt())

        rig.scrollToKey("84de4837-425c-5386-b5ea-eac31500ba27")
        lines(hasText("file both with the passport papers"))
        picture("handles") // the two drawn kinds are inspected in the pictures.

        rig.scrollToKey("b71b0e04-6a2d-5de3-ab33-666742eebd2c")
        val code = lines(hasText("sha256 3f1c 9a0e 51b2 77d4"))
        stockToEdges(picture("code"), code.first.center.y.toInt())
    }

    @Test fun aHeldDraftReturnsToHandAtTheSameAxis() {
        open("held-send-and-discard")
        val empty = stationary(field)
        assertGlyphInk(picture("placeholder"), empty, faded)
        val words = instrumentation.context.assets.open("conversation/scenarios/held-send-and-discard/typed.txt").bufferedReader().use { it.readText() }
        rig.type(field, words)
        rig.waitUntil("keyboard up") { rig.keyboardUp() }
        rig.keyboardDown()
        val axis = lines(field).first.left
        rig.tap(hasContentDescription("send"))
        rig.waitUntil("the pending put") { rig.journal.any { it.method == "PUT" } }
        val sending = lines(field)
        assertEquals(axis, sending.first.left, 1f)
        assertGlyphInk(picture("sending"), sending.first, faded)
        val stop = hasContentDescription("stop waiting")
        rig.waitUntil("stop waiting offered", 20_000) { rig.nodes(stop).isNotEmpty() }
        rig.tap(stop)
        rig.waitUntil("the held draft") { rig.nodes(hasContentDescription("send again")).isNotEmpty() }
        val held = lines(field)
        assertEquals(axis, held.first.left, 1f)
        assertGlyphInk(picture("held"), held.first, hand)
    }

    @Test fun aTextlessTurnAndQuotedMatterKeepTheirGrounds() {
        open("antiphon-turns")
        rig.scrollToKey("be059a42-f946-5f16-ab75-3f011f524d67")
        val file = row("file, archive-notes.pdf")
        val clock = rig.look { rig.onScreen(rig.nodes(hasText("09:22"), merged = false).single()) }
        val shot = picture("textless")
        assertTrue("clock and first handle stand on different rows: $clock, $file", clock.center.y in file.top..file.bottom)
        assertGround(shot, shot.width - 2, clock.center.y.toInt(), stock)

        rig.scrollToKey("53e84915-f308-50d3-abd2-ef14f03b61bd")
        val quote = lines(hasText("take the second reading."))
        val code = lines(hasText("sample = 17"))
        val header = lines(hasText("reading"))
        val cell = lines(hasText("seventeen"))
        val markdown = picture("owner-blocks")
        assertGlyphInk(markdown, header.first, faded)
        assertTrue("the table header lacks small caps: ${header.features}", "smcp" in header.features && "c2sc" in header.features)
        for (line in listOf(quote, code, cell)) assertGlyphInk(markdown, line.first, ink)
        for (line in listOf(code, cell)) {
            val y = line.first.center.y.toInt()
            assertGround(markdown, shot.width - 2, y, stock)
            assertGround(markdown, code.first.left.toInt() - 2, y, paper)
        }
    }

    @Test fun onlyTheHistoricalDecisionUsesHand() {
        open("antiphon-turns")
        rig.scrollToKey("61c8171a-d853-561f-bd29-e6d1986408ab")
        val decision = row("you, approved")
        val shot = picture("decision")
        val left = Rect(decision.left, decision.top, decision.center.x, decision.bottom)
        val right = Rect(decision.center.x, decision.top, decision.right, decision.bottom)
        assertGlyphInk(shot, left, hand)
        assertGlyphInk(shot, right, hand)
        val revision = row("revision, draft revision")
        val revisionShot = picture("revision")
        assertTrue("hand on the draft revision", pixels(revisionShot, revision).none { distance(it, hand) <= 12 })
    }

    private fun row(label: String): Rect {
        val match = hasContentDescription(label, substring = true)
        rig.waitUntil(label) { rig.nodes(match).size == 1 }
        rig.scrollTo(match)
        return stationary(match, merged = true)
    }

    private fun assertGround(shot: Bitmap, x: Int, y: Int, expected: Int) {
        val color = shot.getPixel(x, y)
        assertTrue("ground at ($x,$y) is #%06x, expected #%06x".format(color and 0xffffff, expected), distance(color, expected) <= 3)
    }

    private fun stockToEdges(shot: Bitmap, y: Int) {
        for (x in listOf(1, shot.width - 2)) assertGround(shot, x, y, stock)
    }

    private data class Lines(val first: Rect, val last: Rect, val baseline: Float, val features: String)

    private fun stationary(matcher: SemanticsMatcher, merged: Boolean = false): Rect {
        var previous: Rect? = null
        var since = 0L
        rig.waitUntil("visible and stationary: ${matcher.description}") {
            val node = rig.nodes(matcher, merged).singleOrNull() ?: return@waitUntil false
            val bounds = rig.shownOnScreen(node)
            val now = SystemClock.elapsedRealtime()
            if (bounds != previous) {
                previous = bounds
                since = now
            }
            // A text's semantics bounds sit inside its padding. The outer layout may also hold
            // a scroll viewport. Compare the height with the same semantics node's own size.
            !bounds.isEmpty && abs(bounds.height - node.size.height) <= 1 && now - since >= 300
        }
        return checkNotNull(previous)
    }

    private fun lines(matcher: SemanticsMatcher): Lines {
        val visible = stationary(matcher)
        return rig.look {
            val node = rig.nodes(matcher, merged = false).single()
            val layouts = mutableListOf<TextLayoutResult>()
            check(node.config[SemanticsActions.GetTextLayoutResult].action!!(layouts))
            val layout = layouts.single()
            val at = visible.topLeft
            fun line(i: Int) = Rect(layout.getLineLeft(i), layout.getLineTop(i), layout.getLineRight(i), layout.getLineBottom(i))
                .translate(at)
            Lines(line(0), line(layout.lineCount - 1), at.y + layout.firstBaseline, layout.layoutInput.style.fontFeatureSettings.orEmpty())
        }
    }

    // persist the same bitmap that was sampled. the orchestrator clears app data after every case.
    private fun picture(name: String): Bitmap {
        val ui = instrumentation.uiAutomation
        val bitmap = checkNotNull(ui.takeScreenshot()).copy(Bitmap.Config.ARGB_8888, false)
        val path = "/data/local/tmp/antiphon-$name-$scheme-$scale.png"
        val (output, input) = ui.executeShellCommandRw("dd of=$path")
        ParcelFileDescriptor.AutoCloseOutputStream(input).use { check(bitmap.compress(Bitmap.CompressFormat.PNG, 100, it)) }
        ParcelFileDescriptor.AutoCloseInputStream(output).use { it.readBytes() }
        return bitmap
    }

    private fun dp(value: Int) = value * density

    private fun distance(a: Int, b: Int): Int = maxOf(
        abs((a shr 16 and 255) - (b shr 16 and 255)),
        abs((a shr 8 and 255) - (b shr 8 and 255)), abs((a and 255) - (b and 255)),
    )

    private fun pixels(shot: Bitmap, rect: Rect) = sequence {
        for (y in rect.top.toInt().coerceAtLeast(0) until rect.bottom.toInt().coerceAtMost(shot.height))
            for (x in rect.left.toInt().coerceAtLeast(0) until rect.right.toInt().coerceAtMost(shot.width))
                yield(shot.getPixel(x, y))
    }

    private fun assertGlyphInk(shot: Bitmap, line: Rect, expected: Int) {
        val drawn = pixels(shot, line).filter { distance(it, paper) > 48 }.toList()
        assertTrue("the line has no glyphs in #%06x".format(expected),
            drawn.isNotEmpty() && drawn.count { distance(it, expected) <= 12 } >= drawn.size / 20 + 1)
    }

    companion object {
        @JvmStatic @Parameterized.Parameters(name = "{0}-{1}")
        fun displays() = listOf("light", "dark").flatMap { scheme -> listOf(1f, 1.3f, 2f).map { arrayOf<Any>(scheme, it) } }
    }
}
