# sorts

one row per sort of spec §8, and no others. the tick ("choose") on the
`Sorts` board is not a sort: the spec dropped it.

drawing: `viewBox 0 0 24 24`, no fill, stroke in the current ink, round caps
and round joins. stem 1.75, hair 1.1, in grid units, so both scale with the
drawn size. paths for the original sorts follow the `Sorts` board; the two circles are
written as two half arcs of the same circle (radius error 0); `again` is
`undo` with x → 24 − x, the arc's sweep flag flipped and its `h` negated,
checked by sampling: every point of the mirrored undo lies on again, max
distance 0.

size: 24dp standing alone (foot, index, plate keys), 20dp inside a row of
type (slip, reference row, apparatus entry, folder row, find row). never
smaller. always centred in a target of at least 48 × 48dp. sizes are dp: a
sort does not grow with font scale.

state is shape first, then ink. armed, a sort is ink with its stems (the
rest state). inert, it is faded and all hairline: its stems drop to the
hair, 1.1. the three leaves take the same two drawings: the shown leaf is
ink with its stems; the others are faded and all hairline, so the shown
leaf never differs by ink alone (ink against faded is 2.89:1 light, 2.13:1
dark, under the 3:1 a state carried by luminance needs).

pressed: stems 2.2, hairs and ink unchanged, no ripple, no tween, on any
sort and any leaf, shown or not.

the words that are controls (keep, discard, move) take
the nib's two weights as a rule: each line rests on a rule of its own ink,
as long as the line, hung from the foot of its line box, clear of the
descenders; a hair (1.1dp) at rest, a stem (1.75dp) under the finger,
growing down. the words never change ink or weight, and the rule is drawn,
not laid out, so keep / discard side by side hold still while one is
pressed. values in face.md, under lines.

