# pause and resume in jarvis status

## product decision

put `pause jarvis` under status on web and android. while jarvis is paused, show `paused · resume` in the header. leave the composer gutter empty. the owner can suspend jarvis while it is idle, keep receiving messages and return later. withdrawing one request is a different operation.

the hold belongs to the owner conversation and survives restart. pause interrupts the main attempt, holds pending and waiting work, and cancels actions that have yet to enter execution. an external write already underway can finish. a launched remote job can keep running. resume makes held requests eligible again, in ordinary queue order. a correction sent while paused can follow the request it concerns. [control transaction](../../src/jarvis/messages.py) · [worker](../../src/jarvis/service.py)

## the two headers

| | ordinary use | confirmed pause |
| --- | --- | --- |
| web | add a small `status ⌄` disclosure. keep the wordmark’s home link and the ¶ shortcut to owed replies. use the same disclosure in narrow chat | show `paused · resume` beside status. one press on `resume` releases the hold |
| android | make the existing `j`, mark, legend and chevron one status target. retain the leaf tabs and the composer’s writing axis, including with the keyboard open | use the same paused wording and direct resume action. allow the header to wrap at large type |

opening status shows the current reading and the named action. the chevron signals disclosure even when jarvis is idle. use “jarvis status” and the expanded state for accessibility. preserve the android 48 dp target. back, escape and outside tap dismiss without submitting. while an existing modal covers the page, dismiss it first. preserve drafts, attachments, references, send receipts and scroll position. restore focus to the invoking control on dismissal.

while presence reports draining, use `pausing · resume`. the owner can lift the hold immediately. show “held requests can run again” in the paused disclosure. give resume the same accessible description. expose one actionable resume at a time. use the existing typography, focus styling and reduced-motion behavior.

## command rules

| situation | client behavior |
| --- | --- |
| fresh, running or idle | offer pause inside status |
| stale or awaiting the first reading, with access | show last-heard time or “status unavailable”. offer explicit pause. a new resume requires fresh confirmation of a hold |
| signed out or update required | use the existing access screen and disable submissions |
| submitting | save the id and literal command before sending. disable repeated presses |
| receipt unknown | show visible feedback and an explicit retry using the same id and body, including after tab reload or activity recreation. polling, opening the disclosure and reconnecting send zero commands |
| receipt received | clear the pending intent and refresh presence. display the confirmed state. each press submits the action the owner selected, even if a poll changes the display before dispatch |

**the last distinct command the server accepts wins.** a delayed phone resume can release a newer web pause. the owner chose that consequence. use the existing conversation lock, control sequence and exact-id replay. a replay returns its original receipt and leaves later commands in force. send `{"control":"pause"}` or `{"control":"resume"}` to `PUT /api/messages/{submission_id}`. the wire and schema already express this contract. [ingress](../../src/jarvis/home_uploads.py) · [receipts](../../src/jarvis/home_http.py)

## delivery plan

1. **web.** adapt the existing presence binding, its per-tab pending record and its narrow-header placement. use one action handler for the disclosure and direct resume. replace the standalone button, listener and obsolete selectors. retain the owed mark’s click handler. [shell](../../src/jarvis/static/home/index.html) · [presence](../../src/jarvis/static/home/presence.js) · [styles](../../src/jarvis/static/home/home.css)
2. **android.** move saved intent, submission and feedback from the foot into the shell that owns the header. closing the disclosure must leave the operation alive. reuse the presence reader, typed owner command, transport and word button. remove conditional gutter padding, footer feedback and the orphaned pause/play glyphs. retain the shared retry glyph and the draft’s independent “stop waiting” action. [shell](../../android/app/src/main/java/dev/niels/jarvis/Shell.kt) · [foot](../../android/app/src/main/java/dev/niels/jarvis/Foot.kt) · [sorts](../../android/app/src/main/java/dev/niels/jarvis/Sorts.kt)
3. **align failure handling.** both clients accept 200/201 with a valid receipt. 409/422 settle as refused. a pre-ingress 400/413 is definite on the first send and leaves an earlier ambiguous submission unresolved on retry. retain intent on timeout, malformed success or server failure. use the existing receipt readers and access handling. retire the old presence-404 compatibility branches in the two readers. a missing required endpoint is a failed status read. [web receipt reader](../../src/jarvis/static/home/home.js) · [android transport](../../android/app/src/main/java/dev/niels/jarvis/HomeApi.kt) · [android presence](../../android/app/src/main/java/dev/niels/jarvis/Presence.kt)
4. **check repeated resume.** the current control transaction fences an active attempt on every new control. two devices can press resume on the same hold and the second can interrupt work the first has just released. reproduce with two distinct submissions. under the existing lock, acknowledge and order a resume received while already running without fencing that attempt. retain the existing pause, genuine release and exact-id replay behavior. this needs one server-side check. [transaction](../../src/jarvis/messages.py)

## evidence and hard cut

- exercise desktop web, narrow web chat and the android leaves. prove two presses pause and one resumes. check keyboard focus, screen-reader actions, large type, an open draft and both web shortcuts. opening or dismissing status produces zero writes.
- through the real home api on a disposable owner, drop only the status read, then only the command reply. verify an explicit stale pause, a waiting new resume and exact-id retry across reload or recreation. reproduce both cross-device orders, including an old successful retry after a newer command. count committed commands and verify the active turn survives a redundant resume.
- use macbook for the integration fixture and android build. for a detached rehearsal use dev-server’s `scripts/rehearse-worktree`. inner checks remove fixtures. preserve named evidence outside scratch, reopen and hash it, and report checks and cleanup separately.
- ship one web shell and one signed android build through the existing release paths. settle any ambiguous old-client submission by its original id before retiring that client. reload the owner’s open tabs and upgrade the handset. verify both installed headers and the missing footer action, including accessibility. historical command records remain readable. the existing wire suffices, so retirement of already-loaded ui is operational and requires that reload and upgrade. record the installed result in the design record and close this issue.

## trade-offs

pause costs one extra press and moves beyond thumb reach on some phones. web spends one short label to retain both navigation shortcuts. resume stays conspicuous and can release queued work in one press, even while an earlier effect settles. a failed status read can delay a fresh resume. server ordering makes a delayed command effective across devices. the client keeps one small pending record within its existing recovery lifetime. this cut buys a clear system control and leaves per-request cancellation for a separately justified use case.
