package dev.niels.jarvis

import android.animation.ValueAnimator
import android.os.SystemClock.elapsedRealtime
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.State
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
import androidx.compose.ui.graphics.lerp
import androidx.compose.ui.layout.AlignmentLine
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.em
import java.time.Instant
import kotlinx.coroutines.delay
import org.json.JSONObject

internal val RuleAir = 30.dp

@Composable
private fun drying(wet: Boolean): State<Float> {
    var held by remember { mutableStateOf(wet) }
    LaunchedEffect(wet) {
        if (held && !wet) delay(1_000)
        held = wet
    }
    val solid = wet || held
    return animateFloatAsState(
        if (solid) 1f else 0f,
        if (solid || !ValueAnimator.areAnimatorsEnabled()) snap()
        else tween(700, easing = CubicBezierEasing(.22f, .61f, .36f, 1f)),
        label = "drying new ink",
    )
}

@Composable
internal fun NewRule(
    since: Instant?, wet: Boolean, count: Int, pending: ChatHistory.Clear?, clear: () -> Unit, undo: () -> Unit,
) {
    val palette = inks
    val ground by drying(wet)
    val time = since?.let { "since ${clock(it)}" }
    val label = listOfNotNull(if (count == 0) "none new" else "$count new", time).joinToString(" ")
    Column(Modifier.fillMaxWidth().padding(top = RuleAir, bottom = 9.dp)) {
        Spacer(Modifier.fillMaxWidth().height(3.dp).stock(palette.ink, 24.dp))
        Row(Modifier.fillMaxWidth()) {
            Row(Modifier.weight(1f).clearAndSetSemantics { heading(); contentDescription = label }) {
                BasicText("new", Modifier.stock(palette.ink.copy(alpha = ground), 24.dp, 0.dp).padding(end = 6.dp),
                    style = type.caps.copy(color = lerp(palette.faded, palette.paper, ground),
                        fontWeight = FontWeight(600), letterSpacing = .12.em), maxLines = 1)
                if (time != null) BasicText(time, Modifier.padding(start = 8.dp), style = type.murmur,
                    maxLines = 1, softWrap = false, overflow = TextOverflow.Ellipsis)
            }
            if (pending == null) {
                SortButton(Sort.Clear, if (count == 0) "clear the rule" else "clear new replies", clear)
            } else {
                BasicText("${pending.count} cleared", Modifier.align(Alignment.CenterVertically), style = type.caps,
                    maxLines = 1, softWrap = false)
                SortButton(Sort.Undo, "undo the clear", undo, enabled = !pending.sending)
            }
        }
    }
}

@Composable
internal fun MessagePlate(
    route: Route.Message, nav: Nav, api: HomeApi, reload: Pair<Int, Int>, history: ChatHistory, confirmReceipt: suspend () -> Boolean,
    sending: Boolean,
) {
    val read = remember(route) { ReadState<ChatMessage>() }
    val path = "/api/messages/${route.id}"
    val polling = history.attending && !sending
    read.load(route to sending, reload, poll = if (polling) true else null) {
        val epoch = history.authorizationEpoch
        val row = api.read(path)?.let {
            if (it.optString("id") != route.id) throw org.json.JSONException("invalid message response")
            ChatMessage(it)
        }
        if (!confirmReceipt() || epoch != history.authorizationEpoch) throw ChatPageDeferred()
        row
    }
    val row = read.data
    Plate("message", row?.let { "${it.speaker}, ${at(it.stamp.at, spoken = true)}" }, LocalDismissPlate.current, keys = {}) {
        read.status("opening this message", polled = polling)
        if (read.received && row == null) BasicText("this message is no longer available", style = type.murmur)
        if (row != null) {
            val viewport = remember { ChatViewport() }
            val scroll = rememberScrollState()
            viewport.Observe(history, with(LocalDensity.current) { type.body.fontSize.toPx() * 1.5f },
                history.canObserve(row, detached = true), sampling = history.attending, detached = true)
            Column(Modifier.weight(1f, fill = false).onGloballyPositioned { viewport.viewport = it }
                .verticalScroll(scroll).padding(start = 24.dp, end = 16.dp)) {
                ChatCard(row, history, viewport, selected = true, detached = true, navigate = nav::follow)
            }
        }
    }
}

