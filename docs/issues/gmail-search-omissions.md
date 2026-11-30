# gmail search can omit mail visible to its owner

on november 29 the owner counted two conversations in a gmail search. jarvis sent the same query through google's unattended endpoint. google returned zero conversations, reported at least two omissions under `DATA_PROTECTION_POLICY`, and supplied no next page. the return email had opened directly in another read. google gave no rule specific to either message. [google's search contract](https://developers.google.com/workspace/gmail/api/reference/mcp/tools_list/search_threads)

check the same query, grant and search options through the approval-capable endpoint. record the number returned, any omissions and whether google requested an owner decision. close when the installed search returns both owner-visible conversations. [public google issue](https://issuetracker.google.com/issues/590238273)
