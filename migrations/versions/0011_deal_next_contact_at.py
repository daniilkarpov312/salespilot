"""Add a dedicated next-contact timestamp to deals.

Revision ID: 0011_deal_next_contact_at
Revises: 0010_backfill_lost_closed_at
"""
from alembic import op
import sqlalchemy as sa

revision = "0011_deal_next_contact_at"
down_revision = "0010_backfill_lost_closed_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if "deals" not in sa.inspect(bind).get_table_names():
        return
    columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
    if "next_contact_at" not in columns:
        op.add_column("deals", sa.Column("next_contact_at", sa.DateTime(timezone=True), nullable=True))
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("deals")}
    if "ix_deals_next_contact_at" not in indexes:
        op.create_index("ix_deals_next_contact_at", "deals", ["next_contact_at"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    if "deals" not in sa.inspect(bind).get_table_names():
        return
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("deals")}
    if "ix_deals_next_contact_at" in indexes:
        op.drop_index("ix_deals_next_contact_at", table_name="deals")
    columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
    if "next_contact_at" in columns:
        op.drop_column("deals", "next_contact_at")
