package dev.niels.jarvis

import androidx.compose.foundation.IndicationNodeFactory
import androidx.compose.foundation.LocalIndication
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.combinedClickable
import androidx.compose.foundation.interaction.InteractionSource
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.collectIsFocusedAsState
import androidx.compose.foundation.interaction.collectIsPressedAsState
import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.sizeIn
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.selection.LocalTextSelectionColors
import androidx.compose.foundation.text.selection.TextSelectionColors
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.Typography
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.ReadOnlyComposable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.draw.drawWithContent
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeJoin
import androidx.compose.ui.graphics.drawscope.DrawScope
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.graphics.vector.PathParser
import androidx.compose.ui.layout.AlignmentLine
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.layout
import androidx.compose.ui.node.DelegatableNode
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.text
import androidx.compose.ui.text.AnnotatedString
import androidx.compose.ui.text.ExperimentalTextApi
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.Font
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontSynthesis
import androidx.compose.ui.text.font.FontVariation
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.Hyphens
import androidx.compose.ui.text.style.LineBreak
import androidx.compose.ui.text.style.LineHeightStyle
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.TextUnit
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import androidx.compose.ui.unit.sp
import kotlin.math.roundToInt

private val LightSurface = Color(0xFFFBFAF6)
private val DarkSurface = Color(0xFF20221F)
private val LightInk = Color(0xFF252621)
private val DarkInk = Color(0xFFF3F2E8)
private val LightLine = Color(0xFFD8D9CE)
private val DarkLine = Color(0xFF42453E)

@Composable
internal fun rubric() = if (isSystemInDarkTheme()) Color(0xFFEE9A83) else Color(0xFFA33B25)

@Composable
internal fun JarvisPaper(
    modifier: Modifier = Modifier.fillMaxSize(),
    content: @Composable () -> Unit,
) {
    val dark = isSystemInDarkTheme()
    val colors = if (dark) darkColorScheme(
        background = Color(0xFF191B19), surface = DarkSurface, onSurface = DarkInk,
        onBackground = DarkInk, primary = Color(0xFFB5CBB7), onPrimary = Color(0xFF1C3524),
        onSurfaceVariant = Color(0xFFACAFA5), outline = Color(0xFF777C73), outlineVariant = DarkLine,
        surfaceContainerLowest = DarkSurface, surfaceContainerLow = DarkSurface, surfaceContainer = DarkSurface,
        surfaceContainerHigh = DarkSurface, surfaceContainerHighest = DarkSurface, error = DarkInk,
    ) else lightColorScheme(
        background = Color(0xFFF4F2EC), surface = LightSurface, onSurface = LightInk,
        onBackground = LightInk, primary = Color(0xFF43564A), onPrimary = Color.White,
        onSurfaceVariant = Color(0xFF64675F), outline = Color(0xFF777C73), outlineVariant = LightLine,
        surfaceContainerLowest = LightSurface, surfaceContainerLow = LightSurface, surfaceContainer = LightSurface,
        surfaceContainerHigh = LightSurface, surfaceContainerHighest = LightSurface, error = LightInk,
    )
    val type = Typography()
    MaterialTheme(colorScheme = colors, typography = type.copy(
        headlineLarge = type.headlineLarge.copy(fontFamily = FontFamily.Serif),
        headlineSmall = type.headlineSmall.copy(fontFamily = FontFamily.Serif),
    )) {
        Surface(modifier, color = colors.background, contentColor = colors.onBackground, content = content)
    }
}

@OptIn(ExperimentalTextApi::class)
private fun literata(size: TextUnit) = FontFamily(
    listOf(380, 400, 600).flatMap { weight ->
        listOf(
            R.font.literata_3_103_roman to FontStyle.Normal,
            R.font.literata_3_103_italic to FontStyle.Italic,
        ).map { (resource, style) ->
            Font(resource, FontWeight(weight), style, variationSettings = FontVariation.Settings(
                FontVariation.weight(weight), FontVariation.opticalSizing(size),
            ))
        }
    },
)

