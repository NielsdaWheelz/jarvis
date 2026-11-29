# the rig's idle waits can starve

in the page-and-foot rig (`android/app/src/androidTest`), a screen with a
compose text field redraws at every frame, whether or not the field is
focused; a screen without one is still. the writes that ask for each next
frame are foundation's text state, set from positioned callbacks and from
measure (`TextContextMenuGestureNode.setLocalCoordinates`, the default text
context menu providers, `TextFieldLayoutStateCache.setMeasureInputs`). their
stacks run through `AndroidComposeView.measureAndLayoutForTest`, called by
the rule's environment (`createEmptyComposeRule`, ui-test 1.11.3), whose
clock `Rig` advances at every vsync. whether the same page is still outside
the rule is not known.

on a loaded host the main thread then spends nearly every frame in
`HardwareRenderer.nSyncAndDrawFrame`, and its looper always has a vsync
message due. every wait for an idle looper starves: espresso's (the rule's
reads and presses, `Espresso.*`) gives up after 60 s with
`AppNotIdleException: MAIN_LOOPER_HAS_IDLED`, and
`Instrumentation.waitForIdleSync` (`ActivityScenario.onActivity`,
`recreate`, `moveToState`, `close`) has no limit at all.

impact: any rig test on a page with the foot's field can fail in the rig,
not at its claim, or hang without a verdict. the foot's field is on every
leaf. `Rig`'s teardown closes the activity through `ActivityScenario`, so a
test can hang after its body has finished. `FootTest` reads and presses on
the main thread and through the input system instead; the other classes do
not.

evidence (2026-11-29, instance 3, today's chat, `held-send-and-discard`;
probes never committed): on the launcher page 0 draws a second; on chat with
nothing focused, 60 draws and about 750 coordinate writes a second, the same
with the field focused and through a held send. 4 of 5 runs of a held send
hung a look through the rule (at +6 s, +15 s, +26 s, and once at a time not
recorded) while other emulators loaded the host. 1163 reads of the tree
through `Instrumentation.runOnMainSync` over the same 60 s took 8 ms at most.

resolved when a page with the field draws nothing in a second in which
nothing happens, in the rig, or when no rig code waits for an idle looper.
deleting the rig after the cut also resolves it.
