# the conversation page

how the conversation page places itself and marks what is new, on web and on
android. the owner approved the law on 1 december 2026 as "leaf and rule"
([specimen](https://claude.ai/artifact/8yp19KoA48qAHkt7XiyVye)). it is not yet
installed.

§1 to §5 are the contract. they stay, and are kept true. §6 to §11 are the
work plan. they are deleted at install. line numbers are at `df976ce7`.

this page owns placement and marks on both clients. the records that used to
(0125, new, shown and owed; 0127, the daybook) left the tree on 29 november
2026. what this page keeps from them it restates in §2.1. what it changes is
listed in §6. [page-and-foot.md](page-and-foot.md) remains the record of the
android cut and yields to this page where the two differ.

## 1. terms

| term | meaning |
|---|---|
| line | a row the owner wrote |
| note | a work note from jarvis (`source = native_progress`). never marked |
| piece | any other row from jarvis. only pieces are new or shown |
| the writing | the rows in order, then the presence tail while it shows. its end is the bottom of its last element |
| prompt of a piece | the line directly above it with only notes between. a piece may have none |
| marker of a piece | the rule if it stands over the piece; else the day-head if the piece opens a day; else the piece |
| port | the part of the page's scroller the owner can see, of height `P`. on web it is the scroller cut by the visual viewport. its edges are the top and the fold |
| pad | the scroller's own bottom padding |
| at the end | the end of the writing is above the fold, or no more than 48 below it |
| air | 12 below the top |
| inset | four and a half lines of body text below the top (108 at 24 leading) |
| new, shown | the service's fact about a piece (§2.1) |
| attending | web: document visible, window focused, a trusted input in the last 120 s. android: activity resumed and window focused |
| visit | a stretch of attending. it ends after five minutes without attending. dwell accrues within one visit. a visit no longer places the page or strikes the rule |
| watched | said of an arriving piece: the page is on screen, the owner is attending and has been since the previous read of the conversation, and the page follows |
| marked | said of a piece: new, and either it arrived unwatched or it has been new on this client for 1.5 s |
| leaf | the page as a send leaves it: the line at the top, blank paper beneath |
| reserve | scroll range after the writing that lets a leaf's line rest at the top. it is not writing |
| rule | the one hard line above the first piece of an unwatched batch |
| bar | the margin stroke beside a marked piece |
| foot | the composer, as everywhere in this repo. never an edge of the port |

lengths are css px on web and dp on android unless §3 gives two values. a
row's position is measured to its own box; margins and air are not part of
it.

## 2. the law

### 2.1 what stands

these come from the deleted records and are not changed here.

1. no client composes a row. sent words wait greyed in the foot until the
   service's receipt. the row is the service's.
2. new and shown are per piece and belong to the service. no client keeps a
   read-up-to-here position and nothing in this page creates one. the words
   are new and shown, never read.
3. a client reports a piece shown when its first and its last rendered line
   have each had a second on screen, cumulative, while attending, within one
   visit; when the owner acts on a control inside it; when it is wholly on
   screen as the owner sends; or when the owner clears. the exact cases are
   the code's: `chat-attention.js` and `ChatShown.kt`. a new visit resets the
   dwell and re-reads the loaded pages, as before.
4. rubric means a reply is owed and nothing else. new-ness is ink.
5. the owner's own scroll is never animated, undone or resisted.
6. every animation is caused by a confirmed fact.
7. state is shape and words, never colour alone. arrivals make at most one
   polite announcement in ten seconds. arrival and drying never move focus.

### 2.2 state

each client holds this in memory. none of it is sent to the service.

| name | meaning |
|---|---|
| `crossing` | the submission a press armed. void once the owner scrolls or taps a destination, the receipt lands, or the draft is discarded |
| `leaf` | the line of the standing leaf and the `shift` it was given, or none |
| `follows` | the end of the writing was in view when the page last came to rest |
| `rule` | the piece the rule stands over, or none |
| `lapsed` | attention has been lost since the last read of the conversation. it is set where attention is lost, not where it is sampled |
| `unwatched` (per piece) | the piece arrived unwatched |
| `since` (per piece) | when this client first saw the piece new |

### 2.3 invariants

**I1. one writer.** on each client one module assigns the scroll position.
everything else may read it.

**I2. four causes.** the page moves itself only:

- (a) to turn a leaf, at a receipt whose crossing is still armed;
- (b) to advance, when `follows` and a change has pushed the end of the
  writing down against the fold: the writing grew, or the port shrank;
- (c) at an opening;
- (d) to a destination the owner taps.

attention moves nothing. a shown receipt moves nothing. no clock moves
anything. a change that does not push the end down moves nothing, so the page
never pulls back a scroll the owner made near the end.

**I3. the advance.** with `S` the scroll position and `p` the first new
piece whose bottom is below the top:

```
S′ = max(S, min(endRest, rest(p)))        with no such p:  S′ = max(S, endRest)
```

so an advance never goes up, never passes the end of the writing, and never
carries writing that has not been shown off the top. notes, the tail and
pieces all obey the one formula.

**I4. still.** any other change leaves the first row in view where it stood
before the change. on a leaf, the reserve is what makes that possible. the
page may write the scroll position to keep it true. that is not a move, and
it never returns the page to a place the owner has scrolled away from.

**I5. the owner's hand.** an owner scroll voids the crossing. from its first
motion until it rests, the page moves nothing and does not follow. at rest,
`follows` is what the geometry says. a tap that names a destination also
voids the crossing.

**I6. attention has one job and a half.** it decides receipts, and it decides
the word *watched*. it gates no move.

**I7. the reserve is exact.** with `T` the distance from `top(line)` of the
leaf's line (§2.5) to the end of the writing:

```
R = max(0, P − shift − T − pad)
```

`shift` is fixed when the leaf is turned. `R` is recomputed whenever the
writing or the port changes, before I4 is applied. so the leaf is the true
end of the scroll: the owner cannot scroll past it into blank paper, and a
short answer leaves the line where it stood. `R` may fall to zero and rise
again as the port changes (a keyboard up, then down); that does not end the
leaf. the leaf ends at the next leaf, or when a scroll, the owner's or an
advance, comes to rest with no part of its line in the port. a leaf that has
ended does not come back.

**I8. one rule.** at most one stands.

- it stands directly above its piece's marker position: never above a note,
  never above a line.
- struck at an opening, above the first new piece loaded.
- struck at an arrival, above the first arriving piece that is new, when that
  piece is not watched and no piece already under the standing rule is still
  new.
- it enters only where it displaces nothing in view: in the same change that
  writes its piece, or below the fold.
- it is not moved while it stands in the port and the owner is attending.
  it stays where it is and its tab reverses again; the new batch's own start
  is marked by its bars alone.
- it leaves only at an owner act: the receipt of a send, or a clear when
  nothing is new.
- its tab is reversed while a piece under it that arrived unwatched is still
  new, and dries otherwise, with the hold and fade in §4. drying removes the tab's
  ground and nothing else.
- it never moves or leaves on a timer or on a glance.

**I9. the bar.** a piece earns a bar exactly while it is marked. the bar
stands at once on what arrived unwatched, and after 1.5 s on what arrived
watched and has still not been shown. when the mark clears, the bar dries
as in §4. the bar takes no room. notes and lines never wear one.

**I10. counts.** the header count and the favicon are the service's total.
the web ledge counts the marked pieces off screen. all as before. the lozenge
is the glyph of a count and of nothing else.

**I11. nothing outlives the page.** a reload or a cold start is an opening.
the rule then stands only if something is still new, and no leaf stands.
android's recreation (a rotation, the night flip) is not an opening: it
keeps `follows`, the place and the leaf.

### 2.4 events

| event | what the page does |
|---|---|
| press | arms the crossing. reports wholly visible pieces shown, as before. the scroll position does not change |
| owner scroll | I5 |
| receipt, crossing armed | the rule goes. the line turns a leaf (§2.5), with the one animation (§4) |
| receipt, crossing void | the rule goes. the line is written at the end. I3 or I4 |
| receipt while the page is not on screen | the leaf is turned as a cut when the page is next shown, before anything else is placed |
| a line from another device | written at the end. I3 or I4. it turns no leaf here |
| rows arrive | the batch is judged, its pieces marked and the rule struck (I8) in the same change, before the page moves. then I3 or I4 |
| tail shows, hides or grows | I3 or I4 |
| a piece is shown | its bar fades. the tab may dry. nothing moves |
| clear, with anything new | the new pieces are declared shown, with the 5 s undo as before. the tab dries. the rule stays. the control is inert while the clear is pending |
| clear, with nothing new | the rule goes at the tap. I4 |
| opening | §2.5 |
| ledge or next-new tap | voids the crossing. `rest` of the nearest new piece below, else of the last above. android, with nothing new: the end |
| a link to a message | voids the crossing. the row goes where it went before this page: to its remembered offset on web, its top to the inset on android. web does not advance while a message route is open |
| earlier rows load | I4 |
| the port changes: a resize, the keyboard, the foot or a box above the page growing | the reserve is recomputed and the page keeps its place (I4). then I3. a position the browser or the list changed in the same breath is the port's doing, not the owner's |
| the narrow web panel closes and reopens | a receipt that landed while it was closed turns its leaf first. else, closed at the end: `rest` of the first new piece, or `endRest`. closed elsewhere: as it was |
| return after any absence | no placement of its own. the first read is an arrival, and `lapsed` makes it unwatched |
| cold start with a saved place (android) | an opening if the page was following and something is new. otherwise the saved place |

### 2.5 the positions

`y(x)` is the distance of `x` below the top of the port. `end` is that
distance for the end of the writing.

```
endRest      = S + end − P + pad
shift(line)  = air,  or  0.4·P − height(line)  when the line is taller than 0.4·P
top(line)    = its day-head when it opens a day and is not tall, else the line

leaf(line)   = S + y(top(line)) − shift(line)

rest(p):  q = prompt of p,  m = marker of p
          q exists and y(m) − y(top(q)) ≤ P/2   →  S + y(top(q)) − shift(q)
          otherwise                             →  S + y(m) − inset

opening:  nothing new                           →  endRest
          more new than is loaded               →  the top of what is loaded
          otherwise                             →  rest(first new piece)
```

a tall line shows its last lines, ending 40% of the way down the port. every
position is clamped to the scroll range, and only a leaf makes range: after a
reload, an exchange shorter than the port sits whole at the end, not at the
top. an opening is applied once more when the fonts settle, unless the owner
has scrolled, and no frame shows a placement that an opening then corrects.

android cannot measure a row above the port. when a piece's prompt is above
the port and its marker already stands in the upper half, an advance leaves
the page still. this errs toward stillness by at most `P/2 − inset`.

## 3. marks

| mark | web | android |
|---|---|---|
| rule | 3 px of `--ink`, full bleed from rail edge to rail edge. 2.5u of air above, as margin, and .75u below | 3 dp of `inks.ink`, full bleed. 30 dp of air above and 9 dp below, inside its own item |
| tab | `new` in small caps, 600, .12em, hanging from the rule at the left, reversed (ink ground, rail letters) out to the rail's edge. dry: no ground, muted letters. `since 13:05` follows in muted italic: the time of the row before the rule | the same, in the phone's small-caps style |
| clear | at the right of the rule's caption line. while a clear is pending the ledge carries `N cleared · undo` | one sort at the right in every state, so the row's height never changes. pending: `N cleared` and undo in the same box |
| bar | 3 px of `--ink`, the height of the piece, .9375rem left of the text edge. on a full-bleed slab (a failure, a control, a workspace block) it is inset to the same line, or the sheet's clip eats it | 3 dp of `inks.ink`, the height of the card, at −21 dp so it clears the owed ¶ |
| ledge | 3 px ink top edge. the count in small caps beside a lozenge, then a catchword: the first 90 characters of the piece a tap would go to, muted italic, one line | none. the header keeps the count |
| selected piece | a ground wash of `--accent`, bleeding to the rail edges. no line | `inks.wash` through `Modifier.stock`, when selected and not detached. no line |
| count glyph | the lozenge, in the header count, the ledge and the favicon | the lozenge, in the header |

the hollow lozenge is gone. so is every lozenge beside a row.

**speech.** a piece is prefixed with a hidden `new` exactly while it is
marked. drying adds no spoken mark. the rule is a named separator on web and a heading on android;
its name carries the count of new pieces under it (`3 new since 13:05`) and
says `none new since 13:05` when there are none. the polite arrival
announcement stays. when the rule's own control removes it, focus goes to
the piece that stood under it, without scrolling.

measured on the specimen by a luminance-only model of a glance (blur 2.6 px,
peak contrast in L\*): a line of body text 34; the old boundary 17 dry and 23
wet; the rule 83. the model is not the owner's eye.

## 4. motion

- **the crossing.** at a leaf the page travels from where it stood to the
  leaf. `min(420, 140 + |dy|/2)` ms, `cubic-bezier(.2, 0, 0, 1)`, `|dy|`
  capped at one port. web translates `#chat-page`; android scrolls the list.
  it is the only movement the page animates. android's old 28 dp row
  translate is gone: the scroll is the crossing.
- **drying.** once a mark clears, its ink holds for one second, then the
  bar fades and the tab's ground clears over 700 ms,
  `cubic-bezier(.22, .61, .36, 1)`. receipts, counts and speech change on
  their usual timing. a bar appears at once.
- arrivals, openings and taps are cuts.
- a leaf turned while the page is hidden or not composed is a cut.
- under reduced motion, or animator scale zero, the crossing and the fades
  are cuts too. drying still holds its ink for one second.
- any owner input ends the crossing where it stands.
- shown is not sampled while the crossing runs.

## 5. owners

### 5.1 web

`chat-page.js` is the only writer of `#chat`'s scroll position (I1).
`chat-attention.js` owns receipts, counts, the rule, the bars and the ledge,
and never writes scroll. `home.js` owns the data and wires the two.
`presence.js` owns the tail and changes it only through the `keep` it is
handed. neither module imports the other.

```js
// chat-page.js
export function chatPage({ chat, sheet, list, tail, reduced, held, clamp, changing, changed })
//   chat: the scroller.  sheet: #chat-page; it carries the crossing and holds the reserve.
//   list: #messages.     tail: #presence-tail.
//   held(): a message route is open, or a return is pending.
//   clamp(): attention.head().   changing(), changed(): attention.beforeLayoutChange, attention.update.

port()                        // { top, bottom } of #chat inside the visual viewport
keep(change, quiet = false)   // every change INSIDE the scroller runs here: rows, the tail, the rule, the older button
arm(submission)               // a press
disarm()                      // the draft is discarded
cross(submission, line)       // a receipt, called inside keep's change. records the leaf if that crossing is still armed. → boolean
open(target, { initial = false } = {})  // { piece, marker, capped } | { message, offset } | null for the end.
                                       // a message disarms. initial yields to a receipt already placed.
go(target)                    // an owner tap: rest({ piece, marker }). a cut. disarms
hold()                        // the narrow panel closes
release()                     // it reopens. a receipt that landed while it was closed turns its leaf, as a cut: → false.
                              // closed elsewhere than the end: restores the place: → false. closed at the end: → true
fonts(state)                  // "fallback" | "settled". re-applies a pending opening
moving()                      // the crossing is running
show()                        // show a deferred receipt or opening at document return
hide()                        // stop the crossing at document departure
```

`keep`, in order:

1. if the port is not the size the page last saw, run the port steps
   (below) first.
2. if the scroll position is then not where the page last left it, that was
   the owner (I5).
3. read the first row in view and its offset, and `end − P`.
4. `changing()`, unless quiet.
5. `change(follows)`.
6. recompute the reserve. it depends on no scroll position, so it cannot
   loop.
7. a leaf recorded in step 5: go to `leaf(line)` and start the crossing.
   otherwise restore the row of step 3 (I4), and, if `follows`, not held, and
   `end − P` grew, advance (I3).
8. store the position the page is leaving, and `follows`, unless an owner
   scroll is in flight.
9. `changed()`, unless quiet, after the call has returned to its top level.

a `keep` inside a `keep` runs its change and nothing else. with no layout
(the narrow panel closed) only steps 4, 5 and 9 run, and neither the reserve,
the leaf nor `follows` is touched.

the port steps: recompute the reserve; if the browser changed the position,
restore the one the page last left; advance if `follows` and the end is below
the fold; store the port's size. the page runs them from one
`ResizeObserver` on `#chat`, from the visual viewport's `resize` and
`scroll`, and from step 1, because a `keep` or a scroll event can arrive
before the observer does (the foot shrinks at a receipt before the merge; a
permission box opens alone). so a change outside the scroller needs no
wrapper. the visual viewport counts only at scale 1: while the owner has
zoomed, the port is the scroller's own box.

an owner scroll is a scroll event whose position the page did not leave,
with the port unchanged. `follows` is false from the first one until
`scrollend`, or until 150 ms pass with no scroll event where `scrollend` is
missing.

```js
// chat-attention.js
export function chatAttention({ chat, list, ledge, sidebarOpen, icon, live, formatTime,
  port, keep, go, disarm, moving, newVisit, jump, earlier, request, recheck, failure })
//   gone from the options: stopAttending, place, preservePosition, advancing.
//   newVisit() now only re-reads the loaded pages. sampling uses port().

head()                 // { piece, marker } for the first fresh piece whose bottom is below the top, else null
first()                // { piece, marker } for the first fresh piece loaded, else null
arrived(ids, follows)  // messages() alone calls this, on every read, inside keep, after the rows are in the list.
                       // ids: the pieces this read added after the latest known row. follows: keep's argument, and not held.
                       // the batch is unwatched when lapsed ∨ ¬attending() ∨ ¬follows ∨ no layout.
                       // then: its fresh pieces are flagged unwatched and the rule is struck above the first of them (I8).
                       // last: lapsed = ¬attending(). lapsed is also set where sample() sees attending turn false.
opened()               // an opening: every fresh piece loaded is unwatched; strikes above first()
crossed()              // the owner's send has its receipt: the rule goes
placeRule()            // reconcile the rule with its piece after a merge changes day heads
//   unchanged: attending, fresh, update, flush, reading, totals, page, olderStale, beforeLayoutChange,
//   remember, announce, clearProjection, render, restoreFocus, sent; and the module's exports tracked, instant, precedingArticle.
//   gone: openBoundary.
```

the dom between them:

- `piece` and `marker` are elements. fresh means what it means today: new,
  and not being reported or cleared.
- rows are `#messages > article[data-role][data-source][data-message-id]`,
  with `.day-head` siblings, as today.
- the rule is `#chat-rule.new-rule`, a sibling in `#messages`, directly
  before its piece's day-head or its piece.
- a marked piece has the class `new` on its `article`, which is focusable by
  script (`tabindex="-1"`). the bar is the article's `::before`.
- `chat-page.js` creates `#chat-reserve` as the last child of `#chat-page`
  and sizes it inline. no stylesheet rule serves it.

### 5.2 android

`Placement.kt` is the only caller of the conversation list's scroll
functions (I1). its placements wait their turn behind one gate, set `moving`
while they run, and end by storing `following`. a placement the owner's
finger cancels ends quietly and leaves its bookkeeping true. `ChatHistory` in
`ChatShown.kt` owns receipts, the rule and the judgment *watched*.
`Entry.kt` draws the cards and the rule. `Conversation.kt` hosts the list and
the effects that call `Placement`.

```kotlin
// Placement.kt
internal class Writing(val keys: List<String>, val indexes: Map<String, Int>,
                       val byId: Map<String, ChatMessage>, val topPx: (String) -> Int,
                       val air: Int, val inset: Int, val tolerance: Int, val density: Float)
internal class Placement(val list: LazyListState, private val history: ChatHistory) {
    var following: Boolean; private set
    var moving: Boolean; private set           // no sampling and no owner-scroll reading while true
    fun measurePort(): Modifier               // measure the visible list and invalidate its tail on resize
    fun measureTail(): Modifier               // measure the presence tail and reserve as one lazy item
    suspend fun enter(w: Writing, leaf: String?, cold: Boolean)
                                               // the first placement of a composition. leaf: a line whose receipt landed while
                                               // the page was not composed; it is turned as a cut. cold: the process began without
                                               // this history; then §2.4's cold start. otherwise the saved place
    suspend fun cross(w: Writing, id: String, animate: Boolean)
    suspend fun update(w: Writing)             // preserve the previous visible row, then advance by I3 if needed
    fun retainPrepend(w: Writing)               // request the same row and offset in the prepend's measure pass
    suspend fun goTo(writing: () -> Writing, id: String?, messageLink: Boolean = false)
                                               // after owner rest: link → row at inset; new piece → rest; null → endRest
    suspend fun observe(owner: () -> Unit)     // owner motion voids the crossing and turns off following until rest
    fun interrupt()                            // stop the crossing at its current position
    companion object { fun saver(list: LazyListState, history: ChatHistory): Saver<Placement, Any> }
                                               // following, the place (row, offset), the leaf (row, shift)
}

// Shell.kt
class Talk { var armed: Int? }             // history.crossing at an accepted press. null once voided or spent

// ChatShown.kt
class ChatHistory {
    var boundary: String?; private set     // the piece the rule stands over.
                                           // set: an opening's first read, which also flags every new piece loaded unwatched;
                                           //      an unwatched batch, judged on rows known before it, above its first new piece,
                                           //      unless ruleInPort while attending.
                                           // null: accept(); clear() with nothing new; lost authority; its row gone
    fun watch(following: Boolean, ruleInPort: Boolean)
                                           // fed by Conversation while it is on screen. it latches nothing.
                                           // default (false, false). Conversation calls watch(false, false) when it leaves
    fun unwatched(id: String): Boolean     // the piece arrived unwatched and is still new
    // attend(false) sets lapsed. refresh judges the arriving batch with lapsed ∨ ¬watching, then clears lapsed if attending
}

// Entry.kt
@Composable internal fun ChatCard(row, history, viewport, selected = false, detached = false, navigate, deliveries, editions)
    // bar and drying per §4, wash when selected and attached, spoken `new` while marked
@Composable internal fun NewRule(since: Instant?, wet: Boolean, count: Int, pending: ChatHistory.Clear?,
                                 clear: () -> Unit, undo: () -> Unit)
```

the presence tail and reserve share the final lazy item. the list's outer
measure sends the new port height and invalidates that item before the list
measures it. the lazy item's parent otherwise caches its measurement across
height changes because its own vertical constraints are unbounded. the same
pass subtracts the measured tail height from the reserve. the frame probe
observed a clamp with both the parent-constraint and
`fillParentMaxHeight` variants.

the leaf's `shift` is fixed when it is turned. the reserve starts at its
upper bound, `P`, so the first frame cannot clamp, and becomes exact on the
first layout that has both the leaf's line and the trailing item. the
initial day-head offset is stored in the line's coordinate so an earlier
same-day page can relocate the day-head without relocating that line. the leaf ends as I7
says: the test runs when an owner scroll or an advance comes to rest, never
when the port changes and never while a placement is moving.

earlier rows load only when the owner's scroll has come to rest. a load
under a moving finger would cancel `hold`, leave `earlier` in view, and load
again (C:421).

`cross` runs in an effect keyed on `history.crossing` alone, and marks the
crossing spent before it scrolls. the drag-start hook stays (C:273–282), now
inside `observe`; its `owner` callback is where `Conversation` clears
`talk.armed`, `entered` and `goTo`. the walk to older unloaded pieces stays
in `Conversation` (C:201–207).

## 6. rulings (plan)

owner, 1 december 2026.

1. the hard line and the fresh leaf are approved as the specimen shows them.
2. a page the owner placed stays placed, also across an absence. the ledge or
   the header count takes him to the rule.
3. ink, not rubric.
4. the selected piece becomes a wash, because a margin stroke now means new.
5. the hollow lozenge goes.
6. the phone gains one animated scroll at the receipt, and its scroll effect
   may be restructured.
7. 0125 is amended in the boundary, the mark, sending, arrival and opening.
   its receipts, its vocabulary and its refusal of a read position stand.
8. ordinary turns emit zero or one work note.
9. this page is the one living contract. the plan is deleted at install.
10. web keeps the 120 s attending window.
11. placement has one owner per client.
12. proof is as the android cut: a temporary rig per client run by the
    builders, then the owner's pass on desktop and handset. rigs are deleted
    at install. no test is kept.
13. hard cutover. no legacy path, no flag, no fallback.
14. the work is split along boundaries that do not overlap.

where this plan departs from the specimen. the owner has not seen these.

- `follows` is a fact of rest, not a mode that sticks. the specimen's flag
  stayed true after the page placed a long piece, so a later note could throw
  the page past writing he had not read.
- the page advances only when a change pushes the end down. the specimen,
  written out as code, would have pulled back any scroll he made within 48 px
  of the end.
- the reserve is exact, and the leaf ends when he leaves it. the specimen's
  fixed spacer let him scroll past a short answer to a page showing two lines
  over blank paper.
- `rest` serves the opening and every advance. the specimen put his line at
  the top only at an opening.
- marks stand at once on what arrived unwatched. the specimen waited 1.5 s on
  everything, so a short piece read on return was never marked at all.
- a clear with anything new dries the rule and leaves it; a clear with
  nothing new removes it. the specimen removed it five seconds after the tap,
  under his eyes.
- a rule in view is not moved while he is attending.
- only the crossing animates. the specimen also glided on a watched arrival
  and on a ledge tap.
- the phone's 28 dp row translate is deleted.

## 7. what goes (plan)

web:

| what | where |
|---|---|
| `pinned`, `scrollTarget`, `heldPosition`, `pendingOpening`, `fontOpening`, `advance`, `placeVisit`, `visitOpening` | home.js:80–83 and every use |
| `stopAttending`, `place`, `preservePosition`, `advancing` in the attention options; `newVisit` setting `visitOpening` | home.js:94–106 |
| the scroll to the bottom at the press | home.js:665–666 |
| the receipt's follow test and its inline animation | home.js:577–597 |
| `chatOffset`, `insetPosition`, `scrollChat`, `chatAnchor`, `preserveChatPosition`, `preservePage`, `restoreChatAnchor`, `applyOpening`, the scroll listener, `finishAdvance` | home.js:563–566, 882–958. rewritten in `chat-page.js` |
| the `preservePage` wrappers around changes outside the scroller | home.js:190, 205, 429, 448, 456, 520, 543, 550, 559, 669, 1749, 1771. the port observer serves them |
| the attending veto, and the 48 px test taken after the fact | home.js:1226–1239 |
| `pinned = false` at a return and at a selection | home.js:1343, 1682 |
| the visit's hold on placement | chat-attention.js:382; home.js:95. `VISIT`, `absentSince` and the dwell reset stay |
| `viewport()`, which becomes `port()` in `chat-page.js` | chat-attention.js:48–55 |
| `boundary`, `openBoundary`, the `dry` class | chat-attention.js:41, 304–310, 561–572 |
| the `.new-mark` element, its `shown` class, and marks kept past shown | chat-attention.js:282–283, 299–300, 389, 553–556. the hidden `new` prefix (301, 557–559) and the owed label (284) stay |
| the sweep of a retired storage key | chat-attention.js:32–34 |
| `.new-mark` rules | home.css:265–271, 282–298. the shared lozenge rule at 272–281 keeps `.chat-lozenge` and `.chat-count::before` |
| `.new-boundary` rules; `.selected::after` | home.css:299–318; 357–365 |
| `.new-boundary` in the spacing selectors, renamed `.new-rule` | home.css:1169–1178 |

android (C = Conversation.kt, S = ChatShown.kt, Sh = Shell.kt, P = Paper.kt):

| what | where |
|---|---|
| `pinned`, `atEdge`, `held`, `placedHeight`, `appliedCrossing` | C:132, 133, 136, 141, 143 and every use |
| the 28 dp row translate: `entryCrossing`, `crossing`, its effect, `movingRow`, `crossingAtRest` | C:148–152, 307, 450–452. the sampling gate reads `!moving` instead |
| `talk.sent`, its key and reset | Sh:112; C:156, 188, 265; Foot.kt:122 |
| attention in placement, and the none-new guard | C:178, 232, 236, 241, 247 |
| the boundary row | C:429–442. its heading (C:437) passes to `NewRule` |
| `hiddenTop`, `cardHeight` | C:350–354, 512, 521, 557–558 |
| the row lozenge and its owed offset; the selected line | C:569–575; 564–566 |
| `marked` and its effect | S:270, 333, 431, 547; C:526–531, 538, 541. the spoken `new` moves to *marked* |
| the visit-scoped boundary | S:331, 386 |
| `arrivedAway`, `awayFrom`, `awayThrough`: server stamps compared with the phone's clock | S:248–249, 323–324, 327, 338–340; C:178 |
| `placedVisit`, `appliedVisit` | S:266, 385–388, 545; C:134, 156, 219, 264 |
| `Mark.New`, `Lozenge` and their branches | P:255–260, 266–267, 281–291, 331 |

these stay: `visit`, `absentAt`, `startVisit()` and `timings.clear()`
(S:325–334), which serve the receipts and the re-read; the polite
announcement (C:249–261, 464–469).

consolidated on the way: the four `scrollToItem(keys.size)` become one
`toEnd()`; the three `atEdge = !canScrollForward` become one `atEnd()`; the
two `top(id)` conversions become one `topPx`, which also answers for a
day-head (48 dp, 0 at index 0) and for the rule (30 dp).

## 8. units (plan)

each unit owns files no other unit touches. the contracts in §5 are fixed
here; only the lead changes a signature. each unit has a builder and an
adversarial reviewer. the two marks units share one designer's pass.

| unit | owns | after |
|---|---|---|
| WR web rig | `rig/web/` | none |
| W1 web page | `chat-page.js` (new), `home.js`, `presence.js` | none |
| W2 web marks | `chat-attention.js`, `home.css`, `index.html` | none |
| A0 the lead's two commits | the verbatim move of C:483–758 to a new `Entry.kt`; then the §5.2 signatures that cross units, as stubs | none |
| AR android rig | `android/rig`, `android/app/src/androidTest`, `android/app/src/debug`, the debug block of `app/build.gradle.kts` | none |
| AM android model | `ChatShown.kt`, `Shell.kt` (`Talk` only), `Foot.kt` | A0 |
| AK android marks | `Paper.kt`, `Entry.kt`, and `rig/SpecimenTest.kt` once AR has restored it | A0 |
| AL android placement | `Placement.kt` (new), `Conversation.kt`, and `rig/ReserveSpikeTest.kt` (new) | AM, and AK's signatures |
| D record | this page, `page-and-foot.md` | both installs |

web: (WR ∥ W1 ∥ W2) → integrate → rig → owner's desktop pass → delete the rig
→ install. one branch, `feat/conversation-page-web`, in a worktree from
`origin/main`.

android: A0, then (AR ∥ AM ∥ AK) → AL → integrate → rig → handset pass →
delete the rig → release. one branch, `feat/conversation-page-android`, in
its own worktree. the macbook builds and runs the emulator.

the two clients share no state and no service change, so they are built
together and installed apart.

**W1** moves every scroll write into `chat-page.js` and rewrites it to §2 and
§5.1. it rewires `accepted`, the composer's submit, `messages`, `merge`,
`earlierMessages`, `refreshVisibleHistory`, `detailRead`,
`restoreChatReturn`, `setPanel` and the font loader. `messages` runs its
merge, `arrived`, and presence's `chatChecked` inside one `keep`; `accepted`
does the same with `crossed`, `cross` and presence's `accepted`. after a
`release()` that returns true it calls `open(attention.first())`. in
`presence.js` every write to the tail's `hidden` goes through the `keep` it
is handed (presence.js:294–295 does not today). the crossing needs its own
name: `armed` in home.js already means the presentation that follows a reply
(home.js:51, 653). alone, it proves the leaf, the reserve and the advance
against a stub attention.

**W2** removes the visit's hold on placement, the boundary and the row
lozenge. it adds `head`, `first`, `arrived`, `opened`, `crossed`, the
`unwatched` flag, the bar, the rule, the ledge's catchword, the wash and the
speech of §3. alone, it proves the marks on a still page built on the real
stylesheet: wet and dry, a slab, light and dark, 390 px wide, and at a
squint.

**WR** serves the real `static/home` files from a loopback fixture that
answers the conversation endpoints from a script, and drives chromium and
webkit through the scenes of §9. playwright comes through `uv run --with`;
nothing is added to the project.

**A0** moves `MessagePlate`, `ChatCard`, `deliveries`, `ApparatusEntry`,
`apparatus`, `LeaderRow` and `Apparatus` to `Entry.kt` without a changed
line; `ChatCard` and `deliveries` become `internal`. `ProvisionalReply`
stays. its second commit declares what the units call across files, so they
build apart: `ChatHistory.unwatched` returning false, `ChatHistory.watch`
doing nothing, `Talk.armed`. AM fills them.

**AR** restores the rig deleted in `a9e33b08` from its parent: `android/rig`,
`src/androidTest/java/dev/niels/jarvis/rig`, `src/androidTest/content`,
`src/debug`, and the 37-line debug block of `app/build.gradle.kts`. it keeps
`Rig.kt`, `Fixtures.kt`, `SmokeTest`, the conversation scenarios and
`FootTest`'s recreation case, and drops the rest, `ScenariosTest` and
`ShotsTest` included. its first repair is known: `Fixtures.kt:94` answers 426
to anything but `one-main-v2`, and the app now sends `one-main-v3`
(`HomeApi.kt:63`). it then writes the android cases of §9 as rig tests. the
cases that read marks go green only at integration, through the semantics AK
gives them.

**AM** makes `ChatHistory` strike the rule in the same snapshot as the rows,
replaces the clock comparison with `lapsed` and `watch`, adds `unwatched`,
lets a committed clear leave the rule, and makes `clear()` with nothing new
remove it. alone, under the old view, it shows a rule at an unwatched batch
that survives a clear's commit and goes at a receipt. so that every commit
builds, it leaves `Talk.sent`, `marked`, `arrivedAway` and `placedVisit`
declared; integration deletes them.

**AK** draws the rule, the bar and the wash, moves the spoken `new` to
*marked*, and deletes the row lozenge. it leaves `ChatCard`'s `hiddenTop`
parameter declared and unused until integration. alone, in `SpecimenTest`,
it shows the bar, the wash and the rule's three states at one height, at font
scale 1.0, 1.3 and 2.0, light and dark.

**AL** begins with the reserve spike (§5.2). it then writes `Placement.kt`
and reduces `Conversation` to the list and the effects that call it. alone,
with AM, it proves the leaf, the keyboard, `rest` and the advance on the
emulator.

**D** deletes §6 to §11 here, and adds one paragraph to the head of
`page-and-foot.md` naming the lines this page overrides: §3:125–126 (the
boundary's gap), 128–130, 164, 254–260; §4:276–277; §5.2:352; §5.3:362–368;
§6:397; §10.7, 10.15, 10.18, 10.19; §11:658–661; §1b:54–55.

## 9. rigs and acceptance (plan)

a check passes when the rig reads the stated geometry from the real client,
or the owner sees it. scenes come from the specimen.

web, in chromium and webkit, at 1280×800 and 390×844, light and dark:

1. send at the end. the scroll position does not change at the press. at the
   receipt the line stands 12 px under the top, and the scroll is at its end.
2. a note and a short answer are written under it. the scroll position does
   not change from the receipt to the answer, also when the tail hides.
3. scroll down after the answer. nothing moves: the leaf is the end. scroll
   up 20 px on the leaf and wait: the page does not pull back. send five
   lines at the end, so the foot shrinks at the receipt: the leaf still
   turns.
4. an answer taller than the port. the page does not move, and the answer's
   first line stays where it fell.
5. notes outrun the port. the last line rests above the fold after each. the
   answer is then wholly in view, or its marker is at the inset.
6. scroll more than 48 px from the end between the press and the receipt. no
   leaf. the row is written at the end and the page stays.
7. scroll up 30 px from the end and wait ten seconds. the page does not come
   back.
8. send from deep in the past. the leaf turns, and the crossing covers one
   port at most in 420 ms at most. tap the ledge between a press and its
   receipt instead: no leaf.
9. a line taller than 40% of the port ends at 40%. the first line of a day
   carries its day-head to the top.
10. wait 121 s without input; an answer lands in view. the rule stands above
    it with the tab reversed and the bar on, at once. move the pointer: the
    bar fades, the tab dries, the rule stays, and no row moves.
11. hide the tab; two pieces arrive; return. the rule is above the first,
    both are barred, and the page is at `min(endRest, rest)`.
12. scroll up; a piece arrives. nothing moves. the ledge shows the count and
    the piece's first words under a 3 px edge, and the rule is above the
    piece. a tap takes the page to its `rest`.
13. clear with two new. the bars go, the tab dries, the ledge offers undo for
    5 s, and the rule stays; a second tap inside the 5 s does nothing. after
    it, clear again: the rule goes at the tap and focus is on the piece
    beneath.
14. the next send removes a standing rule at its receipt.
15. reload with a new answer under the owner's line. an exchange taller than
    the port: the line is at the top. a shorter one: it is whole, at the end.
    reload with a new unprompted piece: the rule is at the inset or the piece
    is whole.
16. open a message by link. it wears the wash, and a bar only if marked.
    nothing advances while its route is open.
17. load earlier rows. the first row in view does not move.
18. an approval box opens above the page in the read that brings an answer,
    and a permission box opens alone in a read that brings nothing. after
    each, the page still follows.
19. the narrow panel closes at the end and reopens with something new: the
    page is at the first new piece's `rest`. a new failure slab shows its
    bar.
20. reduced motion: no crossing animation or fades. the ink holds for one
    second before its cut. the accessibility tree names a marked piece
    with `new` and the rule as a separator.
21. review: nothing but `chat-page.js` assigns `#chat`'s scroll position or
    calls `scrollTo`, `scrollBy` or `scrollIntoView` on it or its rows.
22. `grep -nE "pinned|placeVisit|visitOpening|stopAttending|new-mark|new-boundary|openBoundary" home.js chat-attention.js chat-page.js presence.js home.css index.html`
    finds nothing.

android, on the emulator and then the handset. the handset alone can do 13
and 25.

1. keyboard up at the end of a long page; send. at the buzz the row rises
   once to 12 dp under the list's top, blank paper beneath.
2. the note and the answer are written under it. nothing moves.
3. fling down. nothing moves: the leaf is the end.
4. close the keyboard, then open it. the row's offset from the list's top is
   the same in every frame. the same with an answer long enough that the
   raised keyboard leaves no reserve. drag 20 dp up on the leaf: the next
   layout does not pull the page back.
5. a prompt taller than 40% of the page ends at 40%. closing the keyboard
   leaves its offset unchanged.
6. press send, and drag more than 48 dp from the end before the buzz. the
   row is written at the end and the page stays.
7. send from hours, then leaf to the conversation. the row is at the top,
   with no motion.
8. the first send of a day. the day-head is at the top, the row under it.
9. a long answer does not pull the page down. its bar stays until its last
   line has had a second on screen, then fades.
10. notes outrun the page. the last line stays in view; the answer is then
    wholly in view, or its marker is at the inset.
11. a presence poll lands inside the crossing. the crossing completes.
12. fling up from the end while a reply lands. the fling is not interrupted,
    and the rule is struck above the reply.
13. lock for a minute while a reply lands, then return. the rule stands above
    it with `new` reversed and the bar on, at once.
14. look at it. the tab dries with no shift and the rule stays. scroll past
    and back: it is still there.
15. send. the rule goes.
16. clear with something new: `N cleared` and undo. after 5 s the rule is
    still there, dry. clear again, with nothing new: it goes at the tap. the
    row's height never changes.
17. scroll up while a reply lands. nothing moves, the header count rises, and
    the rule is struck above the reply. a tap on the count goes to its
    `rest`.
18. cold open, the owner's message directly above the first new piece, the
    exchange taller than the page: the message is at the top. unprompted: the
    rule is at the inset. no frame shows another placement first.
19. cold open with nothing new: the end.
20. kill the process at the end, let a reply land, return from recents: an
    opening, not the saved place.
21. rotate, or flip night mode, on a leaf. the row is still at the top.
22. a notification's reply shows the wash and no margin line. if it is also
    marked, the bar reads apart from the wash.
23. no lozenge anywhere but the header.
24. animator scale 0: the leaf turns without motion.
25. at arm's length, light and dark, the rule is found at a squint.
26. scroll to the top. earlier rows load once, without a jump.
27. font scale 1.0, 1.3 and 2.0: the rule, the tab and the bar hold.
28. accessibility: a marked piece is named with `new`; the rule is a
    heading with its count; arrivals announce at most once in ten seconds.
    the owner waived the spoken talkback check during handset review.
29. review: only `Placement.kt` calls `scrollToItem`, `scrollBy`,
    `animateScrollBy` or `scroll` on the conversation list, and the names in
    §7 are gone.

## 10. trade-offs taken (plan)

1. **a placed page stays.** he can return to old text with new writing far
   below. the ledge, or on the phone the header count, is the only sign.
2. **ink, not rubric.** weight carries the mark. if it fails him in use, red
   is the next rung, at the price of red no longer meaning owed.
3. **120 s on web.** an answer he watched arrive without touching anything
   is ruled off and barred until he touches something.
4. **watched is a guess both ways.** a focused desktop with recent input
   counts as watching though his eyes are on the canvas; the cost is a
   missing rule and a late bar. any lapse of attention between two reads (a
   blur, the notification shade, a dialog) makes the next arrival unwatched;
   the cost is a rule too many.
5. **the prompt is found on the page.** an answer that lands after a later
   line is treated as unprompted. the service does hold the true link
   (`trace.native_attempt_id` → `native_input_delivery` → message) and is not
   asked.
6. **one rule, and it is of this client and this sitting.** when a new
   unwatched batch arrives after the last was shown, the rule moves and the
   old place is lost. a rule in view under his eyes does not move, so that
   batch has bars and no rule. after a reload the rule stands above the first
   piece still new, which may be higher than where it stood.
7. **the rule leaves in view.** a clear with nothing new, or a send whose
   crossing is void, removes a rule he may be looking at and closes the text
   up by its height. he caused it. nothing shifts on a timer.
8. **two taps to remove the rule by hand while anything is new.** the first
   declares the new pieces shown, the second removes the line. the next send
   does both.
9. **a leaf he leaves is over.** scroll its line out of the port and back,
   and a short exchange sits at the end, not at the top. the same after a
   reload: only a send makes range.
10. **the reserve trails by one change.** on web a row that changes height
    outside `keep` (a table's expand link, chat-reader.js:153) leaves it
    wrong by that much until the next change. on android `T` is a frame
    late: growth errs toward too much reserve; writing that shrinks under a
    leaf (a tail dying alone) lets the line slip before `hold` re-seats it.
11. **only the crossing animates.** a watched arrival that needs room is a
    cut of up to a port, as it is today.
12. **the phone's 28 dp row translate is deleted.** this rewrites
    page-and-foot §10.7.
13. **no test is kept.** after install, a regression is caught by his eye.
14. **the web diff is larger than first quoted.** about 200 lines move into
    `chat-page.js`. the first estimate of under a hundred assumed a patch in
    place.
15. **a visit no longer places the page.** it still resets the dwell and
    re-reads the loaded pages. the phone's comparison of server stamps with
    its own clock is deleted.
16. **the wash is quiet.** it is weaker at a glance than the line it
    replaces. the selected piece is found by its place, not by its mark.
17. **a retired storage key is no longer swept.** if a browser still holds
    `jarvis.home.shown`, it stays there, inert.
18. **android leaves a small band still** (§2.5), and does not hold a page
    for a selected message as web does.
19. **the soft keyboard on a phone browser is built to the definition of the
    port and not proven.** no rig can raise one, and the owner's phone is the
    android app. while he has pinch-zoomed, the page ignores the visual
    viewport.

## 11. open risks (plan)

each is settled on its rig before the owner's pass.

| risk | settled by |
|---|---|
| web: a change inside the scroller that escapes `keep` is read as an owner scroll and voids a crossing | the rig holds a send across a presence tick, a ledge toggle and a foot resize; check 21 |
| web: the writing under a leaf shrinks and the browser clamps before the reserve grows | check 2 with the tail hiding alone, on both engines |
| web: `scrollend` is missing and the 150 ms rest misreads a slow drag | webkit, check 7 |
| web: a leaf turned before the fonts settle | check 1 with the font deadline forced |
| android: the port reaches the reserve a frame late | AL's spike, then check 4 |
| android: an arrival's scroll cancels the crossing in flight, or the owner's finger kills a placement's bookkeeping | check 11; a drag during the crossing leaves `following` and the leaf consistent |
| android: the tail dies alone under a leaf, and the line slips twice (the content, then its padding) | kill a tail under an open leaf and read the line's offset per frame |
| android: an opening needs a laid-out frame before it can measure | check 18 |
| android: the wash's contrast, about 1.16:1 on paper by arithmetic, unverified in dark | measured as the rule was |
| android: the bar's clearance of notices on stock, and the rule row's height beside a 48 dp clear | the designer's pass |
