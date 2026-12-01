# provider standing approval for the enrolled google account

open · 2026-11-30. jarvis has delegated authority for its classified workspace
operations. google evaluates its own approval policy on each call. the enrolled
production grant is a consumer gmail account, so workspace administrator rules
cannot supply a permanent grant for it. [approval policy](https://developers.google.com/workspace/guides/mcp-elicitation#when_approvals_are_requested) · [administrator controls](https://knowledge.workspace.google.com/admin/apps/control-which-apps-access-google-workspace-data#manage-ai-agent-access-user-review)

google offers user-selected saved approval for matching calls from the same agent
when policy permits. its supported scopes include the tool, the resource, the
audience and the resource owner. saved approvals expire after 90 days. trashing
still requires a choice on each call. google currently offers no user inventory or
revocation of saved tool approvals. workspace administrators can allow eligible
activities for managed accounts by organization, organizational unit or
configuration group. [offered choices](https://developers.google.com/workspace/guides/mcp-elicitation#approval_choices_reference) · [expiry and management](https://developers.google.com/workspace/guides/configure-mcp-servers#known_issues)

read-only inspection of production found four recorded standing-choice
selections for gmail reads and one one-time calendar selection. the host records
the choice before continuing the provider call, so those rows establish what
the owner selected. current provider-side activation and expiry remain unverified.

resolve standing approval for eligible operations when the enrolled account has
an applicable google-supported policy without a time limit. verify matching
unattended reads and authorized writes on disposable resources. confirm that
the host still excludes owner-only mail sending and calendar actions involving
others. existing-event mutations also require a provider-enforced participant
condition. [host authority](../decisions/0134-google-workspace-catchup.md) · [calendar qualification](calendar-participant-race.md)
