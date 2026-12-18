package dev.niels.jarvis

import android.app.Activity
import android.content.ActivityNotFoundException
import android.net.Uri
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.setValue
import androidx.browser.customtabs.CustomTabsIntent
import net.openid.appauth.browser.BrowserSelector

internal data class TableSource(val lines: String, val digest: String)

internal sealed interface Route {
    data object Home : Route
    data object Artifacts : Route
    data object Todos : Route
    data object Files : Route
    data class Memory(val store: String, val id: String, val event: Boolean = false, val offset: Long? = null) : Route
    data class Message(val id: String) : Route
    data class Source(val reply: String, val slot: Int) : Route
    data class Table(val message: String, val source: TableSource) : Route
    data class Mail(val messageId: String, val actionId: String, val historical: Boolean) : Route
    data class Todo(val id: String) : Route
    data class File(val id: String, val page: Long?) : Route
    data class DriveFile(val subject: String, val id: String, val page: Long? = null) : Route
    data class Artifact(val slug: String, val revision: String?) : Route
}

internal object Routes {
    const val origin = BuildConfig.JARVIS_ORIGIN
    private val originUri = Uri.parse(origin)
    private val uuid = Regex("[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
    private val driveId = Regex("[A-Za-z0-9_-]{1,255}")
    private val slug = Regex("[a-z0-9]+(?:-[a-z0-9]+)*")
    private val revision = Regex("[0-9a-f]{40}|[0-9a-f]{64}")
    private val pageQuery = Regex("page=([1-9][0-9]{0,15})")
    private val eventOffset = Regex("event=true&offset=([0-9]+)")
    private const val maxPage = 9_007_199_254_740_991L

    fun parse(uri: Uri): Route? {
        if (uri.scheme != originUri.scheme || uri.encodedAuthority != originUri.encodedAuthority ||
            uri.encodedFragment != null
        ) return null

        val path = uri.encodedPath.orEmpty()
        val query = uri.encodedQuery
        if (query == null) {
            when (path) {
                "", "/" -> return Route.Home
                "/todos" -> return Route.Todos
                "/artifacts" -> return Route.Artifacts
                "/files" -> return Route.Files
            }
        }
        val segments = path.removePrefix("/").split('/')
        val name = segments.getOrNull(1) ?: return null
        if (segments.size == 3 && segments[0] == "memory" &&
            name in setOf("source_record", "memory_log", "record") && uuid.matches(segments[2])
        ) {
            val offset = when (query) {
                null, "event=true" -> null
                else -> eventOffset.matchEntire(query)?.groupValues?.get(1)?.toLongOrNull() ?: return null
            }
            return Route.Memory(name, segments[2], event = query != null, offset = offset)
        }
        if (segments[0] == "m" && segments.size >= 4 && uuid.matches(name) && query == null) {
            val position = segments[3]
            return when {
                segments[2] == "source" && segments.size == 4 -> position.toIntOrNull()
                    ?.takeIf { it > 0 && it.toString() == position }?.let { Route.Source(name, it) }
                segments[2] == "table" && segments.size == 5 &&
                    Regex("[1-9][0-9]{0,9}(?:-[1-9][0-9]{0,9})?").matches(position) &&
                    Regex("[0-9a-f]{64}").matches(segments[4]) ->
                    Route.Table(name, TableSource(position, segments[4]))
                else -> null
            }
        }
        if (segments[0] == "mail") {
            if (query != null || segments.size != 4 || segments[2] !in setOf("draft", "revision") ||
                !uuid.matches(name) || !uuid.matches(segments[3])) return null
            return Route.Mail(name, segments[3], historical = segments[2] == "revision")
        }
        if (segments[0] == "artifacts") {
            if (query != null || segments.size > 3 || name.length > 64 || !slug.matches(name)) {
                return null
            }
            val rev = segments.getOrNull(2)
            return if (rev == null || revision.matches(rev)) Route.Artifact(name, rev) else null
        }
        val page = query?.let {
            pageQuery.matchEntire(it)?.groupValues?.get(1)?.toLongOrNull()?.takeIf { it <= maxPage }
        }
        if (segments[0] == "files") {
            val id = segments.getOrNull(2) ?: return null
            if (segments.size != 3 || !driveId.matches(name) || !driveId.matches(id) ||
                (query != null && page == null)
            ) return null
            return Route.DriveFile(name, id, page)
        }
        if (segments.size != 2 || !uuid.matches(name)) return null
        return when (segments[0]) {
            "m" -> if (query == null) Route.Message(name) else null
            "t" -> if (query == null) Route.Todo(name) else null
            "f" -> if (query == null || page != null) Route.File(name, page) else null
            else -> null
        }
    }

    fun url(route: Route): Uri = originUri.buildUpon().apply {
        when (route) {
            Route.Home -> path("/")
            Route.Todos -> appendPath("todos")
            Route.Artifacts -> appendPath("artifacts")
            Route.Files -> appendPath("files")
            is Route.Memory -> {
                appendPath("memory").appendPath(route.store).appendPath(route.id)
                if (route.event) appendQueryParameter("event", "true")
                route.offset?.let { appendQueryParameter("offset", it.toString()) }
            }
            is Route.Message -> appendPath("m").appendPath(route.id)
            is Route.Source -> appendPath("m").appendPath(route.reply).appendPath("source").appendPath(route.slot.toString())
            is Route.Table -> appendPath("m").appendPath(route.message).appendPath("table").appendPath(route.source.lines).appendPath(route.source.digest)
            is Route.Mail -> appendPath("mail").appendPath(route.messageId)
                .appendPath(if (route.historical) "revision" else "draft").appendPath(route.actionId)
            is Route.Todo -> appendPath("t").appendPath(route.id)
            is Route.File -> {
                appendPath("f").appendPath(route.id)
                route.page?.let { appendQueryParameter("page", it.toString()) }
            }
            is Route.DriveFile -> {
                appendPath("files").appendPath(route.subject).appendPath(route.id)
                route.page?.let { appendQueryParameter("page", it.toString()) }
            }
            is Route.Artifact -> {
                appendPath("artifacts").appendPath(route.slug)
                route.revision?.let { appendPath(it) }
            }
        }
    }.build()

    fun openInBrowser(activity: Activity, route: Route): Boolean {
        if (route !is Route.Mail && route !is Route.Memory && !(route is Route.Artifact && route.revision != null)) return false
        val destination = url(route)
        if (parse(destination) != route) return false
        val browser = BrowserSelector.select(activity) { it.useCustomTab } ?: return false
        val tab = CustomTabsIntent.Builder().setSendToExternalDefaultHandlerEnabled(false).build()
        tab.intent.setPackage(browser.packageName)
        return try {
            tab.launchUrl(activity, destination)
            true
        } catch (_: ActivityNotFoundException) {
            false
        }
    }
}

internal enum class Page(val root: Route) { Hours(Route.Todos), Conversation(Route.Home), Shelf(Route.Artifacts) }

private val Route.namesPage: Page? get() = when (this) {
    Route.Home, is Route.Message -> Page.Conversation
    Route.Todos, is Route.Todo -> Page.Hours
    Route.Artifacts, Route.Files -> Page.Shelf
    else -> null
}

/** The saved urls are the entire navigation state. A plate borrows the last named page. */
internal class Trail private constructor(routes: List<Route>) {
    var routes by mutableStateOf(routes)
        private set
    val leafRoute get() = routes.last { it.namesPage != null }
    val page get() = checkNotNull(leafRoute.namesPage)
    val hoursVisit get() = routes.take(routes.indexOfLast { it.namesPage == Page.Hours } + 1)
    val top get() = routes.last()

