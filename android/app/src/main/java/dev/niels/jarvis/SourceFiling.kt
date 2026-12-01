package dev.niels.jarvis

import android.content.Context
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.semantics
import java.io.IOException
import java.util.UUID
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.NonCancellable
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import org.json.JSONException
import org.json.JSONObject

private fun filingRefusal(code: String?): String = when (code) {
    "invalid_filing_gesture" -> "jarvis rejected this filing request. reload to try again"
    "E_FORBIDDEN" -> "your access to this library changed"
    "E_LIBRARY_NOT_FOUND" -> "this library is unavailable"
    "E_MEDIA_NOT_FOUND" -> "this work is unavailable"
    "source_unavailable" -> "this source is unavailable"
    "E_FEED_SUBSCRIPTION_ACTIVE" -> "the subscription still keeps this work in the library"
    "E_RESOURCE_CONFLICT" -> "the shelf changed. check current destinations"
    else -> "nexus refused this filing"
}

private fun filingCopy(receipt: JSONObject, shelf: String = ""): String {
    val outcome = receipt.getJSONObject("outcome")
    if (receipt.string("state") == "refused") return filingRefusal(outcome.string("code"))
    val result = outcome.getString("result")
    val name = outcome.string("library_name") ?: shelf
    val words = when (result) {
        "inserted" -> "saved to $name"
        "already_present" -> "already in $name"
        "removed" -> "removed from $name"
        "already_absent" -> "already out of $name"
        "undone" -> "filing undone"
        else -> throw IOException("unknown filing outcome")
    }
    val included = result == "inserted" || result == "already_present"
    return words + when (receipt.opt("currently_included")) {
        true -> if (included) "" else " · currently in this library"
        false -> if (included) " · currently out of this library" else ""
        else -> " · current placement unchecked"
    }
}

@Composable
internal fun NexusFiling(path: String, api: HomeApi) {
    val context = LocalContext.current
    val history = LocalHistory.current
    val preferences = remember(context) { context.getSharedPreferences("nexus-filing", Context.MODE_PRIVATE) }
    val scope = rememberCoroutineScope()
    var pending by remember(path) { mutableStateOf(preferences.getString(path, null)?.let(::JSONObject)) }
    var copy by remember(path) { mutableStateOf<String?>(null) }
    var destinations by remember(path) { mutableStateOf<JSONObject?>(null) }
    var undo by remember(path) { mutableStateOf<String?>(null) }
    var busy by remember(path) { mutableStateOf(false) }
    var accessChanged by remember(path) { mutableStateOf(false) }

    fun submit(command: JSONObject, shelf: String) {
        if (busy) return
        busy = true
        val saved = JSONObject().put("command", command).put("shelf", shelf)
        pending = saved
        destinations = null
        undo = null
        copy = "saving filing…"
        scope.launch {
            try {
                val recorded = withContext(Dispatchers.IO) { preferences.edit().putString(path, saved.toString()).commit() }
                if (!recorded) throw IOException("could not save filing")
                val id = command.getString("command_id")
                val words = try {
                    val receipt = api.ownerCommand(path, command.toString())
                    if (receipt.string("command_id") != id || receipt.string("operation") != command.string("operation")) {
                        throw IOException("unknown filing receipt")
                    }
                    val words = filingCopy(receipt, shelf)
                    if (receipt.optBoolean("undo_eligible")) undo = id
                    words
                } catch (error: OwnerCommandRefused) {
                    filingRefusal(error.detail)
                }
                withContext(NonCancellable) {
                    if (!withContext(Dispatchers.IO) { preferences.edit().remove(path).commit() }) {
                        undo = null
                        throw IOException("could not save receipt")
                    }
                    pending = null
                    copy = words
                }
            } catch (error: IOException) {
                accessChanged = error is FilingAccessChanged
                copy = if (accessChanged) "nexus access changed. the filing is saved for retry if access returns"
                    else "filing unconfirmed"
                if (error is SignInRequired || error is ViewerUpdateRequired) history.rejectAccess(error)
            } catch (_: JSONException) {
                copy = "filing unconfirmed"
            } finally {
                busy = false
            }
        }
    }

    WordButton(if (pending == null) "file a source" else "retry filing", {
        val saved = pending
        if (saved != null) submit(saved.getJSONObject("command"), saved.getString("shelf"))
        else {
            busy = true
            copy = "checking destinations…"
            undo = null
            scope.launch {
                try {
                    val result = api.read(path)
                    val checking = result?.string("pending_command_id") != null
                    val recent = result?.optJSONObject("recent_receipt")
                    destinations = result.takeUnless { checking }
                    undo = result?.string("undo_command_id").takeUnless { checking }
                    copy = when {
                        result == null -> "filing is unavailable for this source"
                        checking -> "jarvis is checking the last filing"
                        recent != null -> filingCopy(recent)
                        result.objects("destinations").any { it.optBoolean("can_manage") } -> "choose a destination"
                        else -> "no writable named libraries"
                    }
                } catch (error: IOException) {
                    destinations = null
                    copy = "couldn’t check destinations. try again"
                    if (error is SignInRequired || error is ViewerUpdateRequired) history.rejectAccess(error)
                } catch (_: JSONException) {
                    destinations = null
                    copy = "jarvis sent a filing list this phone cannot use"
                } finally {
                    busy = false
                }
            }
        }
    }, enabled = !busy && !accessChanged)
    copy?.let { Note(it, Modifier.semantics { liveRegion = LiveRegionMode.Polite }) }
    destinations?.let { result ->
        for (shelf in result.objects("destinations").filter { it.optBoolean("can_manage") }) {
            val name = shelf.getString("name")
            val include = !shelf.getBoolean("included")
            val audience = if (shelf.string("audience") == "shared") "shared with library members" else "only you"
            val blocked = shelf.string("blocked")
            val words = "${if (include) "save to" else "remove from"} $name · $audience" +
                if (blocked == "FeedSubscription") " · kept by a subscription" else ""
            WordButton(words, {
                val guards = JSONObject().put("included", include)
                    .put("expected_order_revision", shelf.getString("order_revision"))
                if (include) guards.put("expected_removal_revision", result.getString("removal_revision"))
                submit(JSONObject().put("command_id", UUID.randomUUID().toString()).put("operation", "place")
                    .put("library_id", shelf.getString("library_id")).put("guards", guards), name)
            }, enabled = blocked == null && !busy)
        }
    }
    undo?.let { id ->
        WordButton("undo filing", {
            submit(JSONObject().put("command_id", UUID.randomUUID().toString())
                .put("operation", "undo_filing").put("original_command_id", id), "")
        }, enabled = !busy)
    }
}
