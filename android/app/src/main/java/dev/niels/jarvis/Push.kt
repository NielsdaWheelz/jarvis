package dev.niels.jarvis

import android.Manifest
import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.content.ActivityNotFoundException
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.service.notification.StatusBarNotification
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.platform.LocalContext
import androidx.core.app.NotificationCompat
import com.google.android.gms.tasks.Task
import com.google.firebase.FirebaseApp
import com.google.firebase.installations.FirebaseInstallations
import com.google.firebase.messaging.FirebaseMessaging
import com.google.firebase.messaging.FirebaseMessagingService
import com.google.firebase.messaging.RemoteMessage
import java.io.IOException
import java.nio.ByteBuffer
import java.security.MessageDigest
import java.util.UUID
import kotlin.coroutines.resume
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.filterNotNull
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.coroutines.runInterruptible
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.sync.Mutex
import kotlinx.coroutines.sync.withLock
import kotlinx.coroutines.withContext
import kotlinx.coroutines.withTimeoutOrNull
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONObject

private const val PHONE = "/api/push/phone"
private const val REPLY = "reply"
private const val QUESTION = "question"

private fun NotificationManager.prepareChannels() {
    createNotificationChannels(
        listOf(
            NotificationChannel(REPLY, "replies", NotificationManager.IMPORTANCE_DEFAULT),
            NotificationChannel(QUESTION, "questions", NotificationManager.IMPORTANCE_HIGH),
        )
    )
}

class Push : FirebaseMessagingService() {
    override fun onRegistered(installationId: String) {
        PhoneAlerts.get(this).registered(installationId)
    }

    override fun onMessageReceived(message: RemoteMessage) {
        val data = message.data
        val notice = data["notice_id"]?.takeIf(::canonicalUuid) ?: return
        val kind = data["kind"] ?: return
        if (kind !in setOf(REPLY, QUESTION) || data.keys != setOf("kind", "notice_id", "message_id")) return
        val id = data["message_id"]?.takeIf(::canonicalUuid) ?: return
        if (notice == messageNoticeTag(id)) PhoneNotices.get(this).receive(id, kind)
    }
}

private fun NotificationManager.allows(kind: String): Boolean {
    if (!areNotificationsEnabled()) return false
    prepareChannels()
    return getNotificationChannel(kind)?.importance != NotificationManager.IMPORTANCE_NONE
}

private fun notification(context: Context, channel: String, title: String, destination: Intent) =
    NotificationCompat.Builder(context, channel)
        .setSmallIcon(R.drawable.ic_notification)
        .setContentTitle(title)
        .setVisibility(NotificationCompat.VISIBILITY_PUBLIC)
        .setAutoCancel(true)
        .setOnlyAlertOnce(true)
        .setContentIntent(PendingIntent.getActivity(context, 0, destination, PendingIntent.FLAG_IMMUTABLE))

private fun messageNoticeTag(id: String): String {
    val namespace = UUID.fromString(id)
    val bytes = MessageDigest.getInstance("SHA-1").apply {
        update(ByteBuffer.allocate(16).putLong(namespace.mostSignificantBits).putLong(namespace.leastSignificantBits).array())
    }.digest("jarvis-home-notice:reply".toByteArray())
    bytes[6] = (bytes[6].toInt() and 15 or 80).toByte()
    bytes[8] = (bytes[8].toInt() and 63 or 128).toByte()
    val hash = ByteBuffer.wrap(bytes)
    return UUID(hash.long, hash.long).toString()
}

class NoticeDismissed : BroadcastReceiver() {
    override fun onReceive(context: Context, intent: Intent) {
        intent.data?.lastPathSegment?.let { PhoneNotices.get(context).dismissed(it) }
    }
}

internal class PhoneNotices private constructor(private val context: Context) {
    init { context.deleteSharedPreferences("chat-shown") }
    private val manager = context.getSystemService(NotificationManager::class.java)
    private val held = context.getSharedPreferences("held-chat-notices", Context.MODE_PRIVATE)
    private var startup = held.all.keys.toSet()
    private var foreground: Boolean? = null
    private var visibility = 0L
    private val postingReplies = mutableSetOf<String>()
    private var requestedGroupCount: Int? = null
    private var revision = 0L
    private val groupHandler = Handler(Looper.getMainLooper())
    private val reconcileGroup = Runnable { settleGroup() }
    private val issued = mutableMapOf<String, Long>()

