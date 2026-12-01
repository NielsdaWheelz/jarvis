package dev.niels.jarvis

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.net.Uri
import android.os.Build
import android.os.RemoteException
import android.os.ext.SdkExtensions
import android.util.Size
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.unit.dp
import androidx.core.content.FileProvider
import androidx.pdf.PdfPasswordException
import androidx.pdf.SandboxedPdfLoader
import java.io.File
import java.io.IOException
import java.io.OutputStream
import java.time.DateTimeException
import java.time.Instant
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneId
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter
import java.util.UUID
import kotlin.math.ceil
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.awaitCancellation
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONException
import org.json.JSONObject

private const val maxPreviewBytes = 100L * 1024 * 1024

class VerifiedFileProvider : FileProvider(R.xml.file_paths) {
    override fun onCreate(): Boolean {
        context?.cacheDir?.resolve("verified")?.deleteRecursively()
        return super.onCreate()
    }
}

internal const val folderMime = "application/vnd.google-apps.folder"

private val previewTypes = setOf("application/pdf", "image/png", "image/jpeg", "image/gif", "image/webp")

/** a mime's kind (shelf copy, forms): the caps' three to five letters, and the word spoken for it. */
internal fun kindOf(mime: String?): Pair<String, String> = when {
    mime == folderMime -> "dir" to "folder"
    mime == "application/pdf" -> "pdf" to "pdf"
    mime in setOf(
        "application/vnd.google-apps.document", "application/msword",
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "application/vnd.oasis.opendocument.text",
    ) -> "doc" to "document"
    mime in setOf(
        "application/vnd.google-apps.spreadsheet", "application/vnd.ms-excel",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", "application/vnd.oasis.opendocument.spreadsheet",
        "text/csv",
    ) -> "sheet" to "sheet"
    mime in setOf(
        "application/vnd.google-apps.presentation", "application/vnd.ms-powerpoint",
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/vnd.oasis.opendocument.presentation",
    ) -> "deck" to "slides"
    mime?.startsWith("image/") == true -> "img" to "image"
    mime?.startsWith("text/") == true -> "txt" to "text"
    else -> "file" to "file"
}

/** an upload's short status: the shelf's pending rows and the conversation's `file` apparatus. */
internal fun originStatus(row: JSONObject): String = when (row.string("state")) {
    "created" -> "in drive, unverified"
    "uncertain" -> "drive may have it"
    "filed" -> "in drive"
    "unavailable" -> if (row.string("disposition") == "historical_deleted") "deleted" else "unavailable"
    else -> "only on jarvis"
}

// the upload plate's long status.
private fun originStatusLong(row: JSONObject): String = when (row.string("state")) {
    "created" -> "in drive; jarvis has not verified the copy"
    "uncertain" -> "on jarvis; drive may also have a copy"
    "filed" -> ""
    "unavailable" -> when (row.string("disposition")) {
        "historical_deleted" -> "this upload was deleted"
        "abandoned_uncertain" -> "jarvis no longer keeps this upload; drive may have a copy"
        "abandoned" -> "jarvis no longer keeps this upload"
        else -> "this upload is unavailable"
    }
    else -> "only on jarvis; not in drive yet"
}

private const val TryAgain = "try again"

/**
 * a failed read's words (shelf copy, drive problems; shell copy, failed reads) and the spoken label of its `again`,
 * null where a retry cannot succeed. [answered] is the phone's clock when the failure came, for a rate limit's end.
 */
internal fun driveProblem(
    error: Exception, checked: Instant?, answered: Instant, folder: Boolean = false, find: Boolean = false,
): Pair<String, String?> {
    val kept = checked?.let { " · checked ${at(it)}" }.orEmpty()
    val failure = error as? DriveFailure
    return when (failure?.code) {
        "drive_disconnected" -> "google drive is not connected to jarvis" to null
        "drive_inaccessible" -> "this ${if (folder) "folder" else "file"} is gone from drive, or jarvis has no access to it" to null
        "drive_invalid_input" -> (if (find) "drive cannot search for these words" else "this drive address is not valid") to null
        "drive_preview_too_large" -> "too large to show here (over 100 mib)" to null
        "drive_preview_unsupported" -> "this file has no preview here" to null
        "drive_rate_limited" -> {
            val seconds = failure.retryAfter?.toLongOrNull()
            // rounded up to the minute, so the time shown has not already passed.
            val until = seconds?.let { answered.plusSeconds(it + 59).epochSecond / 60 * 60 }?.let(Instant::ofEpochSecond)
            (if (until == null) "drive is limiting requests" else "drive is limiting requests until ${at(until)}") + kept to TryAgain
        }
        "drive_version_changed" -> "the file changed while it was opening$kept" to TryAgain
        "drive_cursor_stale" -> "the listing is out of date$kept" to "start the listing over"
        "drive_unavailable" -> "google drive did not answer$kept" to TryAgain
        else -> (error.readWords + kept) to TryAgain.takeUnless { error.unusableRead }
    }
}

/** a failed read's words where it happened, then `again` where a retry can succeed and the read is not polled. */
@Composable
internal fun Trouble(error: Exception, checked: Instant?, again: () -> Unit, folder: Boolean = false, find: Boolean = false, polled: Boolean = false) {
    // sign-in and update are the page's to say (shell copy).
    if (error is SignInRequired || error is ViewerUpdateRequired) return
    val answered = remember(error) { Instant.now() }
    val (words, label) = driveProblem(error, checked, answered, folder, find)
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        Note(words, Modifier.weight(1f))
        if (label != null && !polled) SortButton(Sort.Again, label, again)
    }
}

/** a read drive answers: its first load is `asking drive`; its failures are drive's words. */
@Composable
internal fun <T> ReadState<T>.driveStatus(folder: Boolean = false, polled: Boolean = false) {
    val failure = failure
    if (failure != null) Trouble(failure, checked, { retry() }, folder = folder, polled = polled)
    else status("asking drive", polled)
}

/** murmur: a plate's note, a failure's words, first load. */
@Composable
internal fun Note(words: String, modifier: Modifier = Modifier, spoken: String? = null) {
    BasicText(words, if (spoken == null) modifier else modifier.semantics { contentDescription = spoken }, type.murmur)
}

