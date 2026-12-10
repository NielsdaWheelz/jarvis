package dev.niels.jarvis

import android.net.Uri
import java.io.IOException
import java.time.Instant
import java.time.LocalDate
import java.time.ZoneId
import java.util.UUID
import org.json.JSONObject

internal enum class WorkSection(val wire: String) { Agenda("agenda"), Habits("habits"), Waiting("waiting") }

internal enum class WorkState(val wire: String) {
    DoingNow("doing_now"), Blocked("blocked"), NextUp("next_up"), Backlog("backlog"),
    Done("done"), Cancelled("cancelled"),
}

internal sealed interface WorkSign {
    data class Todo(val state: WorkState) : WorkSign
    data class Habit(val day: LocalDate?, val checked: Boolean?) : WorkSign
}

internal data class HomeWorkItem(
    val id: String,
    val title: String,
    val sign: WorkSign,
    val dueDate: LocalDate?,
    val section: WorkSection?,
    val nexus: Uri,
) {
    companion object {
        fun decode(row: JSONObject): HomeWorkItem {
            val id = row.getString("id")
            if (!canonicalUuid(id)) throw IOException("invalid work id")
            val sign = when (row.getString("kind")) {
                "todo" -> {
                    val wire = row.string("state")
                    WorkSign.Todo(WorkState.entries.firstOrNull { it.wire == wire }
                        ?: throw IOException("invalid todo state"))
                }
                "habit" -> WorkSign.Habit(row.string("date")?.let(LocalDate::parse), row.opt("checked") as? Boolean)
                else -> throw IOException("invalid work kind")
            }
            val section = row.string("section")?.let { wire ->
                WorkSection.entries.firstOrNull { it.wire == wire } ?: throw IOException("invalid work section")
            }
            val nexus = webUri(row.getString("nexus_href"))
            if (nexus.encodedPath != "/notes/$id" || nexus.encodedQuery != null || nexus.encodedFragment != null) {
                throw IOException("invalid nexus note address")
            }
            return HomeWorkItem(
                id, row.getString("title"), sign, row.string("due_date")?.let(LocalDate::parse), section, nexus,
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

internal data class WorkWaiting(val backlog: Int, val blocked: Int)

internal data class HomeWorkIndex(val items: List<HomeWorkItem>, val clock: WorkClock, val waiting: WorkWaiting) {
    companion object {
        fun decode(page: JSONObject): HomeWorkIndex {
            val items = page.getJSONArray("items").objects().map(HomeWorkItem::decode)
            if (page.get("offset") != 0 || page.get("total") != items.size ||
                items.map { it.id }.toSet().size != items.size || items.any { it.section == null }
            ) throw IOException("incomplete todo list")
            val waiting = page.getJSONObject("waiting")
            return HomeWorkIndex(items, WorkClock.decode(page), WorkWaiting(waiting.getInt("backlog"), waiting.getInt("blocked")))
        }
    }
}

internal data class HomeWorkDetail(
    val item: HomeWorkItem,
    val clock: WorkClock,
    val body: String,
    val firstTextCursor: String?,
    val firstLinksCursor: String?,
    val links: List<Pair<String, String>>,
    val completedOn: LocalDate?,
    val wakeAt: Instant?,
) {
    companion object {
        fun decode(id: String, page: JSONObject): HomeWorkDetail {
            val record = page.getJSONObject("record")
            val item = HomeWorkItem.decode(record)
            if (item.id != id) throw IOException("unexpected work record")
            return HomeWorkDetail(
                item, WorkClock.decode(page), record.getString("content"),
                record.string("next_text_cursor"), record.string("next_links_cursor"),
                record.getJSONArray("links").objects().map { it.getString("label") to it.getString("href") },
                record.string("completed_on")?.let(LocalDate::parse), record.string("wake_at")?.let(Instant::parse),
            )
        }
    }
}

/** Retry the original habit day and value even if the account day has advanced. */
internal class HabitCheck(val itemId: String, val body: String) {
    private val payload = JSONObject(body)
    val id = payload.getString("command_id")
    val date: LocalDate = LocalDate.parse(payload.getString("date"))

    companion object {
        fun create(itemId: String, day: LocalDate, checked: Boolean): HabitCheck {
            val body = JSONObject().put("command_id", UUID.randomUUID().toString()).put("operation", "set_check")
                .put("date", day.toString()).put("checked", checked)
            return HabitCheck(itemId, body.toString())
        }
    }
}
