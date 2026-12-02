package dev.niels.jarvis

import android.content.ClipData
import android.net.Uri
import androidx.compose.foundation.clickable
import androidx.compose.foundation.focusGroup
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.InputMode
import androidx.compose.ui.input.InputModeManager
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.platform.ClipEntry
import androidx.compose.ui.platform.Clipboard
import androidx.compose.ui.platform.LocalClipboard
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalFocusManager
import androidx.compose.ui.platform.LocalInputModeManager
import androidx.compose.ui.semantics.CollectionInfo
import androidx.compose.ui.semantics.CollectionItemInfo
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.collectionInfo
import androidx.compose.ui.semantics.collectionItemInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.*
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import kotlin.math.roundToInt
import org.commonmark.ext.gfm.tables.*
import org.commonmark.node.*
import org.commonmark.node.Text as MdText
import org.json.JSONObject

internal val bare = Regex("""https?://[^\s<>]+|/(?:[mft]/|mail/|files\b|memory/|artifacts\b|todos\b)[^\s<>]*|attachment:[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}""", RegexOption.IGNORE_CASE)

internal val todoBare = Regex(bare.pattern + """|/[a-z0-9][^\s<>]*""", RegexOption.IGNORE_CASE)

/** Return the ranges of plain addresses that the reader will render. */
internal inline fun forEachBareLink(value: String, todo: Boolean, consume: (Int, String) -> Unit) {
    for (match in (if (todo) todoBare else bare).findAll(value)) {
        val previous = value.getOrNull(match.range.first - 1)
        if (previous != null && (previous.isLetterOrDigit() || previous in "_:/")) continue
        var href = match.value.trimEnd('.', ',', ';', ':', '!', '?', '\'', '"', ']', '}', '”', '’')
        while (href.endsWith(")") && href.count { it == ')' } > href.count { it == '(' }) href = href.dropLast(1)
        consume(match.range.first, href)
    }
}

internal fun gmailFileDownload(uri: Uri): Boolean = uri.scheme == "https" && uri.encodedAuthority == Uri.parse(Routes.origin).encodedAuthority &&
    uri.encodedQuery == null && uri.encodedFragment == null &&
    Regex("""/gmail/attachments/[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}""").matches(uri.encodedPath.orEmpty())

internal class Reader(
    val message: JSONObject?, val navigate: (Route) -> Unit, val chat: Boolean, val nexus: Uri?, val external: (Uri) -> Unit,
) {
    val owner = chat && message?.string("role") == "owner"

    fun address(href: String): String? {
        if (href.isEmpty() || href.startsWith("//") || href.any { it <= ' ' || it == '\\' }) return null
        if (href.startsWith("attachment:", ignoreCase = true)) {
            val id = href.substringAfter(':').lowercase()
            return (Routes.origin + "/f/" + id).takeIf { canonicalUuid(id) }
        }
        if (nexus != null && !Uri.parse(href).isAbsolute) {
            return runCatching { java.net.URI.create(nexus.toString()).resolve(href).toASCIIString() }.getOrNull()
        }
        return href
    }

    fun destination(raw: String): (() -> Unit)? {
        val href = address(raw) ?: return null
        val uri = Uri.parse(href).normalizeScheme()
        val origin = Uri.parse(Routes.origin)
        val authority = uri.encodedAuthority
        val internal = uri.scheme == origin.scheme && (authority.equals(origin.encodedAuthority, true) ||
            authority.equals("${origin.encodedAuthority}:443", true))
        if (internal && gmailFileDownload(uri)) return { external(uri) }
        if (href.startsWith("/") || internal) {
            val route = if (internal) Routes.parse(uri.buildUpon().encodedAuthority(origin.encodedAuthority).build()) else hrefRoute(href)
            if (route == null) return null
            if (route is Route.Source && nexus == null || route is Route.Table) return null
            return { navigate(route) }
        }
        if (uri.scheme !in setOf("http", "https") || uri.host.isNullOrBlank() || uri.userInfo != null) return null
        return { external(uri) }
    }
}

@Composable
internal fun reader(
    message: JSONObject?, navigate: (Route) -> Unit, onExternal: () -> Unit = {}, chat: Boolean = false, nexus: Uri? = null,
): Reader {
    val context = LocalContext.current
    val (_, report) = LocalProblem.current
    return Reader(message, navigate, chat, nexus) { uri ->
        onExternal()
        openOutside(context, uri, "the browser", report)
    }
}

