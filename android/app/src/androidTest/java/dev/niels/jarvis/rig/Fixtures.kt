package dev.niels.jarvis.rig

import android.os.SystemClock
import android.util.Log
import android.webkit.MimeTypeMap
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.objects
import java.io.Closeable
import java.io.FileNotFoundException
import java.net.InetAddress
import java.nio.file.Paths
import java.time.Instant
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import okhttp3.Headers
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okio.Buffer
import okio.ByteString
import okio.ByteString.Companion.toByteString
import org.json.JSONObject

/** one request the app made. the journal holds them in arrival order. */
class Request(
    val method: String,
    /** the request target, path and query, percent-encoded as the app sent it. */
    val path: String,
    val headers: Headers,
    val body: ByteString,
    /** `SystemClock.elapsedRealtime()` once the whole request had arrived. */
    val atMillis: Long,
    /** the answer, chosen on arrival; null when the rig refused the request, which fails the test. */
    val served: Served?,
) {
    override fun toString() = "$method $path"
}

/**
 * the answer at [index] of the `then` of the route [on] in [scenario]. [status] is the one
 * sent, 304 when a presence read named the answer's etag; [body] is the file as the
 * scenario names it, null when no body was sent.
 */
data class Served(val scenario: String, val on: String, val index: Int, val status: Int, val body: String?)

/**
 * the scenario server of docs/issues/page-and-foot.md §8 on the device's loopback. the
 * scenario served now answers first, then the base. within a scenario an exact route wins
 * over the one wildcard route that matches. a route's answers are consumed in order and its
 * last one repeats. loads run on the test's thread, answers on the server's.
 */
internal class Fixtures(private val bearer: String) : Closeable {
    // one body per etag on a route, across every scenario of the test, as on the server:
    // a 304 must never leave the app on another body, nor an If-Match name two states.
    private val representations = mutableMapOf<Pair<String, String>, ByteString?>()
    private val base = load("rig/base")
    private val server = MockWebServer()
    private val closing = CountDownLatch(1)
    private val lock = Any()
    private var own: Scenario? = null
    private val turns = ArrayDeque<Turn>()
    private val requests = mutableListOf<Request>()
    private val refusals = mutableListOf<String>()

    /** every scenario's now. */
    val now: Instant = base.now
    val journal: List<Request> get() = synchronized(lock) { requests.toList() }
    val refused: List<String> get() = synchronized(lock) { refusals.toList() }

    /** from now on [name] answers over the base, each of its routes from its first answer. */
    fun serve(name: String) {
        val next = load(name)
        synchronized(lock) { own = next }
    }

    /** the next request matching [on] that a fixture answers serves [name] once its answer is sent. */
    fun after(on: String, name: String) {
        val turn = Turn(Target.parse("after", on), load(name))
        synchronized(lock) { turns += turn }
    }

