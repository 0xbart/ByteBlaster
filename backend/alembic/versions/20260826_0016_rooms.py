"""rooms: multi-room support (rooms, room_memberships, room-scoped sounds/categories/tags/plays)

Revision ID: 0016
Revises: 0015
Create Date: 2026-08-26

Ships atomically with the backend code that knows about room_id — there is no
rolling-deploy window here (single-worker office deployment, same assumption
as services/global_mute.py). Old backend code inserting into categories/tags
without room_id would violate the new NOT NULL constraint the moment this
migration lands, so migration + backend deploy happen together.

Existing global admin/mutemaster/banmaster users are mapped to the equivalent
room role in the new default "General" room, so nobody's moderation power
silently disappears on migration day. This mapping wasn't explicitly
requested — flagging it here for review.
"""
from __future__ import annotations

from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = "0016"
down_revision: Union[str, None] = "0015"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # --- 1. New tables -----------------------------------------------------
    op.create_table(
        "rooms",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(20), nullable=False),
        sa.Column("is_default", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column(
            "created_by_user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("uq_rooms_name_lower", "rooms", [sa.text("lower(name)")], unique=True)

    op.create_table(
        "room_memberships",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("room_id", sa.Integer(), sa.ForeignKey("rooms.id", ondelete="CASCADE"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("role", sa.String(16), nullable=False, server_default="member"),
        sa.Column(
            "joined_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.UniqueConstraint("room_id", "user_id", name="uq_room_membership"),
    )
    op.create_index("ix_room_memberships_user", "room_memberships", ["user_id"])

    # --- 2. Seed the default "General" room --------------------------------
    conn = op.get_bind()
    general_id = conn.execute(
        sa.text(
            "INSERT INTO rooms (name, is_default, created_at) "
            "VALUES ('General', true, now()) RETURNING id"
        )
    ).scalar_one()

    # --- 3. Nullable room_id columns on existing tables ---------------------
    op.add_column("users", sa.Column("active_room_id", sa.Integer(), nullable=True))
    op.add_column("categories", sa.Column("room_id", sa.Integer(), nullable=True))
    op.add_column("tags", sa.Column("room_id", sa.Integer(), nullable=True))
    op.add_column("sounds", sa.Column("room_id", sa.Integer(), nullable=True))
    op.add_column("plays", sa.Column("room_id", sa.Integer(), nullable=True))

    # --- 4. Backfill ---------------------------------------------------------
    conn.execute(sa.text("UPDATE categories SET room_id = :rid"), {"rid": general_id})
    conn.execute(sa.text("UPDATE tags SET room_id = :rid"), {"rid": general_id})
    conn.execute(sa.text("UPDATE sounds SET room_id = :rid"), {"rid": general_id})
    conn.execute(sa.text("UPDATE plays SET room_id = :rid"), {"rid": general_id})
    conn.execute(sa.text("UPDATE users SET active_room_id = :rid"), {"rid": general_id})
    conn.execute(
        sa.text(
            """
            INSERT INTO room_memberships (room_id, user_id, role, joined_at)
            SELECT :rid, id,
                   CASE
                       WHEN is_admin THEN 'admin'
                       WHEN is_mutemaster THEN 'mutemaster'
                       WHEN is_banmaster THEN 'kickmaster'
                       ELSE 'member'
                   END,
                   now()
              FROM users
            """
        ),
        {"rid": general_id},
    )

    # --- 5. Drop old global uniqueness, add room-scoped constraints/FKs -----
    op.execute("ALTER TABLE categories DROP CONSTRAINT IF EXISTS categories_name_key")
    op.execute("ALTER TABLE tags DROP CONSTRAINT IF EXISTS tags_name_key")

    op.alter_column("categories", "room_id", nullable=False)
    op.alter_column("tags", "room_id", nullable=False)
    op.alter_column("sounds", "room_id", nullable=False)
    op.alter_column("plays", "room_id", nullable=False)

    op.create_foreign_key(
        "fk_users_active_room_id", "users", "rooms", ["active_room_id"], ["id"], ondelete="SET NULL"
    )
    op.create_foreign_key(
        "fk_categories_room_id", "categories", "rooms", ["room_id"], ["id"], ondelete="CASCADE"
    )
    op.create_foreign_key("fk_tags_room_id", "tags", "rooms", ["room_id"], ["id"], ondelete="CASCADE")
    op.create_foreign_key(
        "fk_sounds_room_id", "sounds", "rooms", ["room_id"], ["id"], ondelete="CASCADE"
    )
    op.create_foreign_key("fk_plays_room_id", "plays", "rooms", ["room_id"], ["id"], ondelete="CASCADE")

    op.create_unique_constraint("uq_categories_room_name", "categories", ["room_id", "name"])
    op.create_unique_constraint("uq_tags_room_name", "tags", ["room_id", "name"])
    op.create_index("ix_sounds_room_id", "sounds", ["room_id"])
    op.create_index("ix_plays_room_id", "plays", ["room_id"])


def downgrade() -> None:
    op.drop_index("ix_plays_room_id", table_name="plays")
    op.drop_index("ix_sounds_room_id", table_name="sounds")
    op.drop_constraint("uq_tags_room_name", "tags", type_="unique")
    op.drop_constraint("uq_categories_room_name", "categories", type_="unique")

    op.drop_constraint("fk_plays_room_id", "plays", type_="foreignkey")
    op.drop_constraint("fk_sounds_room_id", "sounds", type_="foreignkey")
    op.drop_constraint("fk_tags_room_id", "tags", type_="foreignkey")
    op.drop_constraint("fk_categories_room_id", "categories", type_="foreignkey")
    op.drop_constraint("fk_users_active_room_id", "users", type_="foreignkey")

    op.drop_column("plays", "room_id")
    op.drop_column("sounds", "room_id")
    op.drop_column("tags", "room_id")
    op.drop_column("categories", "room_id")
    op.drop_column("users", "active_room_id")

    op.create_unique_constraint("tags_name_key", "tags", ["name"])
    op.create_unique_constraint("categories_name_key", "categories", ["name"])

    op.drop_index("ix_room_memberships_user", table_name="room_memberships")
    op.drop_table("room_memberships")
    op.drop_index("uq_rooms_name_lower", table_name="rooms")
    op.drop_table("rooms")
