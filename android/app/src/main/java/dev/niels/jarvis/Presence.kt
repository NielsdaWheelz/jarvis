package dev.niels.jarvis

import android.os.SystemClock.elapsedRealtime
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import java.io.IOException
import java.time.DateTimeException
import java.time.Duration
import java.time.Instant
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import org.json.JSONException
import org.json.JSONObject

private const val tickMillis = 3000L
private const val readMillis = 2500L

private enum class Phase { IDLE, QUEUED, WORKING, STANDBY, RETRYING, PAUSED }
internal enum class PresenceMark { NONE, RECEIVED, OWNER, QUIET, OWED, REST }

private data class WorkSample(
    val since: Instant, val triggers: List<String>, val family: String?, val writing: Boolean,
) {
    val forOwner get() = "you" in triggers
    val words get() = when (family) {
        null -> "thinking"
        "gmail" -> if (writing) "writing mail" else "reading mail"
        "calendar" -> if (writing) "updating the calendar" else "checking the calendar"
        "drive", "docs" -> if (writing) "writing to drive" else "reading drive"
        "maps" -> "checking maps"
        "memory" -> if (writing) "taking a note" else "searching memory"
        "web" -> "reading the web"
        "work" -> if (writing) "updating todos" else "checking todos"
        "agent" -> "working with a worker"
        "receipt" -> "rereading a source"
        "shell" -> "running a command"
        else -> "working"
    }
    val triggerWords get() = when (triggers.firstOrNull()) {
        "mail" -> "from mail"
        "todo" -> "from your todos"
        "result" -> "a result came back"
        "recovery" -> "recovering"
        else -> null
    }
}

private data class OwnerWork(val phase: Phase, val ahead: Int)

private data class Sample(
    val at: Instant, val phase: Phase, val until: Instant?, val reason: String?,
    val draining: Boolean, val work: WorkSample?, val owner: OwnerWork?,
    val workers: Int, val owed: List<Route.Message?>, val chat: String,
) {
    val statusWords get() = when (phase) {
        Phase.PAUSED -> if (draining) "pausing" else "paused"
        Phase.STANDBY -> if (reason == "quota") {
            "out of quota" + (until?.let { " · reset reported ${shortTime(it)}" } ?: "")
        } else "can't reach the model" + (until?.let { " · next try ${shortTime(it)}" } ?: "")
        Phase.RETRYING -> "next try ${shortTime(checkNotNull(until))}"
        else -> ""
    }

    val tailWords get() = when (owner?.phase) {
        Phase.WORKING -> work?.takeIf { it.forOwner }?.words ?: "working"
        Phase.QUEUED -> if (owner.ahead > 0 || work != null) "received · after current work" else "received"
        Phase.STANDBY, Phase.RETRYING, Phase.PAUSED -> statusWords
        else -> null
    }

    companion object {
        fun decode(json: JSONObject): Sample = with(json) {
            require(keys().asSequence().toSet() == setOf("as_of", "state", "until", "reason", "draining", "work", "you", "queued", "workers", "owed", "chat"))
            val phase = Phase.valueOf(getString("state").uppercase())
            val until = string("until")?.let(Instant::parse)
            val reason = string("reason")
            require(if (phase == Phase.STANDBY) reason in setOf("quota", "unavailable") else reason == null)
            require(phase != Phase.RETRYING || until != null)
            val work = optJSONObject("work")?.let {
                val triggers = it.getJSONArray("triggers")
                val family = it.string("activity")
                val mode = it.string("mode")
                require(if (family == null) mode == null else mode in setOf("read", "write"))
                WorkSample(Instant.parse(it.getString("since")), List(triggers.length()) { i -> triggers.getString(i) },
                    family, mode == "write")
            }
            val draining = getBoolean("draining")
            require(phase == Phase.PAUSED || work == null || phase == Phase.WORKING)
            require(phase != Phase.WORKING || work != null)
            require(draining == (phase == Phase.PAUSED && work != null))
            val owner = optJSONObject("you")?.let {
                val state = Phase.valueOf(it.getString("state").uppercase())
                val ahead = it.getInt("ahead")
                require(state != Phase.IDLE && ahead >= 0)
                OwnerWork(state, ahead)
            }
            val queued = getJSONObject("queued")
            val workers = getInt("workers")
            require(queued.getInt("you") >= 0 && queued.getInt("other") >= 0 && workers >= 0)
            val owed = getJSONArray("owed").objects().map {
                when (it.getString("kind")) {
                    "google" -> {
                        require(it.isNull("href"))
                        null
                    }
                    "approval", "owner_input" -> {
                        val href = it.getString("href")
                        val id = href.removePrefix("/m/")
                        require(href == "/m/$id" && canonicalUuid(id))
                        Route.Message(id)
                    }
                    else -> throw IllegalArgumentException("invalid owed kind")
                }
            }
            Sample(Instant.parse(getString("as_of")), phase, until, reason, draining, work, owner,
                workers, owed, getString("chat"))
        }
    }
}

