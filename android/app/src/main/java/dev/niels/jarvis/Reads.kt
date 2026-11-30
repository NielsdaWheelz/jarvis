package dev.niels.jarvis

import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import java.io.IOException
import java.time.DateTimeException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.time.temporal.ChronoUnit
import kotlin.math.abs
import kotlinx.coroutines.delay
import org.commonmark.node.FencedCodeBlock
import org.commonmark.node.IndentedCodeBlock
import org.json.JSONException

/** the one record of authority: a refused read reports here, and the page reads "signed out" or "update". */
internal val LocalHistory = staticCompositionLocalOf<ChatHistory> { error("no history") }

/** the foot's status words for a failed hand-off outside the app; null clears them. */
internal val LocalProblem = staticCompositionLocalOf<MutableState<String?>> { error("no foot") }

/** presence's owed rows, titled, for hours and the docket alike. */
internal val LocalOwed = compositionLocalOf<List<OwedRow>> { error("no owed rows") }

/** a read keeps its last success across transient failures. only a successful read restores lost authority. */
internal class ReadState<T> {
    var data by mutableStateOf<T?>(null)
        private set
    var checked by mutableStateOf<Instant?>(null)
        private set
    val received get() = checked != null
    var failure by mutableStateOf<Exception?>(null)
        private set
    /** the shell's words for [failure]; a unit with its own words for a kind (drive) reads [failure]. */
    var error by mutableStateOf<String?>(null)
        private set
    /** a retry can succeed: no answer, a 5xx, and on drive a stale cursor or version (409) and a rate limit (429). */
    var retryable by mutableStateOf(false)
        private set
    val settled get() = received || error != null
    val signedOut get() = failure is SignInRequired
    val authorityLost get() = signedOut || failure is ViewerUpdateRequired
    private var attempt by mutableIntStateOf(0)

    fun retry() { attempt++ }

    fun reject(refusal: IOException) {
        error = when (refusal) {
            is SignInRequired -> "signed out"
            is ViewerUpdateRequired -> UpdateViewerMessage
            else -> throw refusal
        }
        failure = refusal
        data = null
        checked = null
        retryable = false
    }

    suspend fun refresh(read: suspend () -> T?, refuse: suspend (IOException) -> Unit): Boolean {
        val problem: Exception = try {
            data = read()
            checked = Instant.now()
            failure = null
            error = null
            retryable = false
            return true
        } catch (_: ChatPageDeferred) {
            return false
        } catch (refusal: SignInRequired) {
            refusal
        } catch (refusal: ViewerUpdateRequired) {
            refusal
        } catch (e: IOException) {
            e
        } catch (e: JSONException) {
            e
        } catch (e: DateTimeException) {
            e
        } catch (e: IllegalArgumentException) {
            e
        }
        if (problem is SignInRequired || problem is ViewerUpdateRequired) {
            refuse(problem as IOException)
            return false
        }
        if (authorityLost) return false
        val status = (problem as? HttpFailure)?.status ?: (problem as? DriveFailure)?.status
        // a parse refusal: org.json, java.time, a decoder's require, or one of those wrapped as an IOException's cause.
        val unusable = (status != null && status < 500) || problem !is IOException ||
            problem.cause is JSONException || problem.cause is DateTimeException
        failure = problem
        error = when {
            problem is DriveFailure && status == 502 && problem.code == "drive_unavailable" -> "google drive did not answer"
            unusable -> "jarvis sent an answer this phone cannot use"
            else -> "jarvis did not answer"
        }
        retryable = !unusable || (problem is DriveFailure && status in listOf(409, 429))
        return false
    }

    /** poll: null reads once per key, reload and retry; false reads nothing; true reads now and every 3s. */
    @Composable
    fun load(key: Any, reload: Pair<Int, Int>, poll: Boolean? = null, read: suspend () -> T?) {
        val history = LocalHistory.current
        LaunchedEffect(this, key, reload, attempt, poll) {
            if (poll == false) return@LaunchedEffect
            while (true) {
                var refused = false
                refresh(read) {
                    refused = true
                    data = null
                    checked = null
                    failure = null
                    error = null
                    retryable = false
                    history.rejectAccess(it)
                }
                if (refused || poll != true) break
                delay(3_000)
            }
        }
    }