internal val ChatDisplay = FontFamily(
    Font(R.font.cormorant_garamond_regular),
    Font(R.font.cormorant_garamond_italic, style = FontStyle.Italic),
)
internal val ChatBodySize = 17.sp
private val BodyFace = literata(ChatBodySize)
private val ApparatusFace = literata(15.sp)
private val SmallFace = literata(12.sp)

@Composable
internal fun chatBody(owner: Boolean = false, progress: Boolean = false) = TextStyle(
    fontFamily = if (progress) ApparatusFace else BodyFace,
    fontSize = if (progress) 15.sp else ChatBodySize,
    lineHeight = 1.5.em,
    fontWeight = FontWeight(if (isSystemInDarkTheme()) 380 else 400),
    fontStyle = if (owner) FontStyle.Italic else FontStyle.Normal,
    fontSynthesis = FontSynthesis.None,
    lineBreak = if (owner) LineBreak.Simple else LineBreak.Paragraph,
    hyphens = if (owner) Hyphens.None else Hyphens.Auto,
    fontFeatureSettings = "onum",
)

internal val ChatApparatus = TextStyle(
    fontFamily = ApparatusFace, fontSize = 15.sp, lineHeight = 1.5.em, fontSynthesis = FontSynthesis.None,
)

internal val ChatCaps = TextStyle(
    fontFamily = SmallFace, fontSize = 12.sp, lineHeight = 1.4.em, fontSynthesis = FontSynthesis.None,
    fontFeatureSettings = "smcp, c2sc", letterSpacing = .06.em,
)

internal val ChatMurmur = TextStyle(
    fontFamily = ChatDisplay, fontSize = 18.sp, lineHeight = 1.25.em, fontStyle = FontStyle.Italic,
)

@Composable
internal fun MessageStamp(speaker: String, time: String, owed: Boolean = false, fresh: Boolean = false, timeAlpha: Float = 1f) {
    val timeStyle = ChatCaps.copy(fontFeatureSettings = "onum", letterSpacing = .04.em, textAlign = TextAlign.Center)
    val digit = with(LocalDensity.current) { timeStyle.fontSize.toDp() * .72f }
    val muted = MaterialTheme.colorScheme.onSurfaceVariant.copy(alpha = timeAlpha)
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.weight(1f)) {
            if (owed) Text("needs a reply", color = rubric(), style = ChatCaps)
        }
        Row(Modifier.clearAndSetSemantics {
            contentDescription = listOfNotNull("new".takeIf { fresh }, speaker, time.takeIf(String::isNotEmpty)).joinToString(" · ")
        }) {
            for (glyph in time.ifEmpty { " " }) {
                Text(glyph.toString(), if (glyph.isDigit()) Modifier.width(digit) else Modifier, color = muted, style = timeStyle)
            }
        }
    }
}

@Composable
internal fun ChatWord(
    text: String, onClick: () -> Unit, modifier: Modifier = Modifier,
    enabled: Boolean = true, label: String? = null, color: Color = MaterialTheme.colorScheme.onSurface,
    style: TextStyle = ChatApparatus,
) {
    Box(modifier.sizeIn(minWidth = 48.dp, minHeight = 48.dp)
        .clickable(enabled = enabled, role = Role.Button, onClick = onClick)
        .then(if (label == null) Modifier else Modifier.semantics { contentDescription = label }),
        contentAlignment = Alignment.Center,
    ) {
        Text(text, color = if (enabled) color else MaterialTheme.colorScheme.onSurfaceVariant, style = style)
    }
}

@Composable
internal fun Heading(text: String) {
    Text(text, Modifier.semantics { heading() }, style = MaterialTheme.typography.headlineLarge)
}

@Composable
internal fun BodyStatus(text: String) {
    Text(text, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, color = MaterialTheme.colorScheme.onSurfaceVariant)
}

