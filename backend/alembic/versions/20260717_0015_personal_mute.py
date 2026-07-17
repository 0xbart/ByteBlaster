"""user_mutes: personal, time-limited per-user mute

Revision ID: 0015
Revises: 0014
Create Date: 2026-07-17

"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0015"
down_revision: Union[str, None] = "0014"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "user_mutes",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "muter_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "muted_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("muter_user_id", "muted_user_id", name="uq_user_mute"),
        sa.CheckConstraint("muter_user_id <> muted_user_id", name="ck_user_mutes_not_self"),
    )
    op.create_index("ix_user_mutes_muter", "user_mutes", ["muter_user_id"])


def downgrade() -> None:
    op.drop_index("ix_user_mutes_muter", table_name="user_mutes")
    op.drop_table("user_mutes")
