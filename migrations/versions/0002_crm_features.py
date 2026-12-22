"""Add evolving CRM fields and tables.

Revision ID: 0002_crm_features
Revises: 0001_initial
"""
from alembic import op
import sqlalchemy as sa

revision = "0002_crm_features"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())

    if "organizations" in tables and "pipeline_stages" not in _columns("organizations"):
        op.add_column(
            "organizations",
            sa.Column(
                "pipeline_stages",
                sa.JSON(),
                nullable=False,
                server_default=sa.text(
                    '\'[{"key":"new","label":"Новый"},{"key":"contacted","label":"Связались"},{"key":"negotiation","label":"Переговоры"},{"key":"proposal","label":"Предложение"},{"key":"won","label":"Успешно"},{"key":"lost","label":"Проиграно"}]\''
                ),
            ),
        )

    if "users" in tables:
        columns = _columns("users")
        if "timezone" not in columns:
            op.add_column("users", sa.Column("timezone", sa.String(64), nullable=False, server_default="UTC"))
        if "daily_digest_enabled" not in columns:
            op.add_column("users", sa.Column("daily_digest_enabled", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "daily_digest_time" not in columns:
            op.add_column("users", sa.Column("daily_digest_time", sa.String(5), nullable=False, server_default="09:00"))
        if "last_digest_date" not in columns:
            op.add_column("users", sa.Column("last_digest_date", sa.Date(), nullable=True))

    if "memberships" in tables:
        unique_constraints = sa.inspect(bind).get_unique_constraints("memberships")
        has_membership_unique = any(
            constraint.get("column_names") == ["user_id", "organization_id"]
            for constraint in unique_constraints
        )
        if not has_membership_unique:
            with op.batch_alter_table("memberships") as batch_op:
                batch_op.create_unique_constraint(
                    "uq_membership_user_organization", ["user_id", "organization_id"]
                )

    if "tasks" in tables:
        task_indexes = {index["name"] for index in sa.inspect(bind).get_indexes("tasks")}
        if "ix_tasks_due_at" not in task_indexes:
            op.create_index("ix_tasks_due_at", "tasks", ["due_at"])

    if "clients" in tables:
        columns = _columns("clients")
        additions = (
            ("contact_name", sa.String(160)),
            ("tax_id", sa.String(20)),
            ("address", sa.String(255)),
            ("industry", sa.String(120)),
            ("source", sa.String(80)),
            ("city", sa.String(100)),
        )
        for name, column_type in additions:
            if name not in columns:
                op.add_column("clients", sa.Column(name, column_type, nullable=True))

    if "deals" in tables and "closed_at" not in _columns("deals"):
        op.add_column("deals", sa.Column("closed_at", sa.DateTime(timezone=True), nullable=True))
    if "deals" in tables:
        op.execute("UPDATE deals SET closed_at = created_at WHERE stage = 'won' AND closed_at IS NULL")

    if "tasks" in tables and "reminded_at" not in _columns("tasks"):
        op.add_column("tasks", sa.Column("reminded_at", sa.DateTime(timezone=True), nullable=True))
    if "tasks" in tables:
        task_columns = _columns("tasks")
        if "recurrence_rule" not in task_columns:
            op.add_column(
                "tasks",
                sa.Column("recurrence_rule", sa.String(16), nullable=False, server_default="none"),
            )
        if "recurrence_until" not in task_columns:
            op.add_column("tasks", sa.Column("recurrence_until", sa.Date(), nullable=True))

    if "sales_targets" not in tables:
        op.create_table(
            "sales_targets",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
            sa.Column("period_start", sa.Date(), nullable=False),
            sa.Column("period_end", sa.Date(), nullable=False),
            sa.Column("amount_target_minor", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("deals_target", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("organization_id", "user_id", "period_start", name="uq_sales_target_period"),
        )
        op.create_index("ix_sales_targets_organization_id", "sales_targets", ["organization_id"])
        op.create_index("ix_sales_targets_user_id", "sales_targets", ["user_id"])

    if "message_templates" not in tables:
        op.create_table(
            "message_templates",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
            sa.Column("title", sa.String(120), nullable=False),
            sa.Column("body", sa.Text(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        )
        op.create_index("ix_message_templates_organization_id", "message_templates", ["organization_id"])
        op.create_index("ix_message_templates_created_by_user_id", "message_templates", ["created_by_user_id"])


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if "organizations" in tables and "pipeline_stages" in _columns("organizations"):
        op.drop_column("organizations", "pipeline_stages")
    if "message_templates" in tables:
        op.drop_table("message_templates")
    if "sales_targets" in tables:
        op.drop_table("sales_targets")
    if "tasks" in tables:
        task_columns = _columns("tasks")
        if "recurrence_until" in task_columns:
            op.drop_column("tasks", "recurrence_until")
        if "recurrence_rule" in task_columns:
            op.drop_column("tasks", "recurrence_rule")
        if "reminded_at" in task_columns:
            op.drop_column("tasks", "reminded_at")
    if "deals" in tables and "closed_at" in _columns("deals"):
        op.drop_column("deals", "closed_at")
    if "clients" in tables:
        columns = _columns("clients")
        for name in ("city", "source", "industry", "address", "tax_id", "contact_name"):
            if name in columns:
                op.drop_column("clients", name)
    if "users" in tables:
        columns = _columns("users")
        for name in ("last_digest_date", "daily_digest_time", "daily_digest_enabled", "timezone"):
            if name in columns:
                op.drop_column("users", name)
