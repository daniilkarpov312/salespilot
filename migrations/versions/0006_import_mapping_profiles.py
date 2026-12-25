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
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "import_mapping_profiles" not in tables:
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

    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("import_mapping_profiles")}
    for name, column in (
        ("ix_import_mapping_profiles_organization_id", "organization_id"),
        ("ix_import_mapping_profiles_created_by_user_id", "created_by_user_id"),
    ):
        if name not in indexes:
            op.create_index(name, "import_mapping_profiles", [column])


def downgrade() -> None:
    bind = op.get_bind()
    if "import_mapping_profiles" not in sa.inspect(bind).get_table_names():
        return
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("import_mapping_profiles")}
    for name in ("ix_import_mapping_profiles_created_by_user_id", "ix_import_mapping_profiles_organization_id"):
        if name in indexes:
            op.drop_index(name, table_name="import_mapping_profiles")
    op.drop_table("import_mapping_profiles")
