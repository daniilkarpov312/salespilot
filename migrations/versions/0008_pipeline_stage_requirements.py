"""Add configurable pipeline stage requirements and deal follow-up fields.

Revision ID: 0008_pipeline_stage_requirements
Revises: 0007_independent_pipelines
"""
from alembic import op
import sqlalchemy as sa

revision = "0008_pipeline_stage_requirements"
down_revision = "0007_independent_pipelines"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    pipeline_columns = {item["name"] for item in inspector.get_columns("pipelines")}
    if "stage_requirements" not in pipeline_columns:
        op.add_column(
            "pipelines",
            sa.Column("stage_requirements", sa.JSON(), nullable=False, server_default=sa.text("'{}'")),
        )

    deal_columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
    if "contact_person" not in deal_columns:
        op.add_column("deals", sa.Column("contact_person", sa.String(length=160), nullable=True))
    if "next_step" not in deal_columns:
        op.add_column("deals", sa.Column("next_step", sa.Text(), nullable=True))
    if "proposal_sent_at" not in deal_columns:
        op.add_column("deals", sa.Column("proposal_sent_at", sa.Date(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    deal_columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
    for name in ("proposal_sent_at", "next_step", "contact_person"):
        if name in deal_columns:
            op.drop_column("deals", name)
    pipeline_columns = {item["name"] for item in sa.inspect(bind).get_columns("pipelines")}
    if "stage_requirements" in pipeline_columns:
        op.drop_column("pipelines", "stage_requirements")
