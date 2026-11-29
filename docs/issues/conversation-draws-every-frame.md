# the conversation draws at every frame

on the emulator at fb58cee, the visible conversation composes, measures and
draws at every frame, about 60 a second, with no touch, arrival or animation.

cause: `Conversation` reads `list.layoutInfo.visibleItemsInfo` in composition
(Conversation.kt:275 at fb58cee) and the lambda that makes the list's rows
captures what was read. each measure writes `layoutInfo`; that invalidates the
composable; the recomposition hands the lazy list an item provider it has not
seen; the list measures again. the frame is asked for twice over: by the
recomposer, for the invalidated composable, and by
`AndroidComposeView.scheduleMeasureAndLayout` when the recomposition's changes
reach the list's measure.

impact: the phone never rests while the conversation is open (battery, heat),
and every per-frame cost in the stream is paid 60 times a second. a test that
waits for the app's main looper to idle starves on it, which is why the
page-and-foot rig stopped waiting for idle (android/app/src/androidTest/content/rig/README.md).

evidence (2026-11-29, rig instance 0, the app with no test rule at all; probes
never committed): draws a second, counted by an `OnDrawListener` and by
`dumpsys gfxinfo`, both: home 0; the conversation 60 with one new reply, 60
with rows and none new, 60 with no rows. compositions that changed something:
301 in 5 s. a `CompositionObserver` named the state that invalidated a
composable at every frame: the one holding the `LazyListMeasureResult`.
entered at every frame: `LazyColumn`, `ChatViewport.Observe`, every
`MessageEntry` and `ChatCard`. in a window of the rig's own: a lazy list alone
0; its `layoutInfo` read in composition, rows untouched, 0; read and the rows'
lambda capturing what was read, 60; a compose text field alone, either kind,
0. the text field's per-frame state writes seen on the conversation
(`TextContextMenuGestureNode.setLocalCoordinates` and the context menu
providers) are positioned callbacks of the relayout, riders, not a cause.

page-and-foot §4 forbids reading `LazyListState.layoutInfo` in composition.
`ReadingTest.aQuietConversationRestsForASecond` measures the application's
window after two rows load and an unchanged presence read answers. the old
conversation drew 299 times in five seconds. resolved when that five-second
window contains a full second without a draw and the reply stays visible.