/** a plate's or row's caps: kind at the start, a time or state at the end. */
@Composable
internal fun Caps(start: String, end: String? = null, spoken: String? = null) {
    Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        BasicText(start, Modifier.weight(1f).then(if (spoken == null) Modifier else Modifier.semantics { contentDescription = spoken }), type.caps)
        if (end != null) BasicText(end, style = type.caps)
    }
}

// a plate's title. with a [link] its long press copies that address.
@Composable
private fun Title(name: String, link: Route? = null) {
    if (link == null) {
        BasicText(name, Modifier.fillMaxWidth().semantics { heading() }, type.title)
    } else {
        val context = LocalContext.current
        Pressable(name, {}, Modifier.fillMaxWidth(), copyLink = { copyLink(context, link) }) {
            BasicText(name, Modifier.align(Alignment.CenterStart), type.title)
        }
    }
}

private val sheetPadding = PaddingValues(start = Gutter, end = 20.dp, top = 8.dp, bottom = 16.dp)

// the shell's plate, its content scrolling inside it, set in from the leaf's edges.
@Composable
private fun Sheet(kind: String, name: String?, keys: @Composable RowScope.() -> Unit, content: @Composable ColumnScope.() -> Unit) {
    Plate(kind, name, LocalDismissPlate.current, keys) {
        Column(
            Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(sheetPadding),
            verticalArrangement = Arrangement.spacedBy(4.dp), content = content,
        )
    }
}

/** every plate but a message's (spec §7). its kind is the route's until its read knows better. */
@Composable
internal fun PlateFor(route: Route, nav: Nav, api: HomeApi, reload: Pair<Int, Int>) {
    when (route) {
        is Route.Source -> SourcePlate(route, nav, api, reload)
        is Route.Table -> TablePlate(route, nav, api, reload)
        is Route.Artifact -> WorkPlate(route, nav, api, reload)
        is Route.DriveFile -> DrivePlate(route, nav, api, reload)
        is Route.File -> UploadPlate(route, nav, api, reload)
        else -> Unit
    }
}

// the source

@Composable
private fun SourcePlate(route: Route.Source, nav: Nav, api: HomeApi, reload: Pair<Int, Int>) {
    val context = LocalContext.current
    val (_, problem) = LocalProblem.current
    val path = "/api/messages/${route.reply}/sources/${route.slot}"
    val read = remember(path) { ReadState<JSONObject>() }
    read.load(path, reload) {
        api.read(path)?.also { found ->
            if (found.string("state") == "available" && found.string("kind") != "nexus") {
                Instant.parse(found.getString("observed_at"))
                found.objects("segments").forEach { it.string("observed_at")?.let(Instant::parse) }
            }
        }
    }
    val nexus = read.data?.takeIf { it.string("kind") == "nexus" }
    if (nexus != null) {
        Sheet("source", nexus.string("title"), keys = {}) {
            if (read.error != null) read.status("checking this source")
            else {
                when (val state = nexus.string("state")) {
                    "exact", "changed_location" -> {
                        if (state == "changed_location") Note("the cited location has changed")
                        val label = if (state == "exact") "open ${nexus.string("location_label") ?: "source"}" else "open work"
                        val href = nexus.string("href")?.let(Uri::parse)?.takeIf {
                            it.scheme == "https" && !it.host.isNullOrEmpty() && it.userInfo == null
                        }
                        if (href != null) WordButton(label, { openOutside(context, href, "nexus", problem) },
                            label = listOfNotNull(label, nexus.string("title"), "in nexus").joinToString(", "))
                        if (nexus.optBoolean("can_file")) NexusFiling(path + "/filing", api)
                    }
                    "temporary_failure" -> {
                        Note("couldn’t check this source")
                        WordButton("retry", read::retry)
                    }
                    else -> Note("source unavailable under current access")
                }
            }
        }
        return
    }
    val source = read.data?.takeIf { it.string("state") == "available" }
    val mail = source?.string("kind") == "mail"
    val fields = source?.objects("fields").orEmpty().map { it.getString("label") to it.getString("value") }
    fun field(label: String) = fields.firstOrNull { it.first == label }?.second
    val title = source?.let { if (mail) field("subject") ?: "no subject" else field("title") ?: "untitled event" }
    val original = source?.string("original_url")?.let(Uri::parse)?.takeIf {
        it.scheme == "https" && it.userInfo == null && it.host == (if (mail) "mail.google.com" else "calendar.google.com")
    }
    Sheet("source", title, keys = {
        if (original != null) SortButton(
            Sort.Exit, if (mail) "open the current message in gmail" else "open the current event in calendar",
            { openOutside(context, original, if (mail) "gmail" else "calendar", problem) },
        )
    }) {
        when {
            read.received && (read.data == null || source == null) -> Note("source unavailable")
            source == null -> read.status("opening this source")
            else -> {
                if (read.error != null) read.status("opening this source")
                SourceBody(route.slot, source, mail, fields, title!!)
                for (file in source.objects("downloads")) {
                    val url = file.string("url")?.let(Uri::parse)?.takeIf(::gmailFileDownload) ?: continue
                    WordButton("download ${file.getString("name")} (${file.getLong("size")} bytes)", { openOutside(context, url, "the browser", problem) })
                }
            }
        }
    }
}

