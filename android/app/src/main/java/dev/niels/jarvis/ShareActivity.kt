package dev.niels.jarvis

import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.safeDrawing
import androidx.compose.foundation.layout.windowInsetsPadding
import androidx.compose.foundation.text.BasicText
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewModelScope
import java.io.IOException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.launch

class ShareActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val capture = ViewModelProvider(this)[ShareCapture::class.java]
        val reopened = savedInstanceState != null ||
            (isTaskRoot && intent.flags and Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY != 0)
        if (!reopened) capture.receive(Drafts.get(this), intent)
        setContent {
            val state by capture.state.collectAsState()
            Paper {
                Column(Modifier.windowInsetsPadding(WindowInsets.safeDrawing).padding(20.dp)) {
                    when (val result = state) {
                        CaptureState.Interrupted -> {
                            BasicText("this share was interrupted", style = type.murmur)
                            WordButton("open chat without adding", capture::openWithoutAdding)
                            WordButton("add to draft", { capture.receive(Drafts.get(this@ShareActivity), intent) })
                        }
                        CaptureState.Copying -> BasicText("copying the shared original", style = type.murmur)
                        is CaptureState.Unavailable -> BasicText(result.message, style = type.murmur)
                        CaptureState.OpenChat -> LaunchedEffect(Unit) {
                            startActivity(Intent(this@ShareActivity, MainActivity::class.java)
                                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_CLEAR_TOP or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                                .putExtra("chat", true))
                            finish()
                        }
                    }
                }
            }
        }
    }
}

internal sealed interface CaptureState {
    data object Interrupted : CaptureState
    data object Copying : CaptureState
    data object OpenChat : CaptureState
    data class Unavailable(val message: String) : CaptureState
}

internal class ShareCapture : ViewModel() {
    private val result = MutableStateFlow<CaptureState>(CaptureState.Interrupted)
    val state: StateFlow<CaptureState> get() = result

    fun openWithoutAdding() {
        if (result.value == CaptureState.Interrupted) result.value = CaptureState.OpenChat
    }

    fun receive(drafts: Drafts, intent: Intent) {
        if (result.value != CaptureState.Interrupted) return
        result.value = CaptureState.Copying
        viewModelScope.launch {
            result.value = try {
                drafts.receive(intent)
                CaptureState.OpenChat
            } catch (e: DraftProblem) {
                CaptureState.Unavailable(checkNotNull(e.message))
            } catch (_: IOException) {
                CaptureState.Unavailable("could not save this share")
            } catch (_: SecurityException) {
                CaptureState.Unavailable("could not read this share")
            }
        }
    }
}
