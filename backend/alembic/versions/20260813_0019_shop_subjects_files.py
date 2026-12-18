"""Add shop subjects and one governed file foundation.

Revision ID: 20260813_0019
Revises: 20260813_0018
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0019"
down_revision: str | None = "20260813_0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "shop_subject_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("shop_id", sa.Uuid(), nullable=False),
        sa.Column("subject_id", sa.Uuid(), nullable=False),
        sa.Column("relation_type", sa.String(length=24), nullable=False),
        sa.Column("is_primary", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("source", sa.String(length=20), server_default="manual", nullable=False),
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
        sa.CheckConstraint(
            "relation_type IN ('owner', 'tenant', 'operator', 'contact')",
            name="ck_shop_subject_bindings_shop_subject_binding_relation_type",
        ),
        sa.CheckConstraint(
            "source IN ('manual', 'import', 'self_claim')",
            name="ck_shop_subject_bindings_shop_subject_binding_source",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_shop_subject_bindings_shop_subject_binding_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL "
            "AND char_length(ended_reason) BETWEEN 2 AND 500)",
            name="ck_shop_subject_bindings_shop_subject_binding_end_state",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "shop_id"],
            ["shops.tenant_id", "shops.community_id", "shops.id"],
            name="fk_shop_subject_bindings_scope_shop_shops",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "subject_id"],
            ["subjects.tenant_id", "subjects.id"],
            name="fk_shop_subject_bindings_tenant_subject_subjects",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by_member_id"],
            ["group_members.id"],
            name="fk_shop_subject_bindings_reviewed_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_shop_subject_bindings"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_shop_subject_bindings_scope_id",
        ),
    )
    op.create_index("ix_shop_subject_bindings_tenant_id", "shop_subject_bindings", ["tenant_id"])
    op.create_index(
        "ix_shop_subject_bindings_community_id",
        "shop_subject_bindings",
        ["community_id"],
    )
    op.create_index("ix_shop_subject_bindings_shop_id", "shop_subject_bindings", ["shop_id"])
    op.create_index(
        "ix_shop_subject_bindings_subject_id",
        "shop_subject_bindings",
        ["subject_id"],
    )
    op.create_index(
        "ix_shop_subject_bindings_reviewed_by_member_id",
        "shop_subject_bindings",
        ["reviewed_by_member_id"],
    )
    op.create_index(
        "ix_shop_subject_bindings_shop_status",
        "shop_subject_bindings",
        ["shop_id", "status"],
    )
    op.create_index(
        "ix_shop_subject_bindings_subject_status",
        "shop_subject_bindings",
        ["subject_id", "status"],
    )
    op.create_index(
        "uq_shop_subject_bindings_active_subject",
        "shop_subject_bindings",
        ["shop_id", "subject_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active' AND deleted_at IS NULL"),
    )
    op.create_index(
        "uq_shop_subject_bindings_primary_relation",
        "shop_subject_bindings",
        ["shop_id", "relation_type"],
        unique=True,
        postgresql_where=sa.text("is_primary AND status = 'active' AND deleted_at IS NULL"),
    )

    op.create_table(
        "files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("object_key", sa.String(length=240), nullable=False),
        sa.Column("original_name", sa.String(length=200), nullable=False),
        sa.Column("purpose", sa.String(length=32), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("scan_status", sa.String(length=20), server_default="clean", nullable=False),
        sa.Column("uploaded_by_member_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "purpose IN "
            "('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document')",
            name="ck_files_file_purpose",
        ),
        sa.CheckConstraint(
            "content_type IN ('image/jpeg', 'image/png', 'application/pdf')",
            name="ck_files_file_content_type",
        ),
        sa.CheckConstraint("size_bytes BETWEEN 1 AND 10485760", name="ck_files_file_size"),
        sa.CheckConstraint(
            "char_length(sha256) = 64 AND sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_files_file_sha256",
        ),
        sa.CheckConstraint(
            "scan_status IN ('clean', 'rejected')",
            name="ck_files_file_scan_status",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'deleted')",
            name="ck_files_file_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_files_scope_communities",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_files_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by_member_id"],
            ["group_members.id"],
            name="fk_files_uploaded_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_files"),
        sa.UniqueConstraint("object_key", name="uq_files_object_key"),
        sa.UniqueConstraint("tenant_id", "community_id", "id", name="uq_files_scope_id"),
    )
    op.create_index("ix_files_tenant_id", "files", ["tenant_id"])
    op.create_index("ix_files_community_id", "files", ["community_id"])
    op.create_index(
        "ix_files_uploaded_by_member_id",
        "files",
        ["uploaded_by_member_id"],
    )
    op.create_index("ix_files_scope_created", "files", ["tenant_id", "community_id", "created_at"])
    op.create_index("ix_files_expiration", "files", ["status", "expires_at"])

    op.create_table(
        "file_bindings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("file_id", sa.Uuid(), nullable=False),
        sa.Column("resource_type", sa.String(length=24), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column("binding_type", sa.String(length=32), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0", nullable=False),
        sa.Column("bound_by_member_id", sa.Uuid(), nullable=False),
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
        sa.CheckConstraint(
            "resource_type IN ('shop', 'payment', 'profile', 'community', 'vehicle', 'parking')",
            name="ck_file_bindings_file_binding_resource_type",
        ),
        sa.CheckConstraint(
            "binding_type IN "
            "('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document')",
            name="ck_file_bindings_file_binding_type",
        ),
        sa.CheckConstraint(
            "sort_order BETWEEN 0 AND 999",
            name="ck_file_bindings_file_binding_sort_order",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_file_bindings_file_binding_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
            "(status = 'inactive' AND ended_at IS NOT NULL "
            "AND char_length(ended_reason) BETWEEN 2 AND 500)",
            name="ck_file_bindings_file_binding_end_state",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "file_id"],
            ["files.tenant_id", "files.community_id", "files.id"],
            name="fk_file_bindings_scope_file_files",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["bound_by_member_id"],
            ["group_members.id"],
            name="fk_file_bindings_bound_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_file_bindings"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_file_bindings_scope_id",
        ),
    )
    op.create_index("ix_file_bindings_tenant_id", "file_bindings", ["tenant_id"])
    op.create_index("ix_file_bindings_community_id", "file_bindings", ["community_id"])
    op.create_index("ix_file_bindings_file_id", "file_bindings", ["file_id"])
    op.create_index("ix_file_bindings_resource_id", "file_bindings", ["resource_id"])
    op.create_index(
        "ix_file_bindings_bound_by_member_id",
        "file_bindings",
        ["bound_by_member_id"],
    )
    op.create_index(
        "ix_file_bindings_resource",
        "file_bindings",
        ["resource_type", "resource_id", "status"],
    )
    op.create_index(
        "ix_file_bindings_file_status",
        "file_bindings",
        ["file_id", "status"],
    )
    op.create_index(
        "uq_file_bindings_one_active_binding",
        "file_bindings",
        ["file_id"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )

    op.execute(
        sa.text(
            """
            INSERT INTO files (
                id, tenant_id, community_id, object_key, original_name, purpose,
                content_type, size_bytes, sha256, scan_status, uploaded_by_member_id,
                expires_at, status, created_at, updated_at, version
            )
            SELECT
                id, tenant_id, community_id, object_key, original_name, 'payment_proof',
                content_type, size_bytes, sha256, 'clean', uploaded_by_member_id,
                NULL, status, created_at, updated_at, 1
            FROM payment_proofs
            """
        )
    )
    op.drop_constraint("fk_payments_scope_proof_payment_proofs", "payments", type_="foreignkey")
    op.create_foreign_key(
        "fk_payments_scope_proof_files",
        "payments",
        "files",
        ["tenant_id", "community_id", "proof_file_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.execute(
        sa.text(
            """
            INSERT INTO file_bindings (
                id, tenant_id, community_id, file_id, resource_type, resource_id,
                binding_type, sort_order, bound_by_member_id, status, created_at,
                updated_at, version
            )
            SELECT
                payment.id, payment.tenant_id, payment.community_id,
                payment.proof_file_id, 'payment', payment.id, 'payment_proof', 0,
                payment.operator_member_id, 'active', payment.created_at,
                payment.updated_at, 1
            FROM payments AS payment
            WHERE payment.proof_file_id IS NOT NULL
            """
        )
    )
    op.drop_table("payment_proofs")


def downgrade() -> None:
    op.create_table(
        "payment_proofs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("object_key", sa.String(length=240), nullable=False),
        sa.Column("original_name", sa.String(length=200), nullable=False),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("uploaded_by_member_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["tenant_id"], ["tenants.id"]),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"], ["communities.tenant_id", "communities.id"]
        ),
        sa.ForeignKeyConstraint(["uploaded_by_member_id"], ["group_members.id"]),
        sa.PrimaryKeyConstraint("id", name="pk_payment_proofs"),
        sa.UniqueConstraint("tenant_id", "community_id", "id", name="uq_payment_proofs_scope_id"),
        sa.UniqueConstraint("object_key", name="uq_payment_proofs_object_key"),
    )
    op.execute(
        sa.text(
            """
            INSERT INTO payment_proofs (
                id, tenant_id, community_id, object_key, original_name, content_type,
                size_bytes, sha256, uploaded_by_member_id, status, created_at, updated_at
            )
            SELECT
                id, tenant_id, community_id, object_key, original_name, content_type,
                size_bytes, sha256, uploaded_by_member_id, status, created_at, updated_at
            FROM files WHERE purpose = 'payment_proof'
            """
        )
    )
    op.drop_constraint("fk_payments_scope_proof_files", "payments", type_="foreignkey")
    op.create_foreign_key(
        "fk_payments_scope_proof_payment_proofs",
        "payments",
        "payment_proofs",
        ["tenant_id", "community_id", "proof_file_id"],
        ["tenant_id", "community_id", "id"],
        ondelete="RESTRICT",
    )
    op.drop_table("file_bindings")
    op.drop_table("files")
    op.drop_table("shop_subject_bindings")
