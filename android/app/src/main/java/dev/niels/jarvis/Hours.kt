package dev.niels.jarvis

import android.content.Context
import android.net.Uri
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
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
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONObject

/** A settled write requires a new read before the next gesture can use its value. */
internal data class WorkRead<T>(val value: T, val revision: Int)
internal data class CompletionPlace(val item: HomeWorkItem, val rank: Int)

/** hours' reads, held by the shell for the visit so a return or a recreation shows the last content at once. */
internal class TodoReads(context: Context) {
    val index = ReadState<WorkRead<HomeWorkIndex>>()
    val home = ReadState<DiscussionRef.Artifact>()
    // state, so a title read from here is observed by whoever shows it.
    val records = mutableStateMapOf<String, ReadState<WorkRead<HomeWorkDetail?>>>()
    /** a todo's newest page of results, polled while it is unfolded. */
    val results = mutableMapOf<String, ReadState<JSONObject>>()
    /** older pages, keyed "{todo}?before={cursor}", each read once when the result above it comes into view. */
    val earlier = mutableStateMapOf<String, ReadState<JSONObject>>()

    private val commands = context.getSharedPreferences("pending-work-commands", Context.MODE_PRIVATE)
    val pending = mutableStateMapOf<String, WorkCommand>().apply {
        for ((id, body) in commands.all) put(id, WorkCommand(id, body as String))
    }
    val sending = mutableStateMapOf<String, Unit>()
    val notices = mutableStateMapOf<String, String>()
    val places = mutableStateMapOf<String, CompletionPlace>()
    val completions = mutableStateMapOf<String, String>()
    var revision by mutableIntStateOf(0)
        private set

    /** a todo's title from what is already read, the index first, then its record; never a read of its own. */
    fun title(id: String): String? =
        index.data?.value?.items?.firstOrNull { it.id == id }?.title
            ?: records[id]?.data?.value?.item?.title

    fun recordGone(id: String): Boolean = records[id]?.data?.let { it.value == null } == true

    suspend fun readIndex(api: HomeApi, requestedRevision: Int): WorkRead<HomeWorkIndex> {
        val page = api.workIndex()
        if (revision == requestedRevision && !page.clock.stale) {
            for (item in page.items) {
                if (item.kind != WorkKind.Todo || item.state != "done") forgetCompletion(item.id)
            }
            for (id in places.keys.toList()) {
                if (id !in pending && id !in completions) places.remove(id)
            }
        }
        return WorkRead(page, requestedRevision)
    }

    suspend fun readDetail(id: String, api: HomeApi, requestedRevision: Int): WorkRead<HomeWorkDetail?> {
        val record = api.workDetail(id)
        if (revision == requestedRevision && (record == null || !record.clock.stale && record.item.state != "done")) {
            forgetCompletion(id)
        }
        return WorkRead(record, requestedRevision)
    }

    private fun forgetCompletion(id: String) {
        if (id !in pending && completions.remove(id) != null) places.remove(id)
    }

