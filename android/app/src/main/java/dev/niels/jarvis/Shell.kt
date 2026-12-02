package dev.niels.jarvis

import android.animation.ValueAnimator
import android.app.Activity
import android.content.Intent
import android.os.SystemClock
import android.view.ViewTreeObserver
import androidx.activity.compose.BackHandler
import androidx.activity.compose.PredictiveBackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.animation.Crossfade
import androidx.compose.animation.ExperimentalAnimationApi
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.SeekableTransitionState
import androidx.compose.animation.core.Transition
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.rememberTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.ime
import androidx.compose.foundation.layout.imeAnimationTarget
import androidx.compose.foundation.layout.imePadding
import androidx.compose.foundation.layout.isImeVisible
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.PagerState
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.MutableState
import androidx.compose.runtime.compositionLocalOf
import androidx.compose.runtime.key
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.runtime.setValue
import androidx.compose.runtime.withFrameNanos
import androidx.compose.runtime.snapshotFlow
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.MotionDurationScale
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.focus.focusProperties
import androidx.compose.ui.focus.FocusRequester
import androidx.compose.ui.focus.focusRequester
import androidx.compose.ui.input.key.Key
import androidx.compose.ui.input.key.key
import androidx.compose.ui.input.key.KeyEventType
import androidx.compose.ui.input.key.onPreviewKeyEvent
import androidx.compose.ui.input.key.type
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.platform.LocalWindowInfo
import androidx.compose.ui.platform.LocalView
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.semantics.hideFromAccessibility
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupProperties
import java.io.IOException
import java.util.UUID
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.Flow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

internal class Nav(
    private val open: (Route, String?) -> Unit, val resolve: (Route) -> Unit,
    val about: (DiscussionRef) -> Unit, val openInBrowser: (Route) -> Boolean,
) {
    fun follow(route: Route, name: String? = null) = open(route, name)
}

internal class Talk(private val trail: Trail, entered: MutableState<String?>, private val destination: MutableState<String?>) {
    var entered by entered
    val bracketed get() = (trail.top as? Route.Message)?.id
    var onScreen by mutableStateOf(emptySet<String>())
    var recordShownOnSend: () -> Unit = {}
    var interruptCrossing: () -> Unit = {}
    var armed by mutableStateOf<Int?>(null)

    var goTo: String?
        get() = destination.value
        set(value) {
            if (value != null) armed = null
            destination.value = value
        }

    private val next = mutableIntStateOf(0)
    var nextNew: Int
        get() = next.intValue
        set(value) {
            armed = null
            next.intValue = value
        }
}

internal val LocalTodoReads = staticCompositionLocalOf<TodoReads> { error("no todo reads") }
internal val LocalDismissPlate = staticCompositionLocalOf<() -> Unit> { error("no plate") }
private val LocalBackProgress = compositionLocalOf<() -> Float> { { 0f } }
private val LocalPlateName = compositionLocalOf<String?> { null }
internal val LocalFootBudget = compositionLocalOf<Dp> { error("no foot") }

private fun plateKey(depth: Int, route: Route) = "$depth ${Routes.url(route)}"

