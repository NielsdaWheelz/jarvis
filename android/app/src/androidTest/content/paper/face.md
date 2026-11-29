# face

the face is literata 3.103 from `res/font`, roman and italic, both axes kept:
opsz 7–72, wght 200–900 (read from the files' `fvar`). the subset holds
every glyph the marks need: `¶ § * † ‡`, and `· … ’`. each role below is
one `FontFamily` whose optical size is the role's size in sp; font scale
leaves it there, so a reader who enlarges text gets the sturdier small cut.

## type

line heights are em, so font scale cannot collapse the leading.

| role | size / line height | style | ink, light · dark |
|---|---|---|---|
| wordmark | 19 / 24 (1.263em) | roman 520 · dark 500, tracked .01em | ink · ink; stale, ink at 65% |
| masthead, the hours date in two lines | 34 / 40 (1.176em) | roman 380 · dark 340 | ink · ink |
| head, a day in the conversation | 27 / 36 (1.333em) | roman 380 · dark 340 | ink · ink |
| title, a work on the shelf and a plate's heading | 22 / 29 (1.318em) | roman 400 · dark 380 | ink · ink |
| body, jarvis | 17 / 25.5 (1.5em) | roman 400 · dark 380; `onum`; `LineBreak.Paragraph`, `Hyphens.Auto` | ink · ink |
| body, the owner | 17 / 25.5 (1.5em) | italic 400 · dark 380; `LineBreak.Simple`, `Hyphens.None`; `em` is roman, code upright | hand · hand; the placeholder ("to jarvis", "find") is this style in faded; his quoted and pasted blocks are ink |
| strong, and an unfolded todo's title | its line's | 600 for markdown strong; 520 · dark 500 for the unfolded title | its line's |
| row: apparatus, slips, the reference row, the docket, notes, bylines | 15 / 24 (1.6em) | roman 400 · dark 380; `onum` | ink · ink; a note under a title, faded |
| murmur: the tail, the head's legend, colophons, a plate's note | 15 / 24 (1.6em) | italic 400 in both | faded · faded |
| caps: kinds, section heads, times | 12 / 24 (2em) alone; a time ending a line rides that line | roman 400 in both; real small caps `smcp, c2sc`; tracked .06em; `onum`; time digits in fixed cells .72em wide | faded; ink for "new since" while anything is new and for "today"; rubric for the "owed" head |
| reader heading (markdown) | 17 / 25.5 | h1–h3 in small caps, h4–h6 at 600 (0127) | ink |
| table (markdown) | 15 / 24 | roman, `lnum, tnum`; header cells in caps, faded (0127) | ink |
| code | 15 in blocks; .86em of its line inline | system monospace, upright; the one face that is not literata (0127) | blocks in ink; inline in the surrounding hand |

dark weights go by role, as the `Night` board sets them: body, owner, rows,
title, wordmark and the unfolded title drop 20; head and masthead drop 40;
murmur and caps keep 400, being small and already faded, where thinner
strokes would cost legibility before they cut any bloom. strong 600 holds.

the owner's axis starts max(56dp, the drawn width of `00:00` in caps +
12dp) past the text edge. the turn and the field share it. his time
stands at the text edge on his first baseline.

## inks

| ink | light | dark | for |
|---|---|---|---|
| paper | `#f6f3ea` | `#141512` | the ground |
| ink | `#1b1c19` | `#ece9dd` | words; sorts armed, the shown leaf; a word control's rule |
| faded | `#63655c` | `#a0a297` | the second voice; inert sorts; leaves not shown; words in flight |
| rule | `#d9d6c8` | `#32342e` | hairlines, and nothing that must be seen |
| rubric | `#a33b25` | `#ee9a83` | owed, and nothing else |
| hand | `#2b4fb0` | `#adc0fa` | the owner, and nothing else: his words, the field while he writes, his decision on an act (ruling 13) |
| stock | `#e8e3d6` | `#000000` (proposed; no board draws it) | the ground of everything that is not said: notices, things, code blocks, tables |
| leaf | `#fcfaf4` | `#1c1d19` (proposed) | a plate's ground |
| wash | `#eae2c8` | `#23241c` | the cited passage on a plate |
| scrim | `#dddbce` at 58% | `#0a0b09` at 58% (proposed) | drawn over the leaf under a plate |

- dark rubric: the `Sorts` and `Night` boards draw `#e88d72`; 0125 pins
  `--rubric: light-dark(#a33b25, #ee9a83)` and 0126 keeps "its values", and
  the spec does not amend them, so the text's `#ee9a83` stands. both pass.