@Composable
internal fun Pane(content: @Composable ColumnScope.() -> Unit) {
    Column(
        Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(20.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
        content = content,
    )
}

@Composable
internal fun Section(title: String) {
    Text(title, Modifier.semantics { heading() }, style = MaterialTheme.typography.titleMedium)
}

// the face of the page and the foot: foundation and ui only. everything above serves the old panes until
// integration deletes it.

internal class Inks(
    val paper: Color,
    val ink: Color,
    val faded: Color,
    val rule: Color,
    /** owed, and nothing else. */
    val rubric: Color,
    val leaf: Color,
    val wash: Color,
    val scrim: Color,
)

private val LightInks = Inks(
    paper = Color(0xFFF6F3EA), ink = Color(0xFF1B1C19), faded = Color(0xFF63655C), rule = Color(0xFFD9D6C8),
    rubric = Color(0xFFA33B25), leaf = Color(0xFFFCFAF4), wash = Color(0xFFEAE2C8),
    scrim = Color(0xFFDDDBCE).copy(alpha = .58f),
)

private val DarkInks = Inks(
    paper = Color(0xFF141512), ink = Color(0xFFECE9DD), faded = Color(0xFFA0A297), rule = Color(0xFF32342E),
    rubric = Color(0xFFEE9A83), leaf = Color(0xFF1C1D19), wash = Color(0xFF23241C),
    scrim = Color(0xFF0A0B09).copy(alpha = .58f),
)

internal val inks: Inks
    @Composable @ReadOnlyComposable get() = if (isSystemInDarkTheme()) DarkInks else LightInks

/**
 * the ground under every pane: paper to the window's edges, ink selection, and no indication, so nothing pressed
 * draws a ripple or foundation's grey; [Pressable]'s content draws the press. a field gives its own cursor,
 * `SolidColor(inks.ink)`.
 */
@Composable
internal fun Paper(content: @Composable () -> Unit) {
    val inks = inks
    // ink at 8% is the strongest tint under which faded words keep 4.5:1, on paper and leaf, light and dark.
    val selection = TextSelectionColors(handleColor = inks.ink, backgroundColor = inks.ink.copy(alpha = .08f))
    CompositionLocalProvider(LocalIndication provides NoIndication, LocalTextSelectionColors provides selection) {
        Box(Modifier.fillMaxSize().background(inks.paper)) { content() }
    }
}

private data object NoIndication : IndicationNodeFactory {
    override fun create(interactionSource: InteractionSource): DelegatableNode = object : Modifier.Node() {}
}

internal class Type(
    val wordmark: TextStyle,
    val masthead: TextStyle,
    val head: TextStyle,
    val title: TextStyle,
    val body: TextStyle,
    val owner: TextStyle,
    val unfolded: TextStyle,
    val row: TextStyle,
    val murmur: TextStyle,
    val caps: TextStyle,
    val code: TextStyle,
)

// one family per size of the scale, keyed by that size in sp, whose optical size is that size whatever the font
// scale: enlarged type keeps the sturdier cut. every family holds every weight a role asks for, roman and italic;
// a typeface loads only when a style first asks for its weight and slant.
@OptIn(ExperimentalTextApi::class)
private val Literata: Map<Int, FontFamily> = listOf(12, 15, 17, 19, 22, 27, 34).associateWith { size ->
    FontFamily(
        listOf(300, 340, 380, 400, 500, 520, 600).flatMap { weight ->
            listOf(
                R.font.literata_3_103_roman to FontStyle.Normal,
                R.font.literata_3_103_italic to FontStyle.Italic,
            ).map { (file, style) ->
                Font(file, FontWeight(weight), style, variationSettings = FontVariation.Settings(
                    FontVariation.weight(weight), FontVariation.Setting("opsz", size.toFloat()),
                ))
            }
        },
    )
}

// face.md's roles, row by row. old-style figures only where it asks for them: body, rows and caps. the display
// roles and the murmur keep literata's lining default, as the boards set them; tables ask for `lnum, tnum`.
private fun typeset(dark: Boolean): Type {
    val inks = if (dark) DarkInks else LightInks
    fun weight(light: Int, night: Int) = FontWeight(if (dark) night else light)
    // the leading is split evenly above and below every line, first and last included, as css splits it, so a
    // line box here is the boards' line box.
    val base = TextStyle(
        color = inks.ink, fontSynthesis = FontSynthesis.None,
        lineHeightStyle = LineHeightStyle(LineHeightStyle.Alignment.Center, LineHeightStyle.Trim.None),
    )
    // [line] is face.md's line height at the nominal size, set in em so font scale cannot collapse the leading.
    fun literata(size: Int, line: Float) =
        base.copy(fontFamily = Literata.getValue(size), fontSize = size.sp, lineHeight = (line / size).em)
    val body = literata(17, 25.5f).copy(
        fontWeight = weight(400, 380), fontFeatureSettings = "onum", lineBreak = LineBreak.Paragraph, hyphens = Hyphens.Auto,
    )
    return Type(
        wordmark = literata(19, 24f).copy(fontWeight = weight(520, 500), letterSpacing = .01.em),
        masthead = literata(34, 40f).copy(fontWeight = weight(380, 340)),
        head = literata(27, 36f).copy(fontWeight = weight(380, 340)),
        title = literata(22, 29f).copy(fontWeight = weight(400, 380)),
        body = body,
        owner = body.copy(fontStyle = FontStyle.Italic, lineBreak = LineBreak.Simple, hyphens = Hyphens.None),
        unfolded = body.copy(fontWeight = weight(520, 500)),
        row = literata(15, 24f).copy(fontWeight = weight(400, 380), fontFeatureSettings = "onum"),
        // murmur and caps keep 400 in the dark: they are small and faded already.
        murmur = literata(15, 24f).copy(fontStyle = FontStyle.Italic, fontWeight = FontWeight(400), color = inks.faded),
        caps = literata(12, 24f).copy(
            fontWeight = FontWeight(400), color = inks.faded, fontFeatureSettings = "smcp, c2sc, onum", letterSpacing = .06.em,
        ),
        code = base.copy(fontFamily = FontFamily.Monospace, fontSize = 15.sp, lineHeight = 1.6.em),
    )
}

private val LightType = typeset(dark = false)
private val DarkType = typeset(dark = true)

internal val type: Type
    @Composable @ReadOnlyComposable get() = if (isSystemInDarkTheme()) DarkType else LightType

/**
 * a time, each digit in a cell .72em wide so times hold their width. its figures are its style's: caps, the
 * default, sets them old-style. never tnum, which literata turns lining.
 */
@Composable
internal fun Time(time: String, modifier: Modifier = Modifier, style: TextStyle = type.caps) {
    val cell = with(LocalDensity.current) { style.fontSize.toDp() * .72f }
    val glyph = style.copy(textAlign = TextAlign.Center)
    Row(modifier.clearAndSetSemantics { text = AnnotatedString(time) }) {
        for (character in time) {
            BasicText(character.toString(), if (character.isDigit()) Modifier.width(cell) else Modifier, glyph)
        }
    }
}

/** the page's start margin. marks hang in it. */
internal val Gutter = 28.dp

// the boards' common axis for hanging marks, before the content's edge.
private val HangCentre = 17.dp

// literata's ascent is 1.177em and its descent .308em, so the middle of its line box, wherever the leading
// puts the box, sits (1.177 - .308) / 2 above the baseline. drawn marks centre there.
private const val LiterataMiddle = .4345f

internal sealed interface Mark {
    /** ¶ in rubric: jarvis waits on the owner. */
    data object Owed : Mark

    /** §: the composer is bound to this. */
    data object About : Mark

    /**
     * 0125's lozenge beside a tracked reply. [wet] 1 is new, filled in ink; 0 is seen, hollow in faded; between,
     * it dries; past either end it holds there, so a spring that overshoots draws the end. the caller moves it,
     * as it holds it sticky beside a tall reply.
     */
    data class New(val wet: Float) : Mark

    /** the owner's hand: a dash on his first line. */
    data object Yours : Mark

    /** a todo on hours: a still ring before its title, open or unfolded alike. */
    data object Todo : Mark
}

// 0125's lozenge, on an 11 grid.
private val Lozenge = PathParser().parsePathString("M5.5 1 10 5.5 5.5 10 1 5.5Z").toPath()

/**
 * [mark] set in [line], silent: its meaning is spoken in words by its caller. a glyph mark is the line's
 * type at the line's size; a drawn mark is cut to the line's size. its first baseline is the line's.
 */
@Composable
internal fun MarkGlyph(mark: Mark, line: TextStyle, modifier: Modifier = Modifier) {
    val silent = modifier.clearAndSetSemantics {}
    // glyph marks are roman 400 in both schemes, whatever their line's hand or weight.
    val glyph = line.copy(fontStyle = FontStyle.Normal, fontWeight = FontWeight(400))
    when (mark) {
        Mark.Owed -> BasicText("¶", silent, glyph.copy(color = inks.rubric))
        Mark.About -> BasicText("§", silent, glyph.copy(color = inks.ink))
        is Mark.New -> {
            val wet = mark.wet.coerceIn(0f, 1f)
            val fill = inks.ink.copy(alpha = wet)
            val edge = lerp(inks.faded, inks.ink, wet)
            Drawn(line, width = 11f / 17, height = 11f / 17, silent) {
                scale(size.width / 11f, pivot = Offset.Zero) {
                    drawPath(Lozenge, fill)
                    drawPath(Lozenge, edge, style = Stroke(1.4f, join = StrokeJoin.Round))
                }
            }
        }
        Mark.Yours -> {
            val faded = inks.faded
            Drawn(line, width = 10f / 17, height = 1.75f / 17, silent) { drawRect(faded) }
        }
        Mark.Todo -> {
            val ink = inks.ink
            // the hours board's ring beside 17: 8 inside a 1.25 line, so 10.5 across its outer edge.
            Drawn(line, width = 10.5f / 17, height = 10.5f / 17, silent) {
                val stroke = size.width * (1.25f / 10.5f)
                drawCircle(ink, radius = (size.width - stroke) / 2, style = Stroke(stroke))
            }
        }
    }
}

// a drawn mark [width] by [height] ems of its line, reporting the baseline it stands on.
@Composable
private fun Drawn(line: TextStyle, width: Float, height: Float, modifier: Modifier, draw: DrawScope.() -> Unit) {
    // ems of the line as set: under nonlinear font scaling a smaller sp would not scale in proportion.
    val em = with(LocalDensity.current) { line.fontSize.toDp() }
    val (across, tall) = em * width to em * height
    Spacer(modifier.size(across, tall).layout { measurable, constraints ->
        val placeable = measurable.measure(constraints)
        val baseline = (placeable.height / 2f + LiterataMiddle * line.fontSize.toPx()).roundToInt()
        layout(placeable.width, placeable.height, mapOf(FirstBaseline to baseline)) { placeable.place(0, 0) }
    }.drawBehind(draw))
}

/**
 * [content] with [mark] hanging in the [Gutter] before it, on the baseline of its first line, which is set in
 * [line], a role of [type]. a glyph mark hangs only beside body or a row. a row reports its highest child's
 * baseline, so a time beside the line rides it (`alignByBaseline`) rather than centring. content without a
 * baseline takes the mark at its top.
 */
@Composable
internal fun Hanging(mark: Mark, line: TextStyle, modifier: Modifier = Modifier, content: @Composable () -> Unit) {
    // a glyph alone in the margin reads small beside its line, so it hangs 2sp larger, in that size's own cut: 19
    // beside body, 17 beside a row. drawn marks are cut to their line already.
    val set = when (mark) {
        Mark.Owed, Mark.About -> {
            val size = line.fontSize.value.roundToInt() + 2
            line.copy(fontFamily = Literata.getValue(size), fontSize = size.sp)
        }
        is Mark.New, Mark.Yours, Mark.Todo -> line
    }
    Layout({ Box { content() }; MarkGlyph(mark, set) }, modifier) { (body, glyph), constraints ->
        val placedBody = body.measure(constraints)
        val placedMark = glyph.measure(Constraints())
        val baseline = placedBody[FirstBaseline]
        val top = if (baseline == AlignmentLine.Unspecified) 0 else baseline - placedMark[FirstBaseline]
        layout(placedBody.width, placedBody.height) {
            placedBody.placeRelative(0, 0)
            placedMark.placeRelative(-HangCentre.roundToPx() - placedMark.width / 2, top)
        }
    }
}

/** a rule across its place: 1dp of rule ink unless told. the opener is 56dp of ink; the field's focus edge, 2dp of ink. */
@Composable
internal fun Line(modifier: Modifier = Modifier, ink: Color = inks.rule, weight: Dp = 1.dp) {
    Spacer(modifier.fillMaxWidth().height(weight).background(ink))
}

/**
 * a pressable thing, at least 48dp each way and spoken as [label] alone: words drawn inside are not read, so it is
 * found by its label, never its text. semantics a caller sets in [modifier] stay; only what is drawn inside is
 * cleared. there is no ripple, no tween and no change of ink: [content] draws [pressed] itself as weight, a sort
 * with `SortState.Pressed`, words by their rule's stem. [selected] is set only on a leaf of the index, which makes
 * it a tab; compose offers accessibility no click on a selected tab. the one long press copies a link and is
 * spoken "copy link".
 */
@Composable
internal fun Pressable(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    enabled: Boolean = true,
    selected: Boolean? = null,
    copyLink: (() -> Unit)? = null,
    content: @Composable BoxScope.(pressed: Boolean) -> Unit,
) {
    val source = remember { MutableInteractionSource() }
    val pressed by source.collectIsPressedAsState()
    val focused by source.collectIsFocusedAsState()
    val ring = inks.ink
    Box(
        modifier
            .sizeIn(minWidth = 48.dp, minHeight = 48.dp)
            // keyboard focus: a 1.5dp ink ring whose inner edge stands 2dp outside the target, so its centre
            // line runs 2.75dp out.
            .drawWithContent {
                drawContent()
                if (focused) {
                    val out = 2.75.dp.toPx()
                    drawRect(ring, Offset(-out, -out), Size(size.width + 2 * out, size.height + 2 * out), style = Stroke(1.5.dp.toPx()))
                }
            }
            // haptics are the spec's list alone, so a long press does not buzz.
            .combinedClickable(
                interactionSource = source, indication = null, enabled = enabled,
                role = if (selected == null) Role.Button else Role.Tab,
                onLongClickLabel = copyLink?.let { "copy link" }, onLongClick = copyLink,
                hapticFeedbackEnabled = false, onClick = onClick,
            )
            // the label is the whole of what it says: words or a count inside would otherwise be spoken again.
            .clearAndSetSemantics {
                contentDescription = label
                if (selected != null) this.selected = selected
            },
        contentAlignment = Alignment.Center,
    ) {
        content(pressed)
    }
}

/**
 * words that are a control: a consent choice, keep, discard, move. set in body, each line rests on a rule of its own
 * ink, clear of the descenders, as long as the line: a hair at rest, a stem under the finger, the sorts' two
 * weights. the rule is drawn, never laid out, so a press moves nothing; a row of two words holds still.
 */
@Composable
internal fun WordButton(words: String, onClick: () -> Unit, modifier: Modifier = Modifier) {
    var set by remember { mutableStateOf<TextLayoutResult?>(null) }
    val ink = inks.ink
    Pressable(words, onClick, modifier) { pressed ->
        val weight = (if (pressed) StemWidth else HairWidth).dp
        BasicText(
            words,
            Modifier
                .align(Alignment.CenterStart)
                .drawBehind {
                    val lines = set ?: return@drawBehind
                    // body's line box ends .3155em under its baseline (literata's .308em descent and half the
                    // leading); g and y reach .23em, so a rule hung from the box's foot clears them by .085em.
                    for (line in 0 until lines.lineCount) {
                        val left = lines.getLineLeft(line)
                        drawRect(ink, Offset(left, lines.getLineBottom(line)), Size(lines.getLineRight(line) - left, weight.toPx()))
                    }
                }
                // room under the last line for the stem, so the rule lies inside the words' own bounds.
                .padding(bottom = StemWidth.dp),
            type.body,
            onTextLayout = { set = it },
        )
    }
}
