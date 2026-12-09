package dev.niels.jarvis

import android.content.Context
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
import androidx.compose.foundation.layout.width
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
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Path
import androidx.compose.ui.graphics.PathEffect
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.drawscope.scale
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.io.IOException
import java.time.LocalDate
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/** A settled write requires a new read before the next gesture can use its value. */
internal data class WorkRead<T>(val value: T, val revision: Int)

/** hours' reads, held by the shell for the visit so a return or a recreation shows the last content at once. */
internal class TodoReads(context: Context) {
    val index = ReadState<WorkRead<HomeWorkIndex>>()
    val home = ReadState<HomeRef.Artifact>()
    // state, so a title read from here is observed by whoever shows it.
    val records = mutableStateMapOf<String, ReadState<WorkRead<HomeWorkDetail?>>>()
    private val commands = context.getSharedPreferences("pending-habit-checks", Context.MODE_PRIVATE)
    val pending = mutableStateMapOf<String, HabitCheck>().apply {
        for ((id, body) in commands.all) put(id, HabitCheck(id, body as String))
    }
    val sending = mutableStateMapOf<String, Unit>()
    val notices = mutableStateMapOf<String, String>()
    var revision by mutableIntStateOf(0)
        private set

    /** a todo's title from what is already read, the index first, then its record; never a read of its own. */
    fun title(id: String): String? =
        index.data?.value?.items?.firstOrNull { it.id == id }?.title
            ?: records[id]?.data?.value?.item?.title

    fun recordGone(id: String): Boolean = records[id]?.data?.let { it.value == null } == true

    suspend fun submit(command: HabitCheck, api: HomeApi, history: ChatHistory) {
        val id = command.itemId
        if (id in sending || pending[id]?.id?.let { it != command.id } == true) return
        sending[id] = Unit
        pending[id] = command
        notices.remove(id)
        try {
            // Save the exact request before it can reach the server, including across phone restarts.
            if (!withContext(Dispatchers.IO) { commands.edit().putString(id, command.body).commit() }) {
                notices[id] = "could not save this change on the phone"
                return
            }
            val refused = try {
                api.checkHabit(command)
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
                if (refused != null) notices[id] = when {
                    refused.status == 404 -> "this item is no longer available"
                    refused.detail == "command_payload_changed" -> "jarvis refused the saved command"
                    refused.status == 409 -> "this item changed before the habit check could be saved"
                    else -> "jarvis could not apply this habit check"
                }
                revision++
            }
        } catch (error: IOException) {
            notices[id] = "could not confirm this habit check"
            if (error is SignInRequired || error is ViewerUpdateRequired) history.rejectAccess(error)
        } finally {
            sending.remove(id)
        }
    }
}

