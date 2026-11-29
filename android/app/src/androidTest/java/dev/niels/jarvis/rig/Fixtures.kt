package dev.niels.jarvis.rig

import android.os.SystemClock
import android.util.Log
import android.webkit.MimeTypeMap
import androidx.test.platform.app.InstrumentationRegistry
import dev.niels.jarvis.objects
import dev.niels.jarvis.string
import java.io.Closeable
import java.io.FileNotFoundException
import java.net.InetAddress
import java.nio.file.Paths
import java.time.Instant
import java.util.concurrent.TimeUnit
import okhttp3.Headers
import okhttp3.mockwebserver.Dispatcher
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import okhttp3.mockwebserver.RecordedRequest
import okio.Buffer
import okio.ByteString
import org.json.JSONObject

/** One request the app made. The journal holds them in arrival order. */
class Request(
    val method: String,
    /** the request target, path and query, percent-encoded as the app sent it. */
    val path: String,
    val headers: Headers,
    val body: ByteString,
    /** `SystemClock.elapsedRealtime()` once the whole request had arrived. */
    val atMillis: Long,
) {
    override fun toString() = "$method $path"
}

/**
 * The scenario server of docs/issues/page-and-foot.md §8 on the device's loopback.
 * The test's scenario answers first, then the base. Within one scenario an exact
 * route wins over the one wildcard route (`*` stands for one path segment) that
 * matches. A route's answers are consumed in order and its last one repeats.
 */
internal class Fixtures(scenario: String) : Closeable {
    private val own = Scenario.load(scenario)
    private val base = Scenario.load("rig/base")
    private val server = MockWebServer()
    private val requests = mutableListOf<Request>()
    private val missing = mutableListOf<String>()
    val now = own.now

    init {
        check(own.now == base.now) { "$scenario declares now ${own.now}; every scenario declares ${base.now}" }
    }

    val journal: List<Request> get() = synchronized(requests) { requests.toList() }
    val unanswered: List<String> get() = synchronized(requests) { missing.toList() }

    fun start(port: Int) {
        server.dispatcher = object : Dispatcher() {
            override fun dispatch(request: RecordedRequest): MockResponse {
                val arrived = Request(
                    checkNotNull(request.method), checkNotNull(request.path), request.headers,
                    request.body.readByteString(), SystemClock.elapsedRealtime(),
                )
                val route = own.route(arrived) ?: base.route(arrived)
                synchronized(requests) {
                    requests += arrived
                    if (route == null) missing += arrived.toString()
                }
                if (route == null) {
                    Log.e("rig", "no fixture answers $arrived")
                    return MockResponse().setResponseCode(500).setBody("no fixture answers $arrived")
                }
                val answer = route.next()
                val tag = answer.etag?.let { "\"$it\"" }
                val fresh = tag != null && arrived.headers.values("If-None-Match")
                    .flatMap { it.split(',') }.any { it.trim().removePrefix("W/") in setOf(tag, "*") }
                val response = MockResponse().setResponseCode(if (fresh) 304 else answer.status)
                    .setHeadersDelay(answer.holdMillis, TimeUnit.MILLISECONDS)
                if (tag != null) response.setHeader("ETag", tag)
                if (!fresh && answer.body != null) {
                    response.setHeader("Content-Type", answer.type).setBody(Buffer().write(answer.body))
                }
                return response
            }
        }
        server.start(InetAddress.getByName("127.0.0.1"), port)
    }

    override fun close() = server.shutdown()
}

private class Answer(val status: Int, val etag: String?, val body: ByteArray?, val type: String, val holdMillis: Long)

private class Route(val on: String, val method: String, val segments: List<String>, val query: String?, val answers: List<Answer>) {
    private var served = 0
    val wild = "*" in segments

    fun matches(request: Request): Boolean {
        val target = request.path.split('?', limit = 2)
        val path = target[0].split('/')
        return request.method == method && target.getOrNull(1) == query && path.size == segments.size &&
            segments.indices.all { segments[it] == "*" || segments[it] == path[it] }
    }

    fun overlaps(other: Route) = method == other.method && query == other.query && segments.size == other.segments.size &&
        segments.indices.all { segments[it] == "*" || other.segments[it] == "*" || segments[it] == other.segments[it] }

    @Synchronized
    fun next(): Answer = answers[minOf(served++, answers.lastIndex)]
}

private class Scenario(val now: Instant, private val routes: List<Route>) {
    fun route(request: Request): Route? {
        val matching = routes.filter { it.matches(request) }
        return matching.firstOrNull { !it.wild } ?: matching.singleOrNull()
    }

    companion object {
        private val methods = setOf("GET", "HEAD", "POST", "PUT", "DELETE", "PATCH")

        /** [name] is `unit/scenario`, read from the test apk's assets at `unit/scenarios/scenario/`. */
        fun load(name: String): Scenario {
            val parts = name.split('/')
            require(parts.size == 2) { "a scenario is named unit/name, not $name" }
            val directory = "${parts[0]}/scenarios/${parts[1]}"
            val json = JSONObject(asset("$directory/scenario.json").decodeToString())
            json.only(directory, "now", "routes")
            val routes = json.getJSONArray("routes").objects().map { route ->
                route.only(directory, "on", "then")
                val on = route.getString("on")
                val (method, target) = on.split(' ').takeIf { it.size == 2 && it[0] in methods && it[1].startsWith("/") }
                    ?: throw IllegalArgumentException("$directory: \"$on\" is not \"METHOD /path\"")
                val answers = route.getJSONArray("then").objects().map { answer ->
                    answer.only("$directory $on", "status", "etag", "body", "holdMillis")
                    val status = answer.getInt("status")
                    // the app answers these by discarding its bearer and refreshing it with the real issuer.
                    require(status in 100..599 && status != 401 && status != 403 && status !in 300..399) {
                        "$directory $on: a fixture never answers $status"
                    }
                    val body = answer.string("body")?.let { Paths.get(directory, it).normalize().toString() }
                    Answer(
                        status, answer.string("etag"), body?.let(::asset),
                        body?.let { MimeTypeMap.getSingleton().getMimeTypeFromExtension(it.substringAfterLast('.')) }
                            ?: "application/octet-stream",
                        answer.optLong("holdMillis", 0),
                    )
                }
                require(answers.isNotEmpty()) { "$directory $on: then is empty" }
                val query = target.split('?', limit = 2).getOrNull(1)
                Route(on, method, target.substringBefore('?').split('/'), query, answers)
            }
            for ((index, route) in routes.withIndex()) for (other in routes.drop(index + 1)) {
                require(route.on != other.on) { "$directory routes \"${route.on}\" twice" }
                require(!(route.wild && other.wild && route.overlaps(other))) {
                    "$directory: \"${route.on}\" and \"${other.on}\" answer the same requests"
                }
            }
            return Scenario(Instant.parse(json.getString("now")), routes)
        }

        private fun JSONObject.only(where: String, vararg allowed: String) {
            val unknown = keys().asSequence().filter { it !in allowed }.toList()
            require(unknown.isEmpty()) { "$where: unknown key ${unknown.joinToString()}" }
        }

        private fun asset(path: String): ByteArray = try {
            InstrumentationRegistry.getInstrumentation().context.assets.open(path).use { it.readBytes() }
        } catch (_: FileNotFoundException) {
            throw IllegalArgumentException("no fixture file $path")
        }
    }
}
