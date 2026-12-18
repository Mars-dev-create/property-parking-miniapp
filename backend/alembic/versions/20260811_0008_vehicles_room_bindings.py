"""Add protected Vehicle master data and room bindings.

Revision ID: 20260811_0008
Revises: 20260811_0007
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260811_0008"
down_revision: str | None = "20260811_0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def lifecycle_columns() -> list[sa.Column]:
    return [
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
    ]


def upgrade() -> None:
    op.create_table(
        "vehicles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("plate_number_hash", sa.String(length=64), nullable=False),
        sa.Column("plate_number_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("plate_color", sa.String(length=16), nullable=False),
        sa.Column("vehicle_type", sa.String(length=20), nullable=False),
        sa.Column("brand", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "char_length(plate_number_hash) = 64 AND plate_number_hash ~ '^[0-9a-f]{64}$'",
            name="ck_vehicles_vehicle_plate_number_hash",
        ),
        sa.CheckConstraint(
            "plate_color IN ('blue', 'yellow', 'green', 'white', 'black', 'other')",
            name="ck_vehicles_vehicle_plate_color",
        ),
        sa.CheckConstraint(
            "vehicle_type IN ('small_car', 'large_car', 'motorcycle', 'other')",
            name="ck_vehicles_vehicle_type",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_vehicles_vehicle_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_vehicles_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_vehicles"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_vehicles_tenant_id_id"),
    )
    op.create_index("ix_vehicles_tenant_id", "vehicles", ["tenant_id"])
    op.create_index(
        "uq_vehicles_tenant_plate_hash_active",
        "vehicles",
        ["tenant_id", "plate_number_hash"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )

    op.create_table(
        "room_vehicle_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(length=20), nullable=False),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
        sa.Column("reviewed_by_member_id", sa.Uuid(), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "relation_type IN ('resident', 'tenant', 'visitor', 'other')",
            name="ck_room_vehicle_bindings_room_vehicle_binding_relation_type",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_room_vehicle_bindings_room_vehicle_binding_status",
        ),
        sa.CheckConstraint(
            "source = 'manual'",
            name="ck_room_vehicle_bindings_room_vehicle_binding_source",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND ended_at IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL)",
            name="ck_room_vehicle_bindings_room_vehicle_binding_end_state",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_vehicle_bindings_scope_room_rooms",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "vehicle_id"],
            ["vehicles.tenant_id", "vehicles.id"],
            name="fk_room_vehicle_bindings_tenant_vehicle_vehicles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_member_id"],
            ["group_members.id"],
            name="fk_room_vehicle_bindings_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_room_vehicle_bindings"),
    )
    op.create_index(
        "ix_room_vehicle_bindings_tenant_id",
        "room_vehicle_bindings",
        ["tenant_id"],
    )
    op.create_index(
        "ix_room_vehicle_bindings_community_id",
        "room_vehicle_bindings",
        ["community_id"],
    )
    op.create_index(
        "ix_room_vehicle_bindings_room_id",
        "room_vehicle_bindings",
        ["room_id"],
    )
    op.create_index(
        "ix_room_vehicle_bindings_vehicle_id",
        "room_vehicle_bindings",
        ["vehicle_id"],
    )
    op.create_index(
        "ix_room_vehicle_bindings_reviewed_by_member_id",
        "room_vehicle_bindings",
        ["reviewed_by_member_id"],
    )
    op.create_index(
        "ix_room_vehicle_bindings_room_status",
        "room_vehicle_bindings",
        ["room_id", "status"],
    )
    op.create_index(
        "ix_room_vehicle_bindings_vehicle_status",
        "room_vehicle_bindings",
        ["vehicle_id", "status"],
    )
    op.create_index(
        "uq_room_vehicle_bindings_active_vehicle",
        "room_vehicle_bindings",
        ["room_id", "vehicle_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("room_vehicle_bindings")
    op.drop_table("vehicles")