private typealias Rows = MutableList<Pair<String, @Composable () -> Unit>>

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
    val urls = visit.map { Routes.url(it).toString() }
    val reachable = visit.mapIndexedNotNull { depth, route ->
        if (route == Route.Todos || route is Route.Todo) urls.take(depth + 1).joinToString("\n") else null
    }
    val root = Routes.url(Route.Todos).toString()
    val waitingVisit = reachable.lastOrNull() ?: root
    var open by rememberSaveable { mutableStateOf(ArrayList(listOfNotNull(todo))) }
    var waitingByVisit by rememberSaveable { mutableStateOf(hashMapOf<String, Boolean>()) }
    val indexedVisit = remember(visit) { mutableStateOf(false) }
    val priorIndex = remember(visit) { reads.index.checked to reads.index.failure }
    LaunchedEffect(visit) { if (todo != null && todo !in open) open = ArrayList(open + todo) }

    val revision = reads.revision
    val scope = rememberCoroutineScope()
    val submit: (HabitCheck) -> Unit = { command ->
        scope.launch { reads.submit(command, api, history) }
    }
    reads.index.load(revision to visit, reload, poll = settled) {
        val index = api.workIndex()
        if (!index.clock.stale) indexedVisit.value = true
        WorkRead(index, revision)
    }
    reads.home.load("/api/home", reload, poll = settled) { api.selectedHome() }
    for (id in open) key(id) {
        reads.records.getOrPut(id, ::ReadState).load(id to revision, reload, poll = settled) {
            WorkRead(api.workDetail(id, reads.records[id]?.data?.value), revision)
        }
    }
    val indexRead = reads.index.data
    val index = indexRead?.value
    val indexAvailable = settled && reads.index.error == null && index?.clock?.stale == false
    val indexReady = indexAvailable && indexRead?.revision == revision
    val today = index?.clock?.today ?: todo?.let { reads.records[it]?.data?.value?.clock?.today } ?: LocalDate.now()
    val summaries = remember(index) { index?.items.orEmpty().associateBy { it.id } }
    val showWaiting = waitingByVisit[waitingVisit] ?: (todo?.let(summaries::get)?.section == WorkSection.Waiting)
    val waiting = index?.waiting?.let { tally ->
        listOfNotNull(
            "${tally.backlog} in backlog".takeIf { tally.backlog > 0 },
            "${tally.blocked} blocked".takeIf { tally.blocked > 0 },
        ).joinToString(" · ")
    }.orEmpty()
    val (waitingItems, agenda) = remember(index) { summaries.values.partition { it.section == WorkSection.Waiting } }
    val loose = (listOfNotNull(todo) + reads.pending.keys
        + reads.notices.keys).distinct().filterNot { it in summaries }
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
            open, reads, nav, setOpen, submit)
    }
    for (item in agenda) {
        rows.todoRows(item.id, item, index?.clock, indexReady, indexAvailable, open, reads, nav, setOpen, submit)
    }
    if (waiting.isNotEmpty()) {
        rows += "waiting" to @Composable {
            Pressable(waiting, {
                waitingByVisit = HashMap(waitingByVisit).apply { put(waitingVisit, !showWaiting) }
            },
                Modifier.semantics { stateDescription = if (showWaiting) "expanded" else "collapsed" },
                clickLabel = if (showWaiting) "hide waiting todos" else "show waiting todos") {
                BasicText(waiting, Modifier.fillMaxWidth(), style = type.murmur)
            }
        }
        if (showWaiting) for (item in waitingItems) {
            rows.todoRows(item.id, item, index?.clock, indexReady, indexAvailable, open, reads, nav, setOpen, submit)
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
    var retainedVisits by rememberSaveable { mutableStateOf(arrayListOf<String>()) }
    if (reachable.isNotEmpty()) {
        SideEffect {
            if (retainedVisits != reachable) {
                val dropped = retainedVisits.filter { it != root && it !in reachable }
                for (visitKey in dropped) scrolls.removeState(visitKey)
                if (dropped.isNotEmpty()) {
                    waitingByVisit = HashMap(waitingByVisit).apply { for (visitKey in dropped) remove(visitKey) }
                }
                retainedVisits = ArrayList(reachable)
            }
        }
        scrolls.SaveableStateProvider(reachable.last()) {
            var anchor by rememberSaveable { mutableStateOf<String?>(null) }
            var offset by rememberSaveable { mutableIntStateOf(0) }
            var rank by rememberSaveable { mutableIntStateOf(0) }
            var placed by rememberSaveable { mutableStateOf(todo == null) }
            var restored by remember { mutableStateOf(false) }
            val todoOf = { key: String -> key.takeUnless { it.startsWith("owed/") }?.substringBefore('/') }
            val exactDetail = todo?.let(summaries::containsKey) == false &&
                (reads.index.checked != priorIndex.first || reads.index.failure !== priorIndex.second)
            val readyToPlace = indexedVisit.value || exactDetail
            val ranked by rememberUpdatedState(remember(index, showWaiting) {
                (if (showWaiting) agenda + waitingItems else agenda).map { it.id }
            })
            LaunchedEffect(keys, settled, readyToPlace) {
                if (!settled || restored) return@LaunchedEffect
                if (!placed) {
                    if (!readyToPlace) return@LaunchedEffect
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
                val owner = todoOf(saved)
                if (index == null) return@LaunchedEffect
                val fallback = owner?.takeIf { it in keys }
                    ?: ranked.elementAtOrNull(rank.coerceAtMost(ranked.size - 1))
                list.scrollToItem(fallback?.let(keys::indexOf) ?: 0)
                restored = true
            }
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

private fun Rows.todoRows(
    id: String, item: HomeWorkItem?, account: WorkClock?, ready: Boolean, available: Boolean,
    open: ArrayList<String>, reads: TodoReads, nav: Nav, setOpen: (ArrayList<String>) -> Unit,
    submit: (HabitCheck) -> Unit,
) {
    val expanded = id in open
    val record = reads.records[id]
    val gone = reads.recordGone(id)
    val command = reads.pending[id]
    val sending = id in reads.sending
    val notice = reads.notices[id]
    val detail = record?.data?.value
    if (item == null) {
        this += id to @Composable {
            Column(horizontalAlignment = Alignment.Start) {
                when {
                    command != null -> WordButton(
                        if (sending) "saving habit check" else "retry habit check",
                        { submit(command) },
                    )
                    notice != null -> Unit
                    gone -> BasicText("this item is no longer available", style = type.murmur)
                    else -> record?.status(opening = "opening this item", polled = true)
                }
                if (notice != null) WorkNotice(notice)
            }
        }
        return
    }
    this += id to @Composable {
        val context = LocalContext.current
        val (_, report) = LocalProblem.current
        val title = item.title
        val state = (item.sign as? WorkSign.Todo)?.state
        val day = account?.today
        val deadline = item.dueDate
        val baseStyle = if (expanded) type.unfolded else type.body
        val titleStyle = when (state) {
            WorkState.Done -> baseStyle.copy(color = inks.faded)
            WorkState.Cancelled -> baseStyle.copy(color = inks.faded, textDecoration = TextDecoration.LineThrough)
            else -> baseStyle
        }
        val spoken = listOfNotNull(title, state?.wire?.replace('_', ' '),
            if (deadline != null && day != null) "due ${due(deadline, day, spoken = true)}" else null,
        ).joinToString(", ")
        Column {
            Row(Modifier.fillMaxWidth().padding(top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                val habit = item.sign as? WorkSign.Habit
                if (habit?.day != null) HabitButton(item, habit, ready, available, command, sending, submit)
                else Box(Modifier.width(48.dp), contentAlignment = Alignment.Center) { WorkInk(item.sign) }
                Pressable(
                    spoken,
                    { setOpen(ArrayList(if (expanded) open - id else open + id)) },
                    Modifier.weight(1f).semantics { stateDescription = if (expanded) "expanded" else "collapsed" },
                    clickLabel = if (expanded) "collapse" else "expand",
                    copyLink = { copyLink(context, Route.Todo(id)) },
                ) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        BasicText(title, Modifier.weight(1f).alignByBaseline(), style = titleStyle)
                        if (deadline != null && day != null && state != WorkState.Done && state != WorkState.Cancelled) {
                            val color = when {
                                deadline < day -> inks.rubric
                                deadline == day -> inks.workAccent
                                else -> inks.faded
                            }
                            BasicText(due(deadline, day), Modifier.alignByBaseline(),
                                style = type.row.copy(color = color), maxLines = 1, softWrap = false)
                        }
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
            val reader = reader(null, { nav.follow(it) }, nexus = detail.item.nexus)
            val document = remember(detail.body, detail.item.title) {
                val firstLine = detail.body.substringBefore('\n')
                val repeatsTitle = firstLine == detail.item.title && MessageDocument(firstLine).destinations.isEmpty()
                MessageDocument(if (repeatsTitle) detail.body.substringAfter('\n', "") else detail.body)
            }
            TodoText(document, reader)
            detail.completedOn?.let { BasicText("completed · ${dayHead(it)}", style = type.row) }
            val seen = document.destinations.mapNotNullTo(mutableSetOf(), reader::address)
            for ((label, href) in detail.links) {
                val action = reader.destination(href)
                if (action != null && seen.add(href)) WordButton(label, action)
            }
            detail.wakeAt?.let { wake ->
                val passed = wake <= detail.clock.asOf
                BasicText("${if (passed) "check was due" else "next check"} ${at(wake)}", style = type.row)
            }

        }
    }
}

@Composable
private fun WorkNotice(words: String) {
    BasicText(words, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, type.murmur)
}

@Composable
private fun HabitButton(
    item: HomeWorkItem, habit: WorkSign.Habit, ready: Boolean, available: Boolean, pending: HabitCheck?,
    sending: Boolean, submit: (HabitCheck) -> Unit,
) {
    val checked = habit.checked == true
    val date = checkNotNull(habit.day)
    val day = dayHead(pending?.date ?: date)
    val label = when {
        sending -> "saving habit check for ${item.title} on $day"
        pending != null -> "retry habit check for ${item.title} on $day"
        else -> "${if (checked) "clear check for" else "check"} ${item.title} for $day"
    }
    val enabled = pending != null || available
    Pressable(label, {
        if (pending != null) submit(pending) else if (ready) submit(HabitCheck.create(item.id, date, !checked))
    }, Modifier.semantics {
        stateDescription = when {
            sending -> "saving"
            pending != null -> "unconfirmed"
            habit.checked == null -> "no record"
            checked -> "checked"
            else -> "unchecked"
        }
    }, enabled = enabled) { pressed ->
        if (pending != null && !sending) SortGlyph(Sort.Again, inks.ink, size = SortSize.InRow, state = if (pressed) SortState.Pressed else SortState.Rest)
        else WorkInk(habit, enabled, pressed)
    }
}

@Composable
private fun WorkInk(sign: WorkSign, enabled: Boolean = true, pressed: Boolean = false) {
    val ink = when {
        !enabled || sign is WorkSign.Habit && sign.day == null -> inks.faded
        pressed || sign is WorkSign.Habit && sign.checked == true -> inks.workAccent
        else -> inks.ink
    }
    val paper = inks.paper
    Canvas(Modifier.size(20.dp)) {
        val unit = size.width / 24f
        val middle = Offset(12f, 12f)
        val stroke = Stroke(1.5f, cap = StrokeCap.Round)
        scale(unit, unit, Offset.Zero) {
            when (sign) {
                is WorkSign.Habit -> {
                    val kept = sign.day != null && sign.checked == true
                    val edge = if (kept) 3.25f else 4.25f
                    val diamond = Path().apply {
                        moveTo(12f, edge)
                        lineTo(24f - edge, 12f)
                        lineTo(12f, 24f - edge)
                        lineTo(edge, 12f)
                        close()
                    }
                    if (kept) drawPath(diamond, ink) else drawPath(diamond, ink, style = stroke)
                }
                is WorkSign.Todo -> {
                    if (sign.state != WorkState.Done) {
                        val ring = if (sign.state == WorkState.Backlog)
                            Stroke(1.5f, pathEffect = PathEffect.dashPathEffect(floatArrayOf(6.4f, 3.81f), 3.2f))
                        else stroke
                        drawCircle(ink, radius = 6.5f, center = middle, style = ring)
                    }
                    when (sign.state) {
                        WorkState.Done -> {
                            drawCircle(ink, radius = 7.75f, center = middle)
                            val tick = Path().apply {
                                moveTo(8.75f, 12.25f)
                                lineTo(11f, 14.5f)
                                lineTo(15.25f, 10.25f)
                            }
                            drawPath(tick, paper, style = stroke)
                        }
                        WorkState.DoingNow -> drawArc(ink, 90f, 180f, true, Offset(5.5f, 5.5f), Size(13f, 13f))
                        WorkState.Blocked -> drawLine(ink, Offset(9f, 12f), Offset(15f, 12f), 1.5f, StrokeCap.Round)
                        WorkState.Cancelled -> drawLine(ink, Offset(8.4f, 15.6f), Offset(15.6f, 8.4f), 1.5f, StrokeCap.Round)
                        WorkState.NextUp, WorkState.Backlog -> Unit
                    }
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
