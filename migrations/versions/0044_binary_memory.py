"""Replace chronological compaction with the binary subject projection."""

from pathlib import Path

from alembic import op

revision = "0044"
down_revision = "0042"
branch_labels = None
depends_on = None


def upgrade() -> None:
    schema = Path(__file__).resolve().parents[1] / "binary_memory_0044.sql"
    op.get_bind().exec_driver_sql(
        schema.read_text(), execution_options={"no_parameters": True}
    )


def downgrade() -> None:
    raise RuntimeError("restore the matched pre-cutover database and reader")
