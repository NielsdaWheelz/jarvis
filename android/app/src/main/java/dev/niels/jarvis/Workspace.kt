package dev.niels.jarvis

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import java.io.IOException
import org.json.JSONException
import org.json.JSONObject

@Composable
internal fun WorkspaceBlockEntry(block: JSONObject) {
    val operation = block.getString("operation").replace('_', ' ')
    Text("${block.getString("product")} · $operation", style = ChatApparatus)
    Text(block.optString("history", "dated google operation"), style = ChatMurmur)
}

/** A saved notification only reads its dated result. */
internal class WorkspaceTapActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val uri = intent.data
        val parts = uri?.pathSegments.orEmpty()
        if (uri?.scheme != "jarvis-check" || uri.authority != "tap" || parts.size != 2 ||
            !parts.all(::canonicalUuid)) {
            finish()
            return
        }
        val (occurrence, todo) = parts
        val api = HomeApi(this)
        val access = Access.get(this)
        fun open(route: Route) {
            startActivity(Intent(Intent.ACTION_VIEW, Routes.url(route), this, MainActivity::class.java)
                .addFlags(Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP))
            finish()
        }
        setContent {
            val auth by access.revision.collectAsState()
            var status by remember(auth) { mutableStateOf("opening dated result…") }
            var signedOut by remember(auth) { mutableStateOf(false) }
            LaunchedEffect(auth) {
                try {
                    val result = api.read("/api/todos/$todo/occurrences/$occurrence")
                    val id = result?.optString("message_id")
                    if (id != null && canonicalUuid(id)) open(Route.Message(id))
                    else status = "this dated result is unavailable"
                } catch (_: SignInRequired) {
                    signedOut = true
                    status = "sign in to open the dated result"
                } catch (_: IOException) {
                    status = "couldn’t open the dated result"
                } catch (_: JSONException) {
                    status = "couldn’t open the dated result"
                }
            }
            JarvisPaper {
                Pane {
                    Text(status)
                    if (signedOut) TextButton(onClick = { access.signIn(this@WorkspaceTapActivity) }) { Text("sign in") }
                    TextButton(onClick = { open(Route.Todo(todo)) }) { Text("open todo and earlier results") }
                }
            }
        }
    }
}