@Composable
internal fun ChatCard(
    row: ChatMessage, history: ChatHistory, viewport: ChatViewport, selected: Boolean = false,
    detached: Boolean = false, navigate: (Route, String?) -> Unit,
    modifier: Modifier = Modifier,
    deliveries: List<DiscussionRef> = row.json.deliveries(),
    editions: List<DiscussionRef.Artifact> = deliveries.filterIsInstance<DiscussionRef.Artifact>(),
) {
    val fresh = history.isNew(row)
    val unwatched = history.unwatched(row.id)
    val since = if (fresh) history.learnedAt(row.id) else 0L
    var aged by remember(row.id, since) { mutableStateOf(fresh && elapsedRealtime() - since >= 1_500) }
    LaunchedEffect(since, unwatched) {
        if (since != 0L && !unwatched && !aged) {
            delay((since + 1_500 - elapsedRealtime()).coerceAtLeast(0))
            aged = true
        }
    }
    val marked = fresh && (unwatched || aged)
    val opacity by drying(marked)
    DisposableEffect(row.id, viewport) { onDispose { viewport.cards.remove(row.id) } }
    val message = row.json
    val source = message.getString("source")
    val trace = source == "native_progress"
    val notice = source in setOf("native_control", "native_failure", "workspace_block") && !row.owner
    val owed = row.id in history.owed
    val palette = inks
    val time = if (detached) at(row.stamp.at) else clock(row.stamp.at)
    val prefix = listOfNotNull("new".takeIf { marked }, row.speaker, if (detached) at(row.stamp.at, spoken = true) else time, "needs a reply".takeIf { owed }).joinToString(", ")
    val style = when {
        row.owner -> type.owner
        trace -> type.row.copy(color = inks.faded)
        notice -> type.row
        else -> type.body
    }
    val direct = { history.record(listOf(row), detached = detached) }
    val follow: (Route, String?) -> Unit = { route, name -> direct(); navigate(route, name) }
    val markdown = remember(message.getString("text")) { MessageDocument(message.getString("text")) }
    val rows = remember(message, deliveries, editions, markdown) { message.apparatus(deliveries, editions, markdown) }
    val proposals = message.objects("proposals")
    val block = row.block
    val things = rows.isNotEmpty() || proposals.isNotEmpty() || block != null
    val closingTime = time.takeUnless { row.owner || trace }
    val axis = if (row.owner) ownerAxis() else 0.dp
    val stock = when {
        selected && !detached -> Modifier.stock(palette.wash, 24.dp)
        notice -> Modifier.stock(palette.stock, 24.dp)
        else -> Modifier
    }
    val card = modifier.fillMaxWidth()
        .onGloballyPositioned { viewport.cards[row.id] = row to it }
        .semantics(mergeDescendants = selected) {
            contentDescription = prefix
            if (selected) this.selected = true
        }.then(stock).drawWithContent {
            drawContent()
            if (opacity > 0f) drawRect(palette.ink, Offset(-21.dp.toPx(), 0f), Size(3.dp.toPx(), size.height), alpha = opacity)
        }

    Box(card) {
        if (owed) MarkGlyph(Mark.Owed, type.body, Modifier.offset(x = (-15).dp))
        Row(Modifier.fillMaxWidth().padding(vertical = if (notice) 6.dp else 0.dp)) {
            if (row.owner) Box(Modifier.width(axis).alignByBaseline().clearAndSetSemantics {}) {
                if (time.contains(' ')) BasicText(time, style = type.caps) else Time(time)
            }
            Column(Modifier.weight(1f).alignByBaseline()) {
                if (row.systemAuthor) BasicText("system", style = type.murmur)
                if (markdown.root.firstChild != null || !things) {
                    MessageMarkdown(message, markdown, { follow(it, null) }, direct, style, closingTime.takeUnless { things })
                }
                if (things) {
                    val last = markdown.root.lastChild
                    val seam = when {
                        last == null -> 0.dp
                        notice -> 3.dp
                        last is org.commonmark.node.FencedCodeBlock || last is org.commonmark.node.IndentedCodeBlock ||
                            last is org.commonmark.ext.gfm.tables.TableBlock -> 2.dp
                        row.owner -> 6.dp
                        else -> 12.dp
                    }
                    Column(Modifier.fillMaxWidth().padding(top = seam)
                        .then(if (notice) Modifier else Modifier.stock(inks.stock, if (row.owner) 0.dp else 24.dp))
                        .padding(vertical = if (notice) 0.dp else 6.dp)) {
                        Apparatus(rows, follow)
                        if (block != null) {
                            BasicText(block.heading, style = type.row)
                            BasicText(block.history, style = type.row.copy(color = inks.faded))
                        }
                        for (proposal in proposals) {
                            val status = proposal.string("status_label") ?: proposal.getString("status").replace('_', ' ')
                            LeaderRow(title = { BasicText(proposal.getString("title"), style = type.row) },
                                end = { BasicText(status, style = type.caps) })
                            BasicText(proposal.getString("detail"), style = type.row.copy(color = inks.faded))
                            Apparatus(buildList {
                                proposal.string("draft_revision_id")?.let {
                                    add(ApparatusEntry("revision", "draft revision", Route.Mail(row.id, it, historical = true)))
                                }
                                proposal.string("owner_message_id")?.let {
                                    add(ApparatusEntry("you", if (proposal.string("decision") == "approve") "approved" else "denied", Route.Message(it)))
                                }
                            }, follow)
                        }
                    }
                    if (closingTime != null) SilentTime(closingTime)
                }
                row.systemStatus?.let { BasicText(it, style = type.murmur) }
            }
        }
    }
}