// A band on the text edge can bleed into the list padding. A nested band keeps its own left edge.
internal fun Modifier.stock(color: Color, start: Dp, end: Dp = 16.dp): Modifier = drawBehind {
    drawRect(color, Offset(-start.toPx(), 0f), Size(size.width + start.toPx() + end.toPx(), size.height))
}

@Composable
internal fun MessageMarkdown(
    message: JSONObject, markdown: MessageDocument, navigate: (Route) -> Unit, onExternal: () -> Unit,
    style: TextStyle, endTime: String?,
) {
    val reader = reader(message, navigate, onExternal, chat = true)
    val clipboard = LocalClipboard.current
    val speaker = if (reader.owner) "you" else "jarvis"
    val attributed = remember(clipboard, speaker) {
        object : Clipboard by clipboard {
            override suspend fun setClipEntry(clipEntry: ClipEntry?) {
                val selected = clipEntry?.clipData?.getItemAt(0)?.text
                clipboard.setClipEntry(if (selected == null) clipEntry else ClipEntry(
                    ClipData.newPlainText(speaker, "$speaker\n$selected"),
                ))
            }
        }
    }
    CompositionLocalProvider(LocalClipboard provides attributed) {
        Column(Modifier.fillMaxWidth(), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            MarkdownBlocks(markdown.root, markdown, reader, style, if (reader.owner) 0.dp else 24.dp, endTime)
        }
    }
}

@Composable
internal fun TodoText(document: MessageDocument, reader: Reader) {
    MarkdownBlocks(document.root, document, reader, type.body, 0.dp, null)
}

@Composable
private fun MarkdownBlocks(
    parent: Node, markdown: MessageDocument, reader: Reader, style: TextStyle, bleed: Dp, endTime: String?,
) {
    parent.children.forEach { node ->
        val close = endTime.takeIf { node.next == null }
        when (node) {
            is org.commonmark.node.Paragraph -> Inline(node, reader, style = style, endTime = close)
            is Heading -> Inline(node, reader, Modifier.semantics { heading() },
                if (node.level <= 3) style.copy(fontFeatureSettings = "smcp, c2sc") else style.copy(fontWeight = FontWeight.SemiBold), close)
            is BlockQuote -> {
                val muted = inks.faded
                Column(Modifier.drawBehind { drawLine(muted, Offset.Zero, Offset(0f, size.height), 1.dp.toPx()) }
                    .padding(start = 12.dp)) {
                    MarkdownBlocks(node, markdown, reader, type.body, 0.dp, close)
                }
            }
            is BulletList, is OrderedList -> node.children.forEachIndexed { i, item ->
                Row {
                    BasicText(if (node is OrderedList) "${(node.markerStartNumber ?: 1) + i}. " else "• ", style = style)
                    Column(Modifier.weight(1f)) { MarkdownBlocks(item, markdown, reader, style, 0.dp, close.takeIf { item.next == null }) }
                }
            }
            is HtmlBlock -> Inline(MdText(node.literal), reader, style = style, endTime = close)
            else -> {
                when (node) {
                    is TableBlock -> {
                        val (number, source) = markdown.tables.getValue(node)
                        val expand = reader.message?.let { number to Route.Table(it.getString("id"), source) }
                        MarkdownTable(node, expand, reader, bleed)
                    }
                    is FencedCodeBlock, is IndentedCodeBlock -> {
                        val literal = if (node is FencedCodeBlock) node.literal else (node as IndentedCodeBlock).literal
                        SelectionContainer {
                            BasicText(literal.removeSuffix("\n"), Modifier.fillMaxWidth().stock(inks.stock, bleed)
                                .horizontalScroll(rememberScrollState()).padding(vertical = 6.dp), style = type.code)
                        }
                    }
                    is ThematicBreak -> Line(Modifier.width(48.dp))
                }
                if (close != null) SilentTime(close)
            }
        }
    }
    if (parent.firstChild == null && endTime != null) SilentTime(endTime)
}

