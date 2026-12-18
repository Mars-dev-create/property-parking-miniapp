"""Add scoped Excel import preflight jobs.

Revision ID: 20260812_0011
Revises: 20260811_0010
Create Date: 2026-08-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260812_0011"
down_revision: str | None = "20260811_0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        "ck_room_vehicle_bindings_room_vehicle_binding_source",
        "room_vehicle_bindings",
        type_="check",
    )
    op.create_check_constraint(
        "ck_room_vehicle_bindings_room_vehicle_binding_source",
        "room_vehicle_bindings",
        "source IN ('manual', 'import')",
    )
    op.create_table(
        "data_import_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("created_by_member_id", sa.Uuid(), nullable=False),
        sa.Column("object_key", sa.String(length=500), nullable=False),
        sa.Column("original_name", sa.String(length=255), nullable=False),
        sa.Column("sha256", sa.String(length=64), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False),
        sa.Column(
            "summary_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "errors_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("imported_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.Column(
            "version",
            sa.Integer(),
            server_default=sa.text("1"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "(status = 'completed' AND imported_at IS NOT NULL) "
            "OR (status <> 'completed' AND imported_at IS NULL)",
            name="ck_data_import_jobs_data_import_job_completion",
        ),
        sa.CheckConstraint(
            "expires_at > created_at",
            name="ck_data_import_jobs_data_import_job_expiry",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(summary_json) = 'object' AND jsonb_typeof(errors_json) = 'array'",
            name="ck_data_import_jobs_data_import_job_json",
        ),
        sa.CheckConstraint(
            "char_length(sha256) = 64 AND sha256 ~ '^[0-9a-f]{64}$'",
            name="ck_data_import_jobs_data_import_job_sha256",
        ),
        sa.CheckConstraint(
            "size_bytes BETWEEN 1 AND 5242880",
            name="ck_data_import_jobs_data_import_job_size",
        ),
        sa.CheckConstraint(
            "status IN ('preflight_ready', 'invalid', 'completed', 'expired')",
            name="ck_data_import_jobs_data_import_job_status",
        ),
        sa.ForeignKeyConstraint(
            ["created_by_member_id"],
            ["group_members.id"],
            name="fk_data_import_jobs_created_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_data_import_jobs_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_data_import_jobs_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_data_import_jobs"),
        sa.UniqueConstraint("object_key", name="uq_data_import_jobs_object_key"),
    )
    op.create_index(
        "ix_data_import_jobs_community_id",
        "data_import_jobs",
        ["community_id"],
    )
    op.create_index(
        "ix_data_import_jobs_created_by_member_id",
        "data_import_jobs",
        ["created_by_member_id"],
    )
    op.create_index(
        "ix_data_import_jobs_expires_at",
        "data_import_jobs",
        ["expires_at"],
    )
    op.create_index(
        "ix_data_import_jobs_scope_created",
        "data_import_jobs",
        ["tenant_id", "community_id", "created_at"],
    )
    op.create_index(
        "ix_data_import_jobs_tenant_id",
        "data_import_jobs",
        ["tenant_id"],
    )


def downgrade() -> None:
    op.drop_table("data_import_jobs")
    op.drop_constraint(
        "ck_room_vehicle_bindings_room_vehicle_binding_source",
        "room_vehicle_bindings",
        type_="check",
    )
    op.create_check_constraint(
        "ck_room_vehicle_bindings_room_vehicle_binding_source",
        "room_vehicle_bindings",
        "source = 'manual'",
    )