    /** [origin] is the installed app's, on the device's loopback. */
    fun start(origin: String) {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val method = checkNotNull(request.method)
                val path = checkNotNull(request.path)
                val body = request.body.readByteString()
                val arrived = SystemClock.elapsedRealtime()
                val refusal = refusal(origin, method, path, request.headers)
                if (refusal == null && needsViewer(method, path.substringBefore('?')) &&
                    request.headers.values("X-Jarvis-Viewer-Contract") != listOf("one-main-v2")
                ) {
                    synchronized(lock) {
                        requests += Request(method, path, request.headers, body, arrived, Served("rig/edge", "$method $path", 0, 426, "update.json"))
                    }
                    return MockResponse().setResponseCode(426).setHeader("Content-Type", "application/json")
                        .setBody(Buffer().write(asset("shell/scenarios/update-required/update.json")))
                }
                val pick = synchronized(lock) {
                    val found = if (refusal != null) null else listOfNotNull(own, base).firstNotNullOfOrNull { scenario ->
                        scenario.route(method, path)?.let { scenario to it }
                    }
                    val pick = found?.let { (scenario, route) ->
                        val index = route.take()
                        val answer = route.answers[index]
                        // the server answers a conditional read on presence alone (home_http.py read_presence).
                        val fresh = "$method $path" == "GET /api/presence" && answer.etag != null &&
                            request.headers.values("If-None-Match").flatMap { it.split(',') }
                                .any { it.trim().removePrefix("W/") in setOf("\"${answer.etag}\"", "*") }
                        Pick(
                            Served(scenario.name, route.on, index, if (fresh) 304 else answer.status, answer.body?.file.takeUnless { fresh }),
                            answer,
                            turns.firstOrNull { it.target.matches(method, path) }?.also(turns::remove),
                        )
                    }
                    requests += Request(method, path, request.headers, body, arrived, pick?.served)
                    if (pick == null) refusals += "$method $path: ${refusal ?: "no fixture answers it"}"
                    pick
                }
                if (pick == null) {
                    Log.e("rig", "refused $method $path: ${refusal ?: "no fixture answers it"}")
                    return MockResponse().setResponseCode(500).setBody(refusal ?: "no fixture answers $method $path")
                }
                // a held answer is the server taking its time: its write commits as it answers.
                val shutting = closing.await(pick.answer.holdMillis, TimeUnit.MILLISECONDS)
                if (pick.turn != null && !shutting) synchronized(lock) { own = pick.turn.next }
                val response = MockResponse().setResponseCode(pick.served.status)
                pick.answer.etag?.let { response.setHeader("ETag", "\"$it\"") }
                if (pick.served.body != null) {
                    val sent = checkNotNull(pick.answer.body)
                    response.setHeader("Content-Type", sent.type).setBody(Buffer().write(sent.bytes))
                }
                return response
            }

            // the server calls this as it shuts down; a held answer then returns at once.
            override fun shutdown() = closing.countDown()
        }
        server.start(InetAddress.getByName("127.0.0.1"), origin.toHttpUrl().port)
    }

    override fun close() = server.shutdown()

    // what the server's edge and its middleware (home_http.py `private`) refuse.
    private fun refusal(origin: String, method: String, target: String, headers: Headers): String? {
        val path = target.substringBefore('?')
        val write = method != "GET" && method != "HEAD"
        return when {
            headers.values("Authorization") != listOf("Bearer $bearer") -> "the edge refuses it without the session's bearer"
            path.startsWith("/api/mail/") -> "the server keeps /api/mail/ for the browser"
            write && headers["Origin"] != origin -> "the server refuses a write from another origin"
            else -> null
        }
    }

    private fun needsViewer(method: String, path: String) =
        (method != "GET" && method != "HEAD" && path.startsWith("/api/")) ||
            path in setOf("/api/messages", "/api/home", "/api/artifacts", "/api/shown", "/api/shown/clear") ||
            listOf("/api/messages/", "/api/submissions/", "/api/artifacts/").any(path::startsWith)

    // [name] is `unit/scenario`, read from the test apk's assets at `unit/scenarios/scenario/`.
    private fun load(name: String): Scenario {
        val parts = name.split('/')
        require(parts.size == 2) { "a scenario is named unit/name, not $name" }
        val directory = "${parts[0]}/scenarios/${parts[1]}"
        val json = JSONObject(asset("$directory/scenario.json").utf8())
        json.only(directory, "now", "routes")
        val routes = json.getJSONArray("routes").objects().map { route ->
            route.only(directory, "on", "then")
            val on = route.getString("on")
            val where = "$directory $on"
            val answers = route.getJSONArray("then").objects().map { answer ->
                answer.only(where, "status", "etag", "body", "holdMillis")
                val status = answer.get("status") as? Int ?: throw IllegalArgumentException("$where: status is not an integer")
                // the app answers 401, 403 and 3xx by discarding its bearer and refreshing it with the real issuer.
                require((status in 200..299 || status in 400..599) && status != 401 && status != 403) { "$where: a fixture never answers $status" }
                val etag = answer.text(where, "etag")
                require(etag == null || status == 200) { "$where: only a 200 carries an etag" }
                val body = answer.text(where, "body")?.let { file ->
                    require(status != 204) { "$where: a 204 carries no body" }
                    Body(
                        file, asset(Paths.get(directory, file).normalize().toString()),
                        MimeTypeMap.getSingleton().getMimeTypeFromExtension(file.substringAfterLast('.')) ?: "application/octet-stream",
                    )
                }
                if (etag != null) {
                    val known = representations.getOrPut(on to etag) { body?.bytes }
                    require(known == body?.bytes) { "$where: etag $etag already names another body" }
                }
                val hold = answer.opt("holdMillis")?.let { it as? Int ?: -1 } ?: 0
                require(hold >= 0) { "$where: holdMillis is not a whole number of milliseconds" }
                Answer(status, etag, body, hold.toLong())
            }
            require(answers.isNotEmpty()) { "$where: then is empty" }
            Route(on, Target.parse(directory, on), answers)
        }
        for ((index, route) in routes.withIndex()) for (other in routes.drop(index + 1)) {
            require(route.on != other.on) { "$directory routes \"${route.on}\" twice" }
            require(!(route.target.wild && other.target.wild && route.target.overlaps(other.target))) {
                "$directory: \"${route.on}\" and \"${other.on}\" answer the same requests"
            }
        }
        val now = Instant.parse(json.getString("now"))
        // the base sets the one now; it is loaded first.
        if (name != "rig/base") require(now == base.now) { "$name declares now $now; every scenario declares ${base.now}" }
        return Scenario(name, now, routes)
    }
}

