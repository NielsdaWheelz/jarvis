package dev.niels.jarvis

import android.animation.ValueAnimator
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.animateScrollBy
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.interaction.DragInteraction
import androidx.compose.foundation.lazy.LazyListItemInfo
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.Saver
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Modifier
import androidx.compose.ui.layout.Measurable
import androidx.compose.ui.layout.MeasureResult
import androidx.compose.ui.layout.MeasureScope
import androidx.compose.ui.layout.layout
import androidx.compose.ui.node.LayoutModifierNode
import androidx.compose.ui.node.ModifierNodeElement
import androidx.compose.ui.node.invalidateMeasurement
import androidx.compose.ui.unit.Constraints
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.Job
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlin.math.abs
import kotlin.math.roundToInt

internal class Writing(
    val keys: List<String>,
    val indexes: Map<String, Int>,
    val byId: Map<String, ChatMessage>,
    val topPx: (String) -> Int,
    val air: Int,
    val inset: Int,
    val tolerance: Int,
    val density: Float,
) {
    fun day(id: String): String? = indexes[id]?.let { keys.getOrNull(it - 1) }?.takeIf { it.startsWith("day-") }

    fun marker(id: String): String {
        val row = day(id) ?: id
        return if (keys.getOrNull(indexes.getValue(row) - 1) == "rule") "rule" else row
    }

    fun prompt(id: String): String? = keys.subList(0, indexes.getValue(id)).asReversed()
        .firstNotNullOfOrNull { key -> byId[key]?.takeUnless { it.json.string("source") == "native_progress" } }
        ?.takeIf(ChatMessage::owner)?.id
}

internal class Placement(val list: LazyListState, private val history: ChatHistory) {
    private data class Place(val id: String, val offset: Int)
    private data class Leaf(val id: String, val shift: Int)

    var following by mutableStateOf(true)
        private set
    var moving by mutableStateOf(false)
        private set
    var scrolling by mutableStateOf(false)
        private set
    var ready by mutableStateOf(false)
        private set
    var ownerRests by mutableIntStateOf(0)
        private set

    private val gate = Mutex()
    private var crossing: Job? = null
    private var place: Place? = null
    private var leaf by mutableStateOf<Leaf?>(null)
    private var lengthToTail by mutableStateOf<Int?>(null)
    var tailHeight by mutableIntStateOf(0)
        private set
    private var measuredPort = 0
    private var trailing: TrailingLayout? = null
    private var lastWriting: Writing? = null
    private var lastEnd: Int? = null
    private var lastPort = 0
    private var priorIncarnation: String? = null

    val savedRow get() = place?.id
    val cold get() = priorIncarnation != history.incarnation
    private val layout get() = list.layoutInfo
    private val port get() = layout.viewportEndOffset - layout.viewportStartOffset
    private val visible get() = layout.visibleItemsInfo
    private fun item(key: String) = visible.firstOrNull { it.key == key }
    private fun top(w: Writing, row: LazyListItemInfo) =
        row.offset - layout.viewportStartOffset + w.topPx(row.key as String)
    private fun bottom(row: LazyListItemInfo) = row.offset + row.size - layout.viewportStartOffset
    private fun end(w: Writing) = item("edge")?.let { top(w, it) + tailHeight }
        ?: w.keys.getOrNull(w.indexes.getValue("edge") - 1)?.let(::item)?.let(::bottom)
    private fun atEnd(w: Writing) = end(w)?.let { it - port <= w.tolerance } ?: !list.canScrollForward

    // Lazy children receive unbounded height and can otherwise reuse a measurement from the old port.
    fun measurePort(): Modifier = Modifier.layout { content, constraints ->
        if (measuredPort != constraints.maxHeight) {
            measuredPort = constraints.maxHeight
            trailing?.invalidateMeasurement()
        }
        val list = content.measure(constraints)
        layout(list.width, list.height) { list.placeRelative(0, 0) }
    }

    fun measureTail(): Modifier = TrailingElement(this)

    private data class TrailingElement(val placement: Placement) : ModifierNodeElement<TrailingLayout>() {
        override fun create() = TrailingLayout(placement)
        override fun update(node: TrailingLayout) {}
    }

    private class TrailingLayout(val placement: Placement) : Modifier.Node(), LayoutModifierNode {
        override fun onAttach() { placement.trailing = this }

        override fun onDetach() {
            if (placement.trailing === this) placement.trailing = null
        }

        override fun MeasureScope.measure(measurable: Measurable, constraints: Constraints): MeasureResult {
            val tail = measurable.measure(constraints)
            placement.tailHeight = tail.height
            val blank = placement.leaf?.let { active ->
                val length = placement.lengthToTail
                if (length == null) placement.measuredPort
                else (placement.measuredPort - active.shift - length - tail.height - 12.dp.roundToPx()).coerceAtLeast(0)
            } ?: 0
            return layout(tail.width, tail.height + blank) { tail.placeRelative(0, 0) }
        }
    }