@Composable
private fun NexusFiling(path: String, api: HomeApi) {
    val context = LocalContext.current
    val history = LocalHistory.current
    val preferences = remember(context) { context.getSharedPreferences("nexus-filing", Context.MODE_PRIVATE) }
    val scope = rememberCoroutineScope()
    var pending by remember(path) { mutableStateOf(preferences.getString(path, null)?.let(::JSONObject)) }
    var copy by remember(path) { mutableStateOf<String?>(null) }
    var destinations by remember(path) { mutableStateOf<JSONObject?>(null) }
    var undo by remember(path) { mutableStateOf<String?>(null) }
    var busy by remember(path) { mutableStateOf(false) }
    var accessChanged by remember(path) { mutableStateOf(false) }

    fun submit(command: JSONObject, shelf: String) {
        if (busy) return
        busy = true
        val saved = JSONObject().put("command", command).put("shelf", shelf)
        pending = saved
        destinations = null
        undo = null
        copy = "saving filing…"
        scope.launch {
            try {
                val recorded = withContext(Dispatchers.IO) { preferences.edit().putString(path, saved.toString()).commit() }
                if (!recorded) throw IOException("could not save filing")
                val id = command.getString("command_id")
                val words = try {
                    val receipt = api.ownerCommand(path, command.toString())
                    if (receipt.string("command_id") != id || receipt.string("operation") != command.string("operation")) {
                        throw IOException("unknown filing receipt")
                    }
                    val outcome = receipt.getJSONObject("outcome")
                    val result = outcome.getString("result")
                    val name = outcome.string("library_name") ?: shelf
                    val words = when (result) {
                        "inserted" -> "saved to $name"
                        "already_present" -> "already in $name"
                        "removed" -> "removed from $name"
                        "already_absent" -> "already out of $name"
                        "undone" -> "filing undone"
                        else -> throw IOException("unknown filing outcome")
                    }
                    if (receipt.optBoolean("undo_eligible")) undo = id
                    val included = result == "inserted" || result == "already_present"
                    words + when (receipt.opt("currently_included")) {
                        true -> if (included) "" else " · currently in this library"
                        false -> if (included) " · currently out of this library" else ""
                        else -> " · current placement unchecked"
                    }
                } catch (error: OwnerCommandRefused) {
                    when {
                        error.detail == "invalid_filing_gesture" -> "jarvis rejected this filing request. reload to try again"
                        error.status == 409 -> "the shelf changed. check current destinations"
                        else -> "nexus refused this filing"
                    }
                }
                withContext(NonCancellable) {
                    if (!withContext(Dispatchers.IO) { preferences.edit().remove(path).commit() }) {
                        undo = null
                        throw IOException("could not save receipt")
                    }
                    pending = null
                    copy = words
                }
            } catch (error: IOException) {
                accessChanged = error is FilingAccessChanged
                copy = if (accessChanged) "nexus access changed. the filing is saved for retry if access returns"
                    else "filing unconfirmed"
                if (error is SignInRequired || error is ViewerUpdateRequired) history.rejectAccess(error)
            } catch (_: JSONException) {
                copy = "filing unconfirmed"
            } finally {
                busy = false
            }
        }
    }

    WordButton(if (pending == null) "file a source" else "retry filing", {
        val saved = pending
        if (saved != null) submit(saved.getJSONObject("command"), saved.getString("shelf"))
        else {
            busy = true
            copy = "checking destinations…"
            undo = null
            scope.launch {
                try {
                    destinations = api.read(path)
                    copy = when {
                        destinations == null -> "filing is unavailable for this source"
                        destinations?.objects("destinations")?.any { it.optBoolean("can_manage") } == true -> "choose a destination"
                        else -> "no writable named libraries"
                    }
                } catch (error: IOException) {
                    destinations = null
                    copy = "couldn’t check destinations. try again"
                    if (error is SignInRequired || error is ViewerUpdateRequired) history.rejectAccess(error)
                } finally {
                    busy = false
                }
            }
        }
    }, enabled = !busy && !accessChanged)
    copy?.let { Note(it, Modifier.semantics { liveRegion = LiveRegionMode.Polite }) }
    destinations?.let { result ->
        for (shelf in result.objects("destinations").filter { it.optBoolean("can_manage") }) {
            val name = shelf.getString("name")
            val include = !shelf.getBoolean("included")
            val audience = if (shelf.string("audience") == "shared") "shared with library members" else "only you"
            val blocked = shelf.string("blocked")
            val words = "${if (include) "save to" else "remove from"} $name · $audience" +
                if (blocked == "FeedSubscription") " · kept by a subscription" else ""
            WordButton(words, {
                val guards = JSONObject().put("included", include)
                    .put("expected_order_revision", shelf.getString("order_revision"))
                if (include) guards.put("expected_removal_revision", result.getString("removal_revision"))
                submit(JSONObject().put("command_id", UUID.randomUUID().toString()).put("operation", "place")
                    .put("library_id", shelf.getString("library_id")).put("guards", guards), name)
            }, enabled = blocked == null && !busy)
        }
    }
    undo?.let { id ->
        WordButton("undo filing", {
            submit(JSONObject().put("command_id", UUID.randomUUID().toString())
                .put("operation", "undo_filing").put("original_command_id", id), "")
        }, enabled = !busy)
    }
}

@Composable
private fun SourceBody(slot: Int, source: JSONObject, mail: Boolean, fields: List<Pair<String, String>>, title: String) {
    val observed = Instant.parse(source.getString("observed_at"))
    val coverage = source.getJSONObject("coverage")
    val kind = if (mail) "mail" else "event"
    Caps("source $slot · $kind", "as of ${at(observed)}", spoken = "source $slot, $kind")
    Title(title)
    fun field(label: String) = fields.firstOrNull { it.first == label }?.second
    SelectionContainer {
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            val byline = if (mail) mailByline(field("from"), field("date")) else eventByline(field("start"), field("end"))
            if (byline != null) BasicText(byline, Modifier.semantics { contentDescription = byline.replace(" – ", " to ").replace("–", " to ") }, type.row)
            if (!mail) {
                listOfNotNull(field("start"), field("end")).mapNotNull { it.substringAfterLast(' ', "").ifEmpty { null } }
                    .filter { '/' in it || it == "UTC" }.distinct()
                    .forEach { BasicText("time zone · $it", style = type.row) }
            }
            val shown = if (mail) setOf("subject", "from", "date") else setOf("title", "start", "end")
            for ((label, value) in fields) {
                if (label in shown) continue
                if (label == "original start" || label == "updated in calendar") {
                    BasicText("$label · ${timeField(value)}", style = type.row)
                } else for (line in value.split('\n')) BasicText("$label · $line", style = type.row)
            }
        }
    }
    if (coverage.string("kind") == "preview") Note("jarvis has only the preview of this mail")
    val omissions = coverage.optJSONArray("omissions")
    for (i in 0 until (omissions?.length() ?: 0)) omission(omissions!!.getString(i), observed, mail)?.let { Note(it) }
    if (coverage.string("passage") == "missing") Note("exact passage unavailable")
    val segments = source.objects("segments")
    segments.forEachIndexed { index, segment ->
        val part = segment.getString("part")
        val digest = segment.getString("digest")
        val start = segment.getLong("start")
        key(part, digest, start) {
            val previous = segments.getOrNull(index - 1)?.takeIf { it.string("part") == part && it.string("digest") == digest }
            val gap = when {
                previous != null && previous.getLong("end") < start -> previous.getLong("end") + 1 to start
                previous == null && start > 0 && segments.none { it !== segment && it.string("part") == part && it.getLong("start") < start } -> 1L to start
                else -> null
            }
            if (gap != null) Note("jarvis did not fetch bytes ${gap.first}–${gap.second}", spoken = "jarvis did not fetch bytes ${gap.first} to ${gap.second}")
            val found = segment.string("observed_at")?.let(Instant::parse)
            if (found != null && at(found) != at(observed)) Note("as of ${at(found)}")
            Segment(segment)
        }
    }
    Note(if (mail) "as jarvis found it; gmail may have changed" else "as jarvis found it; the calendar may have changed")
}

