package dev.niels.jarvis

import android.graphics.Bitmap
import android.os.SystemClock
import android.text.format.Formatter
import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.Image
import androidx.compose.foundation.content.consume
import androidx.compose.foundation.content.contentReceiver
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.BasicText
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.foundation.text.input.TextFieldLineLimits
import androidx.compose.foundation.text.input.TextFieldState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.produceState
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.withFrameNanos
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.focus.FocusDirection
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.isCtrlPressed
import androidx.compose.ui.input.key.isMetaPressed
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.layout.Layout
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalSoftwareKeyboardController
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import java.io.IOException
import java.util.UUID
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/**
 * everything pressed that is not content, bottom up: the index, the composer, slips and the reference, the docket,
 * and status words. the rows above the field and the index take what they need; the field takes
 * what is left of [LocalFootBudget], between one line and six, then scrolls. only one line of field and rows that
 * already pass the budget (large type) pass it.
 */
@OptIn(ExperimentalFoundationApi::class)
@Composable
internal fun Foot(
    drafts: Drafts, history: ChatHistory, presence: Presence, api: HomeApi, reload: Pair<Int, Int>, page: Page,
    onPage: (Page) -> Unit, talk: Talk, pendingRef: DiscussionRef?, closeRef: () -> Unit, problem: String?,
    focus: Boolean, focused: () -> Unit, keyboardUp: Boolean, plateOpen: Boolean,
) {
    val context = LocalContext.current
    val keyboard = LocalSoftwareKeyboardController.current
    val windowFocused = LocalWindowInfo.current.isWindowFocused
    val budget = LocalFootBudget.current
    val updateRequired = history.latest.failure is ViewerUpdateRequired
    val draft = drafts.draft
    val field = remember { FocusRequester() }
    val input = remember(draft?.id) { TextFieldState(draft?.text.orEmpty()) }
    val picker = rememberLauncherForActivityResult(ActivityResultContracts.OpenMultipleDocuments()) {
        if (history.latest.failure !is ViewerUpdateRequired) drafts.append(it)
    }
    var fieldFocused by remember { mutableStateOf(false) }
    var confirmDiscard by remember(draft?.id) { mutableStateOf(false) }
    // a second reference over words waits here for move or keep; a reference while locked is refused in words.
    var asking by remember { mutableStateOf<DiscussionRef?>(null) }
    var refused by remember { mutableStateOf<String?>(null) }
    var sendingWords by remember(drafts.sendingSince) { mutableStateOf(false) }
    var mayStop by remember(drafts.sendingSince) { mutableStateOf(false) }
    val words = input.text.toString()
    val sending = drafts.sending
    val held = draft?.held == true && !sending
    val ready = !history.latest.authorityLost && draft != null && !sending && (!held || drafts.receiptCheck == ReceiptCheck.Missing) &&
        drafts.copying == 0 && draft.canSend(words)
    val composerProblem = refused ?: drafts.problem ?: "message or files are too large.".takeIf {
        words.toByteArray(Charsets.UTF_8).size > TextLimit
    }
    // the stream's text edge (Conversation.kt's 24dp list padding), so the field's words stand on the turn's axis.
    val axis = 24.dp + ownerAxis()
    var reached by rememberSaveable { mutableStateOf(listOf<String>()) }

    fun keepWords() {
        confirmDiscard = false
        asking = null
        field.requestFocus()
    }
    fun submit() {
        if (!ready || history.latest.authorityLost || confirmDiscard || asking != null || plateOpen) return
        field.requestFocus()
        if (drafts.send(words, api, history, talk.recordShownOnSend)) talk.sent++
    }

    LaunchedEffect(input, draft?.id) {
        val id = draft?.id ?: return@LaunchedEffect
        snapshotFlow { input.text.toString() }.collect { drafts.edit(id, it) }
    }
    LaunchedEffect(pendingRef, draft != null, updateRequired) {
        if (updateRequired) return@LaunchedEffect
        val ref = pendingRef ?: return@LaunchedEffect
        val current = drafts.draft ?: return@LaunchedEffect
        closeRef()
        when {
            drafts.locked -> refused = SettleEarlier
            current.ref != null && current.ref != ref && input.text.isNotBlank() -> asking = ref
            else -> drafts.reference(ref)
        }
    }
    LaunchedEffect(drafts.locked) { if (!drafts.locked) refused = null }
    LaunchedEffect(draft?.ref) { if (draft?.ref == null) asking = null }
    LaunchedEffect(focus, windowFocused, plateOpen, updateRequired, asking, draft != null) {
        if (updateRequired) {
            keyboard?.hide()
            return@LaunchedEffect
        }
        if (focus && windowFocused && !plateOpen && asking == null && draft != null && field.requestFocus(FocusDirection.Enter)) {
            withFrameNanos { }
            keyboard?.show()
            focused()
        }
    }
    LaunchedEffect(drafts.sendingSince) {
        val began = drafts.sendingSince ?: return@LaunchedEffect
        delay((began + 400 - SystemClock.elapsedRealtime()).coerceAtLeast(0))
        sendingWords = true
        delay((began + 10_000 - SystemClock.elapsedRealtime()).coerceAtLeast(0))
        mayStop = true
    }

    // A retry carries the original intent even if presence now offers the opposite action.
    var pendingControl by rememberSaveable { mutableStateOf<Pair<String, OwnerControl>?>(null) }
    var controlResult by rememberSaveable(reload.second, history.authorizationEpoch) { mutableStateOf<String?>(null) }
    var sendingControl by remember { mutableStateOf(false) }
    var answeredAtBeat by remember(presence) { mutableStateOf<Long?>(null) }
    val scope = rememberCoroutineScope()
    fun offeredControl(): OwnerControl? = pendingControl?.second
        ?: presence.control.takeIf { presence.hasReading && answeredAtBeat != presence.beat }

    fun sendControl(command: OwnerControl) {
        if (sendingControl || history.latest.authorityLost || offeredControl() != command) return
        val previous = pendingControl
        val submission = previous ?: (UUID.randomUUID().toString() to command)
        pendingControl = submission
        sendingControl = true
        controlResult = null
        scope.launch {
            try {
                controlResult = when (api.submitControl(submission.first, command)) {
                    200, 201 -> "${command.wire} received."
                    400, 413 -> {
                        // A pre-ingress refusal on a replay says nothing about the first attempt.
                        if (previous != null) return@launch
                        "${command.wire} was refused."
                    }
                    409, 422 -> "${command.wire} was refused."
                    401 -> throw SignInRequired()
                    426 -> throw ViewerUpdateRequired()
                    else -> return@launch
                }
                pendingControl = null
                answeredAtBeat = presence.beat
            } catch (error: SignInRequired) {
                history.rejectAccess(error)
            } catch (error: ViewerUpdateRequired) {
                history.rejectAccess(error)
            } catch (_: IOException) {
                // The service may have accepted it. Leave the saved pair available for an explicit retry.
            } finally {
                sendingControl = false
                if (!history.latest.authorityLost) presence.requestChat(reload = true)
            }
        }
    }

    BackHandler(enabled = !plateOpen && !updateRequired && (confirmDiscard || asking != null), onBack = ::keepWords)
    if (plateOpen) return

    val rowStyle = type.row
    val handStyle = type.owner
    Layout(
        contents = listOf(
            {
                Column(Modifier.fillMaxWidth().verticalScroll(rememberScrollState())) {
                    (problem ?: history.writeProblem)?.let { FootStatus(it, Gutter) }
                    if (!history.latest.authorityLost) {
                        val controlWords = pendingControl?.second?.wire
                        val feedback = when {
                            controlWords == null -> controlResult
                            sendingControl -> "sending $controlWords…"
                            else -> "$controlWords receipt unavailable."
                        }
                        feedback?.let { FootStatus(it, Gutter) }
                    }
                    if (!history.latest.authorityLost && page == Page.Conversation && !keyboardUp) Docket(talk, reached) { reached = it }
                    if (draft != null && draft.files.isNotEmpty()) {
                        Row(Modifier.fillMaxWidth().horizontalScroll(rememberScrollState()).padding(start = axis, end = 16.dp),
                            horizontalArrangement = Arrangement.spacedBy(16.dp)) {
                            for (file in draft.files) key(draft.id, file.slot) {
                                val thumbnail by produceState<Bitmap?>(null, file.sha256) {
                                    if (file.sha256 != null) value = drafts.thumbnail(file.slot)
                                }
                                val note = file.problem ?: Formatter.formatShortFileSize(context, file.size).lowercase()
                                Row(Modifier.heightIn(min = 48.dp), verticalAlignment = Alignment.CenterVertically) {
                                    Row(Modifier.clearAndSetSemantics { contentDescription = "${file.name}, $note" },
                                        verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                                        Box(Modifier.size(32.dp), contentAlignment = Alignment.Center) {
                                            thumbnail?.let { Image(it.asImageBitmap(), null, Modifier.size(32.dp)) }
                                                ?: BasicText(file.name.substringAfterLast('.', "").take(5), style = type.caps,
                                                    maxLines = 1, overflow = TextOverflow.Ellipsis)
                                        }
                                        Column(Modifier.widthIn(max = 200.dp)) {
                                            BasicText(file.name, style = rowStyle, maxLines = 1, overflow = TextOverflow.Ellipsis)
                                            BasicText(note, style = type.caps)
                                        }
                                    }
                                    if (!updateRequired && !drafts.locked) SortButton(Sort.Remove, "remove ${file.name}", { drafts.remove(file.slot) },
                                        size = SortSize.InRow)
                                }
                            }
                        }
                    }
                    val bound = draft?.ref
                    val next = asking
                    if (!updateRequired && next != null && bound != null) {
                        Column(Modifier.padding(start = axis, end = 16.dp)) {
                            BasicText("move these words from ${referenceTitle(bound, api, reload)} to ${referenceTitle(next, api, reload)}?", style = type.murmur)
                            Row(horizontalArrangement = Arrangement.spacedBy(24.dp)) {
                                WordButton("move", {
                                    drafts.reference(next)
                                    keepWords()
                                })
                                WordButton("keep", ::keepWords)
                            }
                        }
                    } else if (bound != null) {
                        val title = referenceTitle(bound, api, reload)
                        Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(start = axis, end = 4.dp),
                            verticalAlignment = Alignment.CenterVertically) {
                            Hanging(Mark.About, rowStyle, Modifier.weight(1f).clearAndSetSemantics { contentDescription = "about $title" }) {
                                BasicText(title, style = rowStyle, maxLines = 1, overflow = TextOverflow.Ellipsis)
                            }
                            if (!updateRequired && !drafts.locked) SortButton(Sort.Remove, "stop writing about $title", { drafts.reference(null) }, size = SortSize.InRow)
                        }
                    }
                    composerProblem?.let { FootStatus(it, axis) }
                    when {
                        confirmDiscard && !updateRequired -> Column(Modifier.padding(start = axis, end = 16.dp)) {
                            BasicText("discard these words? a send that did arrive stays in the conversation.", style = type.murmur)
                            Row(horizontalArrangement = Arrangement.spacedBy(24.dp)) {
                                WordButton("keep", ::keepWords)
                                WordButton("discard", {
                                    confirmDiscard = false
                                    drafts.discard()
                                    field.requestFocus()
                                })
                            }
                        }
                        held -> FootStatus(when (drafts.receiptCheck) {
                            ReceiptCheck.Checking -> "checking whether your message arrived…"
                            ReceiptCheck.Unavailable -> "could not check whether your message arrived"
                            ReceiptCheck.Missing -> ReceiptUnknown
                        }, axis)
                        sending && sendingWords -> FootStatus("sending…", axis)
                        drafts.copying > 0 -> FootStatus("adding files", axis)
                    }
                }
            },
            {
                if (draft != null) Column(Modifier.fillMaxWidth()) {
                    Line(ink = if (fieldFocused && !drafts.locked) inks.ink else inks.rule,
                        weight = if (fieldFocused && !drafts.locked) 2.dp else 1.dp)
                    Row(Modifier.fillMaxWidth().padding(end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.width(axis), contentAlignment = Alignment.CenterStart) {
                            val control = offeredControl()
                            if (control != null && !history.latest.authorityLost) {
                                val retry = pendingControl != null && !sendingControl
                                SortButton(
                                    when {
                                        retry -> Sort.Again
                                        control == OwnerControl.PAUSE -> Sort.Pause
                                        else -> Sort.Resume
                                    },
                                    if (retry) "retry ${control.wire}" else control.wire,
                                    { sendControl(control) },
                                    enabled = !sendingControl,
                                )
                            }
                        }
                        val hand = type.owner
                        if (updateRequired) {
                            BasicText(
                                words.ifEmpty { "to jarvis" }, Modifier.weight(1f).padding(vertical = 12.dp),
                                style = if (words.isEmpty() || sending) hand.copy(color = inks.faded) else hand,
                                maxLines = 6, overflow = TextOverflow.Ellipsis,
                            )
                        } else BasicTextField(
                            state = input, readOnly = drafts.locked,
                            textStyle = if (sending) hand.copy(color = inks.faded) else hand,
                            cursorBrush = SolidColor(if (drafts.locked) Color.Transparent else hand.color),
                            lineLimits = TextFieldLineLimits.MultiLine(minHeightInLines = 1, maxHeightInLines = 6),
                            modifier = Modifier.weight(1f).focusRequester(field)
                                .onFocusChanged { fieldFocused = it.isFocused }
                                .semantics {
                                    contentDescription = "to jarvis"
                                    if (sending) stateDescription = "sending"
                                    else if (held) stateDescription = "not confirmed"
                                }
                                .then(if (drafts.locked) Modifier else Modifier.contentReceiver { content ->
                                    val uris = mutableListOf<android.net.Uri>()
                                    val remainder = content.consume { item ->
                                        val uri = item.uri
                                        if (uri?.scheme == "content") uris.add(uri) else false
                                    }
                                    if (uris.isNotEmpty()) drafts.append(uris, content.platformTransferableContent?.extras)
                                    remainder
                                }),
                            decorator = { inner ->
                                Box(Modifier.fillMaxWidth().heightIn(min = 48.dp).padding(vertical = 12.dp),
                                    contentAlignment = Alignment.CenterStart) {
                                    if (words.isEmpty()) BasicText("to jarvis", Modifier.clearAndSetSemantics {}, hand.copy(color = inks.faded))
                                    inner()
                                }
                            },
                        )
                        if (!updateRequired) when {
                            sending -> if (mayStop) SortButton(Sort.Remove, "stop waiting", drafts::stopWaiting)
                            held -> {
                                SortButton(Sort.Send, "send again", ::submit, enabled = ready)
                                SortButton(Sort.Remove, "discard these words", { confirmDiscard = true })
                            }
                            else -> {
                                SortButton(Sort.Add, "add files", { picker.launch(arrayOf("*/*")) })
                                SortButton(Sort.Send, "send", ::submit, enabled = ready)
                            }
                        }
                    }
                }
            },
            {
                if (!updateRequired && !keyboardUp) Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceEvenly) {
                    val new = history.newTotal
                    val onConversation = page == Page.Conversation
                    LeafSort(Sort.Hours, "hours", page == Page.Hours, { if (page != Page.Hours) onPage(Page.Hours) })
                    LeafSort(
                        Sort.Conversation, if (new > 0) "conversation, $new new" else "conversation", onConversation,
                        { if (onConversation) talk.nextNew++ else onPage(Page.Conversation) }, new = new,
                        action = if (!onConversation) null else if (new > 0) "next new reply" else "latest",
                    )
                    LeafSort(Sort.Shelf, "shelf", page == Page.Shelf, { if (page != Page.Shelf) onPage(Page.Shelf) })
                }
            },
        ),
        modifier = Modifier.fillMaxWidth().then(if (updateRequired) Modifier else Modifier.onPreviewKeyEvent {
            if (it.type != KeyEventType.KeyDown) return@onPreviewKeyEvent false
            when {
                it.key == Key.Escape && (confirmDiscard || asking != null) -> {
                    keepWords()
                    true
                }
                it.key == Key.Enter && (it.isCtrlPressed || it.isMetaPressed) -> {
                    submit()
                    true
                }
                else -> false
            }
        }),
    ) { (rows, composer, index), constraints ->
        val loose = constraints.copy(minHeight = 0)
        val placedIndex = index.map { it.measure(loose) }
        val indexHeight = placedIndex.sumOf { it.height }
        // one line of the field, or the sorts beside it, whichever is taller, plus its rule.
        val oneLine = maxOf(48.dp.roundToPx(), (handStyle.lineHeight.value * handStyle.fontSize.toPx() + 24.dp.toPx()).toInt()) + 2.dp.roundToPx()
        val placedRows = rows.map { it.measure(loose.copy(maxHeight = (loose.maxHeight - indexHeight - oneLine).coerceAtLeast(0))) }
        val rowsHeight = placedRows.sumOf { it.height }
        val left = (budget.roundToPx() - rowsHeight - indexHeight).coerceAtLeast(oneLine)
        val placedComposer = composer.map { it.measure(loose.copy(maxHeight = minOf(left, loose.maxHeight).coerceAtLeast(0))) }
        val height = (rowsHeight + placedComposer.sumOf { it.height } + indexHeight).coerceIn(constraints.minHeight, constraints.maxHeight)
        layout(constraints.maxWidth, height) {
            var y = 0
            for (placeable in placedRows + placedComposer + placedIndex) {
                placeable.place(0, y)
                y += placeable.height
            }
        }
    }
}

