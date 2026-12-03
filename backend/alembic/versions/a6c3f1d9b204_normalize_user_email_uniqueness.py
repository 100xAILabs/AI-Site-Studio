"""Normalize account email addresses and enforce case-insensitive uniqueness.

Revision ID: a6c3f1d9b204
Revises: f9b8a7c6d5e4
Create Date: 2026-12-03
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "a6c3f1d9b204"
down_revision: Union[str, None] = "f9b8a7c6d5e4"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    bind = op.get_bind()
    duplicate = bind.execute(sa.text(
        "SELECT lower(trim(email)) FROM users GROUP BY lower(trim(email)) HAVING count(*) > 1 LIMIT 1"
    )).first()
    if duplicate:
        raise RuntimeError(
            "Cannot normalize user emails: case-insensitive duplicates exist. Resolve those accounts before retrying this migration."
        )
    op.execute(sa.text("UPDATE users SET email = lower(trim(email)) WHERE email <> lower(trim(email))"))
    op.execute(sa.text(
        "CREATE UNIQUE INDEX uq_users_email_normalized ON users (lower(trim(email)))"
    ))


def downgrade() -> None:
    op.execute(sa.text("DROP INDEX IF EXISTS uq_users_email_normalized"))
