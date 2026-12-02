package dev.niels.jarvis

import android.content.Context
import android.net.Uri
import java.io.IOException
import java.util.concurrent.TimeUnit
import kotlin.coroutines.resumeWithException
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.suspendCancellableCoroutine
import kotlinx.coroutines.withContext
import okhttp3.Call
import okhttp3.Callback
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.Response
import okhttp3.ResponseBody.Companion.toResponseBody
import okio.BufferedSink
import org.json.JSONArray
import org.json.JSONException
import org.json.JSONObject

internal class DriveFailure(val code: String, val retryAfter: String?, val status: Int) : IOException(code)

/** an answer other than success, 404, 426 or a refusal: a 5xx may pass, a 4xx is definitive. */
internal class HttpFailure(val status: Int) : IOException("http $status")

internal const val UpdateViewerMessage = "update jarvis to continue"
internal class ViewerUpdateRequired : IOException(UpdateViewerMessage)

internal class SignInRequired : IOException("sign in to continue")

internal class HomeApi(context: Context) {
    private val access = Access.get(context)

    suspend fun request(
        path: String,
        method: String = "GET",
        body: RequestBody? = null,
        headers: Map<String, String> = emptyMap(),
        timeoutMillis: Long? = null,
        bufferReceipt: Boolean = false,
    ): Response {
        require(path.startsWith("/api/"))
        val url = requireNotNull(origin.resolve(path))
        require(url.host == origin.host && url.scheme == origin.scheme && url.port == origin.port && url.encodedPath.startsWith("/api/"))
        val readOnly = method == "GET" || method == "HEAD" || (method == "POST" && path == "/api/messages/visible")
        val transport = if (readOnly) reads else client
        val payload = if (readOnly) body else body?.let { source ->
            object : RequestBody() {
                override fun contentType() = source.contentType()
                override fun contentLength() = source.contentLength()
                override fun writeTo(sink: BufferedSink) = source.writeTo(sink)
                override fun isOneShot() = true
            }
        }
        val request = Request.Builder().url(url).method(method, payload)
        for ((name, value) in headers) request.header(name, value)
        request.header("Cache-Control", "no-store")
        request.header("X-Jarvis-Viewer-Contract", "one-main-v4")
        if (method != "GET" && method != "HEAD") request.header("Origin", Routes.origin)
        var bearer = access.currentBearer() ?: throw SignInRequired()
        var response = execute(transport, request.header("Authorization", "Bearer $bearer").build(), timeoutMillis, bufferReceipt)
        val report = method == "POST" && (path == "/api/shown" || path == "/api/shown/clear")
        if (response.code == 401 && (readOnly || report)) {
            response.close()
            access.rejectedBearer(bearer)
            bearer = access.currentBearer() ?: throw SignInRequired()
            response = execute(transport, request.header("Authorization", "Bearer $bearer").build(), timeoutMillis, bufferReceipt)
        }
        if (response.isRedirect || response.code == 401 || response.code == 403) {
            response.close()
            access.rejectedBearer(bearer)
            throw SignInRequired()
        }
        return response
    }

    private suspend fun execute(transport: OkHttpClient, request: Request, timeoutMillis: Long?, bufferReceipt: Boolean): Response = suspendCancellableCoroutine { continuation ->
        val call = transport.newCall(request)
        timeoutMillis?.let { call.timeout().timeout(it, TimeUnit.MILLISECONDS) }
        continuation.invokeOnCancellation { call.cancel() }
        call.enqueue(object : Callback {
            override fun onFailure(call: Call, e: IOException) = continuation.resumeWithException(e)
            override fun onResponse(call: Call, response: Response) {
                // Keep the call cancellable until its accepted row has been read.
                val ready = try {
                    if (bufferReceipt && response.code in listOf(200, 201)) response.use {
                        val body = it.body ?: throw IOException("missing receipt")
                        it.newBuilder().body(body.bytes().toResponseBody(body.contentType())).build()
                    } else response
                } catch (e: IOException) {
                    continuation.resumeWithException(e)
                    return
                }
                continuation.resume(ready) { _, unclaimed, _ -> unclaimed.close() }
            }
        })
    }

