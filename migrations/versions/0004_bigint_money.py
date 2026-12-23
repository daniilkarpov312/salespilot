"""Store monetary amounts in 64-bit integer columns.

Revision ID: 0004_bigint_money
Revises: 0003_client_followups
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_bigint_money"
down_revision = "0003_client_followups"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("deals") as batch_op:
        batch_op.alter_column(
            "amount_minor",
            existing_type=sa.Integer(),
            type_=sa.BigInteger(),
            existing_nullable=False,
        )
    with op.batch_alter_table("sales_targets") as batch_op:
        batch_op.alter_column(
            "amount_target_minor",
            existing_type=sa.Integer(),
            type_=sa.BigInteger(),
            existing_nullable=False,
            existing_server_default="0",
        )


def downgrade() -> None:
    with op.batch_alter_table("sales_targets") as batch_op:
        batch_op.alter_column(
            "amount_target_minor",
            existing_type=sa.BigInteger(),
            type_=sa.Integer(),
            existing_nullable=False,
            existing_server_default="0",
        )
    with op.batch_alter_table("deals") as batch_op:
        batch_op.alter_column(
            "amount_minor",
            existing_type=sa.BigInteger(),
            type_=sa.Integer(),
            existing_nullable=False,
        )