@OptIn(ExperimentalLayoutApi::class)
@Composable
internal fun Shell(
    activity: Activity, trail: Trail, incoming: Flow<Intent>, api: HomeApi, history: ChatHistory,
    notices: PhoneNotices, todos: TodoReads, drafts: Drafts, authRevision: Int, presence: Presence,
    readPage: suspend (String?) -> ChatPage, confirmReceipt: suspend () -> Boolean,
) {
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    var resumed by remember { mutableStateOf(lifecycle.currentState == Lifecycle.State.RESUMED) }
    var resumes by remember { mutableIntStateOf(0) }
    val reload = resumes to authRevision
    val page = trail.page
    val top = trail.top
    val plateOpen = !history.latest.authorityLost && when (top) {
        is Route.Message -> history.latest.received && history.rows.none { it.id == top.id }
        is Route.Source, is Route.Table, is Route.Artifact, is Route.File, is Route.DriveFile -> true
        else -> false
    }
    val pager = remember { PagerState(currentPage = page.ordinal) { Page.entries.size } }
    val settled = resumed && !plateOpen && !pager.isScrollInProgress && pager.settledPage == page.ordinal
    val showingConversation = page == Page.Conversation && !plateOpen
    val foreground = resumed && showingConversation
    val currentConversation by rememberUpdatedState(showingConversation)
    val view = LocalView.current
    // A warm intent can pause and resume the activity between two frames. Handle both transitions
    // at their source: a recomposition observing only the final state would leave sampling stopped.
    DisposableEffect(lifecycle, view) {
        var returning = false
        val focus = ViewTreeObserver.OnWindowFocusChangeListener { focused -> history.attend(resumed && focused) }
        val observer = LifecycleEventObserver { _, event ->
            when (event) {
                Lifecycle.Event.ON_RESUME -> {
                    resumed = true
                    if (returning) resumes++
                    returning = false
                    history.attend(view.hasWindowFocus())
                    if (currentConversation) notices.foreground(true)
                }
                Lifecycle.Event.ON_PAUSE -> {
                    returning = true
                    resumed = false
                    history.attend(false)
                    history.leave(pausing = true)
                }
                else -> Unit
            }
        }
        view.viewTreeObserver.addOnWindowFocusChangeListener(focus)
        lifecycle.addObserver(observer)
        onDispose {
            lifecycle.removeObserver(observer)
            view.viewTreeObserver.removeOnWindowFocusChangeListener(focus)
        }
    }
    DisposableEffect(showingConversation) {
        if (showingConversation && resumed) notices.foreground(true)
        onDispose {
            if (showingConversation && lifecycle.currentState == Lifecycle.State.RESUMED) history.leave(pausing = false)
        }
    }
    val haptic = LocalHapticFeedback.current
    var lastHandoff by remember(presence) { mutableStateOf(presence.handoff) }
    LaunchedEffect(presence.handoff) {
        if (foreground && presence.handoff != null && presence.handoff != lastHandoff) {
            haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
        }
        lastHandoff = presence.handoff
    }
    LaunchedEffect(history.visit, presence) { if (history.visit > 0) presence.requestChat() }
    val pending = history.pendingClear
    LaunchedEffect(pending?.through) {
        if (pending != null) {
            delay((pending.deadline - SystemClock.elapsedRealtime()).coerceAtLeast(0))
            history.commitClear { presence.requestChat() }
        }
    }

    val entered = rememberSaveable { mutableStateOf((top as? Route.Message)?.id) }
    val goTo = rememberSaveable { mutableStateOf((trail.leafRoute as? Route.Message)?.id) }
    val talk = remember(trail) { Talk(trail, entered, goTo) }
    val checkVisible = settled && page == Page.Conversation && !drafts.locked
    LaunchedEffect(checkVisible, history, talk, authRevision) {
        if (checkVisible) snapshotFlow { history.latest.checked }.filterNotNull().collect {
            history.refreshVisible(talk.onScreen)
        }
    }
    var confirmingDraft by remember { mutableStateOf(false) }
    val pages = rememberSaveableStateHolder()
    val plates = rememberSaveableStateHolder()
    var plateNames by rememberSaveable { mutableStateOf(hashMapOf<String, String>()) }
    val visit = trail.routes
    val problem = remember(visit, history.latest.authorityLost) { mutableStateOf<String?>(null) }
    var focus by rememberSaveable { mutableStateOf(false) }
    var pendingRef by rememberSaveable { mutableStateOf<String?>(null) }
    var tickOnSettle by remember { mutableStateOf<Page?>(null) }
    var lastSettled by remember { mutableStateOf(page) }

    fun change(message: Route.Message? = null, name: String? = null, move: () -> Unit) {
        val old = trail.routes
        move()
        val retained = old.zip(trail.routes).takeWhile { (before, after) -> before == after }.size
        val names = HashMap(plateNames)
        for (depth in retained..old.lastIndex) {
            val key = plateKey(depth, old[depth])
            plates.removeState(key)
            names.remove(key)
        }
        if (name != null) names[plateKey(trail.routes.lastIndex, trail.top)] = name
        plateNames = names
        talk.entered = message?.id
        talk.goTo = message?.id
        tickOnSettle = null
    }
    fun leaf(to: Page) {
        change { trail.leaf(to) }
        if (to != page) tickOnSettle = to
    }
    fun openInBrowser(route: Route) = Routes.openInBrowser(activity, route)
    fun follow(route: Route, name: String? = null) {
        if (route is Route.Mail) {
            problem.value = if (openInBrowser(route)) null else "could not open the browser"
        } else change(route as? Route.Message, name) { trail.follow(route) }
    }
    fun back() {
        change { trail.back() }
        talk.goTo = (trail.top as? Route.Message)?.id
    }
    val nav = Nav(
        openInBrowser = ::openInBrowser,
        open = { route, name ->
            if (page == Page.Conversation && !plateOpen && route is Route.Message && history.rows.any { it.id == route.id }) {
                talk.goTo = route.id
            } else follow(route, name)
        },
        resolve = { route ->
            if (trail.routes === visit) {
                val name = if (route is Route.Message) null else plateNames[plateKey(visit.lastIndex, top)]
                change(route as? Route.Message, name) { trail.resolve(route) }
            }
        },
        about = { ref ->
            if (drafts.locked && plateOpen) {
                problem.value = SettleEarlier
            } else {
                pendingRef = ref.json().toString()
                if (!drafts.locked) {
                    if (plateOpen) back()
                    focus = true
                }
                problem.value = null
            }
        },
    )
    val receive by rememberUpdatedState { intent: Intent ->
        intent.data?.let(Routes::parse)?.let(::follow)
        if (intent.getBooleanExtra("chat", false)) {
            change { trail.leaf(Page.Conversation) }
            focus = true
        }
    }
    LaunchedEffect(incoming) { incoming.collect { receive(it) } }
    // A finger can catch an index turn. It cancels that motion, while the observer must live
    // to install the page on which the finger eventually settles.
    LaunchedEffect(trail.routes, plateOpen) {
        if (pager.settledPage != page.ordinal || pager.isScrollInProgress) {
            launch {
                if (tickOnSettle == page && ValueAnimator.areAnimatorsEnabled()) pager.animateScrollToPage(page.ordinal)
                else pager.scrollToPage(page.ordinal)
            }.join()
        }
        if (!plateOpen) snapshotFlow { pager.settledPage.takeUnless { pager.isScrollInProgress } }
            .filterNotNull().collect { index ->
                if (index != page.ordinal) leaf(Page.entries[index])
                else {
                    if (tickOnSettle == page && lastSettled != page) {
                        haptic.performHapticFeedback(HapticFeedbackType.TextHandleMove)
                    }
                    tickOnSettle = null
                    lastSettled = page
                }
            }
    }

    var requestedLogin by rememberSaveable { mutableStateOf(false) }
    var loginInFront by rememberSaveable { mutableStateOf(false) }
    val login = rememberLauncherForActivityResult(ActivityResultContracts.StartActivityForResult()) {
        loginInFront = false
        presence.requestChat(reload = true)
    }
    fun startLogin() {
        if (loginInFront) return
        loginInFront = true
        requestedLogin = true
        login.launch(Intent(activity, AccessLoginActivity::class.java))
    }
    // Save the owner's abandonment. Access numbers revisions in this process alone.
    var observedRevision by remember { mutableIntStateOf(authRevision) }
    var previousLoss by remember { mutableIntStateOf(-1) }
    LaunchedEffect(authRevision, history.latest.signedOut, history.authorizationEpoch, resumed, loginInFront) {
        if (observedRevision != authRevision) {
            observedRevision = authRevision
            requestedLogin = false
            // The prior refusal can still be on the page when the new grant arrives.
            previousLoss = history.authorizationEpoch
        }
        if (resumed && history.latest.signedOut && history.authorizationEpoch > previousLoss &&
            !requestedLogin && !loginInFront
        ) startLogin()
    }
    BackHandler(!plateOpen && (trail.routes.size > 1 || page != Page.Conversation), ::back)

    var backProgress by remember(visit) { mutableFloatStateOf(0f) }
    PredictiveBackHandler(enabled = plateOpen) { events ->
        val started = trail.routes
        try {
            events.collect { backProgress = it.progress }
            if (trail.routes === started) back()
        } finally {
            backProgress = 0f
        }
    }

    CompositionLocalProvider(LocalHistory provides history, LocalTodoReads provides todos, LocalProblem provides problem) {
        val owed = owedRows(presence, history, api)
        PhoneEnrollment(resumed, authRevision, history) { alerts, move ->
            Paper {
                BoxWithConstraints(Modifier.fillMaxSize()) {
                    val density = LocalDensity.current
                    val keyboard = with(density) { WindowInsets.ime.getBottom(this).toDp() }
                    val budget = (maxHeight - keyboard) * .4f
                    val keyboardUp = WindowInsets.isImeVisible || WindowInsets.imeAnimationTarget.getBottom(density) > 0
                    CompositionLocalProvider(LocalOwed provides owed, LocalFootBudget provides budget) {
                        Column(Modifier.fillMaxSize().windowInsetsPadding(WindowInsets.safeDrawing).imePadding()
                            .pointerInput(talk) {
                                awaitEachGesture {
                                    awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                                    talk.interruptCrossing()
                                }
                            }.onPreviewKeyEvent {
                                if (it.type == KeyEventType.KeyDown) talk.interruptCrossing()
                                false
                            }) {
                            Head(presence, api, history, page, available = !plateOpen && !confirmingDraft && !history.latest.authorityLost,
                                showIndex = !keyboardUp && !plateOpen && history.latest.failure !is ViewerUpdateRequired,
                                onPage = ::leaf, onAdvance = { talk.nextNew++ })
                            Box(Modifier.fillMaxWidth().weight(1f).clipToBounds()) {
                                if (history.latest.authorityLost) {
                                    Column(Modifier.padding(horizontal = Gutter)) {
                                        BasicText(if (history.latest.signedOut) "signed out" else UpdateViewerMessage, style = type.body)
                                        if (history.latest.signedOut && requestedLogin && !loginInFront) {
                                            SortButton(Sort.Exit, "sign in", ::startLogin)
                                        }
                                    }
                                } else HorizontalPager(
                                    state = pager, modifier = Modifier.fillMaxSize().then(
                                        if (plateOpen) Modifier.clearAndSetSemantics { hideFromAccessibility() } else Modifier
                                    ),
                                    userScrollEnabled = !plateOpen, beyondViewportPageCount = 0, key = { Page.entries[it].name },
                                ) { index ->
                                    val visible = Page.entries[index]
                                    pages.SaveableStateProvider(visible.name) {
                                        when (visible) {
                                            Page.Hours -> Hours(nav, api, reload, settled && page == visible,
                                                trail.hoursVisit, todos, history, alerts, move)
                                            Page.Conversation -> Conversation(nav, history, presence, readPage, talk, showingConversation,
                                                history.attending && settled && page == visible)
                                            Page.Shelf -> Shelf(nav, api, reload, settled && page == visible, trail.leafRoute)
                                        }
                                    }
                                }
                                if (plateOpen) {
                                    val key = plateKey(trail.routes.lastIndex, top)
                                    CompositionLocalProvider(
                                        LocalDismissPlate provides ::back, LocalPlateName provides plateNames[key],
                                        LocalBackProgress provides { backProgress },
                                    ) {
                                        plates.SaveableStateProvider(key) {
                                            if (top is Route.Message) MessagePlate(top, nav, api, reload, history, confirmReceipt, drafts.sending)
                                            else PlateFor(top, nav, api, reload)
                                        }
                                    }
                                }
                            }
                            Foot(drafts, history, api, reload, page, talk,
                                pendingRef?.let { DiscussionRef.parse(org.json.JSONObject(it)) }, { pendingRef = null },
                                problem.value, focus, { focus = false }, keyboardUp, plateOpen) { confirmingDraft = it }
                        }
                    }
                }
            }
        }
    }
}

