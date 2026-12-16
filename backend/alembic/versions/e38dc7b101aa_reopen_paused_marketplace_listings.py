"""Restore marketplace listings paused solely by the former Extreme policy."""

from alembic import op
import sqlalchemy as sa

revision = "e38dc7b101aa"
down_revision = "c8d7e6f5a4b3"
branch_labels = None
depends_on = None


def upgrade():
    # Exact reason excludes administrative suspensions. Leave storefront-only inventory closed.
    op.execute(sa.text("""
        UPDATE templates SET status = 'PUBLISHED', rejection_reason = NULL
        WHERE is_marketplace IS TRUE AND is_deleted IS FALSE
          AND status = 'SUSPENDED'
          AND rejection_reason = 'Paused: Extreme subscription inactive. Reactivate Extreme to restore listing.'
          AND forked_from_template_id IS NULL AND template_origin = 'marketplace'
    """))


def downgrade():
    # Do not suspend live sales. The former policy is reapplied on the next plan change.
    pass
