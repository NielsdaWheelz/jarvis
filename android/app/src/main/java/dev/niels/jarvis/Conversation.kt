package dev.niels.jarvis

import android.animation.ValueAnimator
import android.os.SystemClock.elapsedRealtime
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.interaction.DragInteraction
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.AlignmentLine
import androidx.compose.ui.layout.FirstBaseline
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import java.io.IOException
import java.time.LocalDate
import java.time.ZoneId
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject

private sealed interface ConversationEnd {
    data class Waiting(val tail: PresenceTail) : ConversationEnd
    data class Reply(val id: String) : ConversationEnd
}

@Composable
internal fun Conversation(
    nav: Nav, history: ChatHistory, presence: Presence, readPage: suspend (String?) -> ChatPage,
    talk: Talk, uncovered: Boolean, sampling: Boolean,
) {
    val list = rememberLazyListState()
    val viewport = remember { ChatViewport() }
    val scope = rememberCoroutineScope()
    val messages = history.rows
    val byId = remember(messages) { messages.associateBy { it.id } }
    val deliveries = remember(messages) { messages.associate { it.id to it.json.deliveries() } }
    val editions = remember(deliveries) { deliveries.values.flatten().filterIsInstance<DiscussionRef.Artifact>() }
    val boundary = history.boundary
    val tail = presence.tail
    // A backdated reply keeps its chronological row while the provisional tail fades.
    val final = messages.lastOrNull()?.takeIf { tail == null && it.id == presence.handoff }
    val end = tail?.let(ConversationEnd::Waiting) ?: final?.let { ConversationEnd.Reply(it.id) }
    val transition = rememberPresenceTransition(end, "reply handoff")
    val showTail = final == null && (tail != null || transition.currentState is ConversationEnd.Waiting)
    val reduced = !ValueAnimator.areAnimatorsEnabled()
    val loaded = history.latest.received || messages.isNotEmpty()
    val through = messages.lastOrNull { it.tracked }?.stamp
    val zone = ZoneId.systemDefault()
    val heads = mutableMapOf<String, LocalDate>()
    val keys = buildList {
        if (history.before != null) add("earlier")
        var previousDay: LocalDate? = null
        for (message in messages) {
            if (message.id == boundary) add("boundary")
            val day = message.stamp.at.atZone(zone).toLocalDate()
            if (day != previousDay) {
                val head = "day-$day"
                heads[head] = day
                add(head)
                previousDay = day
            }
            add(message.id)
        }
        if (showTail) add("tail")
    }
    val indexes = remember(keys) { keys.withIndex().associate { (i, key) -> key to i } }
    var anchor by rememberSaveable { mutableStateOf<String?>(null) }
    var offset by rememberSaveable { mutableIntStateOf(0) }
    var pinned by rememberSaveable { mutableStateOf(true) }
    var atEdge by rememberSaveable { mutableStateOf(true) }
    var appliedVisit by rememberSaveable { mutableIntStateOf(-1) }
    var previousHead by rememberSaveable { mutableStateOf<String?>(null) }
    var held by rememberSaveable { mutableStateOf<String?>(null) }
    var restored by remember(history.authorizationEpoch) { mutableStateOf(false) }
    var restoreSearchFailed by remember(history.authorizationEpoch) { mutableStateOf(false) }
    var moving by remember { mutableStateOf(false) }
    var appliedNext by remember { mutableIntStateOf(talk.nextNew) }
    var appliedCrossing by remember { mutableIntStateOf(history.crossing) }
    var height by remember { mutableIntStateOf(0) }
    var placedHeight by remember { mutableIntStateOf(0) }
    var announcement by remember { mutableStateOf("") }
    var announcedAt by remember { mutableStateOf<Long?>(null) }
    val line = with(LocalDensity.current) { type.body.fontSize.toPx() * 1.5f }
    val inset = (line * 4.5f).toInt()
    val entryCrossing = remember { history.crossing }
    val crossing = remember(history.crossing) {
        if (!reduced && history.crossing != entryCrossing && sampling) Animatable(1f) else null
    }
    LaunchedEffect(crossing) { crossing?.animateTo(0f, tween(240)) }

    val fetchingAnchor = !restored && talk.goTo == null && !restoreSearchFailed &&
        anchor?.let { it !in indexes } == true && history.before != null
    LaunchedEffect(keys, history.placedVisit, history.crossing, talk.sent, talk.nextNew, talk.goTo, height,
        fetchingAnchor, loaded, uncovered, tail?.words, history.authorizationEpoch) {
        if (!loaded) {
            restored = false
            return@LaunchedEffect
        }
        val destination = talk.goTo
        if (uncovered && destination != null && destination !in byId && destination != talk.bracketed) {
            talk.goTo = null
            nav.follow(Route.Message(destination))
            return@LaunchedEffect
        }
        if (keys.isEmpty()) return@LaunchedEffect
        if (fetchingAnchor) {
            val cursor = history.before
            history.earlier(readPage)
            restoreSearchFailed = history.before == cursor
            return@LaunchedEffect
        }
        val oldHead = previousHead?.let { id -> messages.indexOfFirst { it.id == id } } ?: -1
        val arrivals = messages.drop(oldHead + 1).filter { it.tracked }
        val oldAnchor = indexes[anchor]
        if (pinned && oldHead >= 0 && held == null) held = arrivals.firstOrNull(history::arrivedAway)?.id
        moving = true
        try {
            when {
                destination != null && destination in indexes -> {
                    list.scrollToItem(indexes.getValue(destination), -inset)
                    pinned = false
                    atEdge = false
                    talk.goTo = null
                }
                talk.sent > 0 || pinned && history.crossing != appliedCrossing -> {
                    pinned = true
                    atEdge = true
                    held = null
                    list.scrollToItem(keys.size)
                }
                talk.nextNew != appliedNext -> {
                    val visible = list.layoutInfo.visibleItemsInfo
                    val last = visible.lastOrNull()?.index ?: -1
                    val next = messages.firstOrNull { indexes.getValue(it.id) > last && history.isNew(it) }
                        ?: messages.lastOrNull { indexes.getValue(it.id) < list.firstVisibleItemIndex && history.isNew(it) }
                    when {
                        next != null -> talk.goTo = next.id
                        history.newAbove > 0 -> {
                            while (history.before != null && talk.goTo == null) {
                                val cursor = history.before
                                talk.goTo = history.earlier(readPage)
                                if (history.before == cursor) break
                            }
                        }
                        history.newTotal > 0 -> talk.goTo = messages.firstOrNull(history::isNew)?.id
                        else -> {
                            pinned = true
                            atEdge = true
                            held = null
                            list.scrollToItem(keys.size)
                        }
                    }
                    appliedNext = talk.nextNew
                }
                !restored && oldAnchor != null -> list.scrollToItem(oldAnchor, offset)
                !restored || (pinned && appliedVisit != history.placedVisit) -> {
                    val oldest = messages.firstOrNull()?.id
                    val target = when {
                        history.newAbove > 0 -> if (boundary != null && boundary == oldest) "boundary" else oldest
                        boundary != null -> "boundary"
                        else -> messages.firstOrNull(history::isNew)?.id
                    }
                    val index = indexes[target]
                    if (index == null) list.scrollToItem(keys.size) else list.scrollToItem(index, -inset)
                    // An opening boundary can be close enough to the end that its inset clamps at the bottom.
                    atEdge = !list.canScrollForward
                    held = null
                }
                pinned && history.attending && oldHead >= 0 && arrivals.isNotEmpty() -> {
                    val layout = list.layoutInfo
                    val first = layout.visibleItemsInfo.firstNotNullOfOrNull { item ->
                        byId[item.key]?.takeIf(history::isNew)
                    } ?: byId[held]?.takeIf(history::isNew) ?: arrivals.firstOrNull(history::isNew)
                    val index = indexes[first?.id]
                    val visible = layout.visibleItemsInfo.find { it.index == index }
                    if (visible != null) {
                        list.scrollBy((visible.offset - layout.viewportStartOffset - inset).coerceAtLeast(0).toFloat())
                    } else if (index != null && first?.id != held && index > (layout.visibleItemsInfo.lastOrNull()?.index ?: -1)) {
                        list.scrollToItem(index, -inset)
                    }
                    atEdge = !list.canScrollForward
                }
                pinned && atEdge && (height != placedHeight ||
                    history.attending && showTail && held == null && messages.none(history::isNew)) -> list.scrollToItem(keys.size)
            }
            if (oldHead >= 0 && arrivals.isNotEmpty()) {
                val now = elapsedRealtime()
                if (announcedAt?.let { now - it >= 10_000 } != false) {
                    val owe = arrivals.count { it.id in history.owed }
                    val suffix = when (owe) {
                        0 -> ""
                        1 -> ", one needs a reply"
                        else -> ", $owe need a reply"
                    }
                    announcement = "${arrivals.size} new from jarvis$suffix"
                    announcedAt = now
                }
            }
            restored = true
            previousHead = messages.lastOrNull()?.id
            appliedVisit = history.placedVisit
            talk.sent = 0
            appliedCrossing = history.crossing
            placedHeight = height
        } finally {
            moving = false
        }
    }

    LaunchedEffect(list) {
        list.interactionSource.interactions.collect {
            if (it is DragInteraction.Start) {
                pinned = false
                atEdge = false
                held = null
                talk.entered = null
                talk.goTo = null
            }
        }
    }
    LaunchedEffect(list, history.authorizationEpoch) {
        var userScroll = false
        snapshotFlow {
            val item = list.layoutInfo.visibleItemsInfo.firstOrNull {
                it.index >= list.firstVisibleItemIndex && (it.key as? String)?.let(::canonicalUuid) == true
            }
            Triple(item?.key as? String, item?.let { -it.offset } ?: 0, list.isScrollInProgress && !moving)
        }.collect { (id, pixels, scrolling) ->
            if (restored && id != null) {
                anchor = id
                offset = pixels
                if (scrolling) {
                    userScroll = true
                    pinned = false
                    held = null
                } else if (userScroll) {
                    userScroll = false
                    pinned = !list.canScrollForward
                    atEdge = pinned
                }
            }
        }
    }
    val crossingAtRest by remember(crossing) { derivedStateOf { crossing == null || crossing.value == 0f } }
    val entering = final?.id?.takeIf { transition.currentState is ConversationEnd.Waiting }
    val canSample = sampling && crossingAtRest && loaded && restored
    DisposableEffect(talk, canSample, entering) {
        talk.recordShownOnSend = {
            if (canSample) viewport.recordWhole(history, excludedId = entering, onlyId = talk.entered)
        }
        onDispose { talk.recordShownOnSend = {} }
    }
    viewport.Observe(history, line, history.newTotal > history.newAbove,
        canSample, excludedId = entering, onlyId = talk.entered)

    val top: (String) -> Int = { id ->
        val index = indexes.getValue(id)
        val adjacent = keys.getOrNull(index - 1)
        val previous = if (adjacent == "boundary") keys.getOrNull(index - 2) else adjacent
        val prior = byId[previous]
        when {
            adjacent in heads -> 6
            prior == null -> 0
            prior.owner -> 12
            prior.json.string("source") == "native_progress" ->
                if (byId[id]?.json?.string("source") == "native_progress") 0 else if (byId[id]?.owner == true) 42 else 12
            else -> 42
        }
    }
    val density = LocalDensity.current
    // Observe only the keys that actually intersect the viewport. A visible inter-entry gap does
    // not put the message below that gap on screen. Read the layout after measurement.
    LaunchedEffect(list, talk, keys) {
        snapshotFlow {
            val layout = list.layoutInfo
            layout.visibleItemsInfo.mapNotNullTo(mutableSetOf()) { item ->
                val id = item.key as? String ?: return@mapNotNullTo null
                if (id !in byId) return@mapNotNullTo null
                val rowTop = item.offset + with(density) { top(id).dp.roundToPx() }
                id.takeIf { rowTop < layout.viewportEndOffset && item.offset + item.size > layout.viewportStartOffset }
            }
        }.collect { talk.onScreen = it }
    }
    DisposableEffect(talk) { onDispose { talk.onScreen = emptySet() } }
    val showMessage: @Composable (ChatMessage) -> Unit = { message ->
        ChatCard(message, history, viewport, selected = message.id == talk.bracketed,
            hiddenTop = {
                val layout = list.layoutInfo
                val item = layout.visibleItemsInfo.firstOrNull { it.key == message.id }
                if (item == null) 0f else (layout.viewportStartOffset - item.offset) - with(density) { top(message.id).dp.toPx() }
            },
            navigate = nav::follow, deliveries = deliveries.getValue(message.id), editions = editions,
        )
    }
    val showEnd: @Composable () -> Unit = {
        transition.AnimatedContent(
            transitionSpec = {
                (fadeIn(tween(if (reduced) 0 else 280)) togetherWith
                    fadeOut(tween(if (reduced) 0 else if (targetState == null) 200 else 160)))
                    .using(SizeTransform(clip = false) { _, _ -> snap() })
            },
            contentKey = { if (it is ConversationEnd.Reply) it.id else it?.javaClass },
        ) { content ->
            when (content) {
                is ConversationEnd.Waiting -> ProvisionalReply(content.tail, presence.beat)
                is ConversationEnd.Reply -> if (final != null && content.id == final.id) showMessage(final)
                null -> Unit
            }
        }
    }

    Column(Modifier.fillMaxSize()) {
        if (uncovered && history.agyQueued) BasicText("queued for agy", Modifier.padding(horizontal = 24.dp), style = type.murmur)
        if (uncovered) history.permission?.let { request ->
            var problem by remember(request) { mutableStateOf<String?>(null) }
            Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState()).padding(horizontal = 24.dp, vertical = 8.dp)) {
                BasicText(listOfNotNull(request.action, request.target).joinToString(" "), style = type.murmur)
                for ((option, label) in request.options) WordButton(label, {
                    scope.launch {
                        problem = null
                        try {
                            history.choosePermission(request, option)
                        } catch (_: IOException) {
                            problem = "could not send your choice"
                        }
                    }
                }, enabled = history.answering != request)
                problem?.let { BasicText(it, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, type.murmur) }
            }
        }
        if (uncovered && (history.workspaceApprovals.isNotEmpty() || history.workspaceApprovalStatus != null)) {
            Column(Modifier.fillMaxWidth().heightIn(max = 280.dp).verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp)) {
                history.workspaceApprovalStatus?.let {
                    BasicText(it, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, type.murmur)
                }
                for (request in history.workspaceApprovals) key(request.id) {
                    WorkspaceApprovalForm(request, !history.isAnsweringWorkspace(request.id)) { choice ->
                        scope.launch { history.chooseWorkspaceApproval(request, choice, readPage) }
                    }
                }
            }
        }
        if (!loaded) history.latest.status("opening the conversation", polled = true)
        if (history.latest.data?.covered != null && history.visibleRead.error != null)
            history.visibleRead.status("checking earlier messages", polled = true)
        if (loaded) LazyColumn(
            state = list,
            modifier = Modifier.weight(1f).onGloballyPositioned { viewport.viewport = it }
                .onSizeChanged { height = it.height },
            contentPadding = PaddingValues(start = 24.dp, end = 16.dp, bottom = 12.dp),
        ) {
            items(keys, key = { it }) { id ->
                when (id) {
                    "earlier" -> {
                        val cursor = history.before
                        val inView by remember(list) { derivedStateOf { list.firstVisibleItemIndex == 0 } }
                        LaunchedEffect(cursor, restored, inView, talk.entered) {
                            if (inView && restored && talk.entered == null && cursor != null && history.earlierRead.error == null)
                                history.earlier(readPage)
                        }
                        val earlier = history.earlierRead
                        BasicText(earlier.error ?: "opening earlier messages", style = type.murmur)
                        if (earlier.retryable) SortButton(Sort.Again, "try again", { scope.launch { history.earlier(readPage) } })
                    }
                    "boundary" -> {
                        val preceding = messages.getOrNull(messages.indexOfFirst { it.id == boundary } - 1)
                        val label = preceding?.let { "new since ${at(it.stamp.at)}" } ?: "new messages"
                        val count = history.newTotal
                        val pending = history.pendingClear?.takeUnless { it.sending }
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Line(Modifier.weight(1f))
                            BasicText(pending?.let { "${it.count} cleared" } ?: label,
                                Modifier.padding(start = 8.dp).semantics { heading() }, style = type.murmur)
                            if (pending != null) SortButton(Sort.Undo, "undo the clear", history::undo)
                            else if (through != null && count > 0) SortButton(Sort.Clear,
                                if (count == 1) "clear 1 new reply" else "clear $count new replies", { history.clear(through) })
                        }
                    }
                    "tail", final?.id -> Box(Modifier.padding(top = top(id).dp)) { showEnd() }
                    else -> {
                        val day = heads[id]
                        if (day != null) {
                            BasicText(dayHead(day), Modifier.padding(top = if (indexes.getValue(id) == 0) 0.dp else 48.dp)
                                .semantics { heading() }, style = type.head)
                        } else byId[id]?.let { message ->
                            val movingRow = if (crossing != null && message.id == history.crossingId) {
                                Modifier.offset { IntOffset(0, (28.dp.toPx() * crossing.value).roundToInt()) }
                            } else Modifier
                            Box(Modifier.padding(top = top(id).dp).then(movingRow)) { showMessage(message) }
                        }
                    }
                }
            }
            // A single placement here reaches the end even when the final message exceeds the viewport.
            item(key = "edge") {
                if (messages.isEmpty() && !showTail) BasicText("no messages here", style = type.murmur)
                if (history.latest.error != null) history.latest.status("opening the conversation", polled = true)
            }
        }
        if (announcement.isNotEmpty()) {
            Box(Modifier.semantics {
                liveRegion = LiveRegionMode.Polite
                contentDescription = announcement
            })
        }
    }
}

