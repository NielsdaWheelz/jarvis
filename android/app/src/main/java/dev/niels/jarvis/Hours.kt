package dev.niels.jarvis

import android.app.Activity
import android.net.Uri
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.SideEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import org.json.JSONObject

/** hours' reads, held by the shell for the visit so a return or a recreation shows the last content at once. */
internal class TodoReads {
    val index = ReadState<JSONObject>()
    val home = ReadState<DiscussionRef.Artifact>()
    // state, so a title read from here is observed by whoever shows it.
    val records = mutableStateMapOf<String, ReadState<JSONObject>>()
    /** a todo's newest page of results, polled while it is unfolded. */
    val results = mutableMapOf<String, ReadState<JSONObject>>()
    /** older pages, keyed "{todo}?before={cursor}", each read once when the result above it comes into view. */
    val earlier = mutableStateMapOf<String, ReadState<JSONObject>>()

    /** a todo's title from what is already read, the index first, then its record; never a read of its own. */
    fun title(id: String): String? =
        index.data?.objects("items")?.firstOrNull { it.getString("id") == id }?.string("title")
            ?: records[id]?.data?.optJSONObject("record")?.string("title")
}

// 0117: the index is the whole active list or it is refused.
private fun completeIndex(page: JSONObject?): JSONObject {
    val response = page ?: throw IOException("missing todo list")
    val items = response.getJSONArray("items")
    val ids = HashSet<String>()
    for (i in 0 until items.length()) {
        val id = items.getJSONObject(i).getString("id")
        if (!canonicalUuid(id) || !ids.add(id)) throw IOException("invalid todo id")
    }
    if (response.get("offset") != 0 || response.get("total") != ids.size) throw IOException("incomplete todo list")
    return response
}

private fun words(state: String) = state.replace('_', ' ')

/** what a todo row says after its title, shown and spoken. a section already says part of it (good.md, rule 1). */
private fun rowEnd(item: JSONObject, section: String?, today: LocalDate): Pair<String, String> {
    val state = item.getString("state")
    val date = item.string("due_date")?.let(LocalDate::parse)
    val dueWords = date?.let { due(it, today) }
    val dueSaid = date?.let { due(it, today, spoken = true) }
    val busy = words(state).takeIf { state == "blocked" || state == "doing_now" }
    return when (section) {
        "due" -> {
            val overdue = date != null && date < today
            val shown = listOfNotNull(if (overdue) "overdue · $dueWords" else dueWords, busy).joinToString(" · ")
            val spoken = listOfNotNull(dueSaid?.let { "due $it" }, "overdue".takeIf { overdue }, busy)
            shown to spoken.joinToString(", ")
        }
        "next_deadline" -> listOfNotNull(dueWords, busy).joinToString(" · ") to
            listOfNotNull(dueSaid?.let { "due $it" }, busy).joinToString(", ")
        // an exact link's row that left the active list: its state, then its date.
        null -> listOfNotNull(words(state), dueWords?.let { "due $it" }).joinToString(" · ") to
            listOfNotNull(words(state), dueSaid?.let { "due $it" }).joinToString(", ")
        else -> (dueWords?.let { "due $it" } ?: "") to (dueSaid?.let { "due $it" } ?: "")
    }
}

private typealias Rows = MutableList<Pair<String, @Composable () -> Unit>>