    suspend fun read(path: String, timeoutMillis: Long? = null): JSONObject? = withContext(Dispatchers.IO) {
        request(path, timeoutMillis = timeoutMillis).use { response ->
            when {
                response.code == 426 -> throw ViewerUpdateRequired()
                response.code == 404 -> null
                response.isSuccessful -> response.json()
                else -> throw HttpFailure(response.code)
            }
        }
    }

    suspend fun workIndex(): HomeWorkIndex =
        HomeWorkIndex.decode(read("/api/todos?all=true") ?: throw IOException("missing todo list"))

    suspend fun workDetail(id: String, previous: HomeWorkDetail?): HomeWorkDetail? {
        val path = "/api/todos/$id"
        val first = read(path)?.let { HomeWorkDetail.decode(id, it) } ?: return null
        suspend fun continuation(field: String, cursor: String): HomeWorkDetail =
            read("$path?${field}_cursor=${Uri.encode(cursor)}")?.let { HomeWorkDetail.decode(id, it) }
                ?: throw IOException("work continuation unavailable")
        val body = if (first.firstTextCursor != null && first.firstTextCursor == previous?.firstTextCursor) previous.body
        else buildString {
            append(first.body)
            val seen = mutableSetOf<String>()
            var cursor = first.firstTextCursor
            while (cursor != null) {
                if (!seen.add(cursor)) throw IOException("work text continuation repeated")
                val next = continuation("text", cursor)
                append(next.body)
                cursor = next.firstTextCursor
            }
        }
        val links = if (first.firstLinksCursor != null && first.firstLinksCursor == previous?.firstLinksCursor) previous.links
        else buildList {
            addAll(first.links)
            val seen = mutableSetOf<String>()
            var cursor = first.firstLinksCursor
            while (cursor != null) {
                if (!seen.add(cursor)) throw IOException("work link continuation repeated")
                val next = continuation("links", cursor)
                addAll(next.links)
                cursor = next.firstLinksCursor
            }
        }
        return first.copy(body = body, links = links)
    }

    suspend fun ownerCommand(path: String, json: String): JSONObject = withContext(Dispatchers.IO) {
        val body = json.toRequestBody("application/json".toMediaType())
        request(path, "POST", body, timeoutMillis = 10_000, bufferReceipt = true)
            .use { response ->
                when (response.code) {
                    200 -> response.json()
                    404, 409, 422 -> {
                        val detail = try { response.json().string("detail") } catch (_: IOException) { null }
                        throw OwnerCommandRefused(response.code, detail)
                    }
                    503 -> {
                        val detail = try { response.json().string("detail") } catch (_: IOException) { null }
                        if (detail == "nexus_library_access_changed") throw FilingAccessChanged()
                        throw HttpFailure(response.code)
                    }
                    426 -> throw ViewerUpdateRequired()
                    else -> throw HttpFailure(response.code)
                }
            }
    }

    suspend fun checkHabit(command: HabitCheck) {
        val receipt = ownerCommand("/api/todos/${command.itemId}/commands", command.body)
        if (receipt.string("command_id") != command.id || receipt.string("id") != command.itemId || receipt.string("operation") != "set_check") {
            throw IOException("invalid work receipt")
        }
    }

    suspend fun visibleMessages(ids: List<String>): List<ChatMessage?> = withContext(Dispatchers.IO) {
        val body = JSONObject().put("ids", JSONArray(ids)).toString().toRequestBody("application/json".toMediaType())
        request("/api/messages/visible", "POST", body, timeoutMillis = 2_500).use { response ->
            if (response.code == 426) throw ViewerUpdateRequired()
            if (response.code != 200) throw HttpFailure(response.code)
            val slots = JSONArray(response.body?.string() ?: throw IOException("missing response"))
            if (slots.length() != ids.size) throw JSONException("incomplete message projection")
            ids.mapIndexed { i, id ->
                if (slots.isNull(i)) null else ChatMessage(slots.getJSONObject(i)).also {
                    if (it.id != id) throw JSONException("unexpected projected message")
                }
            }
        }
    }

