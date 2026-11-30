"""Recorded Workspace operations used by home projections and source citations."""

from typing import Any

from sqlalchemy import Select, String, select
from sqlalchemy import cast as sql_cast

from jarvis.db import native_invocation, read_position

# Stored action revisions select the projection used when the proposal was made.
HISTORICAL = "historical"
WORKSPACE = "workspace"
PROPOSAL_REVISIONS = {
    "gmail.send_draft": {
        "4ebffb8d6ed82661932d49685968712ae828764402ccac680986268762aeabbc": HISTORICAL
    },
    "calendar.create_event": {
        "2857d94f3bf3cfbb502d409c98d8b9ee0afcb9441a3ecb94c027eaa288c2c768": HISTORICAL,
        "32afd8da1299d2ac73ba1e2b20f46a014ac5894fdbf53df37a4fbc01b6c9b2e3": WORKSPACE,
    },
    "calendar.update_event": {
        "8e3b990f0d5f258920a3d9a44ebf420a6cdfd80f273f398b63d5a41f0a0e0bdb": HISTORICAL,
        "b9798096175c2ab7b6594c0ba80b356dca6f6ebf20c15be118a35f838b8ced04": WORKSPACE,
    },
    "calendar.delete_event": {
        "3c0230b9dc2b9e94080c24d6df117fa439322cbd0266c1746ecf6806e0dbfafe": HISTORICAL,
        "e0d74b90971d2b75e7925f80f1915bc8f91ca8649809b3e6752ff0470a6ac7c0": WORKSPACE,
    },
    "gmail.discard_draft": {
        "ae4bfd899ba2d1ee070f0820032540146ccee5ec0e23573ab034049b230df712": WORKSPACE
    },
    "drive.create": {
        "8f24be6ec80add86ed451289e990db903794080e598223e11207607d857f43d1": WORKSPACE
    },
    "drive.copy": {
        "fd659b9d7f9edeb8443f16eb4babf8ed78c28bf7a7a03b7e33fc84037206f27a": WORKSPACE
    },
    "drive.revise": {
        "c0bb32c2f566a904827e0403f79861c8e3354cfa09e1355fcd58b6ba1e2e43a4": WORKSPACE
    },
    "docs.update": {
        "1fca67a73d3300aa22e817276663c2480bd6d180b50bd2fbe6dd55c43533a9eb": WORKSPACE
    },
}


def original_workspace_reads(grant_id: str) -> Select[Any]:
    """Completed original reads, including those with lost replies."""
    return (
        select(
            native_invocation.c.id,
            native_invocation.c.tool_id,
            native_invocation.c.proposal["arguments"].label("arguments"),
            read_position.c.result["value"].label("value"),
        )
        .join(
            read_position,
            read_position.c.position
            == "native-invocation:" + sql_cast(native_invocation.c.id, String),
        )
        .where(
            native_invocation.c.validation == "accepted",
            native_invocation.c.frozen_contract["effect"].as_string() == "Read",
            read_position.c.state == "completed",
            read_position.c.contract["tool_id"].as_string()
            == native_invocation.c.tool_id,
            read_position.c.contract["workspace_grant_id"].as_string() == grant_id,
        )
    )


def workspace_read_receipts(
    grant_id: str, *, require_success: bool = True
) -> Select[Any]:
    """A recorded reply at its own native read position on this grant."""
    receipts = original_workspace_reads(grant_id).where(
        native_invocation.c.reply_recorded_at.is_not(None),
        native_invocation.c.read_position == read_position.c.position,
        native_invocation.c.reply_receipt["type"].as_string() == "tool_result_ref",
        native_invocation.c.reply_receipt["result_ref"].as_string()
        == read_position.c.position,
    )
    if require_success:
        return receipts.where(
            native_invocation.c.reply_receipt["success"].as_boolean().is_(True),
            read_position.c.result["type"].as_string() == "Success",
        )
    return receipts