    /** first-load words, or a failure's words with "checked" and, where a retry can succeed and nothing polls, again. */
    @Composable
    fun status(opening: String, polled: Boolean = false, modifier: Modifier = Modifier) {
        val problem = error
        if (problem != null && !authorityLost) Row(modifier, verticalAlignment = Alignment.CenterVertically) {
            BodyWords(problem + (checked?.let { " · checked ${at(it)}" } ?: ""), Modifier.weight(1f, fill = false))
            if (!polled && retryable) SortButton(Sort.Again, "try again", ::retry)
        } else if (!received && problem == null && opening.isNotEmpty()) BodyWords(opening, modifier)
    }
}

@Composable
private fun BodyWords(words: String, modifier: Modifier) = BasicText(words, modifier, type.murmur)

/**
 * an owed row as hours and the docket show it. [title] is `a reply` until its message is read; [stamp] is null until
 * then. [label] is the row's spoken form. [problem] is the title read's failure, [retry] its `again` where a retry
 * can succeed; a 404 leaves the row not [available], and not pressable.
 */
internal data class OwedRow(
    val id: String,
    val title: String,
    val stamp: String?,
    val label: String,
    val problem: String?,
    val retry: (() -> Unit)?,
    val available: Boolean,
)

/**
 * presence's owed messages, titled from [ChatHistory.rows] when loaded, else from one `GET /api/messages/{id}` per
 * id, read once per authorization. [OwedRow.label] always opens with
 * `needs a reply`, so the docket can insert its `{i} of {N}` after that prefix.
 */
@Composable
internal fun owedRows(presence: Presence, history: ChatHistory, api: HomeApi): List<OwedRow> {
    // titles read under a lost authority go with it, as the history's rows do; none is read while it is lost.
    val reads = remember(history.authorizationEpoch) { mutableMapOf<String, ReadState<ChatMessage>>() }
    val ids = presence.owed
    // The first presence answer precedes its paired history read. Consult that projection before fetching a title.
    if (history.latest.settled && !history.latest.authorityLost) for (id in ids) if (history.rows.none { it.id == id }) key(id) {
        reads.getOrPut(id, ::ReadState).load(id, 0 to 0) { api.read("/api/messages/$id")?.let(::ChatMessage) }
    }
    return ids.map { id ->
        val read = reads[id]
        val message = history.rows.firstOrNull { it.id == id } ?: read?.data
        if (message != null) {
            val title = replyTitle(message)
            val stamp = stamp(message.stamp.at)
            OwedRow(id, title, stamp, "needs a reply, ${stamp(message.stamp.at, spoken = true)}: ${title.replace(" · ", ", ")}",
                null, null, true)
        } else {
            val gone = read?.received == true
            val problem = if (gone) "this message is no longer available" else read?.error?.takeUnless { read.authorityLost }
            OwedRow(id, "a reply", null, problem?.let { "needs a reply, $it" } ?: "needs a reply", problem,
                read?.takeIf { it.retryable }?.let { it::retry }, !gone)
        }
    }
}

internal fun replyTitle(message: ChatMessage): String =
    plainTitle(message.json.string("text").orEmpty()).ifEmpty { message.block?.heading ?: "a reply" }

/** the first nonblank line of [text] as plain text: markdown marks dropped, every link's text kept. */
internal fun plainTitle(text: String): String {
    for (block in MessageDocument(text).root.children) {
        val plain = when (block) {
            is FencedCodeBlock -> block.literal
            is IndentedCodeBlock -> block.literal
            else -> plainText(block)
        }
        plain.lineSequence().map(String::trim).firstOrNull(String::isNotEmpty)?.let { return it }
    }
    return ""
}

