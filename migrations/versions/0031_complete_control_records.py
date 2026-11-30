"""Require every control to carry its kind, sequence and targets."""

from alembic import op

revision = "0031"
down_revision = "0030"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        ALTER TABLE message
            DROP CONSTRAINT ck_message_control,
            ADD CONSTRAINT ck_message_control CHECK ((
                (control_kind IS NULL AND control_sequence IS NULL
                    AND control_targets IS NULL)
                OR (control_kind IN ('stop', 'pause', 'resume')
                    AND control_sequence > 0 AND control_targets IS NOT NULL)
            ) IS TRUE)
    """)


def downgrade() -> None:
    raise RuntimeError("control records require forward repair")