    private fun measureLeaf(w: Writing) {
        val active = leaf ?: return
        val line = item(active.id)
        val edge = item("edge")
        if (line != null && edge != null) lengthToTail = top(w, edge) - top(w, line)
        if (line != null && edge == null && top(w, line) <= active.shift)
            lengthToTail = port - active.shift
    }

    private fun save(w: Writing, afterScroll: Boolean) {
        lastWriting = w
        lastPort = port
        lastEnd = end(w)
        if (!scrolling) following = atEnd(w)
        place = visible.firstNotNullOfOrNull { row ->
            val id = row.key as String
            if (id in w.byId && bottom(row) > 0 && top(w, row) < port) Place(id, top(w, row)) else null
        }
        if (afterScroll && !scrolling && leaf?.let { active ->
                item(active.id)?.let { bottom(it) > 0 && top(w, it) < port } != true
            } == true) {
            leaf = null
            lengthToTail = null
        }
        measureLeaf(w)
    }

    private suspend fun to(w: Writing, id: String, y: Int) {
        list.scrollToItem(w.indexes.getValue(id), w.topPx(id) - y)
    }

    private suspend fun toEnd(w: Writing) {
        to(w, "edge", port - layout.afterContentPadding - tailHeight)
    }

    private fun lineRest(w: Writing, id: String): Place {
        val row = checkNotNull(item(id))
        val height = row.size - w.topPx(id)
        val cap = (.4f * port).roundToInt()
        return if (height > cap) Place(id, cap - height)
        else Place(w.day(id) ?: id, w.air)
    }

    private fun rest(w: Writing, id: String, advancing: Boolean): Place? {
        val marker = w.marker(id)
        val mark = item(marker) ?: return null
        val prompt = w.prompt(id)
        val owner = prompt?.takeIf { item(it) != null }?.let { lineRest(w, it) }
        val ownerTop = owner?.let { item(it.id) }?.let { top(w, it) }
        val markTop = top(w, mark)
        if (owner != null && ownerTop != null && markTop - ownerTop <= port / 2)
            return owner
        if (advancing && prompt != null && ownerTop == null && markTop <= port / 2) return null
        return Place(marker, w.inset)
    }

    private suspend fun placeNew(w: Writing, id: String) {
        val marker = w.marker(id)
        val prompt = w.prompt(id)
        if (item(marker) == null || prompt != null && item(prompt) == null) to(w, marker, port / 2)
        val rest = rest(w, id, advancing = false) ?: Place(marker, w.inset)
        to(w, rest.id, rest.offset)
    }

    private suspend fun turn(w: Writing, id: String, animate: Boolean) = coroutineScope {
        val previous = place
        val initial = item(id)?.let { top(w, it) }
        val day = w.day(id)
        if (initial == null || day != null && item(day) == null) to(w, id, port / 2)
        val target = lineRest(w, id)
        val shift = target.offset + (item(target.id)?.let { top(w, checkNotNull(item(id))) - top(w, it) } ?: 0)
        val active = Leaf(id, shift)
        leaf = active
        lengthToTail = null
        measureLeaf(w)
        trailing?.invalidateMeasurement()
        if (scrolling) return@coroutineScope
        if (animate && ValueAnimator.areAnimatorsEnabled()) {
            val toward = if (initial != null) (initial - shift).coerceIn(-port, port)
                else if (previous?.let { w.indexes[it.id] }?.let { it > w.indexes.getValue(id) } == true) -port else port
            if (toward != 0) {
                to(w, active.id, active.shift + toward)
                crossing = launch {
                    list.animateScrollBy(toward.toFloat(), tween(
                        durationMillis = minOf(420, 140 + (abs(toward) / (2 * w.density)).roundToInt()),
                        easing = CubicBezierEasing(.2f, 0f, 0f, 1f),
                    ))
                }
                crossing?.join()
                crossing = null
                return@coroutineScope
            }
        }
        to(w, active.id, active.shift)
    }

    fun interrupt() {
        crossing?.cancel()
    }

    suspend fun enter(w: Writing, receipt: String?, cold: Boolean) = gate.withLock {
        if (ready) return@withLock
        moving = true
        try {
            val previous = place
            if (cold) {
                leaf = null
                lengthToTail = null
            }
            when {
                receipt != null && receipt in w.indexes -> turn(w, receipt, animate = false)
                previous != null && previous.id in w.indexes &&
                    (!cold || !following || history.newTotal == 0) -> to(w, previous.id, previous.offset)
                history.newAbove > 0 -> list.scrollToItem(0)
                else -> {
                    val first = w.byId.values.firstOrNull(history::isNew)
                    if (first == null) toEnd(w) else placeNew(w, first.id)
                }
            }
            priorIncarnation = history.incarnation
            ready = true
        } finally {
            save(w, false)
            moving = false
        }
    }