    internal data class BeforeRead(val active: List<StatusBarNotification>, val revision: Long)

    @Synchronized
    fun foreground(visible: Boolean): Long {
        foreground = visible
        return ++visibility
    }

    @Synchronized
    fun waitingAtStartup() = startup.intersect(held.all.keys)

    @Synchronized
    fun finishStartup() {
        if (startup.isEmpty()) return
        val checked = startup
        startup = emptySet()
        if (foreground != true) postHeld(held.all.filterKeys { it in checked })
    }

    @Synchronized
    fun releaseHeld(departure: Long) {
        if (foreground == true || departure != visibility) return
        postHeld(held.all.filterKeys { it !in startup })
    }

    private fun postHeld(waiting: Map<String, *>) {
        for ((id, stored) in waiting) {
            post(id, (stored as String).substringBefore(' '))
            held.edit().remove(id).apply()
        }
        if (waiting.isNotEmpty()) updateGroup()
    }

    @Synchronized
    fun revisionBeforeWrite() = revision

    @Synchronized
    fun confirmHeld(before: Long, ids: Collection<String>) {
        val matched = ids.filter { held.contains(it) && (issued[messageNoticeTag(it)] ?: 0L) <= before }
        if (matched.isEmpty()) return
        val edited = held.edit()
        matched.forEach(edited::remove)
        edited.commit()
    }

    @Synchronized
    fun receive(id: String, kind: String) {
        if (!manager.allows(kind)) return
        val tag = messageNoticeTag(id)
        issued[tag] = ++revision
        if (foreground == true) {
            if (held.edit().putString(id, kind).commit()) return
        }
        post(id, kind)
        if (kind == REPLY) updateGroup()
    }

    @Synchronized
    fun snapshot(): BeforeRead {
        val active = manager.activeNotifications.toList()
        issued.keys.retainAll(active.mapTo(mutableSetOf()) { it.tag } + held.all.keys.map(::messageNoticeTag) + postingReplies)
        return BeforeRead(active, revision)
    }

    @Synchronized
    fun sweep(snapshot: BeforeRead, page: ChatPage) {
        val previous = snapshot.active.associateBy { it.tag }
        val active = manager.activeNotifications.associateBy { it.tag }
        val cancelledReplies = mutableSetOf<String>()
        val shown = page.messages.filter { it.tracked && it.id !in page.new }
        confirmHeld(snapshot.revision, shown.map { it.id })
        for (message in shown) {
            val tag = messageNoticeTag(message.id)
            val notice = active[tag] ?: continue
            if (previous[tag]?.postTime != notice.postTime || (issued[tag] ?: 0) > snapshot.revision) continue
            val kind = notice.notification.channelId
            if (kind == REPLY || (kind == QUESTION && message.id !in page.owed)) {
                manager.cancel(tag, notice.id)
                if (kind == REPLY) cancelledReplies.add(tag)
            }
        }
        if (cancelledReplies.isNotEmpty()) reconcileGroupAfterQueue()
        updateGroup(active.values, cancelledReplies)
    }

    private fun post(id: String, kind: String) {
        if (!manager.allows(kind)) return
        val route = Intent(Intent.ACTION_VIEW, Routes.url(Route.Message(id)), context, MainActivity::class.java)
            .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
        val title = if (kind == REPLY) "jarvis replied" else "jarvis needs your attention"
        val tag = messageNoticeTag(id)
        val notice = notification(context, kind, title, route)
        if (kind == REPLY) {
            postingReplies.add(tag)
            notice.setGroup(ReplyGroup).setGroupAlertBehavior(NotificationCompat.GROUP_ALERT_SUMMARY)
                .setDeleteIntent(groupDismissed(tag))
        }
        issued[tag] = ++revision
        manager.notify(tag, 0, notice.build())
        if (kind == REPLY) reconcileGroupAfterQueue()
    }