@Composable
internal fun MarkdownTable(table: TableBlock, expand: Pair<Int, Route.Table>?, reader: Reader, bleed: Dp = 0.dp) {
    val rows = table.children.flatMap { it.children }.map { it.children.filterIsInstance<TableCell>().toList() }.toList()
    val measurer = rememberTextMeasurer()
    val density = LocalDensity.current
    val style = type.row.copy(fontFeatureSettings = "lnum, tnum")
    val heading = style.copy(color = inks.faded, fontFeatureSettings = "smcp, c2sc, lnum, tnum")
    val widths = (0 until (rows.maxOfOrNull { it.size } ?: 0)).map { col ->
        val pixels = rows.maxOf { row ->
            val cell = row.getOrNull(col)
            if (cell == null) 0 else measurer.measure(plainText(cell), if (cell.isHeader) heading else style, softWrap = false).size.width
        }
        with(density) { pixels.toDp().coerceAtMost(320.dp) + 20.dp }
    }
    val scroll = rememberScrollState()
    val focus = remember { FocusRequester() }
    val inputMode = LocalInputModeManager.current
    var returning by rememberSaveable { mutableStateOf(false) }
    val restore = remember { returning }
    val wide = expand != null && scroll.maxValue != Int.MAX_VALUE && scroll.maxValue > 0
    val open = if (wide) Modifier.heightIn(min = 48.dp).focusRequester(focus)
        .clickable(onClickLabel = "open the table") {
            returning = true
            reader.navigate(checkNotNull(expand).second)
        }.semantics { contentDescription = "table ${expand?.first}" } else Modifier
    Column(Modifier.fillMaxWidth().stock(inks.stock, bleed).then(open).horizontalScroll(scroll)
        .semantics { collectionInfo = CollectionInfo(rows.size, widths.size) }) {
        rows.forEachIndexed { rowIndex, row ->
            Row {
                row.forEachIndexed { col, cell ->
                    val cellStyle = if (cell.isHeader) heading else style
                    val cellModifier = Modifier.width(widths[col]).padding(horizontal = 8.dp, vertical = 3.dp).semantics {
                        collectionItemInfo = CollectionItemInfo(rowIndex, 1, col, 1)
                        if (cell.isHeader) heading()
                    }
                    Inline(cell, reader, cellModifier, cellStyle)
                }
            }
            if (row.any { it.isHeader }) Line(Modifier.width(widths.fold(0.dp) { total, width -> total + width }))
        }
    }
    LaunchedEffect(wide, restore) {
        if (restore && wide) {
            focus.restoreAfterNavigation(inputMode)
            returning = false
        }
    }
}

internal fun plainText(node: Node): String = when (node) {
    is MdText -> node.literal
    is Code -> node.literal
    is HtmlInline -> node.literal
    is SoftLineBreak, is HardLineBreak -> "\n"
    else -> node.children.joinToString("") { plainText(it) }
}

