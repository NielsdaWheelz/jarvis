# inline citations against the 48dp rule

**problem.** page-and-foot §4: every pressable thing is ≥48dp and has a spoken
label. 0124:28 and `content/conversation/copy.md` (citation, bound) put a bound
citation inside the reply's prose as a link, spoken `{label}, source`. a
compose `LinkAnnotation` is one line tall (body 17sp/1.5 is 25.5dp at 1.0)
and its node carries a click and no content description (foundation 1.11.3
`TextLinkScope`, per the adversarial review of the test-17 commit).

**impact.** test 17 (`WholeTest`, laid-out size, content description) fails
every conversation case on a build faithful to 0124: `conversation/full-foot`
holds two citations. builders will bend one rule or the other.

**evidence.** `WholeTest.kt` `small`, `unlabelled`;
`content/conversation/scenarios/full-foot/messages.json` (`#source-1` links).

**resolved when** the lead rules, and `WholeTest` and the copy follow:

- either a link in running text is exempt from 48dp (wcag 2.5.8 makes the
  same exception) and is labelled by its words; then a row "added by the
  tests" in `conversation/copy.md` must say how a test tells such a link from
  a small control without reading the tree's structure;
- or citations leave the prose, and `conversation/copy.md`'s citation rows
  and 0124:28 are amended.

then the conversation cases of test 17 pass.
