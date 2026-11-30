"""Install the immutable 0030 schema in a provisioned, empty database."""

import os
from pathlib import Path

from alembic import op
from sqlalchemy import text

revision = "0030"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    config = op.get_context().config
    connection = op.get_bind()
    if config.attributes["occupied_before_migration"]:
        raise RuntimeError("fresh schema requires an empty provisioned database")
    vector = connection.scalar(
        text("""
        SELECT extversion FROM pg_extension
        WHERE extname = 'vector' AND extnamespace = 'public'::regnamespace
    """)
    )
    if vector != "0.8.6":
        raise RuntimeError("fresh schema requires pgvector 0.8.6 in public")
    admit = config.attributes.get("admit_jarvis_lane")
    if admit is None:
        from jarvis.memory_config import MemoryConfig

        declaration = os.environ.get("JARVIS_MEMORY_CONFIG_PATH")
        if not declaration:
            raise RuntimeError("fresh schema requires JARVIS_MEMORY_CONFIG_PATH")
        admit = MemoryConfig.load(Path(declaration)).jarvis_admitted
    schema = Path(__file__).resolve().parents[1] / "schema_0030.sql"
    connection.exec_driver_sql(
        schema.read_text(), execution_options={"no_parameters": True}
    )
    if admit:
        connection.exec_driver_sql("""
            INSERT INTO memory_lane
                (machine, account, provider, activated_at, last_inventory_at)
            VALUES ('devbox', 'jarvis', 'jarvis', CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
        """)


def downgrade() -> None:
    raise RuntimeError("fresh schema requires forward repair")
