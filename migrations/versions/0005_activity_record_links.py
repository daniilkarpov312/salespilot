"""Link audit events to deal and task records for row-level visibility.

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
    if "deal_id" not in columns:
        op.add_column(
            "activities",
            sa.Column("deal_id", sa.Integer(), sa.ForeignKey("deals.id", ondelete="SET NULL"), nullable=True),
        )
    if "task_id" not in columns:
        op.add_column(
            "activities",
            sa.Column("task_id", sa.Integer(), sa.ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True),
        )
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("activities")}
    if "ix_activities_deal_id" not in indexes:
        op.create_index("ix_activities_deal_id", "activities", ["deal_id"])
    if "ix_activities_task_id" not in indexes:
        op.create_index("ix_activities_task_id", "activities", ["task_id"])


def downgrade() -> None:
    bind = op.get_bind()
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("activities")}
    if "ix_activities_task_id" in indexes:
        op.drop_index("ix_activities_task_id", table_name="activities")
    if "ix_activities_deal_id" in indexes:
        op.drop_index("ix_activities_deal_id", table_name="activities")
    columns = {item["name"] for item in sa.inspect(bind).get_columns("activities")}
    if "task_id" in columns:
        op.drop_column("activities", "task_id")
    if "deal_id" in columns:
        op.drop_column("activities", "deal_id")
