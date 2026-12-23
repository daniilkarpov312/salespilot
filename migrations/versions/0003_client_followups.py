"""Add scheduled client follow-up reminders.

Revision ID: 0003_client_followups
Revises: 0002_crm_features
"""
from alembic import op
import sqlalchemy as sa

revision = "0003_client_followups"
down_revision = "0002_crm_features"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("clients")}
    if "next_contact_at" not in columns:
        op.add_column("clients", sa.Column("next_contact_at", sa.DateTime(timezone=True), nullable=True))
    if "contact_reminded_at" not in columns:
        op.add_column("clients", sa.Column("contact_reminded_at", sa.DateTime(timezone=True), nullable=True))
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("clients")}
    if "ix_clients_next_contact_at" not in indexes:
        op.create_index("ix_clients_next_contact_at", "clients", ["next_contact_at"])


def downgrade() -> None:
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("clients")}
    if "ix_clients_next_contact_at" in indexes:
        op.drop_index("ix_clients_next_contact_at", table_name="clients")
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("clients")}
    if "contact_reminded_at" in columns:
        op.drop_column("clients", "contact_reminded_at")
    if "next_contact_at" in columns:
        op.drop_column("clients", "next_contact_at")
