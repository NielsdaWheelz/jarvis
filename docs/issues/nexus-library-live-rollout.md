# nexus library production cut pending

observed december 1, 2026. jarvis serves `016f123c` at `0039`. nexus web
and api serve `b06f509d4` at `0349`. deploying the merged pair moves nexus
authored writing from format 7 to 8 and wire 26 to 28. the android app and
firefox capture need the matching wire.

the signed android candidates and nexus server artifacts are staged. the
samsung's known usb transport was absent, so its local format-7 writing queue
could not be observed. confirm all writing queues are empty and close the old
writers before migration. mozilla rejected the unlisted signed extension upload
with 403 until the account holder accepts its current developer terms. use the
normal signing lane after acceptance. mint work and library grants from the
same signed-in production owner account.

jarvis `f8fde49a` is the `0040` prerequisite for `d7f1b181` at `0041`.
both pinned backup readers restored populated databases at their exact schema.
the nexus release coordinator reopens its own services after migration.
the stopped jarvis import must therefore run with the owner’s nexus clients
closed. keep the pre-cut backups and compare the exact restored and live import
manifests. the normal nexus release recovery moves forward after migration.

close after both deployments and signed client upgrades. verify the independent
readback of the imported todos, the active account and grant tier, and a live
jarvis search, passage reopen and filing. evidence and candidate hashes are
under `~/.local/state/nexus-library/` on macbook.

[jarvis](https://github.com/NielsdaWheelz/jarvis/pull/392) ·
[recovery readers](https://github.com/NielsdaWheelz/jarvis/pull/393) ·
[nexus](https://github.com/NielsdaWheelz/nexus-web/pull/1195) ·
[installed clients](https://github.com/NielsdaWheelz/nexus-web/pull/1196)