private fun mailByline(from: String?, date: String?): String? {
    val sender = from?.let { Regex("""^\s*"?(.*?)"?\s*<[^>]*>\s*$""").find(it)?.groupValues?.get(1)?.ifBlank { null } ?: it }
    val sent = date?.let {
        try { fullWhen(ZonedDateTime.parse(it, DateTimeFormatter.RFC_1123_DATE_TIME).toInstant()) } catch (_: DateTimeException) { it }
    }
    return when {
        sender != null && sent != null -> "from $sender · $sent"
        sender != null -> "from $sender"
        else -> sent
    }
}

// an event's `{dateTime or date} {timeZone}`, as an instant or a civil date; null when it does not parse.
private fun eventWhen(value: String?): Any? {
    val time = value?.substringBefore(' ') ?: return null
    return try {
        if ('T' in time) OffsetDateTime.parse(time).toInstant() else LocalDate.parse(time)
    } catch (_: DateTimeException) {
        null
    }
}

private fun eventByline(start: String?, end: String?): String? {
    val from = eventWhen(start)
    val to = eventWhen(end)
    return when {
        from is Instant && to is Instant -> {
            val zone = ZoneId.systemDefault()
            if (from.atZone(zone).toLocalDate() == to.atZone(zone).toLocalDate()) "${fullWhen(from)}–${clock(to)}"
            else "${fullWhen(from)} – ${fullWhen(to)}"
        }
        from is LocalDate && to is LocalDate -> {
            val last = to.minusDays(1)
            if (last <= from) dayHead(from) else "${dayHead(from)} – ${dayHead(last)}"
        }
        else -> listOfNotNull(start, end).joinToString(" – ").ifEmpty { null }
    }
}

private fun timeField(value: String): String = when (val time = eventWhen(value)) {
    is Instant -> fullWhen(time)
    is LocalDate -> dayHead(time)
    else -> value
}

// coverage.omissions in the owner's words (shelf copy, source).
private fun omission(entry: String, observed: Instant, mail: Boolean): String? {
    if (entry.startsWith("observations at ")) {
        val times = entry.removePrefix("observations at ").split(", ").mapNotNull {
            try { at(Instant.parse(it)) } catch (_: DateTimeException) { null }
        }.distinct()
        return if (times.isEmpty() || times == listOf(at(observed))) null else "found at ${times.joinToString(", ")}"
    }
    val reason = entry.replace('_', ' ')
    return when {
        reason == "no message body was read" -> null
        reason == "metadata partial" -> "the mail's headers were not all fetched"
        reason == "some byte ranges were not read" -> "parts of this text were not fetched"
        reason == "decoded source text" -> "shown as the mail's source text"
        reason == "only thread membership was observed" -> "jarvis saw only that this mail is in its thread"
        reason == "conflicting filenames" -> "the file names differed between fetches and are left out"
        reason.startsWith("conflicting ") -> "the ${reason.removePrefix("conflicting ")} differed between fetches and is left out"
        reason == "unsupported or malformed part" || reason == "unsupported part" -> "some parts of this mail could not be decoded"
        reason == "provider or result size limit" || reason == "item exceeds result limit" -> "google returned only part of the result"
        reason == "provider policy omissions" -> "google left some search results out"
        reason == "repeated page token" || reason == "continuation size limit" -> "the search that found this mail did not finish"
        reason == "raw unavailable" -> "google did not supply the original mail"
        reason == "omitted thread members" -> "some mails in its thread were not listed"
        reason == "partial observation" -> "jarvis saw only part of this mail"
        reason == "calendar returned a partial result" -> "the calendar returned only part of the event"
        else -> "jarvis saw only part of this ${if (mail) "mail" else "event"}"
    }
}

/**
 * a segment's text, line endings made one. with a highlighted passage, the cited paragraph and the one after are
 * quoted, the passage washed, and the lines around them folded.
 */
@Composable
private fun Segment(segment: JSONObject) {
    val raw = segment.getString("text")
    fun plain(text: String) = text.replace("\r\n", "\n").replace('\r', '\n')
    val text = plain(raw)
    val passage = remember(segment) {
        segment.optJSONArray("highlight")?.let { range ->
            val start = range.getInt(0)
            val selected = raw.substring(start, range.getInt(1))
            val prefix = raw.substring(0, start)
            // Either half of CRLF selects the single displayed newline.
            val first = plain(if (selected.startsWith('\n')) prefix.removeSuffix("\r") else prefix).length
            first until first + plain(selected).length
        }
    }
    if (passage == null) {
        BasicText(text, style = type.body)
        return
    }
    val opens = text.lastIndexOf("\n\n", passage.first).let { if (it < 0) 0 else minOf(it + 2, passage.first) }
    val closes = text.indexOf("\n\n", passage.last).let { if (it < 0) text.length else it }
    val next = text.indexOfFirst(closes) { it != '\n' }
    val quoteEnd = if (next < 0) text.length else text.indexOf("\n\n", next).let { if (it < 0) text.length else it }
    val above = text.substring(0, opens).trimEnd('\n')
    val below = text.substring(quoteEnd).trimStart('\n')
    Fold(above)
    val wash = inks.wash
    BasicText(buildAnnotatedString {
        append(text.substring(opens, quoteEnd))
        addStyle(SpanStyle(background = wash), passage.first - opens, passage.last + 1 - opens)
    }, style = type.body)
    Fold(below)
}

