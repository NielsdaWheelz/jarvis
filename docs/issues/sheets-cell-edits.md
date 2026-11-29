# jarvis can find a spreadsheet and cannot edit its cells

on november 29, 2026, `drive.search` found the owner's editable quote spreadsheet. the registered jarvis tools can edit google docs, but have no operation to read or update spreadsheet cells. the owner asked to record supplier prices and comments. the attempted metadata read through a separate codex app aborted before a result. no sheet write was recorded.

close when jarvis can read the intended cells in an existing workbook, apply scoped price and comment updates, and verify the values by reading them back. preserve surrounding formulas and formatting. a failed read of a supplier's terms must leave that supplier's figures unresolved. [registered tools](../../src/jarvis/definitions.py)