internal fun JSONObject.deliveries(): List<DiscussionRef> {
    val links = objects("artifact_links").mapNotNull(DiscussionRef::parse)
    val presented = DiscussionRef.parse(optJSONObject("present")?.optJSONObject("ref"))
    return (links + listOfNotNull(presented)).distinct()
}

private data class ApparatusEntry(val kind: String, val text: String, val route: Route? = null, val note: String? = null)

private fun JSONObject.apparatus(deliveries: List<DiscussionRef>, editions: List<DiscussionRef.Artifact>, markdown: MessageDocument): List<ApparatusEntry> = buildList {
    val id = getString("id")
    val reference = DiscussionRef.parse(optJSONObject("ref"))
    if (reference != null) add(ApparatusEntry("about", reference.label, reference.route()))
    val files = objects("files")
    for (file in files) {
        val note = originStatus(file)
        add(ApparatusEntry("file", file.string("name") ?: "unnamed file", Route.File(file.getString("id"), null), note))
    }
    val drafts = objects("drafts")
    fun subject(row: JSONObject) = row.string("subject").orEmpty().ifBlank { "(no subject)" }
    val repeated = drafts.filter { it.optBoolean("editable") }.groupingBy(::subject).eachCount()
    val ordinals = mutableMapOf<String, Int>()
    for (draft in drafts.sortedBy { !it.optBoolean("editable") }) {
        val editable = draft.optBoolean("editable")
        val requested = editable && draft.optBoolean("send_requested")
        val subject = subject(draft)
        val ordinal = if (editable && repeated.getValue(subject) > 1) {
            ((ordinals[subject] ?: 0) + 1).also { ordinals[subject] = it }
        } else null
        add(ApparatusEntry(
            if (requested) "email" else if (editable) "draft" else "revision",
            if (requested) "review email" else ordinal?.let { "$subject · $it" } ?: subject,
            Route.Mail(id, draft.getString("create_action_id"), historical = !editable)))
    }
    val revision = string("draft_revision_id")
    val badRevision = string("draft_revision_error") == "integrity"
    if (revision != null && drafts.none { it.opt("editable") != true && it.string("create_action_id") == revision }) {
        add(ApparatusEntry("revision", "draft revision", Route.Mail(id, revision, historical = true),
            "failed integrity checks".takeIf { badRevision }))
    } else if (badRevision) add(ApparatusEntry("revision", "draft revision", note = "failed integrity checks"))
    for (ref in deliveries) {
        if (ref == reference || (ref is DiscussionRef.File && ref.page == null && files.any { it.string("id") == ref.id })) continue
        add(when (ref) {
            is DiscussionRef.Artifact -> ApparatusEntry("work", ref.labelAmong(editions), ref.route())
            is DiscussionRef.File -> ApparatusEntry("file", "original file", ref.route(), ref.page?.let { "page $it" })
            is DiscussionRef.DriveFile -> ApparatusEntry("file", "drive file", ref.route(), ref.page?.let { "page $it" })
            is DiscussionRef.Todo -> ApparatusEntry("todo", ref.label, ref.route())
            is DiscussionRef.Proposal -> continue
        })
    }
    val sources = objects("sources")
    for (source in sources) {
        val slot = source.optInt("slot")
        if (source.string("kind") != "nexus" || source.string("state") != "available" || slot in markdown.markers) continue
        val label = listOfNotNull(source.string("title"), source.string("location_label")).joinToString(" · ")
        add(ApparatusEntry("source $slot", label, Route.Source(id, slot)))
    }
    val present = optJSONObject("present")?.optJSONObject("ref")
    if (present?.string("kind") == "source") {
        val slot = present.optInt("slot")
        val meta = sources.find { it.optInt("slot") == slot }
        if (slot !in markdown.markers && meta != null && meta.string("kind") != "nexus") {
            if (meta.string("state") == "available") add(ApparatusEntry("source",
                if (meta.string("kind") == "event") "cited event" else "cited email", Route.Source(id, slot)))
            else add(ApparatusEntry("source", "unavailable"))
        }
    }
}

