package dev.niels.jarvis

import android.net.Uri
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.derivedStateOf
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.layout.boundsInWindow
import androidx.compose.ui.layout.onGloballyPositioned
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.unit.dp
import java.io.IOException
import java.time.DateTimeException
import java.time.Instant
import java.time.ZoneId
import org.json.JSONException
import org.json.JSONObject

private class Published(
    val slug: String, val current: String, val title: String, val description: String?,
    val count: Int, val last: Instant?, val historyDigest: String?,
)

private suspend fun HomeApi.catalog(): List<Published> {
    val page = read("/api/artifacts") ?: throw HttpFailure(404)
    return page.getJSONArray("items").objects().map {
        Published(it.getString("slug"), it.getString("current"), it.getString("title"), it.string("description"),
            it.getInt("edition_count"), it.string("last_published_at")?.let(Instant::parse), it.historyDigest())
    }
}

/**
 * the shelf: works, then files. the catalog and pending uploads are polled while the shelf is [settled] (spec §5.4);
 * the one drive listing is read once, and its next page once, when its end comes into view.
 */
@Composable
internal fun Shelf(nav: Nav, api: HomeApi, reload: Pair<Int, Int>, settled: Boolean, section: Route) {
    val catalog = remember { ReadState<List<Published>>() }
    catalog.load("catalog", reload, poll = settled) { api.catalog() }
    val pending = remember { ReadState<List<JSONObject>>() }
    pending.load("pending", reload, poll = settled) { api.pendingUploads() }
    var unfolded by rememberSaveable { mutableStateOf<String?>(null) }
    var input by rememberSaveable { mutableStateOf("") }
    var search by rememberSaveable { mutableStateOf("") }
    var recent by rememberSaveable { mutableStateOf(false) }
    val query = when {
        search.isNotEmpty() -> "q=${Uri.encode(search)}"
        recent -> "recent=true"
        else -> "folder=root"
    }
    val listing = rememberListing(api, query, reload, null)
    val scroll = rememberLazyListState()
    val works = catalog.data
    val expanded = works?.find { it.slug == unfolded && it.count > 1 }
    val history = expanded?.let { work ->
        val read = remember(work.slug, work.current, work.count, work.historyDigest) { ReadState<Work>() }
        read.load(work.historyDigest ?: checkNotNull(catalog.checked), reload) {
            api.work(work.slug)?.takeIf { detail ->
                detail.historyDigest == work.historyDigest && detail.editions.size == work.count &&
                    detail.editions.singleOrNull { it.current }?.ref?.revision == work.current
            }
        }
        read
    }
    val detail = history?.data
    val editions = detail?.editions.orEmpty()
    val zone = ZoneId.systemDefault()
    val pins = remember(detail, zone) { detail?.pins(zone).orEmpty() }
    var placed by rememberSaveable(section) { mutableStateOf(section != Route.Files) }
    if (!placed) LaunchedEffect(Unit) {
        // the files head follows the works head, the catalog's words and its rows.
        scroll.scrollToItem(2 + (works?.size ?: 0) + editions.size)
        placed = true
    }
    LazyColumn(Modifier.fillMaxSize(), scroll, PaddingValues(start = Gutter, end = 20.dp, top = 8.dp, bottom = 24.dp)) {
        item("works") { SectionHead("works") }
        item("catalog") {
            catalog.status("opening works", polled = true)
            if (works?.isEmpty() == true) Note("nothing published yet")
        }
        for (work in works.orEmpty()) {
            val open = work.slug == unfolded
            item("work " + work.slug) {
                WorkRow(work, history.takeIf { open }, { unfolded = if (open) null else work.slug }, nav)
            }
            if (open) itemsIndexed(editions, key = { _, edition -> "edition ${work.slug}/${edition.ref.revision}" }) { i, edition ->
                Column {
                    EditionRow(edition, pins[edition.ref], zone, nav)
                    if (i == editions.lastIndex) Line()
                }
            }
        }
        item("files") { SectionHead("files", Modifier.padding(top = 16.dp)) }
        item("find") {
            FindRow(input, { input = it }, search, find = {
                search = input.trim()
                recent = false
            }, clear = {
                input = ""
                search = ""
            })
        }
        items(pending.data.orEmpty(), key = { "upload " + it.getString("id") }) { PendingRow(it, nav) }
        item("pending") { if (pending.error != null) pending.driveStatus(polled = true) }
        if (search.isEmpty()) item("switch") {
            if (recent) Pressable("my drive, folder", { recent = false }, Modifier.fillMaxWidth()) { ItemLine("dir", "my drive", "›") }
            else Pressable("recent files", { recent = true }, Modifier.fillMaxWidth()) { ItemLine("", "recent", "›") }
        }
        listing.data?.let { files ->
            items(files.rows, key = { "drive " + it.getString("id") }) { DriveRow(it, files, nav) }
        }
        item("end") {
            ListingEnd(listing, when {
                search.isNotEmpty() -> "no file names contain “$search”"
                recent -> "no recent files in drive"
                else -> "this folder is empty"
            })
        }
    }
}