private fun String.indexOfFirst(from: Int, predicate: (Char) -> Boolean): Int {
    for (i in from until length) if (predicate(this[i])) return i
    return -1
}

// lines not quoted, folded; they unfold in place.
@Composable
private fun Fold(text: String) {
    val lines = text.lines().count { it.isNotBlank() }
    if (lines == 0) return
    var open by rememberSaveable(text) { mutableStateOf(false) }
    val words = if (lines == 1) "1 line not quoted" else "$lines lines not quoted"
    Pressable(words, { open = !open }, Modifier.fillMaxWidth().semantics { stateDescription = if (open) "expanded" else "collapsed" }) {
        BasicText(words, Modifier.align(Alignment.CenterStart), type.murmur)
    }
    if (open) BasicText(text, style = type.body)
}

// the table

@Composable
private fun TablePlate(route: Route.Table, nav: Nav, api: HomeApi, reload: Pair<Int, Int>) {
    val path = "/api/messages/${route.message}"
    val read = remember(path) { ReadState<JSONObject>() }
    read.load(path, reload) { api.read(path)?.also { Instant.parse(it.getString("at")) } }
    val message = read.data
    val text = message?.getString("text")
    val markdown = remember(text) { text?.let(::MessageDocument) }
    val found = remember(markdown, route.source) { markdown?.resolve(route.source) }
    val table = (found as? TableSelection.Open)?.table
    val indexed = table?.let { markdown?.tables?.get(it) }
    val number = indexed?.first
    val canonical = indexed?.second
    if (canonical != null && canonical != route.source) LaunchedEffect(canonical) {
        nav.resolve(Route.Table(route.message, canonical))
    }
    Sheet("table", number?.toString(), keys = {}) {
        when {
            read.received && message == null -> Note("this message is no longer available")
            message == null -> read.status("opening this table")
            else -> {
                if (read.error != null) read.status("opening this table")
                val speaker = if (message.getString("role") == "owner") "you" else "jarvis"
                val sent = Instant.parse(message.getString("at"))
                if (table == null) {
                    val choices = (found as? TableSelection.Choose)?.choices.orEmpty()
                    if (choices.isEmpty()) Note("this table is not in its message")
                    else {
                        Note("the same table text occurs more than once. choose its location in the message.")
                        for ((source, before) in choices) {
                            val label = "lines ${source.lines}" + (before?.let { " · after $it" } ?: "")
                            Pressable(label, { nav.follow(Route.Table(route.message, source)) }, Modifier.fillMaxWidth()) {
                                BasicText(label, style = type.row)
                            }
                        }
                    }
                    Pressable("open message", { nav.resolve(Route.Message(route.message)) }, Modifier.fillMaxWidth()) {
                        BasicText("open message", style = type.row)
                    }
                } else {
                    Caps("table $number", "$speaker ${at(sent)}", spoken = "table $number, from $speaker, ${at(sent, spoken = true)}")
                    MarkdownTable(table, null, reader(message, { nav.follow(it, null) }))
                }
            }
        }
    }
}

// the work

internal data class Edition(
    val ref: DiscussionRef.Artifact, val title: String, val description: String?, val change: String?,
    val published: Instant?, val current: Boolean,
) {
    fun label(pin: String?, zone: ZoneId, spoken: Boolean = false) = listOfNotNull(
        (change ?: title).takeIf { spoken },
        published?.let { stamp(it, spoken, zone) } ?: "undated",
        pin?.let { "edition $it" },
        "current".takeIf { current },
    ).joinToString(if (spoken) ", " else " · ")
}

internal data class Work(val historyDigest: String?, val editions: List<Edition>) {
    fun pins(zone: ZoneId): Map<DiscussionRef.Artifact, String> {
        fun day(edition: Edition) = edition.published?.atZone(zone)?.toLocalDate()
        val counts = editions.groupingBy(::day).eachCount()
        if (counts.size == editions.size && null !in counts) return emptyMap()
        val sorted = editions.sortedBy { it.ref.revision }
        return buildMap {
            for ((i, edition) in sorted.withIndex()) {
                if (day(edition)?.let { counts.getValue(it) == 1 } == true) continue
                // The longest shared prefix occurs at either sorted neighbor, including editions on other days.
                val neighbors = listOfNotNull(sorted.getOrNull(i - 1)?.ref, sorted.getOrNull(i + 1)?.ref)
                put(edition.ref, edition.ref.pinAmong(neighbors))
            }
        }
    }
}

internal suspend fun HomeApi.work(slug: String): Work? {
    val data = read("/api/artifacts/$slug") ?: return null
    require(data.getString("slug") == slug)
    val current = data.getString("current")
    return Work(data.historyDigest(), data.getJSONArray("editions").objects().map {
        val revision = it.getString("rev")
        Edition(DiscussionRef.Artifact(slug, revision), it.getString("title"), it.string("description"),
            it.string("change"), it.string("published_at")?.let(Instant::parse), revision == current)
    })
}

private val historyDigestPattern = Regex("[0-9a-f]{64}")

internal fun JSONObject.historyDigest(): String? {
    if (!has("history_digest")) return null
    val digest = get("history_digest")
    require(digest is String && historyDigestPattern.matches(digest))
    return digest
}

/** an edition as a row, on the shelf and the work plate: its change or title over its caps. */
@Composable
internal fun EditionRow(edition: Edition, pin: String?, zone: ZoneId, nav: Nav) {
    val context = LocalContext.current
    val route = edition.ref.route()
    Pressable(edition.label(pin, zone, spoken = true), { nav.follow(route, edition.title) }, Modifier.fillMaxWidth(), copyLink = { copyLink(context, route) }) {
        Column(Modifier.align(Alignment.CenterStart).padding(vertical = 4.dp)) {
            BasicText(edition.change ?: edition.title, style = type.row)
            BasicText(edition.label(pin, zone), style = type.caps)
        }
    }
}