internal data class PresenceTail(
    val words: String,
    val shape: PresenceMark,
    val started: Long? = null,
    val frozen: Long? = null,
    val lastHeard: String? = null,
) {
    val mark get() = if (frozen == null && lastHeard == null) shape else PresenceMark.NONE
}

internal class Presence(private val receiptPending: () -> Boolean) {
    var tail by mutableStateOf<PresenceTail?>(null)
        private set
    var handoff by mutableStateOf<String?>(null)
        private set
    var beat by mutableLongStateOf(0L)
        private set
    var stale by mutableStateOf(false)
        private set
    var announcement by mutableStateOf("")
        private set
    private var sample by mutableStateOf<Sample?>(null)
    private var lastHeard: Instant? = null
    private var ownerHeard: Instant? = null
    private var knownStart: Long? = null
    private var etag: String? = null
    private var unsupported = false
    private var failures = 0
    private var pairedFailures = 0
    private var refreshAll = false
    private var receiptEpoch = 0L
    private val wake = Channel<Unit>(Channel.CONFLATED)
    private val unpaired = mutableSetOf<String>()

    val hasReading get() = sample != null && !stale
    val mark get() = when {
        stale -> PresenceMark.NONE
        sample?.phase == Phase.PAUSED -> PresenceMark.REST
        sample?.owed?.isNotEmpty() == true -> PresenceMark.OWED
        sample?.work?.forOwner == true -> PresenceMark.OWNER
        sample?.phase in setOf(Phase.STANDBY, Phase.RETRYING) -> PresenceMark.REST
        sample?.work != null || (sample?.workers ?: 0) > 0 -> PresenceMark.QUIET
        sample?.owner?.phase == Phase.QUEUED && !receiptPending() -> PresenceMark.RECEIVED
        else -> PresenceMark.NONE
    }
    val legend get() = when (mark) {
        PresenceMark.NONE -> if (stale) lastHeardWords(lastHeard) else ""
        PresenceMark.REST -> sample?.statusWords.orEmpty()
        PresenceMark.OWNER -> sample?.work?.words.orEmpty()
        PresenceMark.QUIET -> sample?.work?.let { work ->
            listOfNotNull(work.triggerWords, work.words).joinToString(" · ")
        } ?: sample?.workers?.let { if (it == 1) "1 worker running" else "$it workers running" }.orEmpty()
        PresenceMark.OWED -> "waiting on you"
        PresenceMark.RECEIVED -> ""
    }
    val description get() = when (mark) {
        PresenceMark.NONE -> legend
        PresenceMark.OWNER -> "jarvis is $legend for you"
        PresenceMark.RECEIVED -> "jarvis has received your message"
        PresenceMark.OWED -> "jarvis is waiting on you"
        PresenceMark.REST -> when (sample?.phase) {
            Phase.PAUSED -> "jarvis is $legend"
            Phase.STANDBY -> if (sample?.reason == "quota") "jarvis is $legend" else "jarvis $legend"
            else -> "jarvis will try again at ${sample?.until?.let(::shortTime).orEmpty()}"
        }
        PresenceMark.QUIET -> sample?.work?.let {
            "jarvis is ${it.words}" + (it.triggerWords?.let { trigger -> " · $trigger" } ?: "")
        } ?: if (sample?.workers == 1) "1 worker is running" else "${sample?.workers} workers are running"
    }

    fun nextOwed(current: Route): Route.Message? {
        val owed = sample?.owed.orEmpty()
        val next = owed.indexOfFirst { it == current } + 1
        return owed.getOrNull(if (next < owed.size) next else 0)
    }

    private fun announce(words: String) {
        announcement = if (announcement == words) "${words}\u200b" else words
    }

    fun accepted() {
        receiptEpoch++
        handoff = null
        if (hasReading) tail = PresenceTail("received", PresenceMark.RECEIVED)
        announce("received.")
        requestChat()
    }

    fun requestChat(reload: Boolean = false) {
        if (reload) {
            unsupported = false
            refreshAll = true
        }
        wake.trySend(Unit)
    }

    private fun markStale() {
        stale = true
        tail = tail?.let { it.copy(frozen = it.frozen ?: elapsedRealtime(), lastHeard = lastHeardWords(lastHeard)) }
    }