@Composable
private fun WorkspaceApprovalForm(request: WorkspaceApproval, enabled: Boolean, choose: (String?) -> Unit) {
    Column(Modifier.fillMaxWidth().padding(vertical = 8.dp)) {
        BasicText(request.prompt, style = type.body)
        BasicText("google · ${request.product} · ${request.account} · ${request.operation}", style = type.murmur)
        for ((value, label) in request.choices) WordButton(label, { choose(value) }, enabled = enabled)
        WordButton("cancel", { choose(null) }, enabled = enabled)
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
                ChatCard(row, history, viewport, selected = true, detached = true,
                    hiddenTop = { scroll.value.toFloat() }, navigate = nav::follow)
            }
        }
    }
}

@Composable
private fun ChatCard(
    row: ChatMessage, history: ChatHistory, viewport: ChatViewport, selected: Boolean = false,
    detached: Boolean = false, hiddenTop: () -> Float, navigate: (Route, String?) -> Unit,
    deliveries: List<DiscussionRef> = row.json.deliveries(),
    editions: List<DiscussionRef.Artifact> = deliveries.filterIsInstance<DiscussionRef.Artifact>(),
) {
    val fresh = history.isNew(row)
    LaunchedEffect(row.id, history.visit, fresh) {
        if (fresh) {
            delay((history.learnedAt(row.id) + 1_500 - elapsedRealtime()).coerceAtLeast(0))
            if (history.isNew(row)) history.marked[row.id] = Unit
        }
    }
    DisposableEffect(row.id, viewport) { onDispose { viewport.cards.remove(row.id) } }
    val message = row.json
    val source = message.getString("source")
    val trace = source == "native_progress"
    val notice = source in setOf("native_control", "native_failure", "workspace_block") && !row.owner
    val owed = row.id in history.owed
    val carried = row.id in history.marked
    val ink = inks.ink
    val time = if (detached) at(row.stamp.at) else clock(row.stamp.at)
    val prefix = listOfNotNull("new".takeIf { fresh && carried }, row.speaker, if (detached) at(row.stamp.at, spoken = true) else time, "needs a reply".takeIf { owed }).joinToString(", ")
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
    var cardHeight by remember { mutableIntStateOf(0) }
    val card = Modifier.fillMaxWidth().onSizeChanged { cardHeight = it.height }
        .onGloballyPositioned { viewport.cards[row.id] = row to it }
        .semantics(mergeDescendants = selected) {
            contentDescription = prefix
            if (selected) this.selected = true
        }.then(if (notice) Modifier.stock(inks.stock, 24.dp) else Modifier)
        .drawBehind {
            if (selected) drawLine(ink, Offset(-23.dp.toPx(), 0f), Offset(-23.dp.toPx(), size.height), 2.dp.toPx())
        }

    Box(card) {
        if (carried && !row.owner) {
            val wet by animateFloatAsState(if (fresh) 1f else 0f,
                if (fresh || !ValueAnimator.areAnimatorsEnabled()) snap() else tween(700), label = "drying lozenge")
            MarkGlyph(Mark.New(wet), style, Modifier.offset(x = if (owed) (-24).dp else (-18).dp).graphicsLayer {
                translationY = (hiddenTop() + 8.dp.toPx()).coerceIn(0f, (cardHeight - size.height).coerceAtLeast(0f))
            })
        }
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

private fun JSONObject.deliveries(): List<DiscussionRef> {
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

@Composable
internal fun ProvisionalReply(tail: PresenceTail, beat: Long) {
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var now by remember { mutableLongStateOf(elapsedRealtime()) }
    LaunchedEffect(lifecycle, tail.started, tail.frozen) {
        if (tail.started != null && tail.frozen == null) lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                now = elapsedRealtime()
                delay(1000)
            }
        }
    }
    val seconds = tail.started?.let { ((tail.frozen ?: now) - it) / 1000 }
    val digits = seconds?.takeIf { it >= 20 }?.let(::elapsed)
    Column {
        Row(Modifier.fillMaxWidth().semantics(mergeDescendants = true) {
            contentDescription = listOfNotNull("jarvis", tail.words, digits).joinToString(", ")
        }, verticalAlignment = Alignment.CenterVertically) {
            if (tail.mark != PresenceMark.NONE) PresencePoint(tail.mark, beat)
            BasicText(tail.words, Modifier.weight(1f), style = type.murmur)
            if (digits != null) Time(digits)
        }
        tail.lastHeard?.let { BasicText(it, style = type.murmur) }
    }
}