@Composable
private fun WorkPlate(route: Route.Artifact, nav: Nav, api: HomeApi, reload: Pair<Int, Int>) {
    val (_, problem) = LocalProblem.current
    val read = remember(route.slug) { ReadState<Work>() }
    read.load(route.slug, reload) { api.work(route.slug) }
    val work = read.data
    val current = work?.editions?.find { it.current }
    if (route.revision == null && current != null) LaunchedEffect(current.ref) { nav.resolve(current.ref.route()) }
    val zone = ZoneId.systemDefault()
    val pins = remember(work, zone) { work?.pins(zone).orEmpty() }
    val edition = work?.editions?.find { it.ref.revision == route.revision }
    val pin = edition?.ref?.route()
    val path = edition?.ref?.let { "/api/artifacts/${it.slug}/${it.revision}/discussion" }
    val discussion = remember(path) { ReadState<JSONObject>() }
    if (path != null) discussion.load(path, reload) { api.read(path) }
    val messageId = discussion.data?.string("message_id")?.takeIf(::canonicalUuid)
    val message = remember(messageId) { ReadState<JSONObject>() }
    if (messageId != null) message.load(messageId, reload) { api.read("/api/messages/$messageId")?.also { ChatMessage(it) } }
    Plate("work", edition?.title, LocalDismissPlate.current, keys = {
        if (edition != null && pin != null) {
            SortButton(Sort.About, "write to jarvis about this edition", { nav.about(edition.ref) })
            SortButton(Sort.Exit, "open this edition in the browser", {
                if (!nav.openInBrowser(pin)) problem("could not open the browser")
            })
        }
    }) {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = sheetPadding, verticalArrangement = Arrangement.spacedBy(4.dp)) {
            when {
                read.received && (work == null || (route.revision != null && edition == null)) ->
                    item { Note("this edition is no longer published") }
                edition == null || pin == null -> item { read.status("opening this work") }
                else -> {
                    item("summary") {
                        Column(verticalArrangement = Arrangement.spacedBy(4.dp)) {
                            if (read.error != null) read.status("opening this work")
                            Caps("work", (edition.published?.let { stamp(it, zone = zone) } ?: "undated") + if (edition.current) " · current" else " · not current")
                            Title(edition.title, pin)
                            edition.description?.let { BasicText(it, style = type.body) }
                            edition.change?.let { BasicText(it, style = type.row) }
                            DeliveringMessage(discussion, messageId, message, nav)
                            if (work.editions.size > 1) BasicText("other editions", Modifier.padding(top = 12.dp).semantics { heading() }, type.caps)
                        }
                    }
                    items(work.editions.filter { it.ref != edition.ref }, key = { it.ref.revision }) {
                        EditionRow(it, pins[it.ref], zone, nav)
                    }
                }
            }
        }
    }
}

// the edition's chat message as one line: it follows to the message (shelf copy, work).
@Composable
private fun DeliveringMessage(discussion: ReadState<JSONObject>, id: String?, message: ReadState<JSONObject>, nav: Nav) {
    val delivery = discussion.data
    val row = message.data
    @Composable fun line(words: String, retry: (() -> Unit)? = null) = Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
        BasicText("message", style = type.caps)
        Note(words, Modifier.weight(1f).padding(start = 8.dp))
        if (retry != null) SortButton(Sort.Again, TryAgain, retry)
    }
    when {
        discussion.received && delivery == null -> line("this edition is no longer published")
        delivery == null -> discussion.error?.takeUnless { discussion.authorityLost }?.let {
            line(it, discussion::retry.takeIf { discussion.retryable })
        }
        id == null -> Unit
        message.received && row == null -> line("a reply · this message is no longer available")
        row == null && message.error != null && !message.authorityLost ->
            line("a reply · ${message.error}", message::retry.takeIf { message.retryable })
        row == null -> Pressable("message, a reply", { nav.follow(Route.Message(id), null) }, Modifier.fillMaxWidth()) {
            Row(Modifier.align(Alignment.CenterStart)) { BasicText("message", style = type.caps); Note("a reply", Modifier.padding(start = 8.dp)) }
        }
        else -> {
            val sent = Instant.parse(row.getString("at"))
            val title = replyTitle(ChatMessage(row))
            val name = "jarvis ${at(sent)}"
            Pressable("message, jarvis, ${at(sent, spoken = true)}: ${title.replace(" · ", ", ")}", { nav.follow(Route.Message(id), name) }, Modifier.fillMaxWidth()) {
                Row(Modifier.align(Alignment.CenterStart), verticalAlignment = Alignment.CenterVertically) {
                    BasicText("message", style = type.caps)
                    BasicText(title, Modifier.weight(1f).padding(horizontal = 8.dp), type.row, maxLines = 1)
                    BasicText(name, style = type.caps)
                }
            }
        }
    }
}

// a drive item: a file until it reads as a folder

private val ReadState<JSONObject>.canAttachDriveFile: Boolean
    get() = error == null && data?.opt("can_attach") == true

@Composable
private fun DrivePlate(route: Route.DriveFile, nav: Nav, api: HomeApi, reload: Pair<Int, Int>) {
    val path = "/api/drive/${route.subject}/${route.id}"
    val meta = remember(path) { ReadState<JSONObject>() }
    meta.load(path, reload) { api.drive(path).also { it.getString("name"); it.string("modified")?.let(Instant::parse) } }
    val item = meta.data
    if (item?.string("mime") == folderMime) FolderPlate(route, item, meta, nav, api, reload)
    else FilePlate(route, item, meta, nav, api)
}

// where an item's `exit` hands it: docs, sheets, slides or drive, by its address; null for an address not drive's.
private fun driveDestination(url: String?): Pair<Uri, String>? {
    val target = url?.let(Uri::parse) ?: return null
    if (target.scheme != "https" || target.encodedAuthority !in listOf("drive.google.com", "docs.google.com")) return null
    val path = target.path.orEmpty()
    return target to when {
        target.host == "docs.google.com" && path.startsWith("/document/") -> "docs"
        target.host == "docs.google.com" && path.startsWith("/spreadsheets/") -> "sheets"
        target.host == "docs.google.com" && path.startsWith("/presentation/") -> "slides"
        else -> "drive"
    }
}