@Composable
internal fun Hours(
    nav: Nav, api: HomeApi, reload: Pair<Int, Int>, settled: Boolean, visit: List<Route>, reads: TodoReads,
    presence: Presence, history: ChatHistory, alerts: PhoneSetup?, moveAlerts: () -> Unit,
) {
    val context = LocalContext.current
    val (_, report) = LocalProblem.current
    val owed = LocalOwed.current
    val todo = (visit.lastOrNull() as? Route.Todo)?.id
    var open by rememberSaveable { mutableStateOf(ArrayList(listOfNotNull(todo))) }
    LaunchedEffect(visit) { if (todo != null && todo !in open) open = ArrayList(open + todo) }

    val indexPath = "/api/todos?all=true"
    reads.index.load(indexPath, reload, poll = settled) { completeIndex(api.read(indexPath)) }
    reads.home.load("/api/home", reload, poll = settled) { api.selectedHome() }
    for (id in open) key(id) {
        val path = "/api/todos/$id"
        reads.records.getOrPut(id, ::ReadState).load(path, reload, poll = settled) { api.read(path) }
        reads.results.getOrPut(id, ::ReadState).load("$path/results", reload, poll = settled) { api.read("$path/results") }
    }
    // older pages of results are read once each, not polled; [todoRows] asks for one when the result above it is
    // composed.
    for ((page, state) in reads.earlier) key(page) {
        val id = page.substringBefore('?')
        val path = "/api/todos/$id/results?before=${Uri.encode(page.substringAfter("?before="))}"
        if (id in open) state.load(path, reload) { api.read(path) }
    }
    val index = reads.index.data
    // the owner's day, as the server counts it; the device's until the index answers.
    val today = index?.string("today")?.let(LocalDate::parse) ?: LocalDate.now()
    val summaries = remember(index) { index?.objects("items").orEmpty().associateBy { it.getString("id") } }
    // an exact link to a todo that is no longer active stands above the sections, from its record.
    val pinned = todo?.takeIf { index != null && it !in summaries }
    val setOpen: (ArrayList<String>) -> Unit = { open = it }

    val rows: Rows = mutableListOf()
    rows += "day" to @Composable {
        BasicText(dayHead(today).replaceFirst(' ', '\n'), Modifier.semantics { heading() }, type.masthead)
    }
    if (owed.isNotEmpty()) rows += "owed" to @Composable {
        BasicText("owed", Modifier.padding(top = 16.dp).semantics { heading() }, type.caps.copy(color = inks.rubric))
    }
    for (row in owed) rows += "owed/${row.id}" to @Composable { OwedLine(row, nav) }
    rows += "home" to @Composable {
        val home = reads.home.data
        Column(Modifier.padding(top = 16.dp)) {
            if (home != null) {
                val name = home.slug.replace('-', ' ')
                val route = home.route()
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Pressable("home page, $name", { nav.follow(route, name) }, Modifier.weight(1f),
                        clickLabel = "open the work", copyLink = { copyLink(context, route) }) {
                        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                            BasicText("home", style = type.caps)
                            BasicText(" · $name", style = type.body, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                    SortButton(Sort.Exit, "open $name in the browser", {
                        report(if (Routes.openInBrowser(context as Activity, route)) null else "could not open the browser")
                    })
                }
            }
            if (reads.home.error != null) Row(verticalAlignment = Alignment.CenterVertically) {
                if (home == null) BasicText("home · ", style = type.caps)
                reads.home.status(opening = "", polled = true)
            }
        }
    }
    if (index == null) rows += "opening" to @Composable { reads.index.status(opening = "opening todos", polled = true) }
    else if (summaries.isEmpty() && pinned == null) rows += "empty" to @Composable {
        BasicText("no active todos", Modifier.padding(top = 16.dp), type.murmur)
    }
    if (pinned != null) {
        rows.todoRows(pinned, null, reads.records[pinned]?.data?.optJSONObject("record"), today, open, reads, nav, setOpen)
    }
    var previous: String? = null
    for ((id, item) in summaries) {
        val section = item.getString("section")
        if (section != previous) rows += "section/$section" to @Composable {
            BasicText(words(section), Modifier.padding(top = 20.dp).semantics { heading() }, type.caps)
        }
        previous = section
        rows.todoRows(id, section, item, today, open, reads, nav, setOpen)
    }
    if (index != null) rows += "checked" to @Composable {
        Column(Modifier.padding(top = 20.dp)) {
            if (reads.index.error != null) reads.index.status(opening = "", polled = true)
            else reads.index.checked?.let { BasicText("checked ${at(it)}", style = type.murmur) }
        }
    }
    rows += "alerts" to @Composable { AlertLine(alerts, moveAlerts) }

    val keys = rows.map { it.first }
    val list = rememberLazyListState()
    // an exact link owns a scroll anchor at its trail depth. the rows and their reads belong to the leaf.
    val scrolls = rememberSaveableStateHolder()
    val urls = visit.map { Routes.url(it).toString() }
    val reachable = visit.mapIndexedNotNull { depth, route ->
        if (route == Route.Todos || route is Route.Todo) urls.take(depth + 1).joinToString("\n") else null
    }
    val root = Routes.url(Route.Todos).toString()
    var retained by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    if (reachable.isNotEmpty()) {
        SideEffect {
            if (retained != reachable) {
                for (dropped in retained) if (dropped != root && dropped !in reachable) scrolls.removeState(dropped)
                retained = ArrayList(reachable)
            }
        }
        scrolls.SaveableStateProvider(reachable.last()) {
            var anchor by rememberSaveable { mutableStateOf<String?>(null) }
            var offset by rememberSaveable { mutableIntStateOf(0) }
            var rank by rememberSaveable { mutableIntStateOf(0) }
            var placed by rememberSaveable { mutableStateOf(todo == null) }
            var restored by remember { mutableStateOf(false) }
            val todoOf = { key: String ->
                key.takeUnless { it.startsWith("owed/") || it.startsWith("section/") }?.substringBefore('/')
            }
            val anchorResults = anchor?.let(todoOf)?.let { reads.results[it]?.settled }
            LaunchedEffect(keys, anchorResults, settled) {
                if (!settled || restored) return@LaunchedEffect
                if (!placed) {
                    val target = keys.indexOf(todo)
                    if (target < 0) return@LaunchedEffect
                    list.scrollToItem(target)
                    placed = true
                    restored = true
                    return@LaunchedEffect
                }
                val saved = anchor
                if (saved == null || saved in keys) {
                    list.scrollToItem(if (saved == null) 0 else keys.indexOf(saved), if (saved == null) 0 else offset)
                    restored = true
                    return@LaunchedEffect
                }
                // a missing row can still arrive with its todo's results.
                val owner = todoOf(saved)
                if (index == null) return@LaunchedEffect
                if (owner != null && owner in open && owner in keys && reads.results[owner]?.settled != true) return@LaunchedEffect
                val fallback = owner?.takeIf { it in keys }
                    ?: summaries.keys.elementAtOrNull(rank.coerceAtMost(summaries.size - 1))
                list.scrollToItem(fallback?.let(keys::indexOf) ?: 0)
                restored = true
            }
            val ranked by rememberUpdatedState(summaries.keys.toList())
            LaunchedEffect(list, settled) {
                if (!settled) return@LaunchedEffect
                snapshotFlow {
                    if (!restored) null else {
                        val key = list.layoutInfo.visibleItemsInfo
                            .firstOrNull { it.index == list.firstVisibleItemIndex }?.key as? String
                        key?.let { it to list.firstVisibleItemScrollOffset }
                    }
                }.collect { position ->
                    val (key, pixels) = position ?: return@collect
                    anchor = key
                    offset = pixels
                    todoOf(key)?.let { ranked.indexOf(it) }?.takeIf { it >= 0 }?.let { rank = it }
                }
            }
        }
    }
    LazyColumn(Modifier.fillMaxSize(), state = list, contentPadding = PaddingValues(start = Gutter, end = 20.dp, top = 16.dp, bottom = 24.dp)) {
        items(rows, key = { it.first }) { it.second() }
    }
}

@Composable
private fun OwedLine(row: OwedRow, nav: Nav) {
    Column {
        Pressable(row.label, { nav.follow(Route.Message(row.id)) }, Modifier.fillMaxWidth(),
            enabled = row.available, clickLabel = "go to it") {
            Hanging(Mark.Owed, type.body, Modifier.fillMaxWidth()) {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.Bottom) {
                    BasicText(row.title, Modifier.weight(1f), type.body, maxLines = 2, overflow = TextOverflow.Ellipsis)
                    row.stamp?.let { Time(it, Modifier.padding(start = 12.dp)) }
                }
            }
        }
        // the title read's failure, beside the row and outside it, so its again is its own control.
        row.problem?.let { problem ->
            Row(verticalAlignment = Alignment.CenterVertically) {
                BasicText(problem, Modifier.weight(1f, fill = false), type.murmur)
                row.retry?.let { SortButton(Sort.Again, "try again", it, size = SortSize.InRow) }
            }
        }
    }
}