    // Posting and cancelling are queued by Android. Recount once from the manager after the burst.
    private fun reconcileGroupAfterQueue() {
        groupHandler.removeCallbacks(reconcileGroup)
        groupHandler.postDelayed(reconcileGroup, 250)
    }

    @Synchronized
    private fun settleGroup() {
        // A blocked or rate-limited post may never be acknowledged. Don't invent
        // a count or cancel an apparently empty group based on that uncertainty.
        updateGroup()
        postingReplies.clear()
    }

    @Synchronized
    fun dismissed(tag: String) {
        if (tag == ReplyGroup) postingReplies.clear() else postingReplies.remove(tag)
        updateGroup()
    }

    private fun updateGroup(
        active: Collection<StatusBarNotification> = manager.activeNotifications.asList(),
        cancelled: Set<String> = emptySet(),
    ) {
        val replies = active.filter {
            it.notification.channelId == REPLY && it.notification.group == ReplyGroup && it.tag != ReplyGroup
        }.mapTo(mutableSetOf()) { it.tag }
        postingReplies.removeAll(replies)
        replies.removeAll(cancelled)
        val count = replies.size
        val summary = active.firstOrNull { it.tag == ReplyGroup }
        val title = "jarvis · $count new"
        // An older, different request can still be queued even when the shade already looks right.
        val matches = if (count == 0) summary == null
            else summary?.notification?.extras?.getString(Notification.EXTRA_TITLE) == title
        if (requestedGroupCount == count && matches) return
        if (count == 0) {
            if (postingReplies.isNotEmpty()) return
            manager.cancel(ReplyGroup, 0)
        } else {
            if (!manager.allows(REPLY)) return
            val notice = notification(context, REPLY, title, Intent(context, MainActivity::class.java))
                .setGroup(ReplyGroup)
                .setGroupSummary(true)
                .setGroupAlertBehavior(NotificationCompat.GROUP_ALERT_SUMMARY)
                .setOnlyAlertOnce(true)
                .setDeleteIntent(groupDismissed(ReplyGroup))
                .setAutoCancel(false)
            manager.notify(ReplyGroup, 0, notice.build())
        }
        requestedGroupCount = count
    }

    private fun groupDismissed(tag: String): PendingIntent {
        val intent = Intent(context, NoticeDismissed::class.java).setData(
            Uri.Builder().scheme("jarvis-notice").authority("dismiss").appendPath(tag).build(),
        )
        return PendingIntent.getBroadcast(context, 0, intent, PendingIntent.FLAG_IMMUTABLE)
    }

    companion object {
        private const val ReplyGroup = "jarvis-replies"
        @Volatile private var instance: PhoneNotices? = null

        fun get(context: Context): PhoneNotices = instance ?: synchronized(this) {
            instance ?: PhoneNotices(context.applicationContext).also { instance = it }
        }
    }
}

private data class Slot(val generation: String, val id: String?, val addressHash: String?)

internal enum class SetupRepair { RETRY, SETTINGS }

internal data class PhoneSetup(val generation: String?, val movesAlerts: Boolean, val repair: SetupRepair? = null, val moving: Boolean = false)

internal class PhoneAlerts private constructor(context: Context) {
    private val api = HomeApi(context)
    private val preferences = context.getSharedPreferences("phone-alerts", Context.MODE_PRIVATE)
    private val id by lazy {
        preferences.getString("installation", null) ?: UUID.randomUUID().toString().also {
            if (!preferences.edit().putString("installation", it).commit()) {
                throw IOException("could not save phone installation")
            }
        }
    }
    private val appContext = context.applicationContext
    private val manager = context.getSystemService(NotificationManager::class.java)
    private val callbackScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    // Firebase registration waits for this callback. Publish its address before any slot I/O.
    private val addresses = Mutex()
    private val changes = Mutex()
    private val registered = MutableStateFlow(preferences.getString("registered", null))
    fun hasPermission() = manager.areNotificationsEnabled()

    // Keep this fact across process death, including a death while Android owns the prompt.
    val asked get() = preferences.getString("setup", null) == "settings"
    fun recordPrompt() = preferences.edit().putString("setup", "settings").commit()

