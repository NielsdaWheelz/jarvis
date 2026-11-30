# older chat rows can stay stale on android

the chat token uses the newest message's time and id and the row count.
filing an older attachment or withdrawing its source grant can leave all
three unchanged. android re-reads retained pages on a changed presence
response or resume. an open phone can keep showing the former control
until either event. the source endpoint checks the current grant on access.

the browser now rechecks exposed older message ids on its foreground
poll when the host advertises that read. an installed browser with 513
messages reproduced the stale file and grant independently. both refreshed
on the next poll, with the same token, selected text and scroll position.
a retained browser on a previous release uses that host's existing reads.

resolved when an open android conversation reflects both changes in exposed
older rows through the normal refresh cycle, including after returning to
the conversation, while preserving scroll, selection and shown receipts.
