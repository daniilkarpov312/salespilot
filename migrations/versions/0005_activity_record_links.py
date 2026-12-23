"""Link audit events to deal, task and target-user records for row-level visibility.

Revision ID: 0005_activity_record_links
Revises: 0004_bigint_money
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_activity_record_links"
down_revision = "0004_bigint_money"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    columns = {item["name"] for item in sa.inspect(bind).get_columns("activities")}
    for name in ("deal_id", "task_id", "target_user_id"):
        if name not in columns:
            # Nullable application-managed references keep this additive for
            # legacy SQLite databases with unnamed existing foreign keys.
            op.add_column("activities", sa.Column(name, sa.Integer(), nullable=True))

    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("activities")}
    for name in ("deal_id", "task_id", "target_user_id"):
        index_name = f"ix_activities_{name}"
        if index_name not in indexes:
            op.create_index(index_name, "activities", [name])

def downgrade() -> None:
    bind = op.get_bind()
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("activities")}
    for name in ("target_user_id", "task_id", "deal_id"):
        index_name = f"ix_activities_{name}"
        if index_name in indexes:
            op.drop_index(index_name, table_name="activities")
    columns = {item["name"] for item in sa.inspect(bind).get_columns("activities")}
    for name in ("target_user_id", "task_id", "deal_id"):
        if name in columns:
            op.drop_column("activities", name)
