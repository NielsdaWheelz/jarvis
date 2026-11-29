package dev.niels.jarvis

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.CustomAccessibilityAction
import androidx.compose.ui.semantics.customActions
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.drawText
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.rememberTextMeasurer
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp

/** one case per row of the spec's section 8. one sort, one meaning; no sort without its row. */
internal enum class Sort { Send, Add, Remove, Clear, Undo, Exit, Again, Find, Save, Before, After, Hours, Conversation, Shelf, About, Pause, Resume }

/** a sort stands alone at 24dp (foot, index, plate keys) and at 20dp in a row of type. it never grows with font scale. */
internal enum class SortSize(val side: Dp) { Alone(24.dp), InRow(20.dp) }

/** the nib's two weights, in grid units; a 24dp sort's grid unit is a dp. a pressable word's rule takes them too. */
internal const val HairWidth = 1.1f
internal const val StemWidth = 1.75f

/**
 * a sort's state is its stems' weight, in grid units: hair-thin when inert, a stem at rest, 2.2 pressed. hairs
 * never change. the §, being type, takes the matching font weight.
 */
internal enum class SortState(val stem: Float, val weight: Int) { Inert(HairWidth, 300), Rest(StemWidth, 400), Pressed(2.2f, 600) }

private enum class Nib { Stem, Hair }

// the sorts board's paths on its 24 grid, byte for byte, its two circles written as pairs of half arcs. again
// is undo mirrored, x to 24 - x.
private val Paths: Map<Sort, List<Pair<Nib, Path>>> = Sort.entries.associateWith { sort ->
    when (sort) {
        Sort.Pause -> listOf(Nib.Stem to "M9 5.5v13", Nib.Stem to "M15 5.5v13")
        Sort.Resume -> listOf(Nib.Stem to "M8 5.5v13", Nib.Hair to "M8 18.5 18 12 8 5.5")
        Sort.Send -> listOf(Nib.Stem to "M12 19.5V5", Nib.Hair to "M12 4.8 6.6 10.2", Nib.Stem to "M12 4.8l5.4 5.4")
        Sort.Add -> listOf(Nib.Stem to "M12 5.5v13", Nib.Hair to "M5.5 12h13")
        Sort.Remove -> listOf(Nib.Stem to "M7 7l10 10", Nib.Hair to "M17 7 7 17")
        Sort.Clear -> listOf(Nib.Hair to "M12 6 18 12 12 18 6 12Z", Nib.Stem to "M4.5 12h15")
        Sort.Undo -> listOf(Nib.Hair to "M7.3 9.5A6 6 0 1 1 7.3 15.5", Nib.Stem to "M7.3 9.5V5.4", Nib.Hair to "M7.3 9.5h4.1")
        Sort.Exit -> listOf(Nib.Hair to "M7 17 17 7", Nib.Hair to "M9.5 7H17", Nib.Stem to "M17 7v7.5")
        Sort.Again -> listOf(Nib.Hair to "M16.7 9.5A6 6 0 1 0 16.7 15.5", Nib.Stem to "M16.7 9.5V5.4", Nib.Hair to "M16.7 9.5h-4.1")
        Sort.Find -> listOf(Nib.Hair to "M4.75 10.5a5.75 5.75 0 1 0 11.5 0a5.75 5.75 0 1 0 -11.5 0", Nib.Stem to "M14.7 14.7 19.2 19.2")
        Sort.Save -> listOf(
            Nib.Stem to "M12 4.5V16", Nib.Stem to "M6.6 10.6 12 16", Nib.Hair to "M17.4 10.6 12 16", Nib.Hair to "M6 19.8h12",
        )
        Sort.Before -> listOf(Nib.Hair to "M14.5 6 9 12", Nib.Stem to "M9 12l5.5 6")
        Sort.After -> listOf(Nib.Stem to "M9.5 6 15 12", Nib.Hair to "M15 12l-5.5 6")
        Sort.Hours -> listOf(Nib.Hair to "M4.25 12a7.75 7.75 0 1 0 15.5 0a7.75 7.75 0 1 0 -15.5 0", Nib.Stem to "M12 12l4.2-2.4")
        Sort.Conversation -> listOf(Nib.Stem to "M12 5.5 18.5 12 12 18.5 5.5 12Z")
        Sort.Shelf -> listOf(Nib.Stem to "M7.5 5.5V19M11.5 7.5V19", Nib.Hair to "M14.6 19 17.6 7", Nib.Hair to "M5 20.3h14")
        Sort.About -> emptyList()
    }.map { (nib, path) -> nib to PathParser().parsePathString(path).toPath() }
}

