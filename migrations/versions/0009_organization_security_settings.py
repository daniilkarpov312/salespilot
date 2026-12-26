"""Add organization security settings.

Revision ID: 0009_organization_security_settings
Revises: 0008_pipeline_stage_requirements
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_organization_security_settings"
down_revision = "0008_pipeline_stage_requirements"
branch_labels = None
depends_on = None


def upgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("organizations")}
    if "security_settings" not in columns:
        op.add_column(
            "organizations",
            sa.Column("security_settings", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        )


def downgrade() -> None:
    columns = {item["name"] for item in sa.inspect(op.get_bind()).get_columns("organizations")}
    if "security_settings" in columns:
        op.drop_column("organizations", "security_settings")