private class Body(val file: String, val bytes: ByteString, val type: String)

private class Answer(val status: Int, val etag: String?, val body: Body?, val holdMillis: Long)

private class Pick(val served: Served, val answer: Answer, val turn: Turn?)

private class Turn(val target: Target, val next: Scenario)

// `METHOD /path?query` as the app sends it; `*` stands for one path segment, for ids the app makes up.
private class Target(val method: String, val segments: List<String>, val query: String?) {
    val wild = "*" in segments

    fun matches(method: String, target: String): Boolean {
        val path = target.substringBefore('?').split('/')
        return method == this.method && target.split('?', limit = 2).getOrNull(1) == query && path.size == segments.size &&
            segments.indices.all { segments[it] == "*" || segments[it] == path[it] }
    }

    fun overlaps(other: Target) = method == other.method && query == other.query && segments.size == other.segments.size &&
        segments.indices.all { segments[it] == "*" || other.segments[it] == "*" || segments[it] == other.segments[it] }

    companion object {
        fun parse(where: String, on: String): Target {
            val (method, target) = on.split(' ').takeIf { it.size == 2 && it[0] in setOf("GET", "HEAD", "POST", "PUT") && it[1].startsWith("/") }
                ?: throw IllegalArgumentException("$where: \"$on\" is not \"METHOD /path\"")
            return Target(method, target.substringBefore('?').split('/'), target.split('?', limit = 2).getOrNull(1))
        }
    }
}

// guarded by the fixtures' lock.
private class Route(val on: String, val target: Target, val answers: List<Answer>) {
    private var served = 0

    fun take(): Int = minOf(served++, answers.lastIndex)
}

private class Scenario(val name: String, val now: Instant, private val routes: List<Route>) {
    fun route(method: String, target: String): Route? {
        val matching = routes.filter { it.target.matches(method, target) }
        return matching.firstOrNull { !it.target.wild } ?: matching.singleOrNull()
    }
}

private fun JSONObject.only(where: String, vararg allowed: String) {
    val unknown = keys().asSequence().filter { it !in allowed }.toList()
    require(unknown.isEmpty()) { "$where: unknown key ${unknown.joinToString()}" }
}

private fun JSONObject.text(where: String, key: String): String? =
    opt(key)?.let { it as? String ?: throw IllegalArgumentException("$where: $key is not a string") }

private fun asset(path: String): ByteString = try {
    InstrumentationRegistry.getInstrumentation().context.assets.open(path).use { it.readBytes().toByteString() }
} catch (_: FileNotFoundException) {
    throw IllegalArgumentException("no fixture file $path")
}
