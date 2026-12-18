"""Restore archived parking map draft and publication tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260829_0039"
down_revision: str | None = "20260829_0038"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "parking_maps",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("ledger_id", sa.Uuid(), nullable=False),
        sa.Column("floor_no", sa.String(length=32), nullable=False),
        sa.Column("zone_code", sa.String(length=32), nullable=True),
        sa.Column("zone_key", sa.String(length=32), server_default=sa.text("''"), nullable=False),
        sa.Column("accuracy", sa.String(length=20), nullable=False),
        sa.Column("current_published_version_id", sa.Uuid(), nullable=True),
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
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.CheckConstraint(
            "accuracy IN ('visual', 'calibrated', 'cad')",
            name=op.f("ck_parking_maps_parking_map_accuracy"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_parking_maps_tenant_id_tenants"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "ledger_id"],
            ["parking_ledgers.tenant_id", "parking_ledgers.community_id", "parking_ledgers.id"],
            name=op.f("fk_parking_maps_scope_ledger"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parking_maps")),
        sa.UniqueConstraint("tenant_id", "community_id", "id", name="uq_parking_maps_scope_id"),
    )
    op.create_index(op.f("ix_parking_maps_tenant_id"), "parking_maps", ["tenant_id"])
    op.create_index(op.f("ix_parking_maps_community_id"), "parking_maps", ["community_id"])
    op.create_index(op.f("ix_parking_maps_ledger_id"), "parking_maps", ["ledger_id"])
    op.create_index(
        "uq_parking_maps_ledger_floor_zone",
        "parking_maps",
        ["ledger_id", "floor_no", "zone_key"],
        unique=True,
    )

    op.create_table(
        "parking_map_drafts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("map_id", sa.Uuid(), nullable=False),
        sa.Column("base_published_version_id", sa.Uuid(), nullable=True),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("document_hash", sa.String(length=64), nullable=False),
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
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_parking_map_drafts_tenant_id_tenants"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "map_id"],
            ["parking_maps.tenant_id", "parking_maps.community_id", "parking_maps.id"],
            name=op.f("fk_parking_map_drafts_scope_map"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parking_map_drafts")),
        sa.UniqueConstraint("map_id", name="uq_parking_map_drafts_map_id"),
    )
    op.create_index(op.f("ix_parking_map_drafts_tenant_id"), "parking_map_drafts", ["tenant_id"])
    op.create_index(
        op.f("ix_parking_map_drafts_community_id"), "parking_map_drafts", ["community_id"]
    )
    op.create_index(op.f("ix_parking_map_drafts_map_id"), "parking_map_drafts", ["map_id"])

    op.create_table(
        "parking_map_versions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("map_id", sa.Uuid(), nullable=False),
        sa.Column("version_no", sa.Integer(), nullable=False),
        sa.Column("document", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("document_hash", sa.String(length=64), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("published_by", sa.Uuid(), nullable=False),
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
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_parking_map_versions_tenant_id_tenants"),
        ),
        sa.ForeignKeyConstraint(
            ["published_by"],
            ["user_profiles.id"],
            name=op.f("fk_parking_map_versions_published_by_user_profiles"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "map_id"],
            ["parking_maps.tenant_id", "parking_maps.community_id", "parking_maps.id"],
            name=op.f("fk_parking_map_versions_scope_map"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parking_map_versions")),
        sa.UniqueConstraint(
            "tenant_id", "community_id", "id", name="uq_parking_map_versions_scope_id"
        ),
        sa.UniqueConstraint("map_id", "version_no", name="uq_parking_map_versions_map_version"),
    )
    op.create_index(
        op.f("ix_parking_map_versions_tenant_id"), "parking_map_versions", ["tenant_id"]
    )
    op.create_index(
        op.f("ix_parking_map_versions_community_id"), "parking_map_versions", ["community_id"]
    )
    op.create_index(op.f("ix_parking_map_versions_map_id"), "parking_map_versions", ["map_id"])
    op.create_foreign_key(
        op.f("fk_parking_maps_current_published_version_id_versions"),
        "parking_maps",
        "parking_map_versions",
        ["current_published_version_id"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_parking_maps_current_published_version_id_versions"),
        "parking_maps",
        type_="foreignkey",
    )
    op.drop_index(op.f("ix_parking_map_versions_map_id"), table_name="parking_map_versions")
    op.drop_index(op.f("ix_parking_map_versions_community_id"), table_name="parking_map_versions")
    op.drop_index(op.f("ix_parking_map_versions_tenant_id"), table_name="parking_map_versions")
    op.drop_table("parking_map_versions")
    op.drop_index(op.f("ix_parking_map_drafts_map_id"), table_name="parking_map_drafts")
    op.drop_index(op.f("ix_parking_map_drafts_community_id"), table_name="parking_map_drafts")
    op.drop_index(op.f("ix_parking_map_drafts_tenant_id"), table_name="parking_map_drafts")
    op.drop_table("parking_map_drafts")
    op.drop_index("uq_parking_maps_ledger_floor_zone", table_name="parking_maps")
    op.drop_index(op.f("ix_parking_maps_ledger_id"), table_name="parking_maps")
    op.drop_index(op.f("ix_parking_maps_community_id"), table_name="parking_maps")
    op.drop_index(op.f("ix_parking_maps_tenant_id"), table_name="parking_maps")
    op.drop_table("parking_maps")