- wash: the boards declare `#ece6d2` everywhere and use it nowhere; the only
  drawn wash is the `Plate` board's `#eae2c8`. one wash, the drawn one.
- the light scrim is fitted to the `Plate` board (paper becomes `#e9e5da`,
  ink `#8a8b82`): `#dddbce` at 58% reproduces both within two units per
  channel.
  no board draws a dark plate: the dark leaf lifts above night as the light
  leaf lifts above paper (1.08:1 against 1.06:1), and the dark scrim recedes
  toward black at the same 58%.
- stock: antiphon §7.1. android's paper is not the web rail, so the stock is
  refitted to the same 1.15 step below paper. dark paper `#141512` reaches
  1.15 only at black; a lighter band would read as a lifted leaf. the step
  and the polarity (stock deeper than paper) are the rule; the value may be
  refitted at the specimen.
- hand: one blue with one meaning, as rubric is one red (spec §4).

## contrast

wcag 2 relative luminance, ratio `(l1 + .05) / (l2 + .05)`, from the hex
values above. the rule is 4.5:1 for faded, and this file holds every ink that
carries words to it.

| ink on ground | light | dark |
|---|---|---|
| faded on paper | 5.34 | 7.08 |
| faded on leaf | 5.67 | 6.54 |
| faded on wash | 4.57 | 6.05 |
| rubric on paper | 5.90 | 8.37 (board `#e88d72`: 7.40) |
| rubric on leaf | 6.27 | 7.74 (board: 6.85) |
| rubric on wash | 5.05 | 7.15 (board: 6.33) |
| ink on paper | 15.43 | 15.07 |
| ink on wash | 13.21 | 12.88 |
| ink at 65%, the stale wordmark | 5.11 | 6.89 |
| ink at 58%, the first text's words in flight (not used) | **4.10, fails** | 5.72 |
| rule on paper (not text) | 1.31 | 1.45 |
| ink on the scrimmed leaf (inert, hidden) | 2.72 | 3.44 |
| faded on a selection, ink at 8% over paper · leaf | 4.56 · 4.84 | 5.88 · 5.33 |
| stock against paper (not text) | 1.15 | 1.15 |
| faded on stock | 4.62 | 8.11 |
| rubric on stock | 5.11 | 9.59 |
| ink on stock | 13.36 | 17.27 |
| hand on paper · on stock | 6.65 · 5.75 | 10.21 · 11.70 |

every ink in use passes. the first text set words in flight at 58% ink,
4.10:1 on light paper (62% would pass, at 4.62). the lead ruled faded
instead, 5.34 · 7.08, which is what the `Play` board draws for the field in
flight: no new ink, and no alpha to keep in step with two grounds. paper
supplies nothing for it; the field sets its words in `inks.faded`.

a selection is ink at 8% with ink handles: no board draws one, and 8% is the
strongest tint under which faded words keep 4.5:1 on both grounds (12% gives
4.20 on light paper). the tint is faint, 1.17:1 on paper; the handles carry
the extent.

rule ink is below any text or non-text threshold by design, so a rule is
never the only sign of anything. the leaf under a plate is inert and hidden
from speech, so its 2.72 is exempt.

## marks

a mark belongs to its line: glyph marks are type, sized in sp, 2 above the
line they stand beside (19 beside body, 17 beside rows) and at the
wordmark's 19 in the head; drawn marks scale with their line too. a sort
belongs to the finger and stays in dp. glyph marks are hidden from speech
(talkback would say "pilcrow"); their meaning is spoken in words.

