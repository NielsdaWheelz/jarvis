package dev.niels.jarvis

import android.app.Application
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.runtime.DisposableEffect
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.snapshotFlow
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.ViewModelProvider
import java.io.IOException
import kotlinx.coroutines.channels.Channel
import kotlinx.coroutines.flow.receiveAsFlow
import kotlinx.coroutines.flow.first
import org.json.JSONException

internal class HomeVisits(application: Application) : AndroidViewModel(application) {
    val todos = TodoReads(application)
    private var chat: ChatHistory? = null

    fun chat(api: HomeApi, reports: ShownReports, notices: PhoneNotices) =
        chat ?: ChatHistory(api, reports, notices).also { chat = it }
}

class MainActivity : ComponentActivity() {
    private val destinations = Channel<Intent>(Channel.UNLIMITED)

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        enableEdgeToEdge()
        val initial = intent.data?.let(Routes::parse) ?: Route.Home
        if (savedInstanceState == null && (initial is Route.Mail || initial is Route.Memory || intent.getBooleanExtra("chat", false))) {
            destinations.trySend(intent)
        }
        val visits = ViewModelProvider(this)[HomeVisits::class.java]
        val notices = PhoneNotices.get(this)
        notices.foreground(false)
        val api = HomeApi(applicationContext)
        val reports = ShownReports.get(applicationContext)
        val chat = visits.chat(api, reports, notices)
        setContent {
            LaunchedEffect(chat, notices) {
                if (notices.waitingAtStartup().isNotEmpty()) {
                    try {
                        snapshotFlow { chat.latest.settled }.first { it }
                        val unresolved = notices.waitingAtStartup().toMutableSet()
                        unresolved.removeAll(chat.rows.map { it.id }.toSet())
                        var cursor = chat.before
                        while (cursor != null && unresolved.isNotEmpty()) {
                            val page = readChatPage(api, notices, cursor, 2_500) { true }
                            unresolved.removeAll(page.messages.map { it.id }.toSet())
                            cursor = page.before
                        }
                    } catch (failure: IOException) {
                        // Keep the alert when its history is unavailable. A viewer refusal also applies to the shell.
                        if (failure is SignInRequired || failure is ViewerUpdateRequired) chat.rejectAccess(failure)
                    } catch (_: JSONException) {
                        // Preserve an alert when the page cannot be read.
                    }
                }
                notices.finishStartup()
            }
            val trail = rememberSaveable(saver = Trail.saver) { Trail.open(initial) }
            val incoming = remember { destinations.receiveAsFlow() }
            val access = remember { Access.get(this@MainActivity) }
            val drafts = remember { Drafts.get(this@MainActivity) }
            val authRevision by access.revision.collectAsState()
            val presence = remember(authRevision) { Presence { drafts.locked } }
            val haptic = LocalHapticFeedback.current
            DisposableEffect(chat, presence, haptic) {
                val stop = chat.observeReceipt {
                    presence.accepted()
                    haptic.performHapticFeedback(HapticFeedbackType.Confirm)
                }
                onDispose(stop)
            }
            val confirmReceipt: suspend () -> Boolean = remember(api, drafts, chat) {
                { drafts.checkReceipt(api, chat) }
            }
            val readPage: suspend (String?, Long?) -> ChatPage = remember(api, notices, drafts) {
                { before, timeout ->
                    readChatPage(api, notices, before, timeout, confirmReceipt)
                }
            }
            ObservePresence(api, presence, chat, readPage)
            LaunchedEffect(drafts.draft?.held, drafts.sending, authRevision) {
                if (drafts.draft?.held == true && !drafts.sending) {
                    try {
                        confirmReceipt()
                    } catch (lost: SignInRequired) {
                        chat.rejectAccess(lost)
                    } catch (stale: ViewerUpdateRequired) {
                        chat.rejectAccess(stale)
                    } catch (_: IOException) {
                        // The held draft remains actionable while the receipt is unavailable.
                    }
                }
            }
            Shell(this@MainActivity, trail, incoming, api, chat, notices, visits.todos,
                drafts, authRevision, presence, { readPage(it, null) }, confirmReceipt)
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        destinations.trySend(intent)
    }
}
