"""Add independent sales pipelines and assign legacy deals to the default pipeline.

Revision ID: 0007_independent_pipelines
Revises: 0006_import_mapping_profiles
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_independent_pipelines"
down_revision = "0006_import_mapping_profiles"
branch_labels = None
depends_on = None

DEFAULT_STAGES = [
    {"key": "new", "label": "Новый"},
    {"key": "contacted", "label": "Связались"},
    {"key": "negotiation", "label": "Переговоры"},
    {"key": "proposal", "label": "Предложение"},
    {"key": "won", "label": "Успешно"},
    {"key": "lost", "label": "Проиграно"},
]


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "pipelines" not in tables:
        op.create_table(
            "pipelines",
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("name", sa.String(length=100), nullable=False),
            sa.Column("stages", sa.JSON(), nullable=False),
            sa.Column("is_default", sa.Boolean(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.UniqueConstraint("organization_id", "name", name="uq_pipeline_organization_name"),
        )
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("pipelines")}
    if "ix_pipelines_organization_id" not in indexes:
        op.create_index("ix_pipelines_organization_id", "pipelines", ["organization_id"])

    columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
    if "pipeline_id" not in columns:
        if bind.dialect.name == "sqlite":
            with op.batch_alter_table("deals", recreate="always") as batch:
                batch.add_column(sa.Column("pipeline_id", sa.Integer(), nullable=True))
                batch.create_foreign_key(
                    "fk_deals_pipeline_id_pipelines", "pipelines",
                    ["pipeline_id"], ["id"], ondelete="SET NULL",
                )
        else:
            op.add_column(
                "deals",
                sa.Column(
                    "pipeline_id", sa.Integer(),
                    sa.ForeignKey("pipelines.id", ondelete="SET NULL", name="fk_deals_pipeline_id_pipelines"),
                    nullable=True,
                ),
            )
    deal_indexes = {item["name"] for item in sa.inspect(bind).get_indexes("deals")}
    if "ix_deals_pipeline_id" not in deal_indexes:
        op.create_index("ix_deals_pipeline_id", "deals", ["pipeline_id"])

    organizations = bind.execute(sa.text("SELECT id, pipeline_stages FROM organizations")).mappings().all()
    for organization in organizations:
        existing = bind.execute(
            sa.text("SELECT id FROM pipelines WHERE organization_id = :org_id AND is_default = true LIMIT 1"),
            {"org_id": organization["id"]},
        ).first()
        if existing:
            pipeline_id = existing[0]
        else:
            raw_stages = organization["pipeline_stages"]
            if isinstance(raw_stages, str):
                try:
                    import json
                    raw_stages = json.loads(raw_stages)
                except (TypeError, ValueError):
                    raw_stages = None
            stages = raw_stages if isinstance(raw_stages, list) and raw_stages else DEFAULT_STAGES
            result = bind.execute(
                sa.text(
                    "INSERT INTO pipelines (organization_id, name, stages, is_default, created_at) "
                    "VALUES (:org_id, :name, :stages, :is_default, CURRENT_TIMESTAMP)"
                ),
                {
                    "org_id": organization["id"],
                    "name": "Основная",
                    "stages": sa.JSON().bind_processor(bind.dialect)(stages) if sa.JSON().bind_processor(bind.dialect) else stages,
                    "is_default": True,
                },
            )
            pipeline_id = result.lastrowid
            if pipeline_id is None:
                pipeline_id = bind.execute(
                    sa.text("SELECT id FROM pipelines WHERE organization_id = :org_id AND name = 'Основная'"),
                    {"org_id": organization["id"]},
                ).scalar_one()
        bind.execute(
            sa.text("UPDATE deals SET pipeline_id = :pipeline_id WHERE organization_id = :org_id AND pipeline_id IS NULL"),
            {"pipeline_id": pipeline_id, "org_id": organization["id"]},
        )


def downgrade() -> None:
    bind = op.get_bind()
    if "deals" in sa.inspect(bind).get_table_names():
        indexes = {item["name"] for item in sa.inspect(bind).get_indexes("deals")}
        if "ix_deals_pipeline_id" in indexes:
            op.drop_index("ix_deals_pipeline_id", table_name="deals")
        columns = {item["name"] for item in sa.inspect(bind).get_columns("deals")}
        if "pipeline_id" in columns:
            # SQLite cannot DROP COLUMN when the column participates in a
            # foreign-key constraint. Batch mode recreates the table safely.
            with op.batch_alter_table(
                "deals", recreate="always" if bind.dialect.name == "sqlite" else "auto"
            ) as batch:
                batch.drop_constraint("fk_deals_pipeline_id_pipelines", type_="foreignkey")
                batch.drop_column("pipeline_id")
    if "pipelines" in sa.inspect(bind).get_table_names():
        indexes = {item["name"] for item in sa.inspect(bind).get_indexes("pipelines")}
        if "ix_pipelines_organization_id" in indexes:
            op.drop_index("ix_pipelines_organization_id", table_name="pipelines")
        op.drop_table("pipelines")
