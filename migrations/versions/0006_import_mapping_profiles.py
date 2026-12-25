"""Organization-wide reusable client import mappings.

Revision ID: 0006_import_mapping_profiles
Revises: 0005_activity_record_links
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_import_mapping_profiles"
down_revision = "0005_activity_record_links"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "import_mapping_profiles",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("created_by_user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("mapping", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("organization_id", "name", name="uq_import_profile_organization_name"),
    )
    op.create_index("ix_import_mapping_profiles_organization_id", "import_mapping_profiles", ["organization_id"])
    op.create_index("ix_import_mapping_profiles_created_by_user_id", "import_mapping_profiles", ["created_by_user_id"])


def downgrade() -> None:
    op.drop_index("ix_import_mapping_profiles_created_by_user_id", table_name="import_mapping_profiles")
    op.drop_index("ix_import_mapping_profiles_organization_id", table_name="import_mapping_profiles")
    op.drop_table("import_mapping_profiles")
