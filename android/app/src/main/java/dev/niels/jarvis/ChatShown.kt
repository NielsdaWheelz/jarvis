package dev.niels.jarvis

import android.content.Context
import android.graphics.Rect
import android.net.Uri
import android.os.SystemClock
import android.view.accessibility.AccessibilityManager
import android.view.accessibility.AccessibilityNodeInfo
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameMillis
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.isSpecified
import androidx.compose.ui.geometry.Rect as ComposeRect
import androidx.compose.ui.layout.LayoutCoordinates
import androidx.compose.ui.layout.findRootCoordinates
import androidx.compose.ui.platform.LocalView
import java.io.IOException
import java.time.Instant
import java.util.UUID
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.Job
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

internal data class ChatStamp(val id: String, val at: Instant) : Comparable<ChatStamp> {
    override fun compareTo(other: ChatStamp) = compareValuesBy(this, other, ChatStamp::at, ChatStamp::id)
}

internal data class DatedBlock(val heading: String, val history: String)

internal class ChatMessage(val json: JSONObject) {
    val block = json.optJSONObject("workspace_block")?.let {
        DatedBlock("${it.getString("product")} · ${it.getString("operation").replace('_', ' ')}", it.getString("history"))
    }
    val stamp = ChatStamp(json.getString("id"), Instant.parse(json.getString("at")))
    val id get() = stamp.id
    private val source = json.getString("source")
    val owner = json.getString("role") == "owner"
    val systemAuthor = json.string("display_author") == "system"
    val speaker = if (systemAuthor) "system" else if (owner) "you" else "jarvis"
    val systemStatus = when (json.string("system_status")) {
        "reply_unpublished" -> "system · reply could not be published"
        "processing_paused" -> "system · processing paused"
        "delivery_unknown" -> "system · delivery unconfirmed"
        "turn_failed" -> "system · turn failed"
        "turn_stopped" -> "system · turn stopped"
        else -> null
    }
    val tracked = json.getString("role") == "assistant" && source != "native_progress"
    val terminal = source == "native_final" || source == "native_failure"
}

internal class ShownReports private constructor(context: Context) {
    private enum class State { PENDING, ACKNOWLEDGED, DROPPED }

    private val api = HomeApi(context)
    private val notices = PhoneNotices.get(context)
    private val writes = Mutex()
    private val reports = mutableStateMapOf<String, State>()
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private var authority = 0L
    private var retry: Job? = null
    var problem by mutableStateOf<String?>(null)
        private set

    fun hides(id: String): Boolean = reports[id] == State.ACKNOWLEDGED ||
        (reports[id] == State.PENDING && problem == null)
    fun contains(id: String) = id in reports

    fun record(id: String, flushPending: suspend () -> Boolean) {
        if (id in reports) return
        reports[id] = State.PENDING
        if (retry?.isActive == true) return
        retry = scope.launch {
            do {
                delay(1_000)
                if (!flushPending()) break
            } while (State.PENDING in reports.values)
        }
    }

    fun confirmed(ids: Collection<String>) {
        for (id in ids) reports.remove(id)
        if (State.PENDING !in reports.values) problem = null
    }

    fun startVisit() { reports.entries.removeAll { it.value == State.DROPPED } }

    fun reset() {
        authority++
        reports.clear()
        problem = null
    }

    fun launch(run: suspend () -> Unit) = scope.launch { run() }

    suspend fun flush() = withContext(Dispatchers.Main.immediate) {
        writes.withLock {
            while (true) {
                val ids = reports.asSequence().filter { it.value == State.PENDING }.map { it.key }.take(200).toList()
                if (ids.isEmpty()) return@withLock
                val revision = notices.revisionBeforeWrite()
                val writingUnder = authority
                val acknowledged = try {
                    api.writeShown("/api/shown", JSONObject().put("ids", JSONArray(ids)))
                    true
                } catch (_: SignInRequired) {
                    // The API already refreshed once. Reports must not prompt sign-in.
                    false
                } catch (update: ViewerUpdateRequired) {
                    if (writingUnder != authority) return@withLock
                    throw update
                } catch (_: IOException) {
                    if (writingUnder == authority) problem = "could not save shown messages"
                    return@withLock
                }
                if (writingUnder != authority) return@withLock
                val outcome = if (acknowledged) State.ACKNOWLEDGED else State.DROPPED
                ids.filter { it in reports }.forEach { reports[it] = outcome }
                problem = null
                if (!acknowledged) return@withLock
                notices.confirmHeld(revision, ids)
            }
        }
    }

