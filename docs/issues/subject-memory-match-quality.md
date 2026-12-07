# qualify subject pairing quality

the retired absolute cosine score favored shared words over subject continuity in blind tests. the pairing role now uses the existing search rank to find candidates and decides whether to pair or abstain. the original words remain reachable through browsing and search.

on december 6, the sealed `.65` held-out run formed one of two desired pairs and zero of three forbidden pairs. a separate diagnostic measured the missed link at `.646466`. a disjoint extended calibration included wanted pairs down to `.361357` and forbidden pairs up to `.607337`, so no cutoff separated that set. the `.64` candidate uses the midpoint between `.607337` and the original `.673316` upper-level positive, rounded to two places. a fresh sealed held-out run formed one of four desired pairs and zero of seven forbidden pairs. all eight expected singletons stayed separate. search exactly reopened the expected originals for all six questions.

reproduce using the frozen inputs, candidate pins and opened score files under `~/.local/state/jarvis/qualification/binary-pairing-20261206`. `live-calibration-extension/result.json` holds the calibration overlap. `heldout-v2/frozen.sha256` identifies the separately sealed evaluation. reuse of a failure case is a regression check. keep subsequent treatment acceptance on newly frozen cases.

resolved when the real pairing role meets the desired-link and forbidden-pair criteria on an independent set and its cost fits foreground headroom. the new test must record search results separately from model decisions.