@Composable
private fun SectionHead(words: String, modifier: Modifier = Modifier) {
    BasicText(words, modifier.padding(vertical = 4.dp).semantics { heading() }, type.caps)
}

@Composable
private fun WorkRow(work: Published, history: ReadState<Work>?, toggle: () -> Unit, nav: Nav) {
    val context = LocalContext.current
    val many = work.count > 1
    val caps = (work.last?.let { stamp(it) } ?: "undated") + if (many) " · ${work.count} editions" else ""
    val label = when {
        work.last == null -> "${work.title}, undated" + if (many) ", ${work.count} editions" else ""
        many -> "${work.title}, ${work.count} editions, last ${stamp(work.last, spoken = true)}"
        else -> "${work.title}, ${stamp(work.last, spoken = true)}"
    }
    val route = Route.Artifact(work.slug, work.current)
    // a lone edition needs no disclosure: its row opens its plate (0123:174).
    val disclosure = if (many) Modifier.semantics { stateDescription = if (history != null) "expanded" else "collapsed" } else Modifier
    Column {
        key(route, many) {
            Pressable(label, { if (many) toggle() else nav.follow(route, work.title) }, Modifier.fillMaxWidth().then(disclosure),
                copyLink = { copyLink(context, route) }) {
                Column(Modifier.align(Alignment.CenterStart).padding(vertical = 6.dp)) {
                    BasicText(work.title, style = type.title)
                    BasicText(caps, style = type.caps)
                }
            }
        }
        if (history != null) {
            work.description?.let { BasicText(it, style = type.row.copy(color = inks.faded)) }
            if (history.received && history.data == null && history.error == null) {
                Note("the published editions changed")
                SortButton(Sort.Again, "try again", history::retry)
            } else history.status("opening the editions")
        }
        if (history?.data?.editions.isNullOrEmpty()) Line()
    }
}

@Composable
private fun FindRow(input: String, onInput: (String) -> Unit, shown: String, find: () -> Unit, clear: () -> Unit) {
    val words = input.trim()
    Row(verticalAlignment = Alignment.CenterVertically) {
        BasicTextField(
            input,
            // one line of at most 255 characters: the service refuses a longer find (home_drive.py:303-312).
            { if (it.length <= 255 && '\n' !in it) onInput(it) },
            Modifier.weight(1f).heightIn(min = 48.dp).semantics { contentDescription = "find a file" },
            textStyle = type.body,
            singleLine = true,
            cursorBrush = SolidColor(inks.ink),
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Search),
            keyboardActions = KeyboardActions(onSearch = { if (words.isNotEmpty()) find() }),
            decorationBox = { field ->
                Box(contentAlignment = Alignment.CenterStart) {
                    if (input.isEmpty()) BasicText("names in drive", style = type.body.copy(color = inks.faded))
                    field()
                }
            },
        )
        if (words.isNotEmpty()) SortButton(Sort.Find, "search file names for “$words”", find, size = SortSize.InRow)
        if (input.isNotEmpty()) SortButton(
            Sort.Remove, if (shown.isNotEmpty()) "stop searching for “$shown”" else "erase the search words", clear, size = SortSize.InRow,
        )
    }
    Line()
}

