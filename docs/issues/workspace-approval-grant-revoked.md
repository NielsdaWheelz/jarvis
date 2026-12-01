# revoked google grants can hide unanswered approval cards

an offered approval belongs to the google grant that opened it. when that
grant is replaced or disconnected, jarvis hides the card and refuses a
response. the background runner selects approved cards and recovery selects
cards already being sent. an unanswered card from the superseded grant can
therefore leave a request waiting with no actionable card. owner stop can
close the unentered request. [approval handling](../../src/jarvis/workspace_consent.py)

resolve when an explicit, durable grant withdrawal ends the exact unentered
approval with a visible outcome. preserve approvals on the current grant
and evidence of any submission that may have reached google. verify with a
grant rotation, an outstanding card, and a separate current request.
