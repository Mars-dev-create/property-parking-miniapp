"""Add Person master data, protected phones and room bindings.

Revision ID: 20260811_0007
Revises: 20260811_0006
Create Date: 2026-08-11
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260811_0007"
down_revision: str | None = "20260811_0006"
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
    op.create_unique_constraint(
        "uq_rooms_tenant_community_id",
        "rooms",
        ["tenant_id", "community_id", "id"],
    )
    op.create_table(
        "persons",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("name", sa.String(length=80), nullable=False),
        sa.Column("note_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "char_length(name) BETWEEN 1 AND 80",
            name="ck_persons_person_name",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_persons_person_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_persons_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_persons"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_persons_tenant_id_id"),
    )
    op.create_index("ix_persons_tenant_id", "persons", ["tenant_id"])
    op.create_index("ix_persons_tenant_name", "persons", ["tenant_id", "name"])

    op.create_table(
        "person_phones",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("phone_hash", sa.String(length=64), nullable=False),
        sa.Column("phone_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("phone_type", sa.String(length=20), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "char_length(phone_hash) = 64 AND phone_hash ~ '^[0-9a-f]{64}$'",
            name="ck_person_phones_person_phone_hash",
        ),
        sa.CheckConstraint(
            "phone_type IN ('mobile', 'home', 'work', 'other')",
            name="ck_person_phones_person_phone_type",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_person_phones_person_phone_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "person_id"],
            ["persons.tenant_id", "persons.id"],
            name="fk_person_phones_tenant_person_persons",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_person_phones"),
    )
    op.create_index("ix_person_phones_tenant_id", "person_phones", ["tenant_id"])
    op.create_index("ix_person_phones_person_id", "person_phones", ["person_id"])
    op.create_index(
        "ix_person_phones_person_status",
        "person_phones",
        ["person_id", "status"],
    )
    op.create_index(
        "ix_person_phones_tenant_hash",
        "person_phones",
        ["tenant_id", "phone_hash"],
    )
    op.create_index(
        "uq_person_phones_one_primary_active",
        "person_phones",
        ["person_id"],
        unique=True,
        postgresql_where=sa.text("is_primary AND status = 'active' AND deleted_at IS NULL"),
    )

    op.create_table(
        "room_person_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("person_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(length=24), nullable=False),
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
            "relation_type IN ('primary_owner', 'co_owner', 'tenant', 'contact')",
            name="ck_room_person_bindings_room_person_binding_relation_type",
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'import', 'invitation', 'self_claim')",
            name="ck_room_person_bindings_room_person_binding_source",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_room_person_bindings_room_person_binding_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND ended_at IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL)",
            name="ck_room_person_bindings_room_person_binding_end_state",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_person_bindings_scope_room_rooms",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "person_id"],
            ["persons.tenant_id", "persons.id"],
            name="fk_room_person_bindings_tenant_person_persons",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_member_id"],
            ["group_members.id"],
            name="fk_room_person_bindings_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_room_person_bindings"),
    )
    op.create_index(
        "ix_room_person_bindings_tenant_id",
        "room_person_bindings",
        ["tenant_id"],
    )
    op.create_index(
        "ix_room_person_bindings_community_id",
        "room_person_bindings",
        ["community_id"],
    )
    op.create_index("ix_room_person_bindings_room_id", "room_person_bindings", ["room_id"])
    op.create_index(
        "ix_room_person_bindings_person_id",
        "room_person_bindings",
        ["person_id"],
    )
    op.create_index(
        "ix_room_person_bindings_reviewed_by_member_id",
        "room_person_bindings",
        ["reviewed_by_member_id"],
    )
    op.create_index(
        "ix_room_person_bindings_room_status",
        "room_person_bindings",
        ["room_id", "status"],
    )
    op.create_index(
        "ix_room_person_bindings_person_status",
        "room_person_bindings",
        ["person_id", "status"],
    )
    op.create_index(
        "uq_room_person_bindings_active_person",
        "room_person_bindings",
        ["room_id", "person_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_room_person_bindings_one_primary_owner",
        "room_person_bindings",
        ["room_id"],
        unique=True,
        postgresql_where=sa.text(
            "relation_type = 'primary_owner' AND status = 'active' AND deleted_at IS NULL"
        ),
    )


def downgrade() -> None:
    op.drop_table("room_person_bindings")
    op.drop_table("person_phones")
    op.drop_table("persons")
    op.drop_constraint("uq_rooms_tenant_community_id", "rooms", type_="unique")