private val Leaves = setOf(Sort.Hours, Sort.Conversation, Sort.Shelf)

/**
 * [sort] drawn in [ink], round caps and joins, its strokes scaled with [size], for a sort at the end of a row that
 * is itself pressed. about is set, not drawn: the face's §, roman, at 19dp whatever the size.
 */
@Composable
internal fun SortGlyph(
    sort: Sort,
    ink: Color,
    modifier: Modifier = Modifier,
    size: SortSize = SortSize.Alone,
    state: SortState = SortState.Rest,
) {
    Drawing(sort, ink, modifier, size, state, filled = false)
}

// [filled] is the conversation's lozenge while anything is new, and nothing else: only [LeafSort] asks for it.
@Composable
private fun Drawing(sort: Sort, ink: Color, modifier: Modifier, size: SortSize, state: SortState, filled: Boolean) {
    if (sort == Sort.About) {
        val measurer = rememberTextMeasurer()
        val face = with(LocalDensity.current) { 19.dp.toSp() }
        // the wordmark is set in literata's 19 cut, the §'s own size; its tracking is the wordmark's alone.
        val style = type.wordmark.copy(fontSize = face, fontWeight = FontWeight(state.weight), color = ink, letterSpacing = 0.sp)
        Spacer(modifier.size(size.side).drawBehind {
            val set = measurer.measure("§", style)
            // the §'s ink runs from .156em below its baseline to .714em above, so its middle is .279em up.
            drawText(set, topLeft = Offset(
                (this.size.width - set.size.width) / 2,
                this.size.height / 2 + .279f * face.toPx() - set.firstBaseline,
            ))
        })
    } else {
        val strokes = Paths.getValue(sort)
        Spacer(modifier.size(size.side).drawBehind {
            scale(this.size.width / 24f, pivot = Offset.Zero) {
                for ((nib, path) in strokes) {
                    if (filled) drawPath(path, ink)
                    val width = when (nib) {
                        Nib.Stem -> state.stem
                        Nib.Hair -> HairWidth
                    }
                    drawPath(path, ink, style = Stroke(width, cap = StrokeCap.Round, join = StrokeJoin.Round))
                }
            }
        })
    }
}

/**
 * [sort] as a control, centred in at least 48dp and spoken as [label], the words for what it does where it
 * stands. armed it is ink; inert it is faded and its stems lose their weight, so the state is shape, not colour
 * alone.
 */
@Composable
internal fun SortButton(
    sort: Sort,
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    size: SortSize = SortSize.Alone,
    enabled: Boolean = true,
) {
    require(sort !in Leaves) { "a leaf is pressed only in the index" }
    Pressable(label, onClick, modifier, enabled) { pressed ->
        val state = when {
            !enabled -> SortState.Inert
            pressed -> SortState.Pressed
            else -> SortState.Rest
        }
        SortGlyph(sort, if (enabled) inks.ink else inks.faded, size = size, state = state)
    }
}

/**
 * one of the index's three leaves, a tab. the [shown] leaf is ink with its stems, the rest state, and selected;
 * the others are faded and all hairline, the inert drawing, so the shown leaf differs by shape and not by ink
 * alone. pressed, any leaf's stems go to 2.2. [label] never says selected. [new] replies fill the conversation's
 * lozenge and stand beside it in row type and the leaf's ink, which grows with the font while the sort does not.
 *
 * compose offers accessibility no click on a selected tab. where the shown leaf's tap still does something, its
 * caller names that act in [action] ("next new reply", "latest"), and the tap is offered under that name as a
 * custom accessibility action too.
 */
@Composable
internal fun LeafSort(
    sort: Sort,
    label: String,
    shown: Boolean,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    new: Int = 0,
    action: String? = null,
) {
    require(sort in Leaves) { "$sort is not a leaf" }
    require(new == 0 || (new > 0 && sort == Sort.Conversation)) { "only the conversation counts new replies" }
    val (ink, rest) = if (shown) inks.ink to SortState.Rest else inks.faded to SortState.Inert
    val offered = if (action == null) modifier else modifier.semantics {
        customActions = listOf(CustomAccessibilityAction(action) { onClick(); true })
    }
    Pressable(label, onClick, offered, selected = shown) { pressed ->
        Row(horizontalArrangement = Arrangement.spacedBy(3.dp), verticalAlignment = Alignment.CenterVertically) {
            Drawing(sort, ink, Modifier, SortSize.Alone, if (pressed) SortState.Pressed else rest, filled = new > 0)
            if (new > 0) BasicText("$new", style = type.row.copy(color = ink))
        }
    }
}
