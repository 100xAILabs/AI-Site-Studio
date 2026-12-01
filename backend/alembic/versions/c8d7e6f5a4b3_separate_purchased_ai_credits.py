"""Track purchased AI credits separately from expiring plan credits.

Revision ID: c8d7e6f5a4b3
Revises: b7c6d5e4f3a2
Create Date: 2026-11-30
"""

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "c8d7e6f5a4b3"
down_revision: Union[str, None] = "b7c6d5e4f3a2"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    user_columns = {column["name"] for column in inspector.get_columns("users")}
    if "purchased_ai_credits" not in user_columns:
        op.add_column(
            "users",
            sa.Column(
                "purchased_ai_credits",
                sa.Integer(),
                nullable=False,
                server_default="0",
            ),
        )

    # Preserve already purchased, currently available credits. Existing single
    # balance records cannot show whether a partial remainder came from a plan
    # or a top-up, so cap the backfill at both the paid total and current balance.
    users = sa.table(
        "users",
        sa.column("id"),
        sa.column("ai_credits"),
        sa.column("purchased_ai_credits"),
    )
    purchased_by_user = {}
    if "orders" in inspector.get_table_names():
        order_columns = {column["name"] for column in inspector.get_columns("orders")}
        metadata_col = (
            "metadata"
            if "metadata" in order_columns
            else ("extra_metadata" if "extra_metadata" in order_columns else None)
        )
        if metadata_col is not None:
            orders = sa.table(
                "orders",
                sa.column("user_id"),
                sa.column("status"),
                sa.column(metadata_col),
            )
            for user_id, order_status, metadata in bind.execute(
                sa.select(orders.c.user_id, orders.c.status, getattr(orders.c, metadata_col))
            ).yield_per(500):
                if str(order_status).lower() != "completed":
                    continue
                if isinstance(metadata, str):
                    try:
                        import json

                        metadata = json.loads(metadata)
                    except (TypeError, ValueError):
                        continue
                if not isinstance(metadata, dict) or metadata.get("type") != "ai_credits":
                    continue
                try:
                    credits = max(0, int(metadata.get("credits_to_add") or 0))
                except (TypeError, ValueError):
                    continue
                purchased_by_user[user_id] = purchased_by_user.get(user_id, 0) + credits

    for user_id, balance in bind.execute(
        sa.select(users.c.id, users.c.ai_credits)
    ).yield_per(500):
        paid_balance = min(max(0, int(balance or 0)), purchased_by_user.get(user_id, 0))
        bind.execute(
            sa.update(users)
            .where(users.c.id == user_id)
            .values(purchased_ai_credits=paid_balance)
        )

    # Historic settlement paths varied by seller and payment processor. Mark
    # prior rows for reconciliation so an old destination/route transfer is not
    # accidentally paid a second time after this migration.
    for table_name in ("payments", "creator_earnings"):
        if table_name not in inspector.get_table_names():
            continue
        columns = {column["name"] for column in inspector.get_columns(table_name)}
        if "settlement_mode" not in columns:
            op.add_column(
                table_name,
                sa.Column("settlement_mode", sa.String(length=20), nullable=False, server_default="legacy"),
            )


def downgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    for table_name in ("creator_earnings", "payments"):
        if table_name in inspector.get_table_names():
            columns = {column["name"] for column in inspector.get_columns(table_name)}
            if "settlement_mode" in columns:
                op.drop_column(table_name, "settlement_mode")
    if "purchased_ai_credits" in {column["name"] for column in inspector.get_columns("users")}:
        op.drop_column("users", "purchased_ai_credits")
