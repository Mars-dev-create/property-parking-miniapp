"""add parking subject and vehicle relationship history

Revision ID: 20260813_0023
Revises: 20260813_0022
Create Date: 2026-08-13 23:58:00
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0023"
down_revision: str | None = "20260813_0022"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _history_columns() -> list[sa.Column]:
    return [
        sa.Column("reviewed_by_member_id", sa.Uuid(), nullable=False),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ended_reason", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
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


def _common_constraints(prefix: str) -> list[sa.Constraint]:
    return [
        sa.CheckConstraint(
            "source IN ('manual', 'import')",
            name=f"ck_{prefix}_{prefix.removesuffix('s')}_source",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name=f"ck_{prefix}_{prefix.removesuffix('s')}_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL "
            "AND ended_at > started_at AND char_length(ended_reason) BETWEEN 2 AND 500)",
            name=f"ck_{prefix}_{prefix.removesuffix('s')}_end_state",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id", "space_id"],
            [
                "parking_spaces.tenant_id",
                "parking_spaces.community_id",
                "parking_spaces.ledger_id",
                "parking_spaces.id",
            ],
            name=f"fk_{prefix}_scope_space_parking_spaces",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_member_id"],
            ["group_members.id"],
            name=f"fk_{prefix}_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=f"pk_{prefix}"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name=f"uq_{prefix}_scope_id",
        ),
    ]


def upgrade() -> None:
    op.add_column(
        "parking_spaces",
        sa.Column(
            "manually_adjusted",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )
    op.create_table(
        "parking_subject_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("space_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(length=24), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
        *_history_columns(),
        sa.CheckConstraint(
            "relation_type IN ('owner', 'tenant', 'user', 'contact')",
            name="ck_parking_subject_bindings_parking_subject_binding_relation_type",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_parking_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        *_common_constraints("parking_subject_bindings"),
    )
    for column_name in (
        "tenant_id",
        "community_id",
        "ledger_id",
        "space_id",
        "subject_id",
        "reviewed_by_member_id",
    ):
        op.create_index(
            f"ix_parking_subject_bindings_{column_name}",
            "parking_subject_bindings",
            [column_name],
        )
    op.create_index(
        "ix_parking_subject_bindings_space_status",
        "parking_subject_bindings",
        ["space_id", "status"],
    )
    op.create_index(
        "ix_parking_subject_bindings_subject_status",
        "parking_subject_bindings",
        ["subject_id", "status"],
    )
    op.create_index(
        "uq_parking_subject_bindings_active_subject",
        "parking_subject_bindings",
        ["space_id", "subject_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_parking_subject_bindings_active_primary",
        "parking_subject_bindings",
        ["space_id"],
        unique=True,
        postgresql_where=sa.text("is_primary AND status = 'active' AND deleted_at IS NULL"),
    )

    op.create_table(
        "parking_vehicle_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("space_id", sa.Uuid(), nullable=False),
        sa.Column("vehicle_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(length=20), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
        *_history_columns(),
        sa.CheckConstraint(
            "relation_type IN ('resident', 'tenant', 'visitor', 'other')",
            name="ck_parking_vehicle_bindings_parking_vehicle_binding_relation_type",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "vehicle_id"],
            ["vehicles.tenant_id", "vehicles.id"],
            name="fk_parking_vehicle_bindings_tenant_vehicle_vehicles",
            ondelete="RESTRICT",
        ),
        *_common_constraints("parking_vehicle_bindings"),
    )
    for column_name in (
        "tenant_id",
        "community_id",
        "ledger_id",
        "space_id",
        "vehicle_id",
        "reviewed_by_member_id",
    ):
        op.create_index(
            f"ix_parking_vehicle_bindings_{column_name}",
            "parking_vehicle_bindings",
            [column_name],
        )
    op.create_index(
        "ix_parking_vehicle_bindings_space_status",
        "parking_vehicle_bindings",
        ["space_id", "status"],
    )
    op.create_index(
        "ix_parking_vehicle_bindings_vehicle_status",
        "parking_vehicle_bindings",
        ["vehicle_id", "status"],
    )
    op.create_index(
        "uq_parking_vehicle_bindings_active_vehicle",
        "parking_vehicle_bindings",
        ["space_id", "vehicle_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_parking_vehicle_bindings_active_primary_vehicle",
        "parking_vehicle_bindings",
        ["vehicle_id"],
        unique=True,
        postgresql_where=sa.text("is_primary AND status = 'active' AND deleted_at IS NULL"),
    )


def downgrade() -> None:
    op.drop_table("parking_vehicle_bindings")
    op.drop_table("parking_subject_bindings")
    op.drop_column("parking_spaces", "manually_adjusted")
