"""Replace Person master data with unified individual and organization Subjects.

Revision ID: 20260813_0015
Revises: 20260813_0014
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0015"
down_revision: str | None = "20260813_0014"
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
        "subjects",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("subject_type", sa.String(length=20), nullable=False),
        sa.Column("individual_name", sa.String(length=80), nullable=True),
        sa.Column("organization_name", sa.String(length=160), nullable=True),
        sa.Column("credit_code_hash", sa.String(length=64), nullable=True),
        sa.Column("credit_code_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("note_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "subject_type IN ('individual', 'organization')",
            name="ck_subjects_subject_type",
        ),
        sa.CheckConstraint(
            "(subject_type = 'individual' "
            "AND char_length(individual_name) BETWEEN 1 AND 80 "
            "AND organization_name IS NULL) "
            "OR (subject_type = 'organization' "
            "AND individual_name IS NULL "
            "AND char_length(organization_name) BETWEEN 1 AND 160)",
            name="ck_subjects_subject_name_shape",
        ),
        sa.CheckConstraint(
            "(credit_code_hash IS NULL AND credit_code_ciphertext IS NULL) "
            "OR (subject_type = 'organization' "
            "AND char_length(credit_code_hash) = 64 "
            "AND credit_code_hash ~ '^[0-9a-f]{64}$' "
            "AND credit_code_ciphertext IS NOT NULL)",
            name="ck_subjects_subject_credit_code_shape",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_subjects_subject_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_subjects_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subjects"),
        sa.UniqueConstraint("tenant_id", "id", name="uq_subjects_tenant_id_id"),
    )
    op.create_index("ix_subjects_tenant_id", "subjects", ["tenant_id"])
    op.create_index(
        "ix_subjects_tenant_individual_name",
        "subjects",
        ["tenant_id", "individual_name"],
    )
    op.create_index(
        "ix_subjects_tenant_organization_name",
        "subjects",
        ["tenant_id", "organization_name"],
    )
    op.create_index(
        "ix_subjects_tenant_credit_code_hash",
        "subjects",
        ["tenant_id", "credit_code_hash"],
    )
    op.create_index(
        "uq_subjects_tenant_credit_code_hash_active",
        "subjects",
        ["tenant_id", "credit_code_hash"],
        unique=True,
        postgresql_where=sa.text(
            "subject_type = 'organization' AND credit_code_hash IS NOT NULL "
            "AND status = 'active' AND deleted_at IS NULL"
        ),
    )

    op.execute(
        """
        INSERT INTO subjects (
            id, tenant_id, subject_type, individual_name, organization_name,
            credit_code_hash, credit_code_ciphertext, note_ciphertext, status,
            created_at, updated_at, version, deleted_at
        )
        SELECT
            id, tenant_id, 'individual', name, NULL,
            NULL, NULL, note_ciphertext, status,
            created_at, updated_at, version, deleted_at
        FROM persons
        """
    )

    op.create_table(
        "subject_contacts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("contact_type", sa.String(length=20), server_default="phone", nullable=False),
        sa.Column("value_hash", sa.String(length=64), nullable=False),
        sa.Column("value_ciphertext", sa.LargeBinary(), nullable=False),
        sa.Column("contact_label", sa.String(length=20), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "contact_type IN ('phone')",
            name="ck_subject_contacts_subject_contact_type",
        ),
        sa.CheckConstraint(
            "char_length(value_hash) = 64 AND value_hash ~ '^[0-9a-f]{64}$'",
            name="ck_subject_contacts_subject_contact_value_hash",
        ),
        sa.CheckConstraint(
            "contact_label IN ('mobile', 'home', 'work', 'other')",
            name="ck_subject_contacts_subject_contact_label",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_subject_contacts_subject_contact_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_subject_contacts_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_subject_contacts"),
    )
    op.create_index("ix_subject_contacts_tenant_id", "subject_contacts", ["tenant_id"])
    op.create_index("ix_subject_contacts_subject_id", "subject_contacts", ["subject_id"])
    op.create_index(
        "ix_subject_contacts_subject_status",
        "subject_contacts",
        ["subject_id", "status"],
    )
    op.create_index(
        "ix_subject_contacts_tenant_value_hash",
        "subject_contacts",
        ["tenant_id", "value_hash"],
    )
    op.create_index(
        "uq_subject_contacts_one_primary_active",
        "subject_contacts",
        ["subject_id"],
        unique=True,
        postgresql_where=sa.text("is_primary AND status = 'active' AND deleted_at IS NULL"),
    )
    op.execute(
        """
        INSERT INTO subject_contacts (
            id, tenant_id, subject_id, contact_type, value_hash, value_ciphertext,
            contact_label, is_primary, status, created_at, updated_at, version, deleted_at
        )
        SELECT
            id, tenant_id, person_id, 'phone', phone_hash, phone_ciphertext,
            phone_type, is_primary, status, created_at, updated_at, version, deleted_at
        FROM person_phones
        """
    )

    op.create_table(
        "room_subject_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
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
            "relation_type IN "
            "('primary_owner', 'co_owner', 'tenant', 'operator', 'user', 'contact')",
            name="ck_room_subject_bindings_room_subject_binding_relation_type",
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'import', 'invitation', 'self_claim')",
            name="ck_room_subject_bindings_room_subject_binding_source",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_room_subject_bindings_room_subject_binding_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND ended_at IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL)",
            name="ck_room_subject_bindings_room_subject_binding_end_state",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_subject_bindings_scope_room_rooms",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_room_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_member_id"],
            ["group_members.id"],
            name="fk_room_subject_bindings_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_room_subject_bindings"),
    )
    op.create_index("ix_room_subject_bindings_tenant_id", "room_subject_bindings", ["tenant_id"])
    op.create_index(
        "ix_room_subject_bindings_community_id",
        "room_subject_bindings",
        ["community_id"],
    )
    op.create_index("ix_room_subject_bindings_room_id", "room_subject_bindings", ["room_id"])
    op.create_index(
        "ix_room_subject_bindings_subject_id",
        "room_subject_bindings",
        ["subject_id"],
    )
    op.create_index(
        "ix_room_subject_bindings_reviewed_by_member_id",
        "room_subject_bindings",
        ["reviewed_by_member_id"],
    )
    op.create_index(
        "ix_room_subject_bindings_room_status",
        "room_subject_bindings",
        ["room_id", "status"],
    )
    op.create_index(
        "ix_room_subject_bindings_subject_status",
        "room_subject_bindings",
        ["subject_id", "status"],
    )
    op.create_index(
        "uq_room_subject_bindings_active_subject",
        "room_subject_bindings",
        ["room_id", "subject_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_room_subject_bindings_one_primary_owner",
        "room_subject_bindings",
        ["room_id"],
        unique=True,
        postgresql_where=sa.text(
            "relation_type = 'primary_owner' AND status = 'active' AND deleted_at IS NULL"
        ),
    )
    op.execute(
        """
        INSERT INTO room_subject_bindings (
            id, tenant_id, community_id, room_id, subject_id, relation_type,
            source, reviewed_by_member_id, started_at, ended_at, status,
            created_at, updated_at, version, deleted_at
        )
        SELECT
            id, tenant_id, community_id, room_id, person_id, relation_type,
            source, reviewed_by_member_id, started_at, ended_at, status,
            created_at, updated_at, version, deleted_at
        FROM room_person_bindings
        """
    )

    op.drop_table("room_person_bindings")
    op.drop_table("person_phones")
    op.drop_table("persons")


def downgrade() -> None:
    raise RuntimeError("Subject migration is intentionally irreversible; restore from backup")
