# subscriber chat records an owner wait when main asks to continue

the optional personal acp route calls `publish_product(..., interactive=True)`. when main returns `disposition="continue"`, publication changes the input to `waiting/owner_input`. this attributes a dependency to the owner that the model did not declare. the subscriber runner selects a queued turn with a pending owner input. removing the conversion alone would leave a pending input with a settled turn.

evidence is from [publication](../../src/jarvis/native_publication.py) and [subscriber turn selection](../../src/jarvis/antigravity_personal.py). runtime reproduction is pending. close when a fixed acp finish choosing continuation produces an ordinary eligible continuation across restart, preserves prior receipts and records an owner wait only when the model chooses one. this is separate from [0135](../decisions/0135-terminal-outcomes-and-failure-attribution.md).