    suspend fun submit(command: WorkCommand, place: CompletionPlace?, api: HomeApi, history: ChatHistory) {
        val id = command.itemId
        if (id in sending || pending[id]?.id?.let { it != command.id } == true) return
        sending[id] = Unit
        pending[id] = command
        notices.remove(id)
        if (command.operation == WorkOperation.Complete && place != null) places.putIfAbsent(id, place)
        try {
            // Save the exact request before it can reach the server, including across phone restarts.
            if (!withContext(Dispatchers.IO) { commands.edit().putString(id, command.body).commit() }) {
                notices[id] = "could not save this change on the phone"
                return
            }
            val refused = try {
                api.workCommand(command)
                null
            } catch (error: OwnerCommandRefused) {
                error
            }
            withContext(NonCancellable) {
                if (!withContext(Dispatchers.IO) { commands.edit().remove(id).commit() }) {
                    notices[id] = "could not save the receipt on the phone"
                    return@withContext
                }
                pending.remove(id)
                when {
                    refused != null -> {
                        if (command.operation == WorkOperation.Complete) places.remove(id)
                        if (command.operation == WorkOperation.Undo || refused.status == 404) {
                            completions.remove(id)
                            places.remove(id)
                        }
                        notices[id] = when {
                            refused.status == 404 -> "this item is no longer available"
                            refused.detail == "command_payload_changed" -> "jarvis refused the saved command"
                            refused.status == 409 -> "this item changed before the ${command.operation.label} could be saved"
                            else -> "jarvis could not apply this ${command.operation.label}"
                        }
                    }
                    command.operation == WorkOperation.Complete -> {
                        completions[id] = command.id
                    }
                    command.operation == WorkOperation.Undo -> {
                        completions.remove(id)
                        notices[id] = "restored · the old reminder stays cancelled"
                    }
                    command.operation == WorkOperation.Reopen -> {
                        completions.remove(id)
                        places.remove(id)
                        notices[id] = "reopened"
                    }
                }
                revision++
            }
        } catch (error: IOException) {
            notices[id] = "could not confirm this ${command.operation.label}"
            if (error is SignInRequired || error is ViewerUpdateRequired) history.rejectAccess(error)
        } finally {
            sending.remove(id)
        }
    }
}

private fun words(state: String) = state.replace('_', ' ')