// a todo's row and, unfolded, its notes, check, about and results. each result is a row of the list, so the page
// past the fiftieth is asked for only when the row before it is composed: in view, or about to be.
private fun Rows.todoRows(
    id: String, section: String?, item: JSONObject?, today: LocalDate, open: ArrayList<String>, reads: TodoReads,
    nav: Nav, setOpen: (ArrayList<String>) -> Unit,
) {
    val expanded = id in open
    val record = reads.records[id]
    val gone = record?.received == true && record.data?.optJSONObject("record") == null
    if (item == null) {
        // only a pinned row lacks a summary, and its record is all there is.
        this += id to @Composable {
            if (gone) BasicText("this todo is no longer available", style = type.murmur)
            else record?.status(opening = "opening this todo", polled = true)
        }
        return
    }
    this += id to @Composable {
        val context = LocalContext.current
        val title = item.getString("title")
        val (shown, spoken) = rowEnd(item, section, today)
        Pressable(
            listOf(title, spoken).filter(String::isNotEmpty).joinToString(", "),
            { setOpen(ArrayList(if (expanded) open - id else open + id)) },
            Modifier.fillMaxWidth().padding(top = 4.dp).semantics { stateDescription = if (expanded) "expanded" else "collapsed" },
            clickLabel = if (expanded) "collapse" else "expand",
            copyLink = { copyLink(context, Route.Todo(id)) },
        ) {
            Hanging(Mark.Todo, type.body, Modifier.fillMaxWidth()) {
                Column(Modifier.fillMaxWidth()) {
                    BasicText(title, style = if (expanded) type.unfolded else type.body)
                    if (shown.isNotEmpty()) BasicText(shown, style = type.row.copy(color = inks.faded))
                }
            }
        }
    }
    if (!expanded) return

    this += "$id/record" to @Composable {
        val data = record?.data
        val content = data?.optJSONObject("record")
        Column(Modifier.padding(bottom = 4.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (gone) {
                BasicText("this todo is no longer available", style = type.murmur)
                return@Column
            }
            record?.status(opening = "opening this todo", polled = true)
            if (content == null) return@Column
            content.string("content")?.takeIf(String::isNotEmpty)?.let { BasicText(it, style = type.body) }
            content.string("wake_at")?.let { wake ->
                val due = Instant.parse(wake)
                val passed = data.string("as_of")?.let { due <= Instant.parse(it) } == true
                BasicText("${if (passed) "check was due" else "next check"} ${at(due)}", style = type.row)
            }
            SortButton(Sort.About, "write to jarvis about ${content.getString("title")}", { nav.about(DiscussionRef.Todo(id)) })
        }
    }
    if (gone) return

    val first = reads.results[id]
    this += "$id/results" to @Composable { first?.status(opening = "opening results", polled = true) }
    var page = first?.data
    val seen = HashSet<String>()
    while (page != null) {
        for (result in page.objects("items")) {
            val message = result.getString("message_id")
            if (seen.add(message)) this += "$id/r/$message" to @Composable { ResultRow(result, nav) }
        }
        val cursor = page.string("next_before") ?: break
        val key = "$id?before=$cursor"
        val older = reads.earlier[key]
        if (older == null) {
            this += "$id/more/$cursor" to @Composable { LaunchedEffect(key) { reads.earlier.getOrPut(key, ::ReadState) } }
            break
        }
        this += "$id/page/$cursor" to @Composable {
            if (older.received && older.data == null) BasicText("this todo is no longer available", style = type.murmur)
            else older.status(opening = "opening earlier results")
        }
        page = older.data
    }
}

@Composable
private fun ResultRow(result: JSONObject, nav: Nav) {
    val label = plainTitle(result.getString("label")).ifBlank { "a reply" }
    val at = Instant.parse(result.getString("at"))
    val moment = stamp(at)
    Column {
        Pressable("result, $label, ${stamp(at, spoken = true)}", { nav.follow(Route.Message(result.getString("message_id"))) },
            Modifier.fillMaxWidth(), clickLabel = "go to it") {
            Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                BasicText("result", style = type.caps)
                BasicText(" · $label", Modifier.weight(1f), type.row, maxLines = 2, overflow = TextOverflow.Ellipsis)
                Time(moment, Modifier.padding(start = 12.dp))
            }
        }
        val file = DiscussionRef.parse(result.optJSONObject("file_ref")) as? DiscussionRef.DriveFile
        if (file != null) {
            val name = "drive file" + (file.page?.let { " · page $it" } ?: "")
            Pressable("file, ${name.replace(" · ", ", ")}", { nav.follow(file.route(), name) }, Modifier.fillMaxWidth(),
                clickLabel = "open the file") {
                Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
                    BasicText("file", style = type.caps)
                    BasicText(" · $name", style = type.row)
                }
            }
        }
    }
}

