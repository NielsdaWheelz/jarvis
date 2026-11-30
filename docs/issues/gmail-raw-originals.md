# gmail raw originals can fail on messages with attachments

on november 29 the installed agent could read two messages with pdf attachments. requesting the original through google’s foreground interface produced a tool error without a specific reason or an approval prompt. one body-only original succeeded. the selected attachment download is now verified separately in production. the raw message is still needed for exact headers and mime structure. [production verification](../decisions/0134-google-workspace-catchup.md) · [google issue](https://issuetracker.google.com/issues/590816637)

close when the agent requests the raw original of a previously affected message through google’s foreground interface and the decoded mime contains the known attachment with matching bytes.