/** what a todo row says after its title, shown and spoken. a section already says part of it (good.md, rule 1). */
private fun rowEnd(item: HomeWorkItem, today: LocalDate, completed: Boolean): Pair<String, String> {
    if (completed) return "completed" to "completed"
    val state = item.state ?: return "" to ""
    val date = item.dueDate
    val dueWords = date?.let { due(it, today) }
    val dueSaid = date?.let { due(it, today, spoken = true) }
    val busy = words(state).takeIf { state == "blocked" || state == "doing_now" }
    return when (item.section) {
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
private val workSections = listOf("due", "habits", "next_deadline", "doing_now", "blocked", "next_up", "backlog", "done", "cancelled")

private fun WorkClock.lastRead(): String = "last read ${dayHead(today)} ${clock(asOf, zone)}"

@Composable
internal fun Hours(
    nav: Nav, api: HomeApi, reload: Pair<Int, Int>, settled: Boolean, visit: List<Route>, reads: TodoReads,
    history: ChatHistory, alerts: PhoneSetup?, moveAlerts: () -> Unit,
) {
    val context = LocalContext.current
    val (_, report) = LocalProblem.current
    val owed = LocalOwed.current
    val todo = (visit.lastOrNull() as? Route.Todo)?.id
    var open by rememberSaveable { mutableStateOf(ArrayList(listOfNotNull(todo))) }
    LaunchedEffect(visit) { if (todo != null && todo !in open) open = ArrayList(open + todo) }

    val revision = reads.revision
    val scope = rememberCoroutineScope()
    val submit: (WorkCommand, CompletionPlace?) -> Unit = { command, place ->
        scope.launch { reads.submit(command, place, api, history) }
    }
    reads.index.load(revision, reload, poll = settled) { reads.readIndex(api, revision) }
    reads.home.load("/api/home", reload, poll = settled) { api.selectedHome() }
    for (id in (open + reads.places.keys + reads.completions.keys).distinct()) key(id) {
        reads.records.getOrPut(id, ::ReadState).load(id to revision, reload, poll = settled) {
            reads.readDetail(id, api, revision)
        }
    }
    for (id in open) key(id) {
        val path = "/api/todos/$id"
        reads.results.getOrPut(id, ::ReadState).load("$path/results", reload, poll = settled) { api.read("$path/results") }
    }
    // older pages of results are read once each, not polled; [todoRows] asks for one when the result above it is
    // composed.
    for ((page, state) in reads.earlier) key(page) {
        val id = page.substringBefore('?')
        val path = "/api/todos/$id/results?before=${Uri.encode(page.substringAfter("?before="))}"
        if (id in open) state.load(path, reload) { api.read(path) }
    }
    val indexRead = reads.index.data
    val index = indexRead?.value
    val indexAvailable = settled && reads.index.error == null && index?.clock?.stale == false
    val indexReady = indexAvailable && indexRead?.revision == revision
    val today = index?.clock?.today ?: todo?.let { reads.records[it]?.data?.value?.clock?.today } ?: LocalDate.now()
    val summaries = remember(index) { index?.items.orEmpty().associateBy { it.id } }
    val sections = summaries.values.groupBy { checkNotNull(it.section) }.mapValues { (_, rows) ->
        rows.toMutableList()
    }.toMutableMap()
    val retained = reads.places.values.filter { it.item.id !in summaries && !reads.recordGone(it.item.id) }.sortedBy { it.rank }
    for ((item, rank) in retained) {
        val section = sections.getOrPut(checkNotNull(item.section)) { mutableListOf() }
        section.add(rank.coerceAtMost(section.size), item)
    }
    val sectionIds = sections.values.flatten().mapTo(HashSet()) { it.id }
    // an exact link outside the index stands above the sections. unsettled writes stay reachable there too.
    val loose = (listOfNotNull(todo) + reads.pending.keys + reads.completions.keys.filterNot(reads::recordGone)
        + reads.notices.keys).distinct().filterNot { it in sectionIds }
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
            if (home != null) key(home) {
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
                        report(if (nav.openInBrowser(route)) null else "could not open the browser")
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
    else if (!index.clock.stale && reads.index.error == null && summaries.isEmpty() && loose.isEmpty()) {
        rows += "empty" to @Composable {
            BasicText("no active todos or habits", Modifier.padding(top = 16.dp), type.murmur)
        }
    }
    for (id in loose) {
        val detailRead = reads.records[id]?.data
        val detail = detailRead?.value
        val available = settled && detail?.clock?.stale == false && reads.records[id]?.error == null
        rows.todoRows(id, detail?.item, detail?.clock, available && detailRead?.revision == revision, available,
            settled, null, todo == id, open, reads, nav, setOpen, submit)
    }
    for (section in sections.keys.sortedBy { workSections.indexOf(it).let { rank -> if (rank < 0) Int.MAX_VALUE else rank } }) {
        rows += "section/$section" to @Composable {
            BasicText(words(section), Modifier.padding(top = 20.dp).semantics { heading() }, type.caps)
        }
        for ((rank, item) in sections.getValue(section).withIndex()) {
            rows.todoRows(item.id, item, index?.clock, indexReady && item.id in summaries, indexAvailable,
                settled, CompletionPlace(item, rank), todo == item.id, open, reads, nav, setOpen, submit)
        }
    }
    if (index != null) rows += "checked" to @Composable {
        Column(Modifier.padding(top = 20.dp)) {
            val account = index.clock
            val problem = reads.index.error
            val status = when {
                problem != null -> "$problem · ${account.lastRead()}"
                account.stale -> "nexus unavailable · ${account.lastRead()}"
                else -> "checked ${clock(account.asOf, account.zone)}"
            }
            BasicText(status, style = type.murmur)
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
    var retainedVisits by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    if (reachable.isNotEmpty()) {
        SideEffect {
            if (retainedVisits != reachable) {
                for (dropped in retainedVisits) if (dropped != root && dropped !in reachable) scrolls.removeState(dropped)
                retainedVisits = ArrayList(reachable)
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

// a work row and, unfolded, its notes, check, about and results. each result is a row of the list, so the page
// past the fiftieth is asked for only when the row before it is composed: in view, or about to be.
private fun Rows.todoRows(
    id: String, item: HomeWorkItem?, account: WorkClock?, ready: Boolean, available: Boolean, settled: Boolean, place: CompletionPlace?,
    addressed: Boolean, open: ArrayList<String>, reads: TodoReads, nav: Nav, setOpen: (ArrayList<String>) -> Unit,
    submit: (WorkCommand, CompletionPlace?) -> Unit,
) {
    val expanded = id in open
    val record = reads.records[id]
    val gone = reads.recordGone(id)
    val command = reads.pending[id]
    val sending = id in reads.sending
    val undo = reads.completions[id]?.takeUnless { gone }
    val notice = reads.notices[id]
    val detailRead = record?.data
    val detail = detailRead?.value
    val reopenHere = addressed && expanded && (detail?.item?.state == "done" || command?.operation == WorkOperation.Reopen)
    if (item == null) {
        this += id to @Composable {
            Column(horizontalAlignment = Alignment.Start) {
                when {
                    command != null -> WordButton(
                        if (sending) "saving ${command.operation.label}" else "retry ${command.operation.label}",
                        { submit(command, place) },
                    )
                    undo != null -> WordButton("undo completion", { submit(WorkCommand.create(id, WorkOperation.Undo, originalId = undo), null) })
                    notice != null -> Unit
                    gone -> BasicText("this item is no longer available", style = type.murmur)
                    else -> record?.status(opening = "opening this item", polled = true)
                }
                if (notice != null) WorkNotice(notice)
            }
        }
        if (expanded && gone) workResults(id, reads, nav)
        return
    }
    this += id to @Composable {
        val context = LocalContext.current
        val (_, report) = LocalProblem.current
        val title = item.title
        val (shown, spoken) = rowEnd(item, account?.today ?: item.date ?: LocalDate.now(), undo != null)
        Column {
            Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                WorkCheck(
                    item, account, ready, available, undo, command?.takeUnless { reopenHere }, sending,
                    { submit(it, place) },
                )
                Pressable(
                    listOf(title, spoken).filter(String::isNotEmpty).joinToString(", "),
                    { setOpen(ArrayList(if (expanded) open - id else open + id)) },
                    Modifier.weight(1f).semantics { stateDescription = if (expanded) "expanded" else "collapsed" },
                    clickLabel = if (expanded) "collapse" else "expand",
                    copyLink = { copyLink(context, Route.Todo(id)) },
                ) {
                    Column(Modifier.fillMaxWidth()) {
                        BasicText(title, style = if (expanded) type.unfolded else type.body)
                        if (shown.isNotEmpty()) BasicText(shown, style = type.row.copy(color = inks.faded))
                    }
                }
                Pressable("open $title in nexus", { openOutside(context, item.nexus, "nexus", report) }) {
                    BasicText("⁂", style = type.body.copy(color = inks.rubric))
                }
            }
            if (notice != null) WorkNotice(notice)
        }
    }
    if (!expanded) return

    this += "$id/record" to @Composable {
        val context = LocalContext.current
        val (_, report) = LocalProblem.current
        Column(Modifier.padding(bottom = 4.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            if (gone) {
                BasicText("this item is no longer available", style = type.murmur)
                return@Column
            }
            if (detail == null) {
                record?.status(opening = "opening this item", polled = true)
                return@Column
            }
            val issue = record.error ?: "nexus unavailable".takeIf { detail.clock.stale }
            if (issue != null) BasicText("$issue · ${detail.clock.lastRead()}", style = type.murmur)
            if (detail.body.isNotEmpty()) BasicText(detail.body, style = type.body)
            if (detail.hasMoreText) {
                WordButton("read full text in nexus", { openOutside(context, detail.item.nexus, "nexus", report) })
            }
            detail.item.source?.let { source ->
                WordButton("open source", { openOutside(context, source, "the source", report) },
                    label = "open source for ${detail.item.title}")
            }
            detail.wakeAt?.let { wake ->
                val passed = wake <= detail.clock.asOf
                BasicText("${if (passed) "check was due" else "next check"} ${at(wake)}", style = type.row)
            }
            if (reopenHere) {
                val retry = command?.takeIf { it.operation == WorkOperation.Reopen }
                val available = settled && detailRead.revision == reads.revision && !detail.clock.stale &&
                    record.error == null && command == null
                val label = when {
                    retry != null && sending -> "reopening"
                    retry != null -> "retry reopening"
                    else -> "reopen"
                }
                WordButton(label, { submit(retry ?: WorkCommand.create(id, WorkOperation.Reopen), null) },
                    label = "$label ${detail.item.title}", enabled = retry != null || available)
            } else if (!addressed && detail.item.state == "done") {
                WordButton("open detail", { nav.follow(Route.Todo(id), detail.item.title) }, label = "open details for ${detail.item.title}")
            }
            SortButton(Sort.About, "write to jarvis about ${detail.item.title}", { nav.about(DiscussionRef.Todo(id)) })
        }
    }
    workResults(id, reads, nav)
}

private fun Rows.workResults(id: String, reads: TodoReads, nav: Nav) {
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
            if (older.received && older.data == null) BasicText("these results are no longer available", style = type.murmur)
            else older.status(opening = "opening earlier results")
        }
        page = older.data
    }
}

@Composable
private fun WorkNotice(words: String) {
    BasicText(words, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, type.murmur)
}

@Composable
private fun WorkCheck(
    item: HomeWorkItem, account: WorkClock?, ready: Boolean, available: Boolean,
    undo: String?, pending: WorkCommand?, sending: Boolean,
    submit: (WorkCommand) -> Unit,
) {
    val title = item.title
    val habit = item.kind == WorkKind.Habit
    val day = if (habit) item.date else account?.today
    val checked = item.checked == true
    val operation = when {
        pending != null -> pending.operation
        undo != null -> WorkOperation.Undo
        habit && day != null -> WorkOperation.SetCheck
        item.openTodo && day != null -> WorkOperation.Complete
        else -> null
    }
    if (operation == null) {
        Box(Modifier.size(48.dp), contentAlignment = Alignment.Center) {
            if (item.state == "done") CheckInk(checked = true, enabled = false, pressed = false)
        }
        return
    }
    val savedDay = pending?.date?.let { " on ${dayHead(it)}" }.orEmpty()
    val label = when {
        pending != null && sending -> "saving ${pending.operation.label} for $title$savedDay"
        pending != null -> "retry ${pending.operation.label} for $title$savedDay"
        undo != null -> "undo completion of $title"
        habit -> "${if (checked) "clear check for" else "check"} $title for ${dayHead(checkNotNull(day))}"
        else -> "complete $title"
    }
    val enabled = pending != null || undo != null || available
    // Keep the focus target through a confirmed write and the read that follows it. Further activations coalesce.
    Pressable(label, {
        when {
            pending != null -> submit(pending)
            undo != null -> submit(WorkCommand.create(item.id, WorkOperation.Undo, originalId = undo))
            ready -> submit(WorkCommand.create(item.id, operation, day, checked = (!checked).takeIf { habit }))
        }
    }, Modifier.semantics {
        stateDescription = when {
            sending -> "saving"
            pending != null -> "unconfirmed"
            undo != null -> "completed"
            habit && item.checked == null -> "no record"
            habit && checked -> "checked"
            habit -> "unchecked"
            !ready -> "waiting for a fresh read"
            else -> "open"
        }
    }, enabled = enabled) { pressed ->
        val sort = when {
            pending != null && !sending -> Sort.Again
            undo != null -> Sort.Undo
            else -> null
        }
        if (sort != null) SortGlyph(sort, inks.ink, size = SortSize.InRow, state = if (pressed) SortState.Pressed else SortState.Rest)
        else CheckInk(checked, enabled, pressed)
    }
}

@Composable
private fun CheckInk(checked: Boolean, enabled: Boolean, pressed: Boolean) {
    val ink = if (enabled) inks.ink else inks.faded
    Canvas(Modifier.size(20.dp)) {
        val stroke = (if (pressed) 2.dp else 1.4.dp).toPx()
        drawCircle(ink, radius = 6.dp.toPx(), style = Stroke(stroke))
        if (checked) {
            val bend = center + Offset(-1.dp.toPx(), 2.dp.toPx())
            drawLine(ink, center + Offset(-3.dp.toPx(), 0f), bend, stroke, StrokeCap.Round)
            drawLine(ink, bend, center + Offset(3.dp.toPx(), -2.dp.toPx()), stroke, StrokeCap.Round)
        }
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
