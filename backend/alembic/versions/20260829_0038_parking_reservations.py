"""Restore archived parking reservation records on the current parking model."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260829_0038"
down_revision: str | None = "20260828_0037"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "parking_reservations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("parking_space_id", sa.Uuid(), nullable=False),
        sa.Column("reserved_for", sa.String(length=100), nullable=False),
        sa.Column("contact", sa.String(length=100), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "status", sa.String(length=20), server_default=sa.text("'active'"), nullable=False
        ),
        sa.Column("reason", sa.String(length=240), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("cancelled_by", sa.Uuid(), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('active', 'cancelled', 'completed', 'expired')",
            name=op.f("ck_parking_reservations_parking_reservation_status"),
        ),
        sa.CheckConstraint(
            "ends_at > starts_at",
            name=op.f("ck_parking_reservations_parking_reservation_period"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name=op.f("fk_parking_reservations_tenant_id_tenants"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name=op.f("fk_parking_reservations_scope_communities"),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "parking_space_id"],
            ["parking_spaces.tenant_id", "parking_spaces.community_id", "parking_spaces.id"],
            name=op.f("fk_parking_reservations_scope_space"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"],
            ["user_profiles.id"],
            name=op.f("fk_parking_reservations_created_by_user_profiles"),
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["cancelled_by"],
            ["user_profiles.id"],
            name=op.f("fk_parking_reservations_cancelled_by_user_profiles"),
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_parking_reservations")),
    )
    op.create_index(
        op.f("ix_parking_reservations_tenant_id"),
        "parking_reservations",
        ["tenant_id"],
    )
    op.create_index(
        op.f("ix_parking_reservations_community_id"),
        "parking_reservations",
        ["community_id"],
    )
    op.create_index(
        op.f("ix_parking_reservations_parking_space_id"),
        "parking_reservations",
        ["parking_space_id"],
    )
    op.create_index(
        op.f("uq_parking_reservations_space_active"),
        "parking_reservations",
        ["parking_space_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.create_index(
        op.f("ix_parking_reservations_scope_space_status"),
        "parking_reservations",
        ["tenant_id", "community_id", "parking_space_id", "status"],
    )


def downgrade() -> None:
    op.drop_index(
        op.f("ix_parking_reservations_scope_space_status"), table_name="parking_reservations"
    )
    op.drop_index(op.f("uq_parking_reservations_space_active"), table_name="parking_reservations")
    op.drop_index(
        op.f("ix_parking_reservations_parking_space_id"), table_name="parking_reservations"
    )
    op.drop_index(op.f("ix_parking_reservations_community_id"), table_name="parking_reservations")
    op.drop_index(op.f("ix_parking_reservations_tenant_id"), table_name="parking_reservations")
    op.drop_table("parking_reservations")