    companion object {
        @Volatile private var instance: ShownReports? = null

        fun get(context: Context): ShownReports = instance ?: synchronized(this) {
            instance ?: ShownReports(context.applicationContext).also { instance = it }
        }
    }
}

internal data class NativePermission(
    val submission: String, val id: String, val action: String, val target: String?, val options: List<Pair<String, String>>,
) {
    constructor(value: JSONObject) : this(
        value.getString("submission_id"), value.getString("id"), value.getString("action"), value.string("target"),
        value.getJSONArray("options").objects().map { it.getString("id") to it.getString("label") },
    )
}

internal data class WorkspaceApproval(
    val id: String, val product: String, val account: String, val operation: String, val prompt: String,
    val choices: List<Pair<String, String>>,
) {
    constructor(value: JSONObject) : this(
        value.getString("id"), value.getString("product"), value.getString("account"), value.getString("operation"), value.getString("prompt"),
        value.getJSONArray("choices").objects().map { it.getString("value") to it.getString("label") },
    )
}

internal class ChatPage(page: JSONObject) {
    val permission = page.optJSONObject("permission")?.let(::NativePermission)
    val workspaceApprovals = page.objects("workspace_approvals").map(::WorkspaceApproval)
    val agyQueued = page.optBoolean("agy_queued")
    val projectsVisible = page.optBoolean("visible_message_projection")
    val messages = page.objects("items").map(::ChatMessage)
    val before = page.string("next_before")
    val new = page.ids("new").toSet()
    val newTotal = page.count("new_total")
    val owed = page.ids("owed")

    init {
        if (new.size > newTotal || !messages.filter { it.tracked }.map { it.id }.containsAll(new) ||
            owed.size != page.count("owed_total")
        ) throw JSONException("invalid shown state")
    }

    private fun JSONObject.ids(key: String): List<String> = getJSONArray(key).let { array ->
        List(array.length(), array::getString).also { ids ->
            if (!ids.all(::canonicalUuid) || ids.toSet().size != ids.size) throw JSONException("invalid message ids")
        }
    }

    private fun JSONObject.count(key: String): Int =
        (get(key) as? Int)?.takeIf { it >= 0 } ?: throw JSONException("invalid message count")
}

internal suspend fun readChatPage(
    api: HomeApi, notices: PhoneNotices, before: String?, timeoutMillis: Long?,
    confirm: suspend () -> Boolean,
): ChatPage {
    val active = notices.snapshot()
    val path = "/api/messages" + (before?.let { "?before=${Uri.encode(it)}" } ?: "")
    return ChatPage(api.read(path, timeoutMillis) ?: throw HttpFailure(404)).also {
        if (!confirm()) throw ChatPageDeferred()
        notices.sweep(active, it)
    }
}

internal class ChatPageDeferred : IOException()

internal data class ChatRead(val finals: List<String>, val arrivals: Set<String>, val covered: Set<String>?)