@Composable
private fun Inline(node: Node, reader: Reader, modifier: Modifier = Modifier, style: TextStyle = type.body, endTime: String? = null) {
    val colors = TextLinkStyles(style = SpanStyle(color = style.color,
        textDecoration = TextDecoration.Underline))
    val requester = remember { FocusRequester() }
    val manager = LocalFocusManager.current
    val inputMode = LocalInputModeManager.current
    var lastLink by rememberSaveable { mutableIntStateOf(-1) }
    val restoreLink = remember { lastLink }
    val body = buildAnnotatedString {
        var next = 0
        fun link(href: String, action: () -> Unit, label: AnnotatedString.Builder.() -> Unit) {
            val index = next++
            withLink(LinkAnnotation.Clickable("$index:$href", colors) {
                lastLink = index
                action()
            }, label)
        }
        fun literal(value: String) {
            var end = 0
            forEachBareLink(value, reader.nexus != null) { start, href ->
                val attachment = href.startsWith("attachment:", ignoreCase = true)
                val action = reader.destination(href) ?: return@forEachBareLink
                append(value.substring(end, start))
                link(href, action) { append(if (attachment) "original file" else href) }
                end = start + href.length
            }
            append(value.substring(end))
        }
        fun inline(n: Node, scan: Boolean) {
            fun contents(scanChildren: Boolean = scan) = n.children.forEach { inline(it, scanChildren) }
            when (n) {
                is MdText -> if (scan) literal(n.literal) else append(n.literal)
                is Code -> withStyle(SpanStyle(fontFamily = FontFamily.Monospace, fontStyle = FontStyle.Normal)) { append(n.literal) }
                is Emphasis -> withStyle(SpanStyle(
                    fontStyle = if (reader.owner && style.fontStyle == FontStyle.Italic) FontStyle.Normal else FontStyle.Italic,
                )) { contents() }
                is StrongEmphasis -> withStyle(SpanStyle(
                    fontWeight = if (reader.chat) FontWeight.SemiBold else FontWeight.Bold,
                )) { contents() }
                is HardLineBreak, is SoftLineBreak -> append("\n")
                is HtmlInline -> append(n.literal)
                is Image -> append(plainText(n))
                is Link -> {
                    val marker = sourceMarker.matchEntire(n.destination)
                    val msg = reader.message
                    if (marker != null && msg?.string("role") == "assistant" && msg.optJSONArray("sources") != null) {
                        val slot = marker.groupValues[1].toIntOrNull()
                        val bound = msg.objects("sources").firstOrNull {
                            it.optInt("slot") == slot && it.string("state") == "available"
                        }
                        if (slot != null && bound != null) {
                            link(n.destination, { reader.navigate(Route.Source(msg.getString("id"), slot)) }) {
                                if (bound.string("kind") == "nexus") {
                                    val spoken = listOfNotNull("open source $slot", bound.string("title"), bound.string("location_label"))
                                    withAnnotation(VerbatimTtsAnnotation(spoken.joinToString(", "))) { contents(false) }
                                } else contents(false)
                            }
                        } else {
                            contents(false)
                            append(" (source unavailable)")
                        }
                    } else {
                        val action = reader.destination(n.destination)
                        if (action == null) contents(false) else link(n.destination, action) { contents(false) }
                    }
                }
                else -> contents()
            }
        }
        inline(node, true)
    }
    val hasLinks = body.getLinkAnnotations(0, body.length).isNotEmpty()
    val content = @Composable {
        if (endTime == null) BasicText(body, modifier.focusRequester(requester).focusGroup(), style = style)
        else {
            // The stamp is separate from the selectable and spoken text. Fit it on the final baseline,
            // or wrap just the stamp when the author's last words fill the measure.
            val measured = remember { arrayOfNulls<TextLayoutResult>(1) }
            Layout({
                BasicText(body, modifier.focusRequester(requester).focusGroup(), style = style,
                    onTextLayout = { measured[0] = it })
                Box(Modifier.clearAndSetSemantics {}) { Time(endTime) }
            }, Modifier.fillMaxWidth()) { children, constraints ->
                val words = children[0].measure(constraints.copy(minWidth = 0))
                val stamp = children[1].measure(constraints.copy(minWidth = 0))
                val text = measured[0]
                val right = text?.getLineRight(text.lineCount - 1) ?: words.width.toFloat()
                val top = if (right + 8.dp.toPx() + stamp.width <= constraints.maxWidth && text != null)
                    (text.lastBaseline - stamp[FirstBaseline]).roundToInt().coerceAtLeast(0)
                else words.height
                layout(constraints.maxWidth, maxOf(words.height, top + stamp.height),
                    alignmentLines = mapOf(FirstBaseline to words[FirstBaseline])) {
                    words.placeRelative(0, 0)
                    stamp.placeRelative(constraints.maxWidth - stamp.width, top)
                }
            }
        }
    }
    if (hasLinks) content() else SelectionContainer(content = content)
    LaunchedEffect(restoreLink) {
        if (restoreLink >= 0 && body.getLinkAnnotations(0, body.length).size > restoreLink) {
            if (!requester.restoreAfterNavigation(inputMode)) return@LaunchedEffect
            repeat(restoreLink) { manager.moveFocus(FocusDirection.Next) }
            lastLink = -1
        }
    }
}

// Android's link targets become keyboard-focusable after the touch mode transition.
private suspend fun FocusRequester.restoreAfterNavigation(input: InputModeManager): Boolean {
    input.requestInputMode(InputMode.Keyboard)
    withFrameNanos { }
    return requestFocus()
}

@Composable
internal fun SilentTime(value: String) {
    Box(Modifier.fillMaxWidth().clearAndSetSemantics {}, contentAlignment = Alignment.CenterEnd) { Time(value) }
}
