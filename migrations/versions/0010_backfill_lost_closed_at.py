"""Backfill close timestamps for historical lost deals from the audit trail.

Revision ID: 0010_backfill_lost_closed_at
Revises: 0009_org_security_settings
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_backfill_lost_closed_at"
down_revision = "0009_org_security_settings"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    if not {"deals", "activities"} <= tables:
        return
    bind.execute(sa.text(
        """
        UPDATE deals
        SET closed_at = (
            SELECT MAX(activities.created_at)
            FROM activities
            WHERE activities.deal_id = deals.id
              AND activities.organization_id = deals.organization_id
              AND activities.action = 'deal.stage_changed'
              AND activities.details LIKE '%переведена на этап lost%'
        )
        WHERE deals.stage = 'lost'
          AND deals.closed_at IS NULL
          AND EXISTS (
            SELECT 1
            FROM activities
            WHERE activities.deal_id = deals.id
              AND activities.organization_id = deals.organization_id
              AND activities.action = 'deal.stage_changed'
              AND activities.details LIKE '%переведена на этап lost%'
          )
        """
    ))


def downgrade() -> None:
    # Historical close timestamps are retained: reverting this data-only
    # backfill would require distinguishing them from real close timestamps.
    pass