    fun leaf(page: Page) { routes = listOf(page.root) }
    fun follow(route: Route) { routes = routes + route }
    fun resolve(route: Route) {
        val parent = routes.dropLast(1)
        routes = if (route is Route.Message && parent.lastOrNull() == route) parent else parent + route
    }
    fun back() {
        if (routes.size > 1) routes = routes.dropLast(1) else leaf(Page.Conversation)
    }

    companion object {
        val saver = listSaver<Trail, String>(
            save = { it.routes.map { route -> Routes.url(route).toString() } },
            restore = { urls -> Trail(urls.map { checkNotNull(Routes.parse(Uri.parse(it))) }) },
        )

        fun open(route: Route): Trail = Trail(when (route) {
            Route.Home, Route.Todos, Route.Artifacts -> listOf(route)
            is Route.Source -> listOf(Route.Home, Route.Message(route.reply), route)
            is Route.Table -> listOf(Route.Home, Route.Message(route.message), route)
            is Route.Mail, is Route.Memory -> listOf(Route.Home)
            is Route.Todo -> listOf(Route.Todos, route)
            Route.Files, is Route.Artifact, is Route.DriveFile, is Route.File -> listOf(Route.Artifacts, route)
            is Route.Message -> listOf(Route.Home, route)
        })
    }
}