    suspend fun cross(w: Writing, id: String, animate: Boolean) = gate.withLock {
        if (!ready || id !in w.indexes || scrolling) return@withLock
        moving = true
        try {
            turn(w, id, animate)
        } finally {
            save(w, !following)
            moving = false
        }
    }

    suspend fun awaitRest() {
        snapshotFlow { !scrolling && !list.isScrollInProgress }.first { it }
    }

    suspend fun goTo(writing: () -> Writing, id: String?, messageLink: Boolean = false) {
        awaitRest()
        gate.withLock {
            if (!ready) return@withLock
            val w = writing()
            moving = true
            try {
                when {
                    id == null -> toEnd(w)
                    id !in w.indexes -> return@withLock
                    messageLink || w.byId[id]?.tracked != true -> to(w, id, w.inset)
                    else -> placeNew(w, id)
                }
            } finally {
                save(w, true)
                moving = false
            }
        }
    }

    fun retainPrepend(w: Writing) {
        val before = lastWriting?.byId?.values?.firstOrNull()
        val after = w.byId.values.firstOrNull()
        val saved = place ?: return
        if (!ready || moving || scrolling || before == null || after == null || after.stamp >= before.stamp) return
        val index = w.indexes[saved.id] ?: return
        list.requestScrollToItem(index, w.topPx(saved.id) - saved.offset)
        lastWriting = w
    }

    suspend fun update(w: Writing) = gate.withLock {
        if (!ready || scrolling) return@withLock
        moving = true
        try {
            val saved = place
            val before = lastEnd
            val oldPort = lastPort
            if (saved != null && saved.id in w.indexes &&
                item(saved.id)?.let { top(w, it) } != saved.offset)
                to(w, saved.id, saved.offset)
            val after = end(w)
            val grows = after == null || before != null && after > before
            val advances = following && (after == null || after > port) && (grows || port < oldPort)
            if (advances) {
                val first = w.byId.values.firstOrNull { row ->
                    if (!history.isNew(row)) false
                    else item(row.id)?.let { bottom(it) > 0 } ?: (w.indexes.getValue(row.id) > list.firstVisibleItemIndex)
                }
                val endDistance = after?.let { it - port + layout.afterContentPadding }
                if (first == null) {
                    if (endDistance == null) toEnd(w)
                    else list.scrollBy(endDistance.toFloat())
                } else if (item(w.marker(first.id)) == null) {
                    val from = list.firstVisibleItemIndex
                    val offset = list.firstVisibleItemScrollOffset
                    placeNew(w, first.id)
                    if (list.firstVisibleItemIndex < from ||
                        list.firstVisibleItemIndex == from && list.firstVisibleItemScrollOffset < offset)
                        list.scrollToItem(from, offset)
                } else {
                    val rest = rest(w, first.id, advancing = true)
                    val row = rest?.let { item(it.id) }
                    if (rest != null && row != null) {
                        val distance = top(w, row) - rest.offset
                        list.scrollBy(minOf(endDistance ?: distance, distance).coerceAtLeast(0).toFloat())
                    }
                }
            }
            save(w, advances)
        } finally {
            moving = false
        }
    }

    suspend fun observe(owner: () -> Unit) = coroutineScope {
        launch {
            list.interactionSource.interactions.collect { interaction ->
                if (interaction is DragInteraction.Start) {
                    scrolling = true
                    following = false
                    interrupt()
                    owner()
                }
            }
        }
        snapshotFlow { list.isScrollInProgress to moving }.collect { (active, program) ->
            if (!ready || program) return@collect
            if (active && !scrolling) {
                scrolling = true
                following = false
                owner()
            } else if (!active && scrolling) {
                scrolling = false
                lastWriting?.let { save(it, true) }
                ownerRests++
            }
        }
    }

    companion object {
        fun saver(list: LazyListState, history: ChatHistory): Saver<Placement, Any> = Saver(
            save = { value ->
                arrayListOf(value.priorIncarnation, value.following, value.place?.id, value.place?.offset,
                    value.leaf?.id, value.leaf?.shift, value.lengthToTail)
            },
            restore = { saved ->
                val values = saved as List<*>
                Placement(list, history).apply {
                    priorIncarnation = values[0] as String?
                    following = values[1] as Boolean
                    place = (values[2] as String?)?.let { Place(it, values[3] as Int) }
                    leaf = (values[4] as String?)?.let { Leaf(it, values[5] as Int) }
                    lengthToTail = values[6] as Int?
                }
            },
        )
    }
}