// Name and ending share their first baseline when both fit. Otherwise the ending wraps as a unit.
@Composable
private fun LeaderRow(title: @Composable () -> Unit, end: @Composable () -> Unit) {
    val dots = inks.faded
    Layout({
        Box { title() }
        Box { end() }
        Spacer(Modifier.drawBehind {
            var x = .5.dp.toPx()
            while (x < size.width) {
                drawCircle(dots, .5.dp.toPx(), Offset(x, size.height / 2))
                x += 4.dp.toPx()
            }
        })
    }, Modifier.fillMaxWidth()) { children, constraints ->
        val loose = constraints.copy(minWidth = 0, minHeight = 0)
        val name = children[0].measure(loose)
        val tail = children[1].measure(loose)
        val gap = 4.dp.roundToPx()
        val wrap = name.width + 2 * gap + 12.dp.roundToPx() + tail.width > constraints.maxWidth
        val left = if (wrap) 0 else name.width + gap
        val right = constraints.maxWidth - tail.width
        val rule = children[2].measure(Constraints.fixed((right - left - gap).coerceAtLeast(0), 1.dp.roundToPx()))
        val nameBase = name[FirstBaseline].takeUnless { it == AlignmentLine.Unspecified } ?: (name.height / 2)
        val tailBase = tail[FirstBaseline].takeUnless { it == AlignmentLine.Unspecified } ?: (tail.height / 2)
        val baseline = maxOf(nameBase, tailBase)
        val titleY = if (wrap) 0 else baseline - nameBase
        val tailY = if (wrap) name.height else baseline - tailBase
        layout(constraints.maxWidth, maxOf(titleY + name.height, tailY + tail.height),
            mapOf(FirstBaseline to titleY + nameBase)) {
            name.placeRelative(0, titleY)
            tail.placeRelative(right, tailY)
            rule.placeRelative(left, tailY + tailBase - 1.dp.roundToPx())
        }
    }
}

@Composable
private fun Apparatus(rows: List<ApparatusEntry>, navigate: (Route, String?) -> Unit) {
    val context = LocalContext.current
    for (entry in rows) {
        val route = entry.route
        val outside = route is Route.Mail
        val title = if (route is Route.Todo) LocalTodoReads.current.title(route.id) ?: "a todo" else entry.text
        val name = listOfNotNull(entry.kind, title, entry.note, "opens in the browser".takeIf { outside }).joinToString(", ")
        val contents = @Composable { pressed: Boolean ->
            LeaderRow(title = {
                val style = if (entry.kind == "you") type.owner else type.row
                BasicText(title, style = if (pressed) style.copy(textDecoration = TextDecoration.Underline) else style)
            }, end = {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    val kind = listOfNotNull(entry.kind, entry.note).joinToString(" · ")
                    BasicText(kind, Modifier.weight(1f, fill = false), style = if (entry.kind == "you") type.owner else type.caps)
                    if (outside) SortGlyph(Sort.Exit, inks.ink, size = SortSize.InRow)
                }
            })
        }
        if (route == null) contents(false)
        else Pressable(name, { navigate(route, title) }, Modifier.fillMaxWidth(),
            copyLink = if (route is Route.Todo || route is Route.Artifact || route is Route.File || route is Route.DriveFile)
                ({ copyLink(context, route) }) else null,
        ) { pressed -> contents(pressed) }
    }
}
