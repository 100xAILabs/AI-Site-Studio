"""Add tenant, retention, and payment lookup indexes.

Revision ID: b7d4a2c8e610
Revises: a6c3f1d9b204
Create Date: 2026-12-03
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "b7d4a2c8e610"
down_revision: Union[str, None] = "a6c3f1d9b204"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, None] = None


def upgrade() -> None:
    bind = op.get_bind()
    duplicate_payment = bind.execute(sa.text(
        "SELECT gateway_payment_id FROM payments WHERE gateway_payment_id IS NOT NULL "
        "AND lower(CAST(status AS TEXT)) IN ('captured', 'paid', 'succeeded') "
        "GROUP BY gateway_payment_id HAVING count(*) > 1 LIMIT 1"
    )).first()
    if duplicate_payment:
        raise RuntimeError("Cannot add captured payment idempotency index: duplicate gateway payment IDs exist.")

    for name, table, column in (
        ("ix_order_items_order_id", "order_items", "order_id"),
        ("ix_order_items_template_id", "order_items", "template_id"),
        ("ix_ai_history_created_at", "ai_history", "created_at"),
        ("ix_analytics_events_created_at", "analytics_events", "created_at"),
        ("ix_deployment_logs_timestamp", "deployment_logs", "timestamp"),
        ("ix_site_incidents_created_at", "site_incidents", "created_at"),
        ("ix_studio_builds_finished_at", "studio_builds", "finished_at"),
    ):
        op.execute(sa.text(f"CREATE INDEX IF NOT EXISTS {name} ON {table} ({column})"))

    if bind.dialect.name == "postgresql":
        enum_rows = bind.execute(sa.text(
            "SELECT enumlabel FROM pg_enum e "
            "JOIN pg_type t ON e.enumtypid = t.oid "
            "WHERE t.typname = 'paymentstatus'"
        )).scalars().all()
        captured_labels = [
            lbl for lbl in enum_rows
            if str(lbl).lower() in ("captured", "paid", "succeeded")
        ]
        if captured_labels:
            quoted = ", ".join(f"'{lbl}'" for lbl in captured_labels)
            op.execute(sa.text(
                "CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_captured_gateway_payment_id "
                f"ON payments (gateway_payment_id) WHERE gateway_payment_id IS NOT NULL AND status IN ({quoted})"
            ))
    else:
        op.execute(sa.text(
            "CREATE UNIQUE INDEX IF NOT EXISTS uq_payments_captured_gateway_payment_id "
            "ON payments (gateway_payment_id) WHERE gateway_payment_id IS NOT NULL "
            "AND lower(status) IN ('captured', 'paid', 'succeeded')"
        ))


def downgrade() -> None:
    op.execute(sa.text("DROP INDEX IF EXISTS uq_payments_captured_gateway_payment_id"))
    for name in (
        "ix_order_items_order_id",
        "ix_order_items_template_id",
        "ix_ai_history_created_at",
        "ix_analytics_events_created_at",
        "ix_deployment_logs_timestamp",
        "ix_site_incidents_created_at",
        "ix_studio_builds_finished_at",
    ):
        op.drop_index(name, if_exists=True)
