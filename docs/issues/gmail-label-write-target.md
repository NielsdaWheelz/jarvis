# gmail label updates can escape cross-route admission

open · 2026-11-29. a postgres fixture queued two `gmail.update_label` actions in the same conversation and account, one per route. the inputs shared a `labelId` and supplied different names. the action store compared their full arguments. the retained self-mode catalog lists the operation. its input schema and the effect of these arguments at google remain unverified.

confirm the enrolled connector’s label identifier and namespace. verify that an unresolved update blocks another update of the same label in both route orders and admits updates to a different label. preserve the existing main-to-main policy.
