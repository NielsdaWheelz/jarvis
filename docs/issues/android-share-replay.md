# android can append a restored share twice

one share can occupy two draft slots if the process dies after the manifest
commits and before the receiver opens chat and finishes. the receiver remembers
it started in a viewmodel. the draft owns the bytes but does not identify the
delivery that appended them.

on an api 36 emulator, share a 1 mib file from another app's private provider
with a temporary read grant. pause navigation after the manifest commits, kill
the receiver process and reopen its task from recents. both copies retain the
original digest under one draft id. the normal control completes with one copy.

if android saved activity state before the commit, the same activity record
and its saved identifier return. killing the foreground receiver before any
save leaves an empty task. reopening its card creates a new activity record
with a null bundle and the original readable file. the drills widened the
publication-to-navigation interval. they do not establish incidence.

close when one restoration cannot silently append twice, deliberate identical
shares remain independent and both overlapping shares retain their caller
results and grants. a restored share must respect a draft already sent or
discarded.