@Composable
private fun FolderPlate(route: Route.DriveFile, item: JSONObject, meta: ReadState<JSONObject>, nav: Nav, api: HomeApi, reload: Pair<Int, Int>) {
    val context = LocalContext.current
    val (_, problem) = LocalProblem.current
    val name = item.getString("name")
    val exit = driveDestination(item.string("url"))
    val listing = rememberListing(api, "folder=${route.id}", reload, route.subject)
    Sheet("folder", name, keys = {
        if (meta.canAttachDriveFile)
            SortButton(Sort.About, "write to jarvis about this folder", { nav.about(DiscussionRef.DriveFile(route.subject, route.id, null)) })
        if (exit != null) SortButton(Sort.Exit, "open in drive", { openOutside(context, exit.first, "drive", problem) })
    }) {
        val trail = item.objects("trail")
        if (trail.isNotEmpty() || item.optBoolean("trail_partial")) FlowRow(verticalArrangement = Arrangement.Center) {
            if (item.optBoolean("trail_partial")) BasicText(if (trail.isEmpty()) "…" else "… / ", Modifier.align(Alignment.CenterVertically), type.caps)
            trail.forEachIndexed { index, ancestor ->
                val ancestorName = ancestor.getString("name")
                Pressable("$ancestorName, folder", { nav.resolve(Route.DriveFile(route.subject, ancestor.getString("id"))) }) {
                    BasicText(ancestorName, style = type.caps)
                }
                if (index < trail.lastIndex) BasicText(" / ", Modifier.align(Alignment.CenterVertically), type.caps)
            }
        }
        Title(name, route.copy(page = null))
        if (meta.error != null) meta.driveStatus(folder = true)
        listing.data?.let { files ->
            files.rows.forEach { row -> key(row.getString("id")) { DriveRow(row, files, nav) } }
        }
        ListingEnd(listing, "this folder is empty")
    }
}

private class Download(val file: File? = null, val mime: String? = null, val error: Exception? = null)

private class Preview(val bitmap: Bitmap? = null, val pages: Int = 0, val problem: String? = null)

@Composable
private fun FilePlate(route: Route.DriveFile, item: JSONObject?, meta: ReadState<JSONObject>, nav: Nav, api: HomeApi) {
    val context = LocalContext.current
    val history = LocalHistory.current
    val (_, problem) = LocalProblem.current
    val path = "/api/drive/${route.subject}/${route.id}"
    val mime = item?.string("mime")
    val pdf = mime == "application/pdf"
    val version = item?.takeIf { it.optBoolean("preview") }?.string("version")
    var attempt by remember { mutableIntStateOf(0) }
    // the file stays across resume while this version is current. a replacement starts empty.
    val download by key(path, version, mime, attempt) {
        produceState<Download?>(null) {
            if (version == null) return@produceState
            var file: File? = null
            try {
                value = withContext(Dispatchers.IO) {
                    val directory = context.cacheDir.resolve("verified")
                    directory.mkdirs()
                    val destination = File.createTempFile("drive-", ".preview", directory)
                    file = destination
                    api.request("$path/content?version=${Uri.encode(version)}").use { response ->
                        response.checkDrive()
                        val bytes = response.body ?: throw IOException("missing response")
                        val type = response.header("Content-Type")?.substringBefore(';')
                        if (type != mime || type !in previewTypes) throw JSONException("preview type $type")
                        destination.outputStream().use { bytes.writeExactly(it) }
                        Download(destination, type)
                    }
                }
                awaitCancellation()
            } catch (refusal: SignInRequired) {
                history.rejectAccess(refusal)
            } catch (refusal: ViewerUpdateRequired) {
                history.rejectAccess(refusal)
            } catch (error: IOException) {
                value = Download(error = error)
            } catch (error: JSONException) {
                value = Download(error = error)
            } finally {
                file?.delete()
            }
        }
    }
    var page by rememberSaveable(path) { mutableLongStateOf(route.page ?: 1L) }
    val current = download
    val local = current?.file
    val preview by key(local, page) {
        produceState<Preview?>(null) {
            if (local != null) value = previewOriginal(context, local, checkNotNull(current.mime), page)
        }
    }
    val pages = preview?.pages ?: 0
    val missing = pdf && pages > 0 && page > pages
    val name = item?.getString("name")
    val exit = driveDestination(item?.string("url"))
    val (kind, spokenKind) = kindOf(mime)
    Sheet("file", name, keys = {
        if (pdf && pages > 0) {
            if (missing) SortButton(Sort.Before, "show page 1", { page = 1 })
            else if (page > 1) SortButton(Sort.Before, "show page ${page - 1}", { page-- })
            if (!missing && page < pages) SortButton(Sort.After, "show page ${page + 1}", { page++ })
        }
        if (meta.canAttachDriveFile) {
            val paged = pdf && pages > 1 && !missing
            SortButton(Sort.About, if (paged) "write to jarvis about page $page" else "write to jarvis about this file", {
                nav.about(DiscussionRef.DriveFile(route.subject, route.id, if (paged) page else null))
            })
        }
        if (exit != null) SortButton(Sort.Exit, "open in ${exit.second}", { openOutside(context, exit.first, exit.second, problem) })
    }) {
        if (item == null || name == null) {
            meta.driveStatus()
            return@Sheet
        }
        if (meta.error != null) meta.driveStatus()
        Caps("$kind · drive", item.string("modified")?.let { "changed ${stamp(Instant.parse(it))}" }, spoken = "$spokenKind in drive")
        Title(name, route.copy(page = null))
        val shown = preview
        when {
            route.page != null && !pdf -> Note("the file is no longer a pdf")
            !item.optBoolean("preview") -> Note(
                if (mime in previewTypes) "drive does not allow downloading this file"
                else "no preview here · it opens in ${exit?.second ?: "drive"}",
            )
            current?.error != null -> Trouble(current.error, meta.checked, {
                if ((current.error as? DriveFailure)?.code == "drive_version_changed") meta.retry() else attempt++
            })
            shown == null -> Note("asking drive")
            missing -> Note("the file has $pages ${if (pages == 1) "page" else "pages"}; there is no page $page")
            shown.problem != null -> Note(shown.problem)
            shown.bitmap != null -> {
                val words = if (pdf) "page $page of $pages" else name
                if (pdf && pages > 1) Pressable(words, {}, Modifier.fillMaxWidth(),
                    copyLink = { copyLink(context, route.copy(page = page)) }) {
                    BasicText(words, Modifier.align(Alignment.CenterStart), type.caps)
                }
                Image(shown.bitmap.asImageBitmap(), words, Modifier.fillMaxWidth())
            }
        }
    }
}

