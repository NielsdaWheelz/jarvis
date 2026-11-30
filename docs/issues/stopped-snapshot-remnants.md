# private remnants after an interrupted stopped snapshot retirement

older releases moved a superseded stopped copy into a random directory under its committed receipt. a kill during removal can leave a database dump and private state there. a disposable linux replay at `96d664c` left `.retired-snapshot-*/snapshot/database.dump` after the same handoff and a later qualified handoff both completed. installed extent is unknown.

current custody retries its own `retired-snapshot` directory. for a historical remnant, identify the exact older committed receipt, match its saved `snapshot.json` to the nested `SNAPSHOT.json`, and verify that a newer served, qualified stopped copy survives. obtain owner approval for that specific superseded snapshot before disposal. retain ambiguous or partial copies for inspection. close this issue when the owner has accounted for the historical directories on the installed host.