    suspend fun receipt(id: String): SubmissionReceipt? =
        read("/api/submissions/$id", timeoutMillis = 2_500)?.let(SubmissionReceipt::decode)

    suspend fun submitControl(id: String, control: OwnerControl): Int {
        val body = JSONObject().put("control", control.wire).toString().toRequestBody("application/json".toMediaType())
        val code = submit(id, body).first
        if (code == 426) throw ViewerUpdateRequired()
        return code
    }

    suspend fun choosePermission(permission: NativePermission, option: String) = withContext(Dispatchers.IO) {
        val path = "/api/submissions/${Uri.encode(permission.submission)}/permissions/${Uri.encode(permission.id)}"
        val body = JSONObject().put("option_id", option).toString().toRequestBody("application/json".toMediaType())
        request(path, "POST", body, timeoutMillis = 3_000).use {
            when (it.code) {
                200 -> if (it.json().string("option_id") != option) throw IOException("invalid permission receipt") else Unit
                409 -> Unit
                426 -> throw ViewerUpdateRequired()
                else -> throw HttpFailure(it.code)
            }
        }
    }

    suspend fun chooseWorkspaceApproval(id: String, choice: String?) = withContext(Dispatchers.IO) {
        val body = JSONObject().put("choice", choice ?: JSONObject.NULL).toString().toRequestBody("application/json".toMediaType())
        request("/api/workspace/approvals/${Uri.encode(id)}", "POST", body, timeoutMillis = 6_000).use {
            when (it.code) {
                204 -> true
                409 -> false
                426 -> throw ViewerUpdateRequired()
                else -> throw HttpFailure(it.code)
            }
        }
    }

    suspend fun submit(id: String, body: RequestBody): Pair<Int, SubmissionReceipt?> = withContext(Dispatchers.IO) {
        request("/api/messages/$id", "PUT", body, bufferReceipt = true).use {
            it.code to if (it.code == 200 || it.code == 201) SubmissionReceipt.decode(it.json()) else null
        }
    }

    suspend fun writeShown(path: String, data: JSONObject) = withContext(Dispatchers.IO) {
        request(path, "POST", data.toString().toRequestBody("application/json".toMediaType()), timeoutMillis = 3_000)
            .use { response ->
                when (response.code) {
                    204 -> Unit
                    426 -> throw ViewerUpdateRequired()
                    else -> throw IOException("could not save shown messages")
                }
            }
    }

    suspend fun selectedHome(): HomeRef.Artifact? {
        val data = read("/api/home") ?: throw HttpFailure(404)
        val view = data.get("view")
        if (view == JSONObject.NULL) return null
        return HomeRef.parse(view as? JSONObject) as? HomeRef.Artifact
            ?: throw JSONException("invalid home selection")
    }

    suspend fun drive(path: String): JSONObject = withContext(Dispatchers.IO) {
        request(path).use { response ->
            response.checkDrive()
            response.json()
        }
    }

    suspend fun pendingUploads(): List<JSONObject> = withContext(Dispatchers.IO) {
        request("/api/drive/pending").use { response ->
            response.checkDrive()
            try {
                JSONArray(response.body?.string() ?: throw IOException("missing response")).objects()
            } catch (error: JSONException) {
                throw IOException("invalid response", error)
            }
        }
    }

    private companion object {
        val origin = Routes.origin.toHttpUrl()
        val client = OkHttpClient.Builder()
            .followRedirects(false)
            .retryOnConnectionFailure(false)
            .readTimeout(45, TimeUnit.SECONDS)
            .writeTimeout(45, TimeUnit.SECONDS)
            .build()
        // A stale pooled connection can be retried only for an idempotent read.
        val reads = client.newBuilder().retryOnConnectionFailure(true).build()
    }
}

