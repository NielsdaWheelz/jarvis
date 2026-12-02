package dev.niels.jarvis

import android.animation.ValueAnimator
import android.os.SystemClock.elapsedRealtime
import androidx.compose.animation.AnimatedContent
import androidx.compose.animation.SizeTransform
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.snap
import androidx.compose.animation.core.tween
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.animation.togetherWith
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.interaction.DragInteraction
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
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
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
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
