# one failed vector can hold later pairing decisions

a failed embedding leaves its root eligible. a later no-partner decision waits for every eligible root to have a vector. one failed job can therefore hold many later decisions and block the historical rebuild while the original text remains readable.

the december 6 postgres probe failed the oldest vector five times. the other two leaves indexed, and both no-partner decisions stayed pending. retrying only the failed vector let both settle. the receipt is `~/.local/state/jarvis/qualification/binary-pairing-20261206/review-poisoned-embedding-01/poisoned-root.json`.

resolve when a failed vector has an explicit, isolated repair path and later pairing jobs can make progress while search accurately reports the missing coverage. keep the cutover check explicit about any outstanding failure.