    private suspend fun confirm(api: HomeApi, history: ChatHistory): Sample? {
        if (unsupported) return null
        val headers = etag?.let { mapOf("If-None-Match" to it) }.orEmpty()
        val (code, payload, tag) = try {
            withContext(Dispatchers.IO) {
                api.request("/api/presence", headers = headers, retryAuthentication = false, timeoutMillis = readMillis)
                    .use { response ->
                        val decoded = if (response.code == 200) Sample.decode(response.json()) else null
                        Triple(response.code, decoded, response.header("ETag"))
                    }
            }
        } catch (signedOut: SignInRequired) {
            history.rejectAccess(signedOut)
            markStale()
            return null
        } catch (_: IOException) {
            null
        } catch (_: JSONException) {
            null
        } catch (_: DateTimeException) {
            null
        } catch (_: IllegalArgumentException) {
            null
        } ?: Triple(0, null, null)
        val checked = when (code) {
            304 -> sample
            200 -> payload?.takeIf { tag != null && tag.startsWith('"') && tag.endsWith('"') }?.also { etag = tag }
            404 -> {
                unsupported = true
                etag = null
                sample = null
                knownStart = null
                tail = null
                stale = false
                announcement = ""
                failures = 0
                pairedFailures = 0
                unpaired.clear()
                return null
            }
            else -> null
        }
        if (checked == null) {
            if (++failures >= 3) markStale()
            return null
        }
        if (checked.work?.since != sample?.work?.since) {
            knownStart = checked.work?.let { elapsedRealtime() - Duration.between(it.since, checked.at).toMillis().coerceAtLeast(0) }
        }
        if (sample?.phase != checked.phase) {
            when (checked.phase) {
                Phase.STANDBY -> announce(checked.statusWords.substringBefore(" · "))
                Phase.RETRYING -> announce("retrying")
                Phase.PAUSED -> announce("paused")
                else -> Unit
            }
        }
        failures = 0
        stale = false
        lastHeard = Instant.now()
        sample = checked
        beat++
        return checked
    }

    suspend fun poll(api: HomeApi, history: ChatHistory, page: suspend (String?, Long?) -> ChatPage) {
        unsupported = false
        var readVisit: Int? = null
        var pairedToken: String? = null
        while (true) {
            val began = elapsedRealtime()
            val sampledEpoch = receiptEpoch
            val checked = confirm(api, history)
            val settling = checked != null && checked.owner == null && tail != null && sampledEpoch == receiptEpoch && !receiptPending()
            if (settling) tail = tail?.let { it.copy(frozen = it.frozen ?: elapsedRealtime()) }
            if (checked?.owner != null && sampledEpoch == receiptEpoch && !receiptPending()) {
                handoff = null
                val hasOwnerWork = checked.work?.forOwner == true
                val shape = when (checked.owner.phase) {
                    Phase.QUEUED -> PresenceMark.RECEIVED
                    Phase.WORKING -> if (hasOwnerWork) PresenceMark.OWNER else PresenceMark.REST
                    else -> PresenceMark.REST
                }
                val start = knownStart.takeIf { hasOwnerWork && checked.owner.phase in setOf(Phase.WORKING, Phase.PAUSED) }
                tail = checked.tailWords?.let { PresenceTail(it, shape, start) }
                ownerHeard = lastHeard
                pairedFailures = 0
            }
            val visit = history.visit
            val revisit = refreshAll || readVisit != visit
            val tokenChanged = checked != null && checked.chat != pairedToken
            refreshAll = false
            val paired = history.refresh(revisit, recheckRetained = tokenChanged) { before ->
                page(before, readMillis)
            }
            var arrivals = emptySet<String>()
            if (paired) {
                readVisit = visit
                if (checked != null) pairedToken = checked.chat
                val read = checkNotNull(history.latest.data)
                arrivals = read.arrivals
                unpaired += arrivals
                if (checked != null && sampledEpoch == receiptEpoch) {
                    pairedFailures = 0
                    if (checked.owner == null) {
                        if (tail != null) handoff = read.finals.lastOrNull { it in unpaired }
                        tail = null
                        unpaired.clear()
                    } else if (arrivals.isEmpty()) {
                        unpaired.clear()
                    }
                }
            } else {
                if (revisit) refreshAll = true
                if (history.latest.signedOut) markStale()
                else if (settling && sampledEpoch == receiptEpoch && ++pairedFailures >= 3) tail = tail?.copy(lastHeard = lastHeardWords(ownerHeard))
            }
            if (arrivals.isEmpty() || unsupported) {
                withTimeoutOrNull((tickMillis - elapsedRealtime() + began).coerceAtLeast(0)) { wake.receive() }
            }
        }
    }
}

@Composable
internal fun ObservePresence(
    api: HomeApi, presence: Presence, history: ChatHistory, page: suspend (String?, Long?) -> ChatPage,
) {
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle, api, presence, history, page) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) { presence.poll(api, history, page) }
    }
}