private fun okhttp3.ResponseBody.writeExactly(output: OutputStream) {
    val length = contentLength()
    if (length !in 0..maxPreviewBytes) throw IOException("content length $length", JSONException("content length"))
    byteStream().use { input ->
        var copied = 0L
        val buffer = ByteArray(64 * 1024)
        while (true) {
            val count = input.read(buffer)
            if (count < 0) break
            copied += count
            if (copied > length) throw IOException("file download incomplete")
            output.write(buffer, 0, count)
        }
        if (copied != length) throw IOException("file download incomplete")
    }
}

private suspend fun previewOriginal(context: Context, file: File, mime: String, number: Long): Preview = withContext(Dispatchers.IO) {
    try {
        if (mime == "application/pdf") {
            if (SdkExtensions.getExtensionVersion(Build.VERSION_CODES.S) < 13) {
                return@withContext Preview(problem = "showing pdf pages needs an android system update")
            }
            val uri = FileProvider.getUriForFile(context, "${context.packageName}.files", file)
            SandboxedPdfLoader(context).openDocument(uri, password = null).use { document ->
                val count = document.pageCount
                // a page past the end is the plate's to say, with the count.
                if (number !in 1L..count.toLong()) return@withContext Preview(pages = count)
                val index = number.toInt() - 1
                val page = document.getPageInfo(index)
                if (page.width <= 0 || page.height <= 0) return@withContext Preview(pages = count, problem = "android could not draw this file")
                val scale = minOf(1600.0 / page.width, 2400.0 / page.height)
                val width = ceil(page.width * scale).toInt().coerceAtLeast(1)
                val height = ceil(page.height * scale).toInt().coerceAtLeast(1)
                document.getPageBitmapSource(index).use { source -> Preview(source.getBitmap(Size(width, height)), count) }
            }
        } else {
            val options = BitmapFactory.Options().apply { inJustDecodeBounds = true }
            BitmapFactory.decodeFile(file.path, options)
            val span = maxOf(options.outWidth, options.outHeight)
            options.inSampleSize = 1
            while (span / options.inSampleSize > 1600) options.inSampleSize *= 2
            options.inJustDecodeBounds = false
            val bitmap = BitmapFactory.decodeFile(file.path, options)
            Preview(bitmap, problem = if (bitmap == null) "android could not draw this file" else null)
        }
    } catch (_: PdfPasswordException) {
        Preview(problem = "this pdf is locked with a password")
    } catch (failure: RuntimeException) {
        if (failure is CancellationException) throw failure
        Preview(problem = "android could not draw this file")
    } catch (_: IOException) {
        Preview(problem = "android could not draw this file")
    } catch (_: RemoteException) {
        Preview(problem = "android could not draw this file")
    }
}

// an upload

@Composable
private fun UploadPlate(route: Route.File, nav: Nav, api: HomeApi, reload: Pair<Int, Int>) {
    val path = "/api/drive/origin/${route.id}"
    val read = remember(path) { ReadState<JSONObject>() }
    read.load(path, reload) { api.drive(path).also { it.string("received_at")?.let(Instant::parse) } }
    val origin = read.data
    if (origin?.string("state") == "filed") {
        LaunchedEffect(origin) {
            nav.resolve(Route.DriveFile(origin.getString("subject"), origin.getString("file_id"), route.page))
        }
        return
    }
    val name = origin?.let { it.string("name") ?: "unnamed file" }
    val keeps = origin?.string("state") in setOf("staged", "filing", "uncertain", "created")
    val context = LocalContext.current
    val history = LocalHistory.current
    val scope = rememberCoroutineScope()
    var saved by rememberSaveable { mutableStateOf<Long?>(null) }
    var failed by rememberSaveable { mutableStateOf(false) }
    val destination = rememberLauncherForActivityResult(ActivityResultContracts.CreateDocument("application/octet-stream")) { uri ->
        if (uri != null) scope.launch {
            try {
                withContext(Dispatchers.IO) {
                    api.request("$path/content").use { response ->
                        response.checkDrive()
                        val bytes = response.body ?: throw IOException("missing response")
                        val output = context.contentResolver.openOutputStream(uri) ?: throw IOException("destination unavailable")
                        output.use { bytes.writeExactly(it) }
                    }
                }
                saved = Instant.now().epochSecond
                failed = false
            } catch (refusal: SignInRequired) {
                history.rejectAccess(refusal)
            } catch (refusal: ViewerUpdateRequired) {
                history.rejectAccess(refusal)
            } catch (_: IOException) {
                failed = true
            }
        }
    }
    Sheet("upload", name, keys = {
        if (keeps) SortButton(Sort.Save, "keep a copy", { destination.launch(name.orEmpty()) })
        if (origin != null) SortButton(Sort.About, "write to jarvis about this file", { nav.about(DiscussionRef.File(route.id, null)) })
    }) {
        val failure = read.failure
        when {
            origin == null && (failure as? DriveFailure)?.code == "drive_inaccessible" -> Note("jarvis has no such upload")
            origin == null || name == null -> read.driveStatus()
            else -> {
                if (read.error != null) read.driveStatus()
                val (kind, spokenKind) = kindOf(origin.string("mime") ?: origin.string("media_type"))
                Caps("$kind · upload", origin.string("received_at")?.let { "received ${stamp(Instant.parse(it))}" }, spoken = "$spokenKind upload")
                Title(name, Route.File(route.id, null))
                Note(originStatusLong(origin))
                when {
                    failed -> Note("could not save a copy")
                    saved != null -> Note("saved ${at(Instant.ofEpochSecond(saved!!))}")
                }
            }
        }
    }
}