with a hardware keyboard, focus is a 1.5dp ink ring 2dp outside the target
(the `Play` board's `focus-visible` rule).

| name | spoken | strokes | meaning |
|---|---|---|---|
| send | send | stem `M12 19.5V5` · hair `M12 4.8 6.6 10.2` · stem `M12 4.8l5.4 5.4` | send; send again when held |
| add | add files | stem `M12 5.5v13` · hair `M5.5 12h13` | attach files |
| remove | remove | stem `M7 7l10 10` · hair `M17 7 7 17` | take a local thing away: a slip, the reference, a held draft; stop waiting |
| clear | clear the new replies | hair `M12 6 18 12 12 18 6 12Z` · stem `M4.5 12h15` | clear the new replies |
| undo | undo the clear | hair `M7.3 9.5A6 6 0 1 1 7.3 15.5` · stem `M7.3 9.5V5.4` · hair `M7.3 9.5h4.1` | take the clear back |
| exit | open outside jarvis | hair `M7 17 17 7` · hair `M9.5 7H17` · stem `M17 7v7.5` | open outside the app |
| again | try again | hair `M16.7 9.5A6 6 0 1 0 16.7 15.5` · stem `M16.7 9.5V5.4` · hair `M16.7 9.5h-4.1` | repeat a read; retry an ambiguous owner control with the same intent and id |
| pause | pause | stem `M9 5.5v13` · stem `M15 5.5v13` | pause jarvis via typed owner control |
| resume | resume | stem `M8 5.5v13` · hair `M8 18.5 18 12 8 5.5` | resume jarvis via typed owner control |
| find | find a file | hair `M4.75 10.5a5.75 5.75 0 1 0 11.5 0a5.75 5.75 0 1 0 -11.5 0` (board: `circle cx 10.5 cy 10.5 r 5.75`) · stem `M14.7 14.7 19.2 19.2` | search the listing |
| save | keep a copy on this phone | stem `M12 4.5V16` · stem `M6.6 10.6 12 16` · hair `M17.4 10.6 12 16` · hair `M6 19.8h12` | keep a copy on the phone |
| before | previous page | hair `M14.5 6 9 12` · stem `M9 12l5.5 6` | pdf page |
| after | next page | stem `M9.5 6 15 12` · hair `M15 12l-5.5 6` | pdf page |
| hours | hours | hair `M4.25 12a7.75 7.75 0 1 0 15.5 0a7.75 7.75 0 1 0 -15.5 0` (board: `circle cx 12 cy 12 r 7.75`) · stem `M12 12l4.2-2.4` | the leaves |
| conversation | conversation | stem `M12 5.5 18.5 12 12 18.5 5.5 12Z`; filled with the ink while anything is new | the leaves |
| shelf | shelf | stem `M7.5 5.5V19M11.5 7.5V19` · hair `M14.6 19 17.6 7` · hair `M5 20.3h14` | the leaves |
| about | write to jarvis about this | no strokes: the face's `§` (`U+00A7`), literata roman 400 at 19dp in both schemes (sized in dp like every sort, not sp); pressed, weight 600, the type's way of thickening a stem | bind the composer to this (the face's `§`) |

## words in place

the spoken value above is the default. a caller gives the words for what the
sort does where it stands, and never changes what it does.

- send, held: "send again".
- remove: a slip "remove {name}"; the reference "stop writing about
  {title}"; a send in flight past 10s "stop waiting"; a held draft "discard
  these words" (it asks keep / discard).
- exit: "open in gmail", "open in calendar", "open in drive", "open in the
  browser"; signed out, "sign in"; alerts denied, "open settings".
- conversation, when `new_total` > 0: "conversation, {n} new"; the count
  beside it is row type (15), and scales with the font while the sort does
  not.
- about: "write to jarvis about this todo", "… this work", "… this file",
  "… this page". it is an act, not a toggle: it shows no bound state, and
  the bound todo's `§` looks like any other. the foot's reference row is the
  one statement of what is bound.
- the three leaves: the shown one is ink with its stems and carries the
  selected state; the label never says "selected" itself. compose gives a
  selected tab no click, so where the shown leaf's tap still acts, its
  caller names the act and it is offered as a custom accessibility action
  too. today that is the shown conversation alone: "next new reply" while
  there is one to go to, else "latest".
- an ambiguous control's `again` is "retry pause" or "retry resume".
- a stale drive cursor's `again` restarts the listing; to the owner it is the
  same act, so it is still "try again".

spoken strings are lowercase, carry no role word ("button" is the role's
job) and separate their parts with commas, never "·".

## measured (grid units)

ink is Σ stroke length × width; extent includes half the stroke at rest.

| sort | ink | extent x | extent y |
|---|---|---|---|
| send | 47.1 | 6.05–18.27 | 3.92–20.38 |
| add | 37.0 | 4.95–19.05 | 4.62–19.38 |
| remove | 40.3 | 6.12–17.88 | 6.12–17.88 |
| clear | 63.6 | 3.62–20.38 | 5.45–18.55 |
| undo | 46.2 | 6.42–19.05 | 4.53–19.05 |
| exit | 36.9 | 6.45–17.88 | 6.12–17.55 |
| again | 46.2 | 4.95–17.57 | 4.53–19.05 |
| find | 50.9 | 4.20–20.07 | 4.20–20.07 |
| save | 55.1 | 5.45–18.55 | 3.62–20.35 |
| before | 23.2 | 8.12–15.38 | 5.45–18.88 |
| after | 23.2 | 8.62–15.88 | 5.12–18.55 |
| hours | 62.0 | 3.70–20.30 | 3.70–20.30 |
| conversation | 64.3 | 4.62–19.38 | 4.62–19.38 |
| shelf | 72.8 | 4.45–19.55 | 4.62–20.85 |

pressed (stems 2.2), the widest reach is 3.4 (clear's strike) and 20.85
(shelf's hair). undo and again sit 0.74 off centre, towards their closed
side; the arc's open side reads light, so this is left as drawn.

the nib, checked segment by segment: every open straight stroke is a stem
when vertical or falling (`\`) and a hair when horizontal or rising (`/`),
every curve a hair, except clear's strike (a horizontal stem) and the hour
hand (a rising stem). the two lozenges and two circles are each one weight.