@Composable
internal fun Plate(
    kind: String, name: String?, onDismiss: () -> Unit, keys: @Composable RowScope.() -> Unit,
    content: @Composable ColumnScope.() -> Unit,
) {
    val fromRow = LocalPlateName.current
    val openedAs by rememberSaveable { mutableStateOf(fromRow ?: name) }
    val title = when {
        kind == "table" && name != null -> "table $name"
        openedAs != null -> "$kind, $openedAs"
        else -> kind
    }
    val appear = remember { Animatable(if (ValueAnimator.areAnimatorsEnabled()) 1f else 0f) }
    LaunchedEffect(Unit) { appear.animateTo(0f, tween(200)) }
    val progress = LocalBackProgress.current
    // Hit-test the plate's blank paper as well as its controls. A tap cannot pass through to a covered row.
    BoxWithConstraints(Modifier.fillMaxSize().background(inks.scrim).pointerInput(Unit) {
        awaitPointerEventScope { while (true) awaitPointerEvent() }
    }) {
        val gap = (maxHeight * .20f).coerceAtLeast(48.dp).coerceAtMost(maxHeight)
        Box(Modifier.fillMaxWidth().height(gap).clickable(onClick = onDismiss)
            .semantics { contentDescription = "close ${kind.substringBefore(' ')}" })
        Column(Modifier.fillMaxSize().padding(top = gap).graphicsLayer {
            translationY = if (ValueAnimator.areAnimatorsEnabled()) size.height * maxOf(appear.value, progress()) else 0f
        }.background(inks.leaf).semantics { paneTitle = title }) {
            Line()
            Column(Modifier.fillMaxWidth().weight(1f), content = content)
            LocalProblem.current.value?.let { FootStatus(it) }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.End, content = keys)
        }
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun Head(
    presence: Presence, api: HomeApi, history: ChatHistory, page: Page, available: Boolean,
    showIndex: Boolean, onPage: (Page) -> Unit, onAdvance: () -> Unit,
) {
    val opacity by rememberPresenceTransition(presence.stale, "wordmark").animateFloat(
        transitionSpec = { tween(if (ValueAnimator.areAnimatorsEnabled()) 600 else 120) }, label = "ink",
    ) { if (it) .65f else 1f }
    var open by remember(available) { mutableStateOf(false) }
    var pending by rememberSaveable { mutableStateOf<Pair<String, OwnerControl>?>(null) }
    var sending by remember { mutableStateOf(false) }
    var result by rememberSaveable(history.authorizationEpoch) { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    val trigger = remember { FocusRequester() }
    var refocus by remember { mutableStateOf(false) }
    val windowFocused = LocalWindowInfo.current.isWindowFocused
    LaunchedEffect(refocus, windowFocused, available) {
        if (refocus && windowFocused) {
            withFrameNanos { }
            if (available) trigger.requestFocus()
            refocus = false
        }
    }
    fun dismiss() {
        open = false
        refocus = true
    }
    fun submit(command: OwnerControl) {
        if (sending || !available || history.latest.authorityLost) return
        val earlier = pending
        if (earlier != null && earlier.second != command) return
        val submission = earlier ?: (UUID.randomUUID().toString() to command)
        pending = submission
        result = null
        sending = true
        if (open) dismiss()
        scope.launch {
            try {
                result = when (api.submitControl(submission.first, command)) {
                    200, 201 -> {
                        presence.controlAccepted()
                        null
                    }
                    400, 413 -> if (earlier == null) "${command.wire} was refused." else return@launch
                    409, 422 -> "${command.wire} was refused."
                    else -> return@launch
                }
                pending = null
            } catch (error: SignInRequired) {
                history.rejectAccess(error)
            } catch (error: ViewerUpdateRequired) {
                history.rejectAccess(error)
            } catch (_: IOException) {
                // Retain the original id and command for an explicit retry.
            } finally {
                sending = false
                if (!history.latest.authorityLost) presence.requestChat(reload = true)
            }
        }
    }
    // Polling can replace the offered action between finger-down and finger-up.
    var pressed by remember(open, available) { mutableStateOf<Pair<OwnerControl, String>?>(null) }
    fun holdSelection(literal: OwnerControl) = Modifier.pointerInput(literal) {
        awaitEachGesture {
            awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
            pressed = literal to presence.legend
            try {
                do {
                    val event = awaitPointerEvent(PointerEventPass.Final)
                } while (event.changes.any { it.pressed })
            } finally {
                pressed = null
            }
        }
    }
    val pinnedResume = !open && pressed?.first == OwnerControl.RESUME
    val mark = if (pinnedResume) PresenceMark.REST else presence.mark
    val paused = pinnedResume || presence.paused
    val legend = pressed?.second ?: presence.legend
    val command = pressed?.first ?: pending?.second ?: if (presence.paused) OwnerControl.RESUME else OwnerControl.PAUSE
    val action = when {
        pending != null -> "retry ${command.wire}"
        command == OwnerControl.RESUME -> "resume"
        else -> "pause jarvis"
    }
    val consequence = "held requests can run again"
    val actionLabel = if (command == OwnerControl.RESUME) "$action, $consequence" else action
    val feedback = pending?.second?.wire?.let { if (sending) "sending $it…" else "$it receipt unavailable." } ?: result
    Box {
        Column(Modifier.fillMaxWidth().padding(start = Gutter, end = 4.dp)) {
            FlowRow(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween,
                itemVerticalAlignment = Alignment.CenterVertically) {
                FlowRow(itemVerticalAlignment = Alignment.CenterVertically) {
                    Box {
                        var height by remember { mutableIntStateOf(0) }
                        Pressable("jarvis status", { open = true }, Modifier.focusProperties { canFocus = available }.focusRequester(trigger)
                            .onSizeChanged { height = it.height }.semantics {
                                stateDescription = (if (open) "expanded" else "collapsed") + ", " + presence.reading
                            }, enabled = available) {
                            Row(verticalAlignment = Alignment.CenterVertically) {
                                BasicText("j", Modifier.alpha(opacity), style = type.wordmark)
                                if (mark != PresenceMark.NONE) PresencePoint(mark, presence.beat)
                                if (paused) BasicText("⌄", Modifier.padding(horizontal = 4.dp), style = type.murmur)
                                if (legend.isNotEmpty()) BasicText(legend,
                                    Modifier.weight(1f, fill = false).padding(start = 6.dp), style = type.murmur,
                                    maxLines = 1, overflow = TextOverflow.Ellipsis)
                                if (!paused) BasicText("⌄", Modifier.padding(horizontal = 4.dp), style = type.murmur)
                            }
                        }
                        if (open) Popup(alignment = Alignment.TopStart, offset = IntOffset(0, height),
                            properties = PopupProperties(focusable = true), onDismissRequest = ::dismiss) {
                            Column(Modifier.widthIn(min = 160.dp, max = 280.dp).background(inks.leaf)
                                .semantics {
                                    paneTitle = "jarvis status"
                                    contentDescription = "jarvis status"
                                    stateDescription = "expanded"
                                }
                                .onPreviewKeyEvent {
                                    if (it.type == KeyEventType.KeyDown && it.key == Key.Escape) { dismiss(); true } else false
                                }.padding(horizontal = 16.dp, vertical = 8.dp)) {
                                key(command) {
                                    WordButton(action, { submit(command) }, holdSelection(command), label = actionLabel, enabled = !sending)
                                }
                                BasicText(presence.reading, style = type.body)
                                if (presence.paused || command == OwnerControl.RESUME) BasicText(consequence, style = type.murmur)
                            }
                        }
                    }
                    if (available && command == OwnerControl.RESUME && !open && pending == null) Row(verticalAlignment = Alignment.CenterVertically) {
                        BasicText(" · ", style = type.murmur)
                        WordButton("resume", { submit(OwnerControl.RESUME) }, holdSelection(OwnerControl.RESUME), label = "resume, $consequence")
                    }
                }
                if (showIndex) Row {
                    val new = LocalHistory.current.serverNewTotal
                    val onConversation = page == Page.Conversation
                    LeafSort(Sort.Hours, "hours", page == Page.Hours, { if (page != Page.Hours) onPage(Page.Hours) })
                    LeafSort(
                        Sort.Conversation, if (new > 0) "conversation, $new new" else "conversation", onConversation,
                        { if (onConversation) onAdvance() else onPage(Page.Conversation) }, new = new,
                        action = if (!onConversation) null else if (new > 0) "next new reply" else "latest",
                    )
                    LeafSort(Sort.Shelf, "shelf", page == Page.Shelf, { if (page != Page.Shelf) onPage(Page.Shelf) })
                }
            }
            if (available && feedback != null) BasicText(feedback, Modifier.semantics { liveRegion = LiveRegionMode.Polite }, style = type.murmur)
        }
        Box(Modifier.size(1.dp).semantics {
            liveRegion = LiveRegionMode.Polite
            if (presence.announcement.isNotEmpty()) contentDescription = presence.announcement
        })
    }
    Line()
}

// Presence supplies its own reduced-motion durations, including at system scale zero.
private object PresenceMotionTime : MotionDurationScale {
    override val scaleFactor = 1f
}

@Composable
internal fun <T> rememberPresenceTransition(target: T, label: String): Transition<T> {
    val driver = remember { SeekableTransitionState(target) }
    val transition = rememberTransition(driver, label = label)
    LaunchedEffect(target) {
        withContext(PresenceMotionTime) { driver.animateTo(target) }
    }
    return transition
}

@OptIn(ExperimentalAnimationApi::class)
@Composable
internal fun PresencePoint(mark: PresenceMark, beat: Long) {
    val reduced = !ValueAnimator.areAnimatorsEnabled()
    val colors = inks
    rememberPresenceTransition(mark, "presence shape").Crossfade(animationSpec = tween(if (reduced) 120 else 240)) { shape ->
        if (shape == PresenceMark.OWED) {
            MarkGlyph(Mark.Owed, type.wordmark)
        } else {
            val scale = remember { Animatable(1f) }
            val echo = remember { Animatable(0f) }
            val opacity = remember { Animatable(1f) }
            val owner = shape == PresenceMark.OWNER
            val quiet = shape == PresenceMark.QUIET
            LaunchedEffect(shape, beat, reduced) {
                if (shape != mark || !(owner || quiet)) return@LaunchedEffect
                withContext(PresenceMotionTime) {
                    scale.snapTo(if (quiet) .86f else 1f)
                    echo.snapTo(0f)
                    opacity.snapTo(1f)
                    if (reduced) {
                        if (owner) {
                            opacity.animateTo(.45f, tween(450))
                            opacity.animateTo(1f, tween(450))
                        }
                    } else coroutineScope {
                        launch {
                            scale.animateTo(if (owner) 1.34f else 1.06f,
                                tween(if (owner) 132 else 224, easing = CubicBezierEasing(.2f, 0f, 0f, 1f)))
                            scale.animateTo(if (owner) 1f else .86f,
                                tween(if (owner) 1068 else 1376, easing = CubicBezierEasing(.3f, 0f, .1f, 1f)))
                        }
                        launch {
                            echo.animateTo(1f, tween(if (owner) 1800 else 2000,
                                easing = CubicBezierEasing(.15f, .6f, .25f, 1f)))
                        }
                    }
                }
            }
            Canvas(Modifier.size(24.dp)) {
                val radius = 3.dp.toPx()
                when (shape) {
                    PresenceMark.OWNER, PresenceMark.QUIET -> {
                        val color = if (owner) colors.ink else colors.faded
                        val t = echo.value
                        if (!reduced && t > 0f && t < 1f) {
                            drawCircle(color, radius * (1f + t * if (owner) 3.4f else 2f),
                                alpha = (1f - t) * if (owner) .85f else .5f)
                        }
                        drawCircle(color, radius * scale.value, alpha = opacity.value)
                    }
                    PresenceMark.RECEIVED, PresenceMark.REST -> drawCircle(
                        if (shape == PresenceMark.RECEIVED) colors.ink else colors.faded,
                        radius, style = Stroke(1.dp.toPx()),
                    )
                    else -> Unit
                }
            }
        }
    }
}
