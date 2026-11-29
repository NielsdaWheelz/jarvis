package dev.niels.jarvis

import android.animation.ValueAnimator
import androidx.compose.animation.Crossfade
import androidx.compose.animation.ExperimentalAnimationApi
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.CubicBezierEasing
import androidx.compose.animation.core.SeekableTransitionState
import androidx.compose.animation.core.Transition
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.rememberTransition
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.layout.wrapContentHeight
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.MotionDurationScale
import androidx.compose.ui.draw.alpha
import androidx.compose.ui.focus.onFocusChanged
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.semantics.LiveRegionMode
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.liveRegion
import androidx.compose.ui.semantics.selected
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.stateDescription
import androidx.compose.ui.text.font.FontStyle
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import java.time.Instant
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

internal fun lastHeardWords(at: Instant?): String = at?.let { "last heard ${shortTime(it)}" } ?: "not connected"

// Presence supplies its own reduced-motion durations, including at system scale zero.
private object PresenceMotionTime : MotionDurationScale {
    override val scaleFactor = 1f
}

@Composable
internal fun <T> rememberPresenceTransition(target: T, label: String): Transition<T> {
    val driver = remember { SeekableTransitionState(target) }
    val transition = rememberTransition(driver, label = label)
    LaunchedEffect(target) {
        withContext(PresenceMotionTime) { driver.animateTo(target) }
    }
    return transition
}

@Composable
internal fun PresenceWordmark(
    presence: Presence, selected: Boolean, openHome: () -> Unit, activate: () -> Unit,
    reveal: (Boolean) -> Unit,
) {
    val mark = presence.mark
    val wordmarkOpacity by rememberPresenceTransition(presence.stale, "wordmark")
        .animateFloat(transitionSpec = { tween(if (ValueAnimator.areAnimatorsEnabled()) 600 else 120) }, label = "ink") {
            if (it) .65f else 1f
        }
    Row(verticalAlignment = Alignment.CenterVertically) {
        Box(
            modifier = Modifier.heightIn(min = 48.dp).widthIn(min = 48.dp).clickable(role = Role.Button, onClick = openHome)
                .padding(start = 12.dp, end = 3.dp).semantics {
                    this.selected = selected
                    if (presence.description.isNotEmpty()) stateDescription = presence.description
                },
            contentAlignment = Alignment.Center,
        ) {
            Text("jarvis", modifier = Modifier.alpha(wordmarkOpacity),
                style = MaterialTheme.typography.titleLarge.copy(fontFamily = ChatDisplay))
        }
        val control = if (mark == PresenceMark.NONE) Modifier else Modifier.onFocusChanged { reveal(it.isFocused) }
            .clickable(role = Role.Button, onClick = activate)
            .semantics { contentDescription = presence.description }
        Box(Modifier.size(48.dp).then(control), contentAlignment = Alignment.CenterStart) {
            if (presence.hasReading) {
                Box(Modifier.offset(x = (-8).dp, y = 3.dp)) { PresencePoint(mark, presence.beat) }
            }
        }
    }
}

@Composable
internal fun PresenceDivider(presence: Presence, revealed: Boolean) {
    val legend = presence.legend.takeUnless { presence.mark == PresenceMark.OWNER && !revealed }.orEmpty()
    Box(Modifier.fillMaxWidth().height(1.dp)) {
        HorizontalDivider()
        if (legend.isNotEmpty()) {
            Text(legend, modifier = Modifier.padding(start = 12.dp, end = 12.dp)
                .wrapContentHeight(Alignment.CenterVertically, unbounded = true)
                .background(MaterialTheme.colorScheme.background).padding(horizontal = 4.dp),
                maxLines = 1, overflow = TextOverflow.Ellipsis, color = MaterialTheme.colorScheme.onSurfaceVariant,
                style = MaterialTheme.typography.labelLarge.copy(fontFamily = ChatDisplay, fontStyle = FontStyle.Italic))
        }
        // Stable live region; the graphics and their changing descriptions stay quiet.
        Text(presence.announcement, modifier = Modifier.size(1.dp).semantics { liveRegion = LiveRegionMode.Polite },
            color = Color.Transparent)
    }
    Spacer(Modifier.height(8.dp))
}

@OptIn(ExperimentalAnimationApi::class)
@Composable
internal fun PresencePoint(mark: PresenceMark, beat: Long) {
    val reduced = !ValueAnimator.areAnimatorsEnabled()
    val colors = MaterialTheme.colorScheme
    rememberPresenceTransition(mark, "presence shape").Crossfade(animationSpec = tween(if (reduced) 120 else 240)) { shape ->
        if (shape == PresenceMark.OWED) {
            Text("¶", color = rubric(), style = MaterialTheme.typography.titleLarge.copy(fontFamily = ChatDisplay))
        } else {
            val scale = remember { Animatable(1f) }
            val echo = remember { Animatable(0f) }
            val opacity = remember { Animatable(1f) }
            val owner = shape == PresenceMark.OWNER
            val quiet = shape == PresenceMark.QUIET
            LaunchedEffect(shape, beat, reduced) {
                if (shape != mark || !(owner || quiet)) return@LaunchedEffect
                withContext(PresenceMotionTime) {
                    scale.snapTo(if (quiet) .86f else 1f)
                    echo.snapTo(0f)
                    opacity.snapTo(1f)
                    if (reduced) {
                        if (owner) {
                            opacity.animateTo(.45f, tween(450))
                            opacity.animateTo(1f, tween(450))
                        }
                    } else coroutineScope {
                        launch {
                            scale.animateTo(if (owner) 1.34f else 1.06f,
                                tween(if (owner) 132 else 224, easing = CubicBezierEasing(.2f, 0f, 0f, 1f)))
                            scale.animateTo(if (owner) 1f else .86f,
                                tween(if (owner) 1068 else 1376, easing = CubicBezierEasing(.3f, 0f, .1f, 1f)))
                        }
                        launch {
                            echo.animateTo(1f, tween(if (owner) 1800 else 2000,
                                easing = CubicBezierEasing(.15f, .6f, .25f, 1f)))
                        }
                    }
                }
            }
            Canvas(Modifier.size(24.dp)) {
                val radius = 3.dp.toPx()
                when (shape) {
                    PresenceMark.OWNER, PresenceMark.QUIET -> {
                        val color = if (owner) colors.primary else colors.onSurfaceVariant
                        val t = echo.value
                        if (!reduced && t > 0f && t < 1f) {
                            drawCircle(color, radius * (1f + t * if (owner) 3.4f else 2f),
                                alpha = (1f - t) * if (owner) .85f else .5f)
                        }
                        drawCircle(color, radius * scale.value, alpha = opacity.value)
                    }
                    PresenceMark.RECEIVED, PresenceMark.REST -> drawCircle(
                        if (shape == PresenceMark.RECEIVED) colors.primary else colors.onSurfaceVariant,
                        radius, style = Stroke(1.dp.toPx()),
                    )
                    else -> Unit
                }
            }
        }
    }
}