    private suspend fun read(): Slot = withContext(Dispatchers.IO) {
        api.request(PHONE).use { it.slot() }
    }

    private fun okhttp3.Response.slot(): Slot {
        if (code == 426) throw ViewerUpdateRequired()
        if (!isSuccessful) throw IOException("phone status unavailable")
        val json = json()
        val tag = header("ETag").orEmpty()
        if (tag.length != 38 || tag.first() != '"' || tag.last() != '"' ||
            !canonicalUuid(tag.substring(1, 37))) throw IOException("invalid phone generation")
        val owner = json.opt("installation_id")
        val address = json.opt("address_hash")
        if (owner === JSONObject.NULL && address === JSONObject.NULL) return Slot(tag, null, null)
        if (owner !is String || !canonicalUuid(owner) || address !is String ||
            !address.matches(Regex("[0-9a-f]{64}"))) throw IOException("invalid phone registration")
        return Slot(tag, owner, address)
    }

    private fun hash(fid: String): String = MessageDigest.getInstance("SHA-256")
        .digest(fid.toByteArray(Charsets.UTF_8)).joinToString("") { "%02x".format(it) }

    private suspend fun update(current: Slot, fid: String, replace: Boolean): Slot {
        val addressHash = hash(fid)
        if (current.id == id && current.addressHash == addressHash) return current
        val body = JSONObject().put("installation_id", id).put("fid", fid).put("replace", replace)
            .toString().toRequestBody("application/json".toMediaType())
        try {
            val result = withContext(Dispatchers.IO) {
                api.request(PHONE, "PUT", body, mapOf("If-Match" to current.generation))
                    .use { if (it.code == 426) throw ViewerUpdateRequired() else if (it.isSuccessful) it.slot() else null }
            }
            if (result != null && result.id == id && result.addressHash == addressHash) return result
        } catch (error: ViewerUpdateRequired) {
            throw error
        } catch (error: SignInRequired) {
            throw error
        } catch (_: IOException) {
            // The server may have committed the slot before contact was lost.
        }
        return read()
    }

    fun registered(fid: String) {
        callbackScope.launch {
            try {
                addresses.withLock {
                    if (FirebaseInstallations.getInstance().id.await() != fid) return@launch
                    if (!preferences.edit().putString("registered", fid).commit()) return@launch
                    registered.value = fid
                }
                changes.withLock {
                    if (registered.value != fid) return@withLock
                    val slot = read()
                    if (slot.id == id && registered.value == fid) update(slot, fid, replace = false)
                }
            } catch (_: IOException) {
                // A foreground read will reconcile the confirmed SDK address after login.
            } catch (_: IllegalStateException) {
                // Firebase configuration is absent or unusable.
            }
        }
    }

    private fun setup(slot: Slot, fid: String?): PhoneSetup? {
        if (!hasPermission() && asked) return PhoneSetup(null, false, SetupRepair.SETTINGS)
        if (slot.id == id && hasPermission() && fid != null && slot.addressHash == hash(fid)) return null
        return PhoneSetup(slot.generation, slot.id != null && slot.id != id)
    }

    suspend fun refresh(): PhoneSetup? = changes.withLock {
        if (!hasPermission() && asked) return@withLock PhoneSetup(null, false, SetupRepair.SETTINGS)
        val slot = read()
        val confirmed = registered.value?.takeIf { slot.id == id && FirebaseInstallations.getInstance().id.await() == it }
        setup(if (confirmed == null) slot else update(slot, confirmed, replace = false), confirmed)
    }

    private suspend fun registerAddress(): String {
        if (FirebaseApp.getApps(appContext).isEmpty()) throw IOException("push setup required")
        val messaging = FirebaseMessaging.getInstance()
        return withTimeoutOrNull(15_000) {
            runInterruptible(Dispatchers.IO) { messaging.isAutoInitEnabled = true }
            messaging.register().await()
            val latest = FirebaseInstallations.getInstance().id.await()
            registered.filterNotNull().first { it == latest }
        } ?: throw IOException("phone address unconfirmed")
    }

