# the conversation page

how the conversation page places itself and marks what is new, on web and on
android. the owner approved the law on 1 december 2026 as "leaf and rule"
([specimen](https://claude.ai/artifact/8yp19KoA48qAHkt7XiyVye)).

this page owns placement and marks on both clients. the records that used to
(0125, new, shown and owed; 0127, the daybook) left the tree on 29 november
2026. §2.1 restates the parts still in force. [page-and-foot.md](page-and-foot.md) remains the record of the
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