@Composable
internal fun FootStatus(words: String, start: Dp) {
    BasicText(words, Modifier.padding(start = start, end = 16.dp, top = 4.dp, bottom = 4.dp)
        .semantics { liveRegion = LiveRegionMode.Polite }, type.murmur)
}

/**
 * the docket: on the conversation, the owed row a tap reaches next, when one is wholly off screen. taps cycle,
 * newest first: a reached row is not named again until every other is reached or on screen.
 */
@Composable
private fun Docket(talk: Talk, reached: List<String>, reach: (List<String>) -> Unit) {
    val owed = LocalOwed.current
    val off = owed.filter { it.id !in talk.onScreen }
    if (off.isEmpty()) return
    val fresh = off.filter { it.id !in reached }
    val next = fresh.firstOrNull() ?: off.first()
    // the row's own spoken form, with its place among those off screen when there are several.
    val label = "needs a reply" + (if (off.size > 1) ", ${off.indexOf(next) + 1} of ${off.size}" else "") +
        next.label.removePrefix("needs a reply")
    Pressable(label, {
        val ids = owed.map { it.id }.toSet()
        reach((if (fresh.isEmpty()) emptyList() else reached.filter { it in ids }) + next.id)
        talk.goTo = next.id
    }, Modifier.fillMaxWidth(), clickLabel = "go to it") {
        Hanging(Mark.Owed, type.row, Modifier.align(Alignment.CenterStart).padding(start = Gutter, end = 16.dp)) {
            BasicText(next.title, style = type.row, maxLines = 1, overflow = TextOverflow.Ellipsis)
        }
    }
}