    suspend fun connect(generation: String, move: Boolean): PhoneSetup? {
        manager.prepareChannels()
        val fid = registerAddress()
        return changes.withLock {
            if (FirebaseInstallations.getInstance().id.await() != fid || registered.value != fid) {
                throw IOException("phone address changed")
            }
            val current = read()
            if (current.generation != generation || (!move && current.id != null && current.id != id)) {
                return@withLock setup(current, fid)
            }
            val observed = update(current, fid, replace = current.id != id)
            setup(observed, fid)?.let {
                if (move && it.movesAlerts) it.copy(repair = SetupRepair.RETRY) else it
            }
        }
    }

    companion object {
        @Volatile private var instance: PhoneAlerts? = null

        fun get(context: Context): PhoneAlerts = instance ?: synchronized(this) {
            instance ?: PhoneAlerts(context.applicationContext).also { instance = it }
        }
    }
}

@Composable
internal fun PhoneEnrollment(
    resumed: Boolean, authRevision: Int, history: ChatHistory,
    content: @Composable (PhoneSetup?, () -> Unit) -> Unit,
) {
    val context = LocalContext.current
    val (_, report) = LocalProblem.current
    val phone = remember(context) { PhoneAlerts.get(context) }
    val scope = rememberCoroutineScope()
    var setup by remember(authRevision) { mutableStateOf<PhoneSetup?>(null) }
    var permissionGeneration by rememberSaveable(authRevision) { mutableStateOf<String?>(null) }
    var permissionMoves by rememberSaveable(authRevision) { mutableStateOf(false) }

    suspend fun connect(generation: String, move: Boolean) {
        val moving = if (move) PhoneSetup(generation, true, moving = true) else null
        setup = moving
        try {
            setup = phone.connect(generation, move)
        } catch (error: SignInRequired) {
            history.rejectAccess(error)
        } catch (error: ViewerUpdateRequired) {
            history.rejectAccess(error)
        } catch (_: IOException) {
            setup = moving?.copy(moving = false, repair = SetupRepair.RETRY)
        } catch (_: IllegalStateException) {
            setup = moving?.copy(moving = false, repair = SetupRepair.RETRY)
        }
    }

    val permission = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        val generation = permissionGeneration
        permissionGeneration = null
        if (generation != null) {
            if (granted) scope.launch { connect(generation, permissionMoves) }
            else setup = PhoneSetup(null, false, SetupRepair.SETTINGS)
        }
    }

    suspend fun enroll(action: PhoneSetup) {
        val generation = action.generation ?: return
        if (phone.hasPermission()) connect(generation, action.movesAlerts)
        else if (phone.asked) setup = PhoneSetup(null, false, SetupRepair.SETTINGS)
        else if (phone.recordPrompt()) {
            permissionGeneration = generation
            permissionMoves = action.movesAlerts
            permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    val signedIn = history.latest.received && !history.latest.authorityLost
    LaunchedEffect(resumed, signedIn, authRevision) {
        if (!signedIn) setup = null
        if (!resumed || !signedIn || permissionGeneration != null || setup?.moving == true) return@LaunchedEffect
        try {
            val action = phone.refresh()
            setup = action
            if (action != null && !action.movesAlerts && action.repair == null) enroll(action)
        } catch (error: SignInRequired) {
            history.rejectAccess(error)
        } catch (error: ViewerUpdateRequired) {
            history.rejectAccess(error)
        } catch (_: IOException) {
            // Check again at the next resume.
        } catch (_: IllegalStateException) {
            // Firebase is unavailable.
        }
    }

    content(setup) {
        val action = setup
        if (action?.repair == SetupRepair.SETTINGS) {
            try {
                context.startActivity(Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, context.packageName))
                report(null)
            } catch (_: ActivityNotFoundException) {
                report("could not open notification settings")
            }
        } else if (action != null && action.movesAlerts && !action.moving && permissionGeneration == null) {
            scope.launch { enroll(action) }
        }
    }
}

private suspend fun <T> Task<T>.await(): T = suspendCancellableCoroutine { continuation ->
    addOnCompleteListener { task ->
        if (task.isSuccessful) continuation.resume(task.result)
        else continuation.resumeWithException(IOException("push registration unavailable"))
    }
}
