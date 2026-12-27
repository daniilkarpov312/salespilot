"""Track whether a deal follow-up reminder has been sent.

Revision ID: 0012_deal_followup_reminded_at
Revises: 0011_deal_next_contact_at
"""
from alembic import op
import sqlalchemy as sa

revision = "0012_deal_followup_reminded_at"
down_revision = "0011_deal_next_contact_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "deals" not in sa.inspect(bind).get_table_names():
        return
    columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
    if "next_contact_reminded_at" not in columns:
        op.add_column(
            "deals",
            sa.Column("next_contact_reminded_at", sa.DateTime(timezone=True), nullable=True),
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "deals" not in sa.inspect(bind).get_table_names():
        return
    columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
    if "next_contact_reminded_at" in columns:
        op.drop_column("deals", "next_contact_reminded_at")
