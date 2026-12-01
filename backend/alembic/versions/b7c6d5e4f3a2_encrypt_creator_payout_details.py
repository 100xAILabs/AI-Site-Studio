"""Encrypt creator payout JSON values in place.

Revision ID: b7c6d5e4f3a2
Revises: a1b2c3d4e5f6
Create Date: 2026-11-27
"""

from typing import Sequence, Union
import json

import sqlalchemy as sa
from alembic import op

from app.core.security import decrypt_oauth_token, encrypt_oauth_token


revision: str = "b7c6d5e4f3a2"
down_revision: Union[str, None] = "a1b2c3d4e5f6"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    users = sa.table(
        "users",
        sa.column("id"),
        sa.column("creator_payout_details", sa.JSON()),
    )
    rows = bind.execute(
        sa.select(users.c.id, users.c.creator_payout_details).where(
            users.c.creator_payout_details.is_not(None)
        )
    )
    for user_id, details in rows:
        if details is None or (isinstance(details, str) and details.startswith("v1:")):
            continue
        serialized = json.dumps(details, separators=(",", ":"), ensure_ascii=False)
        encrypted = encrypt_oauth_token(serialized)
        bind.execute(
            sa.update(users)
            .where(users.c.id == user_id)
            .values(creator_payout_details=encrypted)
        )


def downgrade() -> None:
    bind = op.get_bind()
    users = sa.table(
        "users",
        sa.column("id"),
        sa.column("creator_payout_details", sa.JSON()),
    )
    rows = bind.execute(
        sa.select(users.c.id, users.c.creator_payout_details).where(
            users.c.creator_payout_details.is_not(None)
        )
    )
    for user_id, details in rows:
        if not isinstance(details, str) or not details.startswith("v1:"):
            continue
        decrypted = json.loads(decrypt_oauth_token(details))
        bind.execute(
            sa.update(users)
            .where(users.c.id == user_id)
            .values(creator_payout_details=decrypted)
        )
