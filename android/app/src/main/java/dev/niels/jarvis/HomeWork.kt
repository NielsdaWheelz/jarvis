package dev.niels.jarvis

import android.net.Uri
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID
import org.json.JSONObject

internal enum class WorkKind { Todo, Habit }

internal data class HomeWorkItem(
    val id: String,
    val title: String,
    val kind: WorkKind,
    val state: String?,
    val dueDate: LocalDate?,
    val section: String?,
    val date: LocalDate?,
    val checked: Boolean?,
    val nexus: Uri,
    val source: Uri?,
) {
    val openTodo get() = kind == WorkKind.Todo && state != "done" && state != "cancelled"

    companion object {
        fun decode(row: JSONObject): HomeWorkItem {
            val id = row.getString("id")
            if (!canonicalUuid(id)) throw IOException("invalid work id")
            val kind = when (row.getString("kind")) {
                "todo" -> WorkKind.Todo
                "habit" -> WorkKind.Habit
                else -> throw IOException("invalid work kind")
            }
            val nexus = webUri(row.getString("nexus_href"))
            if (nexus.encodedPath != "/notes/$id" || nexus.encodedQuery != null || nexus.encodedFragment != null) {
                throw IOException("invalid nexus note address")
            }
            return HomeWorkItem(
                id, row.getString("title"), kind, row.string("state") ?: "backlog".takeIf { kind == WorkKind.Todo },
                row.string("due_date")?.let(LocalDate::parse),
                row.string("section"), row.string("date")?.let(LocalDate::parse), row.opt("checked") as? Boolean,
                nexus, row.string("source_href")?.let(::webUri),
            )
        }
    }
}

private fun webUri(address: String): Uri {
    val uri = Uri.parse(address)
    if (uri.scheme !in setOf("http", "https") || uri.host.isNullOrEmpty() || uri.userInfo != null) {
        throw IOException("invalid work address")
    }
    return uri
}

internal data class WorkClock(val asOf: Instant, val zone: ZoneId, val today: LocalDate, val stale: Boolean) {
    companion object {
        fun decode(page: JSONObject): WorkClock {
            val asOf = Instant.parse(page.getString("as_of"))
            val zone = ZoneId.of(page.getString("timezone"))
            val today = page.string("today")?.let(LocalDate::parse) ?: asOf.atZone(zone).toLocalDate()
            return WorkClock(asOf, zone, today, page.getBoolean("stale"))
        }
    }
}

internal data class HomeWorkIndex(val items: List<HomeWorkItem>, val clock: WorkClock) {
    companion object {
        fun decode(page: JSONObject): HomeWorkIndex {
            val items = page.getJSONArray("items").objects().map(HomeWorkItem::decode)
            if (page.get("offset") != 0 || page.get("total") != items.size ||
                items.map { it.id }.toSet().size != items.size || items.any { it.section == null }
            ) throw IOException("incomplete todo list")
            return HomeWorkIndex(items, WorkClock.decode(page))
        }
    }
}

internal data class HomeWorkDetail(
    val item: HomeWorkItem,
    val clock: WorkClock,
    val body: String,
    val hasMoreText: Boolean,
    val wakeAt: Instant?,
) {
    companion object {
        fun decode(id: String, page: JSONObject): HomeWorkDetail {
            val record = page.getJSONObject("record")
            val item = HomeWorkItem.decode(record)
            if (item.id != id) throw IOException("unexpected work record")
            return HomeWorkDetail(
                item, WorkClock.decode(page), record.getString("content").substringAfter('\n', ""),
                record.string("next_text_cursor") != null, record.string("wake_at")?.let(Instant::parse),
            )
        }
    }
}

internal enum class WorkOperation(val wire: String, val label: String) {
    Complete("complete", "completion"),
    Reopen("reopen", "reopening"),
    SetCheck("set_check", "habit check"),
    Undo("undo", "undo"),
}

/** The stored request body is replayed byte for byte, including the addressed day. */
internal class WorkCommand(val itemId: String, val body: String) {
    private val payload = JSONObject(body)
    val id = payload.getString("command_id")
    val operation = WorkOperation.entries.single { it.wire == payload.getString("operation") }
    val date = payload.string("date")?.let(LocalDate::parse)

    companion object {
        fun create(
            itemId: String, operation: WorkOperation, date: LocalDate? = null, checked: Boolean? = null,
            originalId: String? = null,
        ): WorkCommand {
            val body = JSONObject().put("command_id", UUID.randomUUID().toString()).put("operation", operation.wire)
            date?.let { body.put("date", it.toString()) }
            checked?.let { body.put("checked", it) }
            originalId?.let { body.put("original_command_id", it) }
            return WorkCommand(itemId, body.toString())
        }
    }
}

internal class WorkCommandRefused(val status: Int, val detail: String?) : IOException(detail ?: "http $status")
