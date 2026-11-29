# the full foot against 40% of the window

**problem.** page-and-foot §3: the foot never exceeds 40% of the window above
the keyboard, and the field shows at most six lines before it scrolls.
estimated, not measured, on the rig's 384dp × 832dp display:

- keyboard up, font scale 1.0: about 530dp above the keyboard, so 212dp
  allowed. two stacked slips, the `§` row and the consent line at 48dp each
  take 192dp before one line of the field.
- keyboard down: the index and the docket join, and a six-line field makes
  about 450dp of the 333dp allowed.
- keyboard up, 2.0: about 500dp above, 200dp allowed; six field lines alone
  are about 260dp.

**impact.** test 17's conversation cases (`conversation/full-foot`) may fail
at every scale on a faithful build. `WholeTest` reads §3 literally, the open
consent panel included. it measures the foot from its highest node, or the
page's end when that is higher, down to the keyboard's top or the navigation
bar's, so the foot's own padding counts. it does not force one design: a foot
that scrolls within itself passes, since a node its own scroller cuts is
excused and one wholly out of view is not foot.

**resolved when** the lead rules what gives (slips side by side, fewer field
lines at large scales, a foot that scrolls within itself, or a looser bound),
the copy says so where it is observable, and the conversation cases of test
17 pass. the numbers above are the first thing to measure once the foot
exists.