@Composable
private fun PendingRow(row: JSONObject, nav: Nav) {
    val context = LocalContext.current
    val name = row.string("name") ?: "unnamed file"
    val (kind, spoken) = kindOf(row.string("mime"))
    val status = originStatus(row)
    val route = Route.File(row.getString("id"), null)
    Pressable("$name, $spoken, $status", { nav.follow(route, name) }, Modifier.fillMaxWidth(), copyLink = { copyLink(context, route) }) {
        ItemLine(kind, name, status)
    }
}

// a file's row: kind, the whole name, and the one fact that tells it from its neighbours.
@Composable
private fun ItemLine(kind: String, name: String, end: String?, second: String? = null) {
    Row(Modifier.fillMaxWidth().padding(vertical = 4.dp), verticalAlignment = Alignment.Top) {
        BasicText(kind, Modifier.widthIn(min = 44.dp).padding(end = 8.dp), type.caps)
        Column(Modifier.weight(1f)) {
            BasicText(name, style = type.row)
            if (second != null) BasicText(second, style = type.murmur)
        }
        if (end != null) BasicText(end, Modifier.padding(start = 8.dp), type.caps)
    }
}

/**
 * one drive listing: a folder, recent or a find, page by page. it is never polled; each page is asked for once, the
 * first when it opens and each next one when the end comes into view (spec §5.4).
 */
internal class Listing(val find: Boolean) {
    var data by mutableStateOf<DriveRows?>(null)
    var next by mutableStateOf<String?>(null)
    var pages by mutableIntStateOf(0)
    var wanted by mutableIntStateOf(1)
    var partial by mutableStateOf(false)
    var failure by mutableStateOf<Exception?>(null)
    var checked by mutableStateOf<Instant?>(null)
    var attempt by mutableIntStateOf(0)
    var reloaded: Pair<Int, Int>? = null

    /** a stale cursor starts over with none; anything else asks for the failed page again. old rows stay meanwhile. */
    fun again() {
        if ((failure as? DriveFailure)?.code == "drive_cursor_stale") restart()
        failure = null
        attempt++
    }

    fun restart() {
        pages = 0
        next = null
        wanted = 1
        partial = false
        failure = null
        attempt++
    }
}

/** rows and parent paths from one accepted first page and its continuations. */
internal class DriveRows(val subject: String, first: List<JSONObject>) {
    var rows by mutableStateOf(first)
    val duplicateNames by derivedStateOf { rows.groupBy { it.getString("name") }.filterValues { it.size > 1 } }
    val locations = mutableStateMapOf<String, String>()

    /** the second line, for a name the listing shows more than once. */
    fun second(row: JSONObject): String? {
        val names = duplicateNames[row.getString("name")] ?: return null
        fun location(item: JSONObject): String? {
            val parent = item.string("parent") ?: return "not in any folder"
            return locations[parent]
        }
        val where = location(row) ?: return null
        val siblings = names.filter { location(it) == where }
        if (siblings.size == 1) return where
        val times = siblings.map { it.string("modified")?.let { time -> fullWhen(Instant.parse(time)) } }
        if (null !in times && times.distinct().size == times.size) return "$where · changed ${times[siblings.indexOf(row)]}"
        val id = row.getString("id")
        val suffix = id.takeLast(6)
        val collides = siblings.count { it.getString("id").takeLast(6) == suffix } > 1
        return "$where · id ${if (collides) id else suffix}"
    }
}