// the colophon's second line. enrolment itself is the shell's; hours shows only what needs the owner.
@Composable
private fun AlertLine(alerts: PhoneSetup?, moveAlerts: () -> Unit) {
    // the question belongs to one holding of the slot: a new generation folds it.
    var unfolded by rememberSaveable(alerts?.generation) { mutableStateOf(false) }
    Column(Modifier.padding(top = 8.dp)) {
        when {
            alerts == null -> Unit
            alerts.repair == SetupRepair.SETTINGS -> Row(verticalAlignment = Alignment.CenterVertically) {
                BasicText("alerts are off for this phone", Modifier.weight(1f, fill = false), type.murmur)
                SortButton(Sort.Exit, "open notification settings", moveAlerts)
            }
            alerts.moving -> BasicText("moving alerts to this phone", style = type.murmur)
            alerts.movesAlerts -> {
                // with another phone holding the slot, a retry is owed only to a move that failed.
                val failed = alerts.repair == SetupRepair.RETRY
                val open = unfolded
                Pressable("alerts go to another phone", { unfolded = !open }, Modifier.fillMaxWidth()
                    .semantics { stateDescription = if (open) "expanded" else "collapsed" },
                    clickLabel = if (open) "collapse" else "expand") {
                    BasicText("alerts go to another phone", Modifier.fillMaxWidth(), type.murmur)
                }
                if (open) {
                    BasicText(if (failed) "could not move alerts" else "moving alerts here stops them on the other phone.",
                        style = type.body)
                    Row(horizontalArrangement = Arrangement.spacedBy(24.dp)) {
                        WordButton("move", moveAlerts, label = "move alerts to this phone")
                        WordButton("keep", { unfolded = false }, label = "keep alerts on the other phone")
                    }
                }
            }
        }
    }
}