| mark | drawn | ink | means | spoken |
|---|---|---|---|---|
| owed | `¶` | rubric | jarvis waits on the owner: an owed message or a reported wait for owner input | the head: the wordmark's description, "jarvis is waiting on you" (0126). an entry: "needs a reply" after the speaker in its spoken prefix, 0125's words in 0127's stamp order: "new, jarvis, needs a reply, 14:05". the docket: "needs a reply", then its title and time. |
| about | `§` | ink | the composer is bound to this | the reference row: "about {title}" (0127's slip words). the sort that binds it is in sorts.md. |
| new | lozenge `M5.5 1 10 5.5 5.5 10 1 5.5Z` on an 11 grid, stroke 1.4, filled | ink | a tracked reply not yet shown (0125); only messages carry it | "new" opens the entry's spoken prefix (0125). the lozenge itself is silent. |
| seen | the same lozenge, hollow | faded | was new this visit and has been shown; gone on the next visit (0125's drying) | silent. the boards label it "seen"; 0125 lets no client show a read or shown state, and the absence of "new" already says it. |
| working | a point, 6 across beside the wordmark; one beat per confirmation, never a loop (0126) | ink for work for the owner; faded, and .86 the size, for work on its own or workers (1b; .86 is 0126's silent beat's rest) | the live process confirms work armed (0126) | the wordmark's description (0126): "jarvis is reading mail for you"; "jarvis is checking the calendar, from mail"; "2 workers are running". never announced. |
| received | a ring, 5 across, 1.25 line, still | ink | jarvis holds the owner's message, queued (0126) | "jarvis has received your message"; announced once, "received." (0126). |
| resting | the same ring | faded | paused, standby or retrying (0126's muted ring) | 0126's sentences: "jarvis is paused", "jarvis is out of quota, reset reported 14:10", "jarvis can't reach the model", "jarvis will try again at 14:10"; the first entry into each is announced. |
| todo | a ring 10.5 across beside body, a 1.25 line (the `Hours` board's 8 inside its border), still | ink | a todo on hours, folded or unfolded alike | silent; the row's title and its section head say it. |
| sources | `*` `†` `‡` | ink | the nth bound citation of a reply (the `Plate` and `Main` boards) | the citation's label (0124), "source, room booking mail, 26 nov"; a failed binding "source unavailable" (0124). never "source 1": a number names nothing. |

- stale is not a mark. 0126 rule 3: the client removes the mark, the
  wordmark fades to 65% ink, and the legend reads "last heard `HH:mm`".
- resting is not on the `Sorts` board but is 0126's shape; it is listed so
  the builder does not lose it.
- todo: the `Hours` and `Play` boards hang it before every todo row, centred
  on the marks' axis and on the middle of the title's line. it was missing
  here until review.
- sources: the spec keeps "the stream as now" and 0124 sets a citation as a
  labelled link, so `* † ‡` have no caller under the text. if the lead takes
  them, the sequence after `‡` skips `§` and `¶`, which mean about and owed
  here, and goes `‖`, then doubled. if not, they leave paper.

## lines

- opener: 56 × 1dp ink. it opens the foot and the boundary.
- the field's focus: the foot's top edge, the full measure × 2dp ink while
  the field has focus (the `Writing` board). it snaps: 0127's 120ms tween is
  not on the spec's list of motions.
- hairline: 1dp rule ink, under the find row, inside a
  table, along a plate's top edge, round a slip's extension cell.
- leader: 1dp faded dots on a 4dp pitch at the baseline, between a handle’s
  name and its kind on stock. every handle prints its kind.
- a word control's rule: under each line of words that are a control, as
  long as the line, in the words' ink, never rule ink (rule ink could not
  show a press). 1.1dp at rest, 1.75dp pressed: a 24dp sort's hair and
  stem. its top is the foot of the line box, .3155em under body's baseline
  (literata's .308em descent and half the leading); g and y reach .23em, p
  .216em, so it clears them by .085em, and it grows down. the words are
  padded 1.75dp below so a pressed rule stays inside their bounds. measured
  at 450dpi: 6px clear of p at font scale 1.0, 7px clear of g at 2.0.
- after clear: the boundary's opener turns rule and its caption faded
  (0125).

## where this departs from the boards

- dark rubric `#ee9a83`, not `#e88d72` (the record pins it; above).
- the `Plate` board's title, 24 / 31, folds into title 22 / 29: a 2sp step
  reads as an accident, and the two sizes are on screen together when a work
  plate rises over the shelf.
- the 13sp italic colophons (hours, a plate's note) fold into murmur, 15: a
  size that only two lines use earns nothing, and 13 faded italic is the
  first thing to go in the dark.
- the find sort draws at 20dp, not 22: two sizes, 24 alone and 20 in a row.
- targets the boards draw at 44 (add, a slip's remove, the reference row, the
  find row, owed rows, the docket, apparatus rows) are 48.
- the seen lozenge is silent, not "seen".
- the `Shelf` board's "new edition" lozenge goes: 0125 marks only tracked
  messages.
- the `Sorts` board's captions are names, not spoken labels: "add a file",
  "keep a copy", "page before", "page after" are spoken "add files" (the
  picker takes several), "keep a copy on this phone", "previous page", "next
  page".
- a dark leaf and scrim, which no board draws.
- the leaves not shown are faded and all hairline; the boards draw them
  faded at full stems (the lead's ruling: state is shape).
- words that are controls rest on a rule of their own ink. the line gains
  weight when pressed.
- the bound todo's `§` shows no pressed state; the `Hours` board marks it
  `aria-pressed` (the lead's ruling: about is not a toggle).
- an armed sort is ink wherever it stands; the `Writing` board draws a
  slip's and the reference's remove faded. this follows sorts.md and has no
  ruling yet; a caller can match the board with `Pressable` and `SortGlyph`
  in faded.