/**
 * Keep the last title across recreation while the unpolled title read refreshes on resume or access change.
 */
@Composable
private fun referenceTitle(ref: DiscussionRef, api: HomeApi, reload: Pair<Int, Int>): String {
    val history = LocalHistory.current
    val fallback = if (ref is DiscussionRef.Todo) "a todo" else ref.label
    if (history.latest.authorityLost) return fallback
    var name by rememberSaveable(ref, reload.second) { mutableStateOf<String?>(null) }
    val read = remember(ref, reload.second) { ReadState<String>() }
    read.load(ref, reload) {
        when (ref) {
            is DiscussionRef.Todo -> api.read("/api/todos/${ref.id}")?.optJSONObject("record")?.string("title")
            is DiscussionRef.Artifact -> api.work(ref.slug)?.editions?.firstOrNull { it.ref == ref }?.title
            is DiscussionRef.File -> api.drive("/api/drive/origin/${ref.id}").string("name")
            is DiscussionRef.DriveFile -> api.drive("/api/drive/${ref.subject}/${ref.id}").string("name")
            is DiscussionRef.Proposal -> null
        }.also { name = it }
    }
    val known = name?.takeUnless { read.authorityLost } ?: return fallback
    val page = (ref as? DiscussionRef.File)?.page ?: (ref as? DiscussionRef.DriveFile)?.page
    return if (page != null) "page $page of $known" else known
}
