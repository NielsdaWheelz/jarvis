"""Keep unaffected agent actions readable across the request hard cut."""

from alembic import op

revision = "0043"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Old answer actions are opaque archives. Other tools never used the
    # native request id stored as a null member in their shared capture.
    op.execute("""
        UPDATE action
        SET execution_contract =
            execution_contract #- '{agent_target,managed_request_id}'
        WHERE tool_name <> 'agent.answer'
          AND execution_contract->'agent_target' ? 'managed_request_id';

        UPDATE action
        SET result = result #- '{tool_result,value,interactionId}'
                            #- '{tool_result,value,responseMode}'
        WHERE tool_name IN ('agent.send', 'agent.action')
          AND result#>'{tool_result,value}' ?| ARRAY['interactionId','responseMode'];
    """)


def downgrade() -> None:
    raise RuntimeError("restore the pre-migration backup")