internal class ChatHistory(
    private val api: HomeApi,
    private val reports: ShownReports,
    private val notices: PhoneNotices,
) {
    val incarnation = UUID.randomUUID().toString()
    private val reads = Mutex()
    private val receiptAuthority = Mutex()
    private var onReceipt: (() -> Unit)? = null
    private val clearing = Mutex()
    private var newIds by mutableStateOf(emptySet<String>())
    private var serverTotal by mutableIntStateOf(0)
    private val learned = mutableMapOf<String, Long>()
    private val timings = mutableMapOf<String, Dwell>()
    val latest = ReadState<ChatRead>()
    val visibleRead = ReadState<Unit>()
    var permission by mutableStateOf<NativePermission?>(null)
        private set
    var answering by mutableStateOf<NativePermission?>(null)
        private set
    var workspaceApprovals by mutableStateOf(emptyList<WorkspaceApproval>())
        private set
    private val answeringWorkspace = mutableStateMapOf<String, Unit>()
    var workspaceApprovalStatus by mutableStateOf<String?>(null)
        private set

    fun isAnsweringWorkspace(id: String) = id in answeringWorkspace
    var agyQueued by mutableStateOf(false)
        private set
    var earlierRead by mutableStateOf(ReadState<ChatRead>())
        private set
    var authorizationEpoch by mutableIntStateOf(0)
        private set
    private var clearProblem by mutableStateOf<String?>(null)
    private var awaitingClearRead by mutableStateOf(false)
    val writeProblem get() = clearProblem ?: reports.problem
    private var lastFrame = 0L
    private var absentAt: Long? = null
    private var lapsed = true
    private var following = false
    private var ruleInPort = false
    private var unwatchedIds by mutableStateOf(emptySet<String>())

    var rows by mutableStateOf(emptyList<ChatMessage>())
        private set
    var crossingId by mutableStateOf<String?>(null)
        private set
    var crossing by mutableIntStateOf(0)
        private set
    var owed by mutableStateOf(emptyList<String>())
        private set
    var before by mutableStateOf<String?>(null)
        private set
    var hasRead by mutableStateOf(false)
        private set
    var attending by mutableStateOf(false)
        private set
    var visit by mutableIntStateOf(0)
        private set
    var placedVisit by mutableIntStateOf(-1)
        private set
    var boundary by mutableStateOf<String?>(null)
        private set
    val marked = mutableStateMapOf<String, Unit>()

    data class Clear(val through: ChatStamp, val count: Int, val deadline: Long, val sending: Boolean = false)
    var pendingClear by mutableStateOf<Clear?>(null)
        private set

    val newAbove get() = if (pendingClear == null && !awaitingClearRead) (serverTotal - newIds.size).coerceAtLeast(0) else 0
    val newTotal get() = newAbove + rows.count(::isNew)
    private val underRule get() = rows.asSequence().dropWhile { it.id != boundary }.filter(::isNew)
    val ruleCount get() = underRule.count()
    val ruleWet get() = underRule.any { it.id in unwatchedIds }

    fun isNew(message: ChatMessage) = message.id in newIds && !reports.hides(message.id) &&
        (pendingClear?.let { message.stamp > it.through } != false)

    fun canObserve(message: ChatMessage, detached: Boolean): Boolean =
        message.tracked && !reports.contains(message.id) &&
            (isNew(message) || (detached && rows.none { it.id == message.id }))

    fun learnedAt(id: String) = learned.getOrPut(id, SystemClock::elapsedRealtime)

    fun observeReceipt(observer: () -> Unit): () -> Unit {
        onReceipt = observer
        return { if (onReceipt === observer) onReceipt = null }
    }

    fun accept(row: ChatMessage) {
        rows = mergeRows(rows, listOf(row))
        boundary = null
        crossingId = row.id
        crossing++
    }

    fun notifyReceipt() { onReceipt?.invoke() }

    suspend fun admitReceipt(epoch: Int, settle: suspend () -> Unit): Boolean = receiptAuthority.withLock {
        if (epoch != authorizationEpoch) return false
        settle()
        true
    }

    private fun mergeRows(older: List<ChatMessage>, newer: List<ChatMessage>) =
        (older + newer).associateBy(ChatMessage::id).values.sortedBy(ChatMessage::stamp)

    private fun insertionsSince(previous: List<ChatMessage>): List<ChatMessage> {
        if (rows === previous) return emptyList()
        val known = previous.mapTo(mutableSetOf(), ChatMessage::id)
        return rows.filter { it.id !in known }
    }

    fun attend(value: Boolean) {
        if (value == attending) return
        val now = SystemClock.elapsedRealtime()
        attending = value
        lastFrame = 0
        if (!value) {
            absentAt = now
            lapsed = true
            timings.values.forEach { it.accessible = 0 }
        } else {
            if (absentAt?.let { now - it >= 300_000 } == true) {
                visit++
                reports.startVisit()
                timings.clear()
            }
        }
    }

    fun unwatched(id: String): Boolean = id in unwatchedIds && rows.any { it.id == id && isNew(it) }

    fun watch(following: Boolean, ruleInPort: Boolean) {
        this.following = following
        this.ruleInPort = ruleInPort
    }

    fun arrivedAway(message: ChatMessage): Boolean = unwatched(message.id)

    suspend fun refresh(revisit: Boolean, page: suspend (String?) -> ChatPage) = reads.withLock {
        applyRead {
            val knownProjection = hasRead
            val initial = !knownProjection || rows.isEmpty()
            val previous = rows
            val known = previous.mapTo(mutableSetOf()) { it.id }
            val retainedEdge = previous.firstOrNull()?.stamp
            val head = page(null)
            workspaceApprovals = head.workspaceApprovals
            val headIds = head.messages.map { it.id }
            val reloadRetained = revisit ||
                head.newTotal < (newIds - headIds.toSet() + head.new).size
            val scanEdge = if (reloadRetained) retainedEdge else previous.lastOrNull()?.stamp
            val retained = mutableListOf(head)
            var current = head
            var loadedNew = head.new.size
            while (true) {
                val cursor = current.before ?: break
                val first = current.messages.firstOrNull() ?: throw JSONException("invalid message page")
                val keep = if (initial) {
                    retained.size < 3 &&
                        (current.newTotal > loadedNew || first.id in current.new)
                } else scanEdge != null && first.stamp > scanEdge
                if (!keep) break
                current = page(cursor)
                retained.add(current)
                loadedNew += current.new.size
            }

            val updated = retained.asReversed().flatMap { it.messages }
            if (initial) before = current.before
            val projected = when {
                initial -> updated
                reloadRetained -> updated.filter { retainedEdge == null || it.stamp >= retainedEdge }
                else -> mergeRows(previous, updated)
            }
            rows = mergeRows(projected, insertionsSince(previous))
            val accepted = rows.mapTo(mutableSetOf()) { it.id }
            val covered = updated.mapTo(mutableSetOf()) { it.id }
            newIds = ((newIds - covered) + retained.flatMap { it.new }).intersect(accepted)
            unwatchedIds = unwatchedIds.intersect(newIds)
            rows.forEach { learnedAt(it.id) }
            permission = head.permission
            agyQueued = head.agyQueued
            acceptPage(current, retained)
            if (!knownProjection) {
                unwatchedIds = newIds
                boundary = rows.firstOrNull(::isNew)?.id
            } else {
                if (boundary != null && boundary !in accepted) boundary = null
                if (lapsed || !attending || !following) {
                    val previousEnd = previous.lastOrNull()?.stamp
                    val arrivals = rows.filter {
                        it.id !in known && (previousEnd == null || it.stamp > previousEnd) && isNew(it)
                    }
                    if (arrivals.isNotEmpty()) {
                        unwatchedIds += arrivals.map(ChatMessage::id)
                        val holdsNew = underRule.any { previousEnd != null && it.stamp <= previousEnd }
                        val holdsPlace = boundary != null && ruleInPort && attending
                        if (!holdsNew && !holdsPlace) boundary = arrivals.first().id
                    }
                }
            }
            lapsed = !attending
            hasRead = true
            val terminals = rows.filter { it.terminal }
            val arrivals = terminals.filter {
                knownProjection && (retainedEdge == null || it.stamp >= retainedEdge) && it.id !in known
            }
            ChatRead(terminals.map { it.id }, arrivals.mapTo(mutableSetOf()) { it.id }, covered.takeIf { head.projectsVisible })
        }
    }

    suspend fun refreshVisible(onScreen: Set<String>) {
        val authority = authorizationEpoch
        fun current() = authority == authorizationEpoch && latest.data?.covered != null
        visibleRead.refresh({
            val fresh = latest.data?.covered ?: return@refresh Unit
            val stale = rows.filter { it.id in onScreen && it.id !in fresh }
            for (batch in stale.chunked(200)) {
                val results = try {
                    api.visibleMessages(batch.map { it.id })
                } catch (error: IOException) {
                    if (!current()) return@refresh Unit
                    throw error
                }
                val replacements = batch.zip(results).filter { (row, updated) ->
                    updated?.json?.toString() != row.json.toString()
                }.toMap()
                if (replacements.isEmpty()) continue
                reads.withLock {
                    if (!current()) return@withLock
                    // A head, earlier read or receipt that replaced a row owns its new value.
                    val missing = mutableSetOf<String>()
                    rows = rows.mapNotNull { row ->
                        if (row !in replacements) return@mapNotNull row
                        val updated = replacements[row]
                        if (updated == null) missing.add(row.id)
                        updated
                    }
                    if (missing.isNotEmpty()) {
                        newIds -= missing
                        owed -= missing
                        reports.confirmed(missing)
                        learned.keys.removeAll(missing)
                        unwatchedIds -= missing
                        missing.forEach { marked.remove(it) }
                        timings.keys.removeAll(missing)
                        if (boundary in missing) boundary = null
                        if (pendingClear?.through?.id in missing) pendingClear = null
                    }
                }
            }
        }) { failure -> reads.withLock { if (current()) loseAuthority(failure) } }
    }

    suspend fun choosePermission(request: NativePermission, option: String) {
        if (permission != request || answering == request) return
        val epoch = authorizationEpoch
        answering = request
        try {
            api.choosePermission(request, option)
            // A head read already in progress can still contain the just-answered question.
            reads.withLock { if (permission == request && authorizationEpoch == epoch) permission = null }
        } catch (error: IOException) {
            if (error !is SignInRequired && error !is ViewerUpdateRequired) throw error
            reads.withLock { if (authorizationEpoch == epoch) loseAuthority(error) }
        } finally {
            if (answering == request) answering = null
        }
    }

    suspend fun chooseWorkspaceApproval(
        request: WorkspaceApproval, choice: String?, page: suspend (String?) -> ChatPage,
    ) {
        if (request !in workspaceApprovals || request.id in answeringWorkspace) return
        val epoch = authorizationEpoch
        answeringWorkspace[request.id] = Unit
        try {
            val queued = try {
                api.chooseWorkspaceApproval(request.id, choice)
            } catch (error: IOException) {
                if (error is SignInRequired || error is ViewerUpdateRequired) {
                    reads.withLock { if (authorizationEpoch == epoch) loseAuthority(error) }
                    return
                }
                null
            }
            val current = reads.withLock {
                if (authorizationEpoch != epoch) return@withLock false
                if (queued != null) workspaceApprovals = workspaceApprovals.filterNot { it.id == request.id }
                val status = when (queued) {
                    true -> "choice queued."
                    false -> "this request has closed. checking approvals."
                    null -> "couldn’t confirm your choice. checking whether the request is still open."
                }
                workspaceApprovalStatus = "${request.product} · ${request.operation} · $status"
                true
            }
            if (current) refresh(revisit = false, page = page)
        } finally {
            if (authorizationEpoch == epoch) answeringWorkspace.remove(request.id)
        }
    }

    suspend fun rejectAccess(error: IOException) = reads.withLock {
        loseAuthority(error)
    }

    suspend fun earlier(page: suspend (String?) -> ChatPage): String? = reads.withLock {
        val cursor = before ?: return@withLock null
        var nearest: String? = null
        applyRead(earlierRead) {
            val older = page(cursor)
            rows = mergeRows(older.messages, rows)
            newIds = newIds + older.new
            older.messages.forEach { learnedAt(it.id) }
            before = older.before
            acceptPage(older, listOf(older))
            nearest = older.messages.lastOrNull(::isNew)?.id
            latest.data
        }
        nearest
    }

    private fun acceptPage(latest: ChatPage, pages: List<ChatPage>) {
        owed = latest.owed
        serverTotal = latest.newTotal
        awaitingClearRead = false
        reports.confirmed(pages.flatMap { page ->
            page.messages.filter { it.tracked && it.id !in page.new }.map { it.id }
        })
    }

    private suspend fun applyRead(state: ReadState<ChatRead> = latest, read: suspend () -> ChatRead?): Boolean =
        state.refresh(read) { loseAuthority(it) }

    private suspend fun loseAuthority(error: IOException): Boolean = receiptAuthority.withLock {
        val newLoss = !latest.authorityLost || hasRead || rows.isNotEmpty()
        latest.reject(error)
        permission = null
        workspaceApprovals = emptyList()
        answeringWorkspace.clear()
        workspaceApprovalStatus = null
        agyQueued = false
        authorizationEpoch++
        reports.reset()
        if (newLoss) {
            rows = emptyList()
            crossingId = null
            earlierRead = ReadState()
            owed = emptyList()
            newIds = emptySet()
            serverTotal = 0
            pendingClear = null
            clearProblem = null
            awaitingClearRead = false
            before = null
            hasRead = false
            boundary = null
            placedVisit = -1
            lapsed = true
            unwatchedIds = emptySet()
            learned.clear()
            marked.clear()
            timings.clear()
        }
        false
    }

    fun clear(through: ChatStamp? = rows.lastOrNull { it.tracked }?.stamp) {
        if (pendingClear != null) return
        if (newTotal == 0) {
            boundary = null
            return
        }
        if (through == null) return
        val count = newAbove + rows.count { it.stamp <= through && isNew(it) }
        pendingClear = Clear(through, count, SystemClock.elapsedRealtime() + 5_000)
    }

    fun undo() {
        if (pendingClear?.sending == false) pendingClear = null
    }

    fun commitClear(refresh: () -> Unit) {
        reports.launch {
            finishClear()
            refresh()
        }
    }

    private suspend fun finishClear() = clearing.withLock {
        val clear = pendingClear ?: return@withLock
        pendingClear = clear.copy(sending = true)
        try {
            reads.withLock {
                if (pendingClear?.through == clear.through) {
                    val revision = notices.revisionBeforeWrite()
                    api.writeShown("/api/shown/clear", JSONObject().put("through", clear.through.id))
                    val ids = rows.filter { it.tracked && it.stamp <= clear.through }.map { it.id }
                    newIds = newIds - ids.toSet()
                    unwatchedIds -= ids.toSet()
                    awaitingClearRead = true
                    reports.confirmed(ids)
                    notices.confirmHeld(revision, ids)
                    clearProblem = null
                }
            }
        } catch (update: ViewerUpdateRequired) {
            rejectAccess(update)
        } catch (_: IOException) {
            clearProblem = "could not save shown messages"
        } finally {
            pendingClear = null
        }
    }

    fun leave(pausing: Boolean) {
        val departure = notices.foreground(false)
        reports.launch {
            try {
                if (pausing) finishClear()
                flushShown()
            } finally {
                clearing.withLock { notices.releaseHeld(departure) }
            }
        }
    }

    suspend fun flushShown(): Boolean {
        try {
            reports.flush()
        } catch (update: ViewerUpdateRequired) {
            rejectAccess(update)
            return false
        }
        return !latest.authorityLost
    }

    fun record(messages: List<ChatMessage>, detached: Boolean = false) {
        if (attending) messages.filter { canObserve(it, detached) }.forEach { reports.record(it.id, ::flushShown) }
    }

    private data class Dwell(var head: Long = 0, var tail: Long = 0, var accessible: Long = 0, var last: Int = 0)

    fun sample(frame: Long, samples: Map<ChatMessage, Int>, detached: Boolean) {
        val elapsed = (frame - lastFrame).takeIf { lastFrame != 0L && it in 0..100 } ?: 0L
        lastFrame = frame
        val active = samples.keys.mapTo(mutableSetOf()) { it.id }
        for ((id, time) in timings) if (id !in active) {
            time.last = 0
            time.accessible = 0
        }
        val done = mutableListOf<ChatMessage>()
        for ((message, visible) in samples) {
            val time = timings.getOrPut(message.id, ::Dwell)
            val continuous = visible and time.last
            if (continuous and 1 != 0) time.head += elapsed
            if (continuous and 2 != 0) time.tail += elapsed
            if (visible and 4 == 0) time.accessible = 0
            else if (continuous and 4 != 0) time.accessible += elapsed
            time.last = visible
            if ((time.head >= 1_000 && time.tail >= 1_000) || time.accessible >= 1_000) done += message
        }
        record(done, detached)
        done.forEach { timings.remove(it.id) }
    }

    fun stopSampling() {
        lastFrame = 0
        timings.values.forEach {
            it.last = 0
            it.accessible = 0
        }
    }
}

