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

NAMING_CONVENTION = {
    "ix": "ix_%(column_0_label)s",
    "uq": "uq_%(table_name)s_%(column_0_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s_%(referred_table_name)s",
    "pk": "pk_%(table_name)s",
}


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {item["name"] for item in inspector.get_columns("activities")}
    missing_deal = "deal_id" not in columns
    missing_task = "task_id" not in columns
    missing_target = "target_user_id" not in columns

    if bind.dialect.name == "sqlite" and (missing_deal or missing_task or missing_target):
        # SQLite cannot ALTER TABLE to add a foreign-key constraint directly.
        # Alembic batch mode safely rebuilds the table and preserves its data.
        with op.batch_alter_table(
            "activities", recreate="always", naming_convention=NAMING_CONVENTION
        ) as batch_op:
            if missing_deal:
                batch_op.add_column(
                    sa.Column(
                        "deal_id", sa.Integer(),
                        sa.ForeignKey("deals.id", name="fk_activities_deal_id_deals", ondelete="SET NULL"),
                        nullable=True,
                    )
                )
            if missing_task:
                batch_op.add_column(
                    sa.Column(
                        "task_id", sa.Integer(),
                        sa.ForeignKey("tasks.id", name="fk_activities_task_id_tasks", ondelete="SET NULL"),
                        nullable=True,
                    )
                )
            if missing_target:
                batch_op.add_column(
                    sa.Column(
                        "target_user_id", sa.Integer(),
                        sa.ForeignKey("users.id", name="fk_activities_target_user_id_users", ondelete="SET NULL"),
                        nullable=True,
                    )
                )
    else:
        if missing_deal:
            op.add_column(
                "activities",
                sa.Column(
                    "deal_id", sa.Integer(),
                    sa.ForeignKey("deals.id", ondelete="SET NULL", name="fk_activities_deal_id_deals"),
                    nullable=True,
                ),
            )
        if missing_task:
            op.add_column(
                "activities",
                sa.Column(
                    "task_id", sa.Integer(),
                    sa.ForeignKey("tasks.id", ondelete="SET NULL", name="fk_activities_task_id_tasks"),
                    nullable=True,
                ),
            )
        if missing_target:
            op.add_column(
                "activities",
                sa.Column(
                    "target_user_id", sa.Integer(),
                    sa.ForeignKey("users.id", ondelete="SET NULL"),
                    nullable=True,
                ),
            )

    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("activities")}
    if "ix_activities_deal_id" not in indexes:
        op.create_index("ix_activities_deal_id", "activities", ["deal_id"])
    if "ix_activities_task_id" not in indexes:
        op.create_index("ix_activities_task_id", "activities", ["task_id"])
    if "ix_activities_target_user_id" not in indexes:
        op.create_index("ix_activities_target_user_id", "activities", ["target_user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("activities")}
    if "ix_activities_task_id" in indexes:
        op.drop_index("ix_activities_task_id", table_name="activities")
    if "ix_activities_deal_id" in indexes:
        op.drop_index("ix_activities_deal_id", table_name="activities")
    if "ix_activities_target_user_id" in indexes:
        op.drop_index("ix_activities_target_user_id", table_name="activities")
    columns = {item["name"] for item in sa.inspect(bind).get_columns("activities")}
    drop_task = "task_id" in columns
    drop_deal = "deal_id" in columns
    drop_target = "target_user_id" in columns
    if bind.dialect.name == "sqlite" and (drop_task or drop_deal or drop_target):
        with op.batch_alter_table(
            "activities", recreate="always", naming_convention=NAMING_CONVENTION
        ) as batch_op:
            if drop_task:
                batch_op.drop_column("task_id")
            if drop_deal:
                batch_op.drop_column("deal_id")
            if drop_target:
                batch_op.drop_column("target_user_id")
    else:
        if drop_task:
            op.drop_column("activities", "task_id")
        if drop_deal:
            op.drop_column("activities", "deal_id")
        if drop_target:
            op.drop_column("activities", "target_user_id")