internal data class SubmissionReceipt(val message: ChatMessage) {
    companion object {
        fun decode(json: JSONObject): SubmissionReceipt = try {
            val id = json.getString("id")
            val row = ChatMessage(json.getJSONObject("message"))
            if (!canonicalUuid(id) || row.id != id || row.json.getString("role") != "owner" ||
                row.json.getString("source") != "web"
            ) throw IOException("invalid receipt")
            SubmissionReceipt(row)
        } catch (e: JSONException) {
            throw IOException("invalid receipt", e)
        } catch (e: java.time.DateTimeException) {
            throw IOException("invalid receipt", e)
        }
    }
}

internal fun Response.checkDrive() {
    if (code == 426) throw ViewerUpdateRequired()
    if (!isSuccessful) {
        val code = try { json().string("detail") } catch (_: IOException) { null }
        throw DriveFailure(code ?: "drive_unavailable", header("Retry-After"), this.code)
    }
}

internal fun Response.json(): JSONObject = try {
    JSONObject(body?.string() ?: throw IOException("missing response"))
} catch (e: JSONException) {
    throw IOException("invalid response", e)
}

internal fun JSONObject.string(key: String): String? = opt(key) as? String

internal class OwnerCommandRefused(val status: Int, val detail: String?) : IOException(detail ?: "http $status")
internal class FilingAccessChanged : IOException("nexus library access changed")

internal fun JSONObject.objects(key: String): List<JSONObject> = optJSONArray(key).objects()

internal fun JSONArray?.objects(): List<JSONObject> =
    if (this == null) emptyList() else List(length()) { getJSONObject(it) }

internal sealed interface HomeRef {
    fun route(): Route
    val label: String

    data class Todo(val id: String) : HomeRef {
        override fun route() = Route.Todo(id)
        override val label = "todo"
    }

    data class Proposal(val messageId: String, val actionId: String) : HomeRef {
        override fun route() = Route.Message(messageId)
        override val label = "proposal"
    }

    data class File(val id: String, val page: Long?) : HomeRef {
        override fun route() = Route.File(id, page)
        override val label = if (page == null) "original file" else "page $page"
    }

    data class DriveFile(val subject: String, val id: String, val page: Long?) : HomeRef {
        override fun route() = Route.DriveFile(subject, id, page)
        override val label = if (page == null) "drive file" else "page $page"
    }

    data class Artifact(val slug: String, val revision: String) : HomeRef {
        override fun route() = Route.Artifact(slug, revision)
        override val label get() = labelAmong(emptyList())

        fun labelAmong(others: List<Artifact>) = "${slug.replace('-', ' ')} · edition ${pinAmong(others)}"

        fun pinAmong(others: List<Artifact>): String {
            val prefix = others.asSequence().filter { it.slug == slug && it != this }
                .maxOfOrNull { revision.commonPrefixWith(it.revision).length + 1 } ?: 0
            return revision.take(maxOf(12, prefix))
        }
    }

    companion object {
        fun parse(value: JSONObject?): HomeRef? = when (value?.string("kind")) {
            "todo" -> Todo(value.getString("id"))
            "proposal" -> Proposal(value.getString("message_id"), value.getString("action_id"))
            "file" -> File(value.getString("id"), (value.opt("page") as? Number)?.toLong())
            "drive_file" -> DriveFile(value.getString("subject"), value.getString("id"), (value.opt("page") as? Number)?.toLong())
            "view" -> Artifact(value.getString("slug"), value.getString("rev"))
            else -> null
        }
    }
}

internal fun hrefRoute(value: String): Route? = Routes.parse(
    Uri.parse(if (value.startsWith("/")) Routes.origin + value else value),
)