internal class ChatViewport {
    var viewport: LayoutCoordinates? = null
    val cards = mutableMapOf<String, Pair<ChatMessage, LayoutCoordinates>>()

    private fun candidates(history: ChatHistory, excludedId: String?, onlyId: String?, detached: Boolean) =
        cards.values.filter { (row, _) ->
            row.id != excludedId && (onlyId == null || row.id == onlyId) && history.canObserve(row, detached)
        }

    fun recordWhole(history: ChatHistory, excludedId: String?, onlyId: String?) {
        val inner = viewport?.screenRect() ?: return
        history.record(candidates(history, excludedId, onlyId, detached = false).mapNotNull { (row, coordinates) ->
            val box = coordinates.screenRect() ?: return@mapNotNull null
            row.takeIf { !box.isEmpty && box.intersect(inner) == box }
        })
    }

    @Composable
    fun Observe(
        history: ChatHistory, line: Float, hasNew: Boolean, sampling: Boolean,
        excludedId: String? = null, onlyId: String? = null, detached: Boolean = false,
    ) {
        val view = LocalView.current
        val accessibility = view.context.getSystemService(AccessibilityManager::class.java)
        LaunchedEffect(this, history.attending, hasNew, sampling, line, excludedId, onlyId, detached) {
            if (!sampling || !history.attending || !hasNew) return@LaunchedEffect
            try {
                while (true) withFrameMillis { now ->
                    val inner = viewport?.screenRect()
                    val candidates = if (inner == null) emptyList() else candidates(history, excludedId, onlyId, detached)
                    val focus = if (candidates.isEmpty() || !accessibility.isEnabled) null else {
                        view.accessibilityNodeProvider?.findFocus(AccessibilityNodeInfo.FOCUS_ACCESSIBILITY)?.let { node ->
                            Rect().also(node::getBoundsInScreen)
                        }
                    }
                    val location = focus?.takeUnless(Rect::isEmpty)?.let { Offset(it.exactCenterX(), it.exactCenterY()) }
                    val samples = buildMap {
                        if (inner != null) for ((message, coordinates) in candidates) {
                            val box = coordinates.screenRect() ?: continue
                            val height = line.coerceAtMost(box.height)
                            var visible = 0
                            if (box.top >= inner.top && box.top + height <= inner.bottom) visible = 1
                            if (box.bottom <= inner.bottom && box.bottom - height >= inner.top) visible = visible or 2
                            if (location != null && inner.contains(location) && box.contains(location)) visible = visible or 4
                            if (visible != 0) put(message, visible)
                        }
                    }
                    history.sample(now, samples, detached)
                }
            } finally {
                history.stopSampling()
            }
        }
    }

    private fun LayoutCoordinates.screenRect(): ComposeRect? {
        if (!isAttached) return null
        val root = findRootCoordinates()
        val origin = root.localToScreen(Offset.Zero)
        if (!origin.isSpecified) return null
        return root.localBoundingBoxOf(this, clipBounds = false).translate(origin)
    }
}
