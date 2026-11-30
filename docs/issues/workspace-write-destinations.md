# google writes can miss a shared destination

open · 2026-11-29. the workspace action store compares one recognized identifier per write. google drive accepts an optional `pregeneratedId` on `create_file` and `copy_file`. the matcher uses the full arguments for create and the source `fileId` for copy. two routes can therefore queue conflicting writes to the same named destination while the first is unsettled.

a postgres admission fixture queued two creates with the same pregenerated id and different titles. it also queued a docs update for the pending destination of a drive copy. archived google mcp tools/list schemas confirm the source, destination and document fields. the fixture made no google requests. `gmail.update_label` with a `labelId` also escaped host admission when other arguments changed. the operation appears in retained discovery, but its input schema still needs confirmation.

resolve by verifying each affected operation's writable resources against its connector schema, including namespace and account. exercise the same destination and distinct destinations in both route orders. keep ordinary creates without remote ids and the existing main-to-main policy working. determine source/read-only versus destination/write conflicts before widening what gets blocked.
