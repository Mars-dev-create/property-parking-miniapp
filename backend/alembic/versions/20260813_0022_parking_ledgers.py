"""add parking ledgers and authoritative parking spaces

Revision ID: 20260813_0022
Revises: 20260813_0021
Create Date: 2026-08-13 23:40:00
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260813_0022"
down_revision: str | None = "20260813_0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "parking_ledgers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("generation_mode", sa.String(length=16), nullable=False),
        sa.Column(
            "generation_config_json",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
        ),
        sa.Column("preview_fingerprint", sa.String(length=64), nullable=False),
        sa.Column("total_spaces", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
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
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 80",
            name=op.f("ck_parking_ledgers_parking_ledger_name"),
        ),
        sa.CheckConstraint(
            "generation_mode IN ('rules', 'explicit')",
            name=op.f("ck_parking_ledgers_parking_ledger_generation_mode"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'inactive', 'archived')",
            name=op.f("ck_parking_ledgers_parking_ledger_status"),
        ),
        sa.CheckConstraint(
            "total_spaces BETWEEN 0 AND 1000",
            name=op.f("ck_parking_ledgers_parking_ledger_total_spaces"),
        ),
        sa.CheckConstraint(
            "char_length(preview_fingerprint) = 64",
            name=op.f("ck_parking_ledgers_parking_ledger_preview_fingerprint"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_parking_ledgers_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_parking_ledgers_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parking_ledgers")),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_parking_ledgers_scope_id",
        ),
    )
    op.create_index(op.f("ix_parking_ledgers_tenant_id"), "parking_ledgers", ["tenant_id"])
    op.create_index(
        op.f("ix_parking_ledgers_community_id"),
        "parking_ledgers",
        ["community_id"],
    )
    op.create_index(
        "uq_parking_ledgers_scope_name_active",
        "parking_ledgers",
        ["tenant_id", "community_id", "name"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_parking_ledgers_scope_status",
        "parking_ledgers",
        ["tenant_id", "community_id", "status"],
    )

    op.create_table(
        "parking_spaces",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("space_no", sa.String(length=32), nullable=False),
        sa.Column("floor_label", sa.String(length=16), nullable=False),
        sa.Column("zone_name", sa.String(length=32), nullable=False),
        sa.Column("position_order", sa.Integer(), nullable=False),
        sa.Column("space_type", sa.String(length=20), nullable=False),
        sa.Column(
            "charging_enabled",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("mechanical_level", sa.String(length=12), nullable=True),
        sa.Column("parent_space_id", sa.Uuid(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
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
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "char_length(space_no) BETWEEN 1 AND 32",
            name=op.f("ck_parking_spaces_parking_space_number"),
        ),
        sa.CheckConstraint(
            "char_length(floor_label) BETWEEN 1 AND 16",
            name=op.f("ck_parking_spaces_parking_space_floor_label"),
        ),
        sa.CheckConstraint(
            "char_length(zone_name) BETWEEN 1 AND 32",
            name=op.f("ck_parking_spaces_parking_space_zone_name"),
        ),
        sa.CheckConstraint(
            "position_order BETWEEN 1 AND 1000",
            name=op.f("ck_parking_spaces_parking_space_position_order"),
        ),
        sa.CheckConstraint(
            "space_type IN ('normal', 'tandem', 'accessible', 'mechanical')",
            name=op.f("ck_parking_spaces_parking_space_type"),
        ),
        sa.CheckConstraint(
            "mechanical_level IS NULL OR mechanical_level IN ('upper', 'middle', 'lower')",
            name=op.f("ck_parking_spaces_parking_space_mechanical_level"),
        ),
        sa.CheckConstraint(
            "(space_type = 'mechanical' AND mechanical_level IS NOT NULL) OR "
            "(space_type <> 'mechanical' AND mechanical_level IS NULL)",
            name=op.f("ck_parking_spaces_parking_space_mechanical_state"),
        ),
        sa.CheckConstraint(
            "(space_type IN ('tandem', 'mechanical')) OR parent_space_id IS NULL",
            name=op.f("ck_parking_spaces_parking_space_parent_type"),
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'active', 'inactive', 'archived')",
            name=op.f("ck_parking_spaces_parking_space_status"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id"],
            [
                "parking_ledgers.tenant_id",
                "parking_ledgers.community_id",
                "parking_ledgers.id",
            ],
            name="fk_parking_spaces_scope_ledger",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id", "parent_space_id"],
            [
                "parking_spaces.tenant_id",
                "parking_spaces.community_id",
                "parking_spaces.ledger_id",
                "parking_spaces.id",
            ],
            name="fk_parking_spaces_scope_parent",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parking_spaces")),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "ledger_id",
            "id",
            name="uq_parking_spaces_scope_ledger_id",
        ),
    )
    op.create_index(op.f("ix_parking_spaces_tenant_id"), "parking_spaces", ["tenant_id"])
    op.create_index(
        op.f("ix_parking_spaces_community_id"),
        "parking_spaces",
        ["community_id"],
    )
    op.create_index(op.f("ix_parking_spaces_ledger_id"), "parking_spaces", ["ledger_id"])
    op.create_index(
        op.f("ix_parking_spaces_parent_space_id"),
        "parking_spaces",
        ["parent_space_id"],
    )
    op.create_index(
        "uq_parking_spaces_ledger_number_active",
        "parking_spaces",
        ["ledger_id", "space_no"],
        unique=True,
        postgresql_where=sa.text("deleted_at IS NULL"),
    )
    op.create_index(
        "ix_parking_spaces_ledger_layout",
        "parking_spaces",
        ["ledger_id", "floor_label", "zone_name", "position_order"],
    )


def downgrade() -> None:
    op.drop_table("parking_spaces")
    op.drop_table("parking_ledgers")
