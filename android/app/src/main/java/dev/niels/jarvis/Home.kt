package dev.niels.jarvis

import android.app.Activity
import android.net.Uri
import android.os.SystemClock
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import kotlinx.coroutines.delay

@Composable
internal fun JarvisHome(
    entry: Route, onNavigate: (Route) -> Unit, onResolve: (Route) -> Unit,
    todoReads: () -> TodoReads, history: ChatHistory, notices: PhoneNotices, onBack: (() -> Unit)?,
    api: HomeApi, authRevision: Int, presence: Presence, drafts: Drafts,
    readPage: suspend (String?) -> ChatPage,
    confirmReceipt: suspend () -> Boolean,
    openDock: Boolean, dockOpened: () -> Unit,
) {
    val context = LocalContext.current
    val activity = context as Activity
    val access = remember { Access.get(context) }
    // Keep the home visit even when it resolves to the same address as a direct link.
    var homeAddress by rememberSaveable { mutableStateOf<String?>(null) }
    val route = if (entry == Route.Home) homeAddress?.let { Routes.parse(Uri.parse(it)) } ?: entry else entry
    val resolve: (Route) -> Unit = { target ->
        if (entry == Route.Home) homeAddress = Routes.url(target).toString() else onResolve(target)
    }
    var chat by rememberSaveable { mutableStateOf(false) }
    var focusDock by remember { mutableStateOf(false) }
    var requestedReference by remember { mutableStateOf<DiscussionRef?>(null) }
    var localError by remember { mutableStateOf<String?>(null) }
    val panes = rememberSaveableStateHolder()
    val closeChat = {
        requestedReference = null
        focusDock = false
        chat = false
    }
    BackHandler(enabled = chat, onBack = closeChat)
    LaunchedEffect(openDock) {
        if (openDock) {
            chat = true
            focusDock = true
            dockOpened()
        }
    }
    var refresh by remember { mutableIntStateOf(0) }
    val reload = refresh to authRevision
    var revealPresence by remember(presence.mark) { mutableStateOf(false) }
    val refreshPresence = { presence.requestChat(reload = true) }
    val signIn = { access.signIn(activity) }
    val setupHome = entry == Route.Home && route != Route.Home && !chat
    val phone = remember { PhoneAlerts.get(context) }
    LaunchedEffect(reload, setupHome) { phone.refresh(setupHome) }
    val lifecycle = (activity as androidx.lifecycle.LifecycleOwner).lifecycle
    var resumed by remember { mutableStateOf(lifecycle.currentState == Lifecycle.State.RESUMED) }
    val focused = LocalWindowInfo.current.isWindowFocused
    val haptic = LocalHapticFeedback.current
    val entryHandoff = remember(presence) { presence.handoff }
    LaunchedEffect(presence, chat) { if (chat) presence.requestChat() }
    LaunchedEffect(presence.handoff) {
        if (presence.handoff != null && presence.handoff != entryHandoff && resumed && chat) {
            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        }
    }
    DisposableEffect(lifecycle) {
        val listener = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> {
                    resumed = true
                    refresh++
                }
                Lifecycle.Event.ON_PAUSE -> {
                    history.attend(false)
                    history.leave(pausing = true)
                    resumed = false
                }
                else -> Unit
            }
        }
        lifecycle.addObserver(listener)
        onDispose { lifecycle.removeObserver(listener) }
    }
    DisposableEffect(resumed, chat) {
        if (resumed && chat) notices.foreground(true)
        onDispose {
            if (resumed && chat && lifecycle.currentState == Lifecycle.State.RESUMED) {
                history.leave(pausing = false)
            }
        }
    }
    LaunchedEffect(resumed, focused) { history.attend(resumed && focused) }
    LaunchedEffect(resumed, authRevision) {
        if (resumed) notices.retireUnsupportedChecks(api)
    }
    LaunchedEffect(presence, history.visit) { if (history.visit > 0) presence.requestChat() }
    val pending = history.pendingClear
    LaunchedEffect(pending?.through) {
        if (pending != null) {
            delay((pending.deadline - SystemClock.elapsedRealtime()).coerceAtLeast(0))
            history.commitClear { presence.requestChat() }
        }
    }

    val discuss: (DiscussionRef?) -> Unit = { ref ->
        if (drafts.locked) {
            localError = SettleEarlier
        } else {
            val current = drafts.draft?.ref
            if (ref != null && current != null && current != ref) requestedReference = ref
            else if (ref != null) drafts.reference(ref)
            chat = true
            focusDock = true
            localError = null
        }
    }
    JarvisPaper {
        Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()) {
            FlowRow(Modifier.padding(horizontal = 8.dp), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                PresenceWordmark(
                    presence, route == Route.Home && !chat,
                    openHome = {
                        if (entry != Route.Home) onNavigate(Route.Home) else closeChat()
                    },
                    activate = {
                        when (presence.mark) {
                            PresenceMark.OWED -> {
                                val owed = presence.nextOwed(if (chat) Route.Home else route)
                                if (owed != null) onNavigate(owed) else chat = true
                            }
                            PresenceMark.OWNER -> revealPresence = !revealPresence
                            else -> refreshPresence()
                        }
                    },
                    reveal = { revealPresence = it },
                )
                val back = if (chat) closeChat else onBack
                back?.let { TextButton(onClick = it) { Text("back") } }
                val destinations = listOf("todos" to Route.Todos, "artifacts" to Route.Artifacts, "files" to Route.Files)
                val section = when (route) {
                    is Route.Todo -> Route.Todos
                    is Route.Artifact -> Route.Artifacts
                    is Route.File, is Route.DriveFile -> Route.Files
                    else -> route
                }
                for ((label, target) in destinations) {
                    val selectedSection = section == target && !chat
                    TextButton(
                        onClick = { if (entry != target) onNavigate(target) else closeChat() },
                        modifier = Modifier.semantics { selected = selectedSection },
                    ) { Text(label, style = if (selectedSection) MaterialTheme.typography.titleMedium else MaterialTheme.typography.labelLarge) }
                }
                if (!chat) TextButton(onClick = { chat = true }, modifier = Modifier.semantics {
                    contentDescription = if (history.newTotal == 0) "open chat" else "open chat, ${history.newTotal} new"
                }) { Text(if (history.newTotal == 0) "chat" else "chat · ◇ ${history.newTotal}") }
                TextButton(onClick = {
                    refresh++
                    refreshPresence()
                }) { Text("refresh") }
            }
            PresenceDivider(presence, revealPresence)
            if (setupHome) PhoneSetupAction(phone, signIn)
            localError?.let { BodyStatus(it) }
            if (!chat && route is Route.Message) WorkspaceApprovalPanel(api, authRevision)
            panes.SaveableStateProvider(if (chat) "chat" else "current") {
                if (chat) Conversation(history, readPage, signIn, onNavigate, discuss, presence, refreshPresence,
                    dock = { pressed ->
                        ChatDock(drafts, focusDock, { focusDock = false }, requestedReference, { requestedReference = null }) { words ->
                            if (drafts.send(words, api, history)) pressed()
                        }
                    }) {
                    WorkspaceApprovalPanel(api, authRevision)
                } else when (route) {
                    Route.Home -> Read("home", reload, signIn, api::selectedHome) { selected ->
                        LaunchedEffect(selected) { resolve(selected?.route() ?: Route.Todos) }
                        Pane { BodyStatus("opening home") }
                    }
                    Route.Todos, is Route.Todo -> TodoViewer((route as? Route.Todo)?.id, todoReads(), api, reload, signIn, onNavigate, discuss)
                    is Route.Message -> MessageDetail(route, api, reload, signIn, onNavigate, discuss, history,
                        drafts.sending, confirmReceipt) { chat = true }
                    is Route.Source -> SourcePane(route, api, refresh, authRevision, onNavigate, onBack)
                    is Route.Table -> TablePane(route, api, reload, signIn, onNavigate, onBack)
                    Route.Files -> DriveList(null, api, reload, signIn, onNavigate, discuss)
                    is Route.File -> OriginPane(route, api, reload, signIn, onResolve)
                    is Route.DriveFile -> FilePane(route, api, reload, signIn, onNavigate, discuss)
                    is Route.Mail -> Pane {
                        TextButton(onClick = { onNavigate(route) }) { Text("open in browser") }
                        TextButton(onClick = { onNavigate(Route.Message(route.messageId)) }) { Text("open message") }
                    }
                    Route.Artifacts -> ArtifactShelf(api, reload, signIn, onNavigate)
                    is Route.Artifact -> ArtifactPane(route, api, reload, signIn, activity, resolve, onNavigate, discuss)
                }
            }
        }
    }
}