@Composable
internal fun rememberListing(api: HomeApi, query: String, reload: Pair<Int, Int>, subject: String?): Listing {
    val history = LocalHistory.current
    val listing = remember(query) { Listing(query.startsWith("q=")) }
    // a resume or a new authorization reads the listing again, keeping its rows until the answer.
    LaunchedEffect(listing, reload) {
        if (listing.reloaded != null && listing.reloaded != reload) listing.restart()
        listing.reloaded = reload
    }
    LaunchedEffect(listing, listing.wanted, listing.attempt) {
        while (listing.pages < listing.wanted && listing.failure == null) {
            val cursor = listing.next
            if (listing.pages > 0 && cursor == null) break
            try {
                val page = api.drive("/api/drive/files?$query" + cursor?.let { "&cursor=${Uri.encode(it)}" }.orEmpty())
                val owner = page.getString("subject")
                if (subject != null && owner != subject) throw DriveFailure("drive_inaccessible", null, 404)
                val items = page.objects("items")
                items.forEach { it.getString("id"); it.getString("name"); it.string("modified")?.let(Instant::parse) }
                val partial = page.getString("coverage") == "partial"
                val next = page.string("next")
                val previous = listing.data.takeIf { cursor != null }
                if (previous == null) listing.data = DriveRows(owner, items)
                else previous.rows = (previous.rows + items).distinctBy { it.getString("id") }
                listing.partial = listing.partial || partial
                listing.next = next
                listing.checked = Instant.now()
                listing.pages++
            } catch (refusal: SignInRequired) {
                history.rejectAccess(refusal)
                return@LaunchedEffect
            } catch (refusal: ViewerUpdateRequired) {
                history.rejectAccess(refusal)
                return@LaunchedEffect
            } catch (error: IOException) {
                listing.failure = error
            } catch (error: JSONException) {
                listing.failure = error
            } catch (error: DateTimeException) {
                listing.failure = error
            }
        }
    }
    val files = listing.data ?: return listing
    val parents = files.duplicateNames.values.flatten().mapNotNull { it.string("parent") }.distinct()
    LaunchedEffect(files, parents) {
        for (parent in parents) {
            if (parent in files.locations) continue
            val location = try {
                val folder = api.drive("/api/drive/${files.subject}/$parent")
                val path = folder.objects("trail").map { it.getString("name") } + folder.getString("name")
                "in " + (if (folder.optBoolean("trail_partial")) "… / " else "") + path.joinToString(" / ")
            } catch (refusal: SignInRequired) {
                history.rejectAccess(refusal)
                return@LaunchedEffect
            } catch (refusal: ViewerUpdateRequired) {
                history.rejectAccess(refusal)
                return@LaunchedEffect
            } catch (_: IOException) {
                "location unknown"
            } catch (_: JSONException) {
                "location unknown"
            }
            files.locations[parent] = location
        }
    }
    return listing
}

/** a listing's row: a file or a folder, each opening its plate. */
@Composable
internal fun DriveRow(row: JSONObject, files: DriveRows, nav: Nav) {
    val context = LocalContext.current
    val name = row.getString("name")
    val mime = row.string("mime")
    val folder = mime == folderMime
    val (kind, spoken) = kindOf(mime)
    val modified = row.string("modified")?.let(Instant::parse)
    val second = files.second(row)
    val said = when {
        folder -> "$name, folder"
        modified != null -> "$name, $spoken, changed ${stamp(modified, spoken = true)}"
        else -> "$name, $spoken"
    }
    val route = Route.DriveFile(files.subject, row.getString("id"))
    Pressable(
        if (second == null) said else "$said, ${second.replace(" · ", ", ")}", { nav.follow(route, name) }, Modifier.fillMaxWidth(),
        copyLink = { copyLink(context, route) },
    ) {
        ItemLine(kind, name, if (folder) "›" else modified?.let { stamp(it) }, second)
    }
}

/** a listing's last words: its failure, its next page asked for as this comes into view, or that it is empty. */
@Composable
internal fun ListingEnd(listing: Listing, empty: String) {
    val failure = listing.failure
    when {
        failure != null -> Trouble(failure, listing.checked, listing::again, folder = true, find = listing.find)
        listing.pages == 0 -> Note("asking drive")
        listing.next != null -> {
            // on screen, not merely composed: a lazy list composes ahead of its viewport.
            var shown by remember(listing.pages) { mutableStateOf(false) }
            Note("asking drive", Modifier.onGloballyPositioned { shown = !it.boundsInWindow().isEmpty })
            if (shown) LaunchedEffect(listing.pages) { listing.wanted = maxOf(listing.wanted, listing.pages + 1) }
        }
        listing.data?.rows.isNullOrEmpty() -> Note(empty)
    }
    if (listing.partial) Note("drive did not search every location")
}