/**
 * a result's server label as plain text. the server keeps a line's first 120 characters (native_journal.py:1722), so
 * a label of that length may end inside a link the parser then reads as literal text: that tail keeps its words and
 * loses its marks. a shorter label, or brackets anywhere but the cut end, are left as written.
 */
internal fun labelTitle(label: String): String {
    val plain = plainTitle(label)
    if (label.codePointCount(0, label.length) < 120) return plain
    return openLink.replace(plain, "$1")
}

private val openLink = Regex("""\[([^\[\]]*)(?:]\([^)]*|])?$""")

/** a hand-off outside the app; [destination] names it in the foot's words if nothing can open it. */
internal fun openOutside(context: Context, uri: Uri, destination: String, report: (String?) -> Unit) {
    try {
        context.startActivity(Intent(Intent.ACTION_VIEW, uri))
        report(null)
    } catch (_: ActivityNotFoundException) {
        report("could not open $destination")
    }
}

internal fun copyLink(context: Context, route: Route) {
    context.getSystemService(ClipboardManager::class.java)
        .setPrimaryClip(ClipData.newPlainText("jarvis link", Routes.url(route).toString()))
}

// the shell's times (shell/copy.md, times and dates): 24-hour, device zone, built from date parts. spoken, a month
// is whole.

private val months = listOf("january", "february", "march", "april", "may", "june", "july", "august", "september",
    "october", "november", "december")

private fun month(date: LocalDate, spoken: Boolean) = months[date.monthValue - 1].let { if (spoken) it else it.take(3) }

private fun day(date: LocalDate, spoken: Boolean, year: Boolean) =
    "${date.dayOfMonth} ${month(date, spoken)}" + if (year) " ${date.year}" else ""

private fun local(at: Instant) = at.atZone(ZoneId.systemDefault())

private fun today() = LocalDate.now(ZoneId.systemDefault())

/** `HH:mm`: a time under its own day head. */
internal fun clock(at: Instant, zone: ZoneId = ZoneId.systemDefault()): String = at.atZone(zone).let { "${it.hour.toString().padStart(2, '0')}:${it.minute.toString().padStart(2, '0')}" }

/** an instant a claim rests on: today its clock, else its date and clock, with a year 180 days or more away. */
internal fun at(at: Instant, spoken: Boolean = false): String {
    val date = local(at).toLocalDate()
    val today = today()
    if (date == today) return clock(at)
    return "${day(date, spoken, abs(ChronoUnit.DAYS.between(today, date)) >= 180)} ${clock(at)}"
}

/** a past moment in a list: today its clock, else its date, with a year in another year. */
internal fun stamp(at: Instant, spoken: Boolean = false, zone: ZoneId = ZoneId.systemDefault()): String {
    val date = at.atZone(zone).toLocalDate()
    val today = LocalDate.now(zone)
    return if (date == today) clock(at, zone) else day(date, spoken, date.year != today.year)
}

/** a todo's civil date: today, tomorrow, a weekday two to six days ahead, else its date. */
internal fun due(date: LocalDate, today: LocalDate = today(), spoken: Boolean = false): String {
    val ahead = ChronoUnit.DAYS.between(today, date)
    return when (ahead) {
        0L -> "today"
        1L -> "tomorrow"
        in 2L..6L -> date.dayOfWeek.name.lowercase()
        else -> day(date, spoken, date.year != today.year)
    }
}

/** `{weekday} d {month}`, with a year in another year. */
internal fun dayHead(date: LocalDate): String =
    "${date.dayOfWeek.name.lowercase()} ${day(date, true, date.year != today().year)}"

internal fun fullWhen(at: Instant): String = "${dayHead(local(at).toLocalDate())}, ${clock(at)}"

/** `m:ss`: a duration. */
internal fun elapsed(seconds: Long): String = "${seconds / 60}:${(seconds % 60).toString().padStart(2, '0')}"
