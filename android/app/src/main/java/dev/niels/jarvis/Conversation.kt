package dev.niels.jarvis

import android.os.SystemClock.elapsedRealtime
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.focusTarget
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.hideFromAccessibility
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import java.io.IOException
import java.time.LocalDate
import java.time.ZoneId
import kotlin.math.roundToInt
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch

@Composable
internal fun Conversation(
    nav: Nav, history: ChatHistory, presence: Presence, readPage: suspend (String?) -> ChatPage,
    talk: Talk, uncovered: Boolean, sampling: Boolean,
) {
    val list = rememberLazyListState()
    val viewport = remember { ChatViewport() }
    val placement = rememberSaveable(history.authorizationEpoch, saver = Placement.saver(list, history)) {
        Placement(list, history)
    }
    val scope = rememberCoroutineScope()
    val messages = history.rows
    val byId = remember(messages) { messages.associateBy { it.id } }
    val deliveries = remember(messages) { messages.associate { it.id to it.json.deliveries() } }
    val editions = remember(deliveries) { deliveries.values.flatten().filterIsInstance<DiscussionRef.Artifact>() }
    val boundary = history.boundary
    val tail = presence.tail
    val density = LocalDensity.current
    val line = with(density) { type.body.fontSize.toPx() * 1.5f }
    val zone = ZoneId.systemDefault()
    val heads = mutableMapOf<String, LocalDate>()
    val keys = buildList {
        if (history.before != null) add("earlier")
        var previousDay: LocalDate? = null
        for (message in messages) {
            if (message.id == boundary) add("rule")
            val day = message.stamp.at.atZone(zone).toLocalDate()
            if (day != previousDay) {
                val head = "day-$day"
                heads[head] = day
                add(head)
                previousDay = day
            }
            add(message.id)
        }
        add("edge")
    }
    val writing = remember(keys, byId, density, line) {
        val indexes = keys.withIndex().associate { (i, key) -> key to i }
        with(density) {
            Writing(keys, indexes, byId, topPx = { id ->
                val index = indexes.getValue(id)
                val adjacent = keys.getOrNull(index - 1)
                val previous = if (adjacent == "rule") keys.getOrNull(index - 2) else adjacent
                val prior = byId[previous]
                val gap = when {
                    id == "edge" -> 0
                    id == "rule" -> 30
                    id in heads -> if (index == 0) 0 else 48
                    adjacent in heads -> 6
                    prior == null -> 0
                    prior.owner -> 12
                    prior.json.string("source") == "native_progress" ->
                        if (byId[id]?.json?.string("source") == "native_progress") 0 else if (byId[id]?.owner == true) 42 else 12
                    else -> 42
                }
                gap.dp.roundToPx()
            }, air = 12.dp.roundToPx(), inset = (line * 4.5f).roundToInt(), tolerance = 48.dp.roundToPx(), density = density.density)
        }
    }
    var visible by remember(placement) { mutableStateOf(false) }
    var appliedNext by remember { mutableIntStateOf(talk.nextNew) }
    var earlierRest by remember(placement) { mutableIntStateOf(0) }
    val loaded = history.hasRead || messages.isNotEmpty()
    val pendingLeaf = history.crossingId.takeIf { talk.armed == history.crossing - 1 }
    val current by rememberUpdatedState(writing)
    val currentUncovered by rememberUpdatedState(uncovered)
    SideEffect { placement.retainPrepend(writing) }

    LaunchedEffect(placement, loaded, uncovered) {
        if (!loaded || !uncovered || placement.ready) return@LaunchedEffect
        val saved = placement.savedRow?.takeUnless { placement.cold && placement.following && history.newTotal > 0 }
        while (saved != null && saved !in current.byId && history.before != null &&
            talk.armed == null && talk.goTo == null) {
            val cursor = history.before
            history.earlier(readPage)
            if (history.before == cursor) break
            withFrameNanos {}
        }
        snapshotFlow { list.layoutInfo }.first { it.totalItemsCount == current.keys.size }
        val receipt = history.crossingId.takeIf { talk.armed == history.crossing - 1 }
        if (receipt != null) talk.armed = null
        placement.enter(current, receipt, placement.cold)
        val link = talk.goTo
        if (link != null && link in current.indexes) {
            placement.goTo({ current }, link, messageLink = true)
            talk.goTo = null
        }
        visible = true
    }
    LaunchedEffect(history.crossing) {
        val id = history.crossingId.takeIf { talk.armed == history.crossing - 1 } ?: return@LaunchedEffect
        if (!placement.ready || !uncovered) return@LaunchedEffect
        talk.armed = null
        snapshotFlow { list.layoutInfo }.first { it.totalItemsCount == current.keys.size }
        placement.cross(current, id, animate = sampling)
    }
    LaunchedEffect(uncovered) {
        val id = history.crossingId.takeIf { talk.armed == history.crossing - 1 } ?: return@LaunchedEffect
        if (!placement.ready || !uncovered) return@LaunchedEffect
        talk.armed = null
        snapshotFlow { list.layoutInfo }.first { it.totalItemsCount == current.keys.size }
        placement.cross(current, id, animate = false)
    }
    LaunchedEffect(placement, visible, talk.goTo, talk.nextNew, uncovered) {
        if (!visible || !uncovered) return@LaunchedEffect
        val destination = talk.goTo
        if (destination != null) {
            talk.armed = null
            placement.interrupt()
            placement.awaitRest()
            if (destination in current.indexes) placement.goTo({ current }, destination, messageLink = true)
            else if (destination != talk.bracketed) nav.follow(Route.Message(destination))
            talk.goTo = null
        }
        if (talk.nextNew != appliedNext) {
            appliedNext = talk.nextNew
            talk.armed = null
            placement.interrupt()
            placement.awaitRest()
            val latest = current
            val items = list.layoutInfo.visibleItemsInfo
            val first = items.firstOrNull()?.index ?: 0
            val last = items.lastOrNull()?.index ?: -1
            val target = latest.byId.values.firstOrNull { history.isNew(it) && latest.indexes.getValue(it.id) > last }
                ?: latest.byId.values.lastOrNull { history.isNew(it) && latest.indexes.getValue(it.id) < first }
                ?: latest.byId.values.firstOrNull(history::isNew)
            var id = target?.id
            while (id == null && history.newAbove > 0 && history.before != null) {
                val cursor = history.before
                id = history.earlier(readPage)
                if (history.before == cursor) break
            }
            if (id != null && id !in current.indexes) snapshotFlow { current.indexes }.first { id in it }
            if (id != null || history.newTotal == 0) placement.goTo({ current }, id)
        }
    }
    LaunchedEffect(placement) {
        placement.observe {
            talk.armed = null
            talk.entered = null
            talk.goTo = null
        }
    }
    LaunchedEffect(placement, talk) {
        snapshotFlow {
            val layout = list.layoutInfo
            val writingNow = current
            val onScreen = layout.visibleItemsInfo.mapNotNullTo(mutableSetOf()) { item ->
                val id = item.key as String
                if (id !in writingNow.indexes) return@mapNotNullTo null
                val rowTop = item.offset + writingNow.topPx(id)
                id.takeIf { rowTop < layout.viewportEndOffset && item.offset + item.size > layout.viewportStartOffset }
            }
            Triple(visible && currentUncovered && placement.following && !placement.scrolling,
                "rule" in onScreen, onScreen.intersect(writingNow.byId.keys))
        }.collect { (following, rule, ids) ->
            history.watch(following, currentUncovered && rule)
            talk.onScreen = ids
        }
    }
    DisposableEffect(placement, talk) {
        talk.interruptCrossing = placement::interrupt
        onDispose {
            talk.interruptCrossing = {}
            history.watch(false, false)
            talk.onScreen = emptySet()
        }
    }

    var announcement by remember { mutableStateOf("") }
    var announcedAt by remember { mutableStateOf<Long?>(null) }
    var previousHead by remember { mutableStateOf<ChatStamp?>(null) }
    LaunchedEffect(messages, visible) {
        val head = messages.lastOrNull()?.stamp
        val previous = previousHead
        previousHead = head ?: previous
        if (!visible || previous == null) return@LaunchedEffect
        val arrivals = messages.filter { it.tracked && it.stamp > previous }
        val now = elapsedRealtime()
        if (arrivals.isNotEmpty() && announcedAt?.let { now - it >= 10_000 } != false) {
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

    val clearTarget = remember { FocusRequester() }
    var focusAfterClear by remember { mutableStateOf<String?>(null) }
    LaunchedEffect(focusAfterClear) {
        if (focusAfterClear != null) {
            withFrameNanos {}
            if (focusAfterClear in talk.onScreen) clearTarget.requestFocus()
        }
    }

    val canSample = sampling && visible && !placement.moving
    DisposableEffect(talk, canSample) {
        talk.recordShownOnSend = {
            if (canSample) viewport.recordWhole(history, excludedId = null, onlyId = talk.entered)
        }
        onDispose { talk.recordShownOnSend = {} }
    }
    viewport.Observe(history, line, history.newTotal > history.newAbove,
        canSample, onlyId = talk.entered)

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
        if (loaded) {
            val port by remember(list) { derivedStateOf { list.layoutInfo.viewportSize.height } }
            LaunchedEffect(placement, visible, writing, placement.tailHeight, port, placement.scrolling, pendingLeaf) {
                if (visible && !placement.scrolling && pendingLeaf == null) {
                    withFrameNanos {}
                    snapshotFlow { list.layoutInfo }.first { it.totalItemsCount == writing.keys.size }
                    placement.update(writing)
                }
            }
            LazyColumn(
                state = list,
                modifier = Modifier.weight(1f).then(placement.measurePort()).onGloballyPositioned { viewport.viewport = it }
                    .graphicsLayer { alpha = if (visible) 1f else 0f }
                    .semantics { if (!visible) hideFromAccessibility() },
                contentPadding = PaddingValues(start = 24.dp, end = 16.dp, bottom = 12.dp),
            ) {
                items(keys, key = { it }) { id ->
                    when (id) {
                        "earlier" -> {
                            val cursor = history.before
                            val inView by remember(list) { derivedStateOf { list.firstVisibleItemIndex == 0 } }
                            LaunchedEffect(cursor, visible, inView, talk.entered, placement.ownerRests) {
                                if (visible && inView && placement.ownerRests != earlierRest &&
                                    !list.isScrollInProgress && talk.entered == null && cursor != null &&
                                    history.earlierRead.error == null) {
                                    earlierRest = placement.ownerRests
                                    history.earlier(readPage)
                                }
                            }
                            val earlier = history.earlierRead
                            BasicText(earlier.error ?: "opening earlier messages", style = type.murmur)
                            if (earlier.retryable) SortButton(Sort.Again, "try again", { scope.launch { history.earlier(readPage) } })
                        }
                        "rule" -> {
                            val since = messages.getOrNull(messages.indexOfFirst { it.id == boundary } - 1)?.stamp?.at
                            NewRule(since, history.ruleWet, history.ruleCount, history.pendingClear, clear = {
                                if (history.newTotal == 0 && history.pendingClear == null) focusAfterClear = boundary
                                history.clear()
                            }, undo = history::undo)
                        }
                        "edge" -> {
                            Column(placement.measureTail()) {
                                if (tail != null) {
                                    val before = messages.lastOrNull()
                                    val gap = when {
                                        before == null -> 0.dp
                                        before.owner || before.json.string("source") == "native_progress" -> 12.dp
                                        else -> 42.dp
                                    }
                                    Box(Modifier.padding(top = gap)) { ProvisionalReply(tail, presence.beat) }
                                }
                                else if (messages.isEmpty()) BasicText("no messages here", style = type.murmur)
                                if (history.latest.error != null) history.latest.status("opening the conversation", polled = true)
                            }
                        }
                        else -> {
                            val day = heads[id]
                            val gap = with(density) { writing.topPx(id).toDp() }
                            if (day != null) {
                                BasicText(dayHead(day), Modifier.padding(top = gap).semantics { heading() }, style = type.head)
                            } else byId[id]?.let { message ->
                                Box(Modifier.padding(top = gap)) {
                                    ChatCard(message, history, viewport, selected = id == talk.bracketed,
                                        navigate = nav::follow, deliveries = deliveries.getValue(id), editions = editions,
                                        modifier = if (id == focusAfterClear) Modifier.focusRequester(clearTarget).focusTarget() else Modifier)
                                }
                            }
                        }
                    }
                }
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
