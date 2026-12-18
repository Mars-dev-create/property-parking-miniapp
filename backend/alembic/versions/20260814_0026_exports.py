"""Add governed asynchronous export jobs and one-time download grants.

Revision ID: 20260814_0026
Revises: 20260813_0025
Create Date: 2026-08-14
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260814_0026"
down_revision: str | None = "20260813_0025"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


EXPORT_TYPES = (
    "owners",
    "residents",
    "property_arrears",
    "property_paid",
    "shops",
    "shop_arrears",
    "shop_paid",
    "parking_spaces",
    "vehicles",
    "annual_parking_fees",
    "shop_utilities",
    "parking_utilities",
)


def upgrade() -> None:
    op.create_table(
        "export_jobs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_user_id", sa.Uuid(), nullable=False),
        sa.Column("requested_by_member_id", sa.Uuid(), nullable=False),
        sa.Column("export_type", sa.String(length=40), nullable=False),
        sa.Column("filters_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("scope_snapshot_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("field_codes_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("masking_policy", sa.String(length=20), nullable=False),
        sa.Column(
            "status",
            sa.String(length=20),
            server_default="queued",
            nullable=False,
        ),
        sa.Column(
            "progress_percent",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column("row_count", sa.Integer(), nullable=True),
        sa.Column("object_key", sa.String(length=240), nullable=True),
        sa.Column("file_name", sa.String(length=200), nullable=True),
        sa.Column("content_sha256", sa.String(length=64), nullable=True),
        sa.Column("size_bytes", sa.BigInteger(), nullable=True),
        sa.Column(
            "attempt_count",
            sa.Integer(),
            server_default="0",
            nullable=False,
        ),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column(
            "cancel_requested",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
        sa.Column("failure_code", sa.String(length=64), nullable=True),
        sa.Column("failure_summary", sa.Text(), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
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
        sa.CheckConstraint(
            f"export_type IN {EXPORT_TYPES!r}",
            name="ck_export_jobs_export_type",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(filters_json) = 'object' "
            "AND jsonb_typeof(scope_snapshot_json) = 'object' "
            "AND jsonb_typeof(field_codes_json) = 'array'",
            name="ck_export_jobs_json_shape",
        ),
        sa.CheckConstraint(
            "masking_policy IN ('full', 'masked')",
            name="ck_export_jobs_masking_policy",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'succeeded', 'failed', 'cancelled', 'expired')",
            name="ck_export_jobs_status",
        ),
        sa.CheckConstraint(
            "progress_percent BETWEEN 0 AND 100",
            name="ck_export_jobs_progress",
        ),
        sa.CheckConstraint(
            "row_count IS NULL OR row_count >= 0",
            name="ck_export_jobs_row_count",
        ),
        sa.CheckConstraint(
            "attempt_count BETWEEN 0 AND 20",
            name="ck_export_jobs_attempt_count",
        ),
        sa.CheckConstraint(
            "(status = 'running' AND locked_at IS NOT NULL AND locked_by IS NOT NULL) "
            "OR (status <> 'running' AND locked_at IS NULL AND locked_by IS NULL)",
            name="ck_export_jobs_lock_state",
        ),
        sa.CheckConstraint(
            "(status = 'succeeded' AND row_count IS NOT NULL AND object_key IS NOT NULL "
            "AND file_name IS NOT NULL AND content_sha256 IS NOT NULL "
            "AND size_bytes IS NOT NULL AND completed_at IS NOT NULL) "
            "OR status <> 'succeeded'",
            name="ck_export_jobs_success_state",
        ),
        sa.CheckConstraint(
            "content_sha256 IS NULL OR "
            "(char_length(content_sha256) = 64 AND content_sha256 ~ '^[0-9a-f]{64}$')",
            name="ck_export_jobs_sha256",
        ),
        sa.CheckConstraint(
            "status <> 'failed' OR (failure_code IS NOT NULL AND failure_summary IS NOT NULL)",
            name="ck_export_jobs_failure_state",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_export_jobs_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_export_jobs_scope_communities",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_user_id"],
            ["user_profiles.id"],
            name="fk_export_jobs_requested_by_user_id_user_profiles",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["requested_by_member_id"],
            ["group_members.id"],
            name="fk_export_jobs_requested_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_export_jobs"),
        sa.UniqueConstraint("object_key", name="uq_export_jobs_object_key"),
    )
    op.create_index("ix_export_jobs_tenant_id", "export_jobs", ["tenant_id"])
    op.create_index("ix_export_jobs_community_id", "export_jobs", ["community_id"])
    op.create_index(
        "ix_export_jobs_requested_by_user_id",
        "export_jobs",
        ["requested_by_user_id"],
    )
    op.create_index(
        "ix_export_jobs_requested_by_member_id",
        "export_jobs",
        ["requested_by_member_id"],
    )
    op.create_index(
        "ix_export_jobs_owner_created",
        "export_jobs",
        ["requested_by_user_id", "created_at"],
    )
    op.create_index(
        "ix_export_jobs_dispatchable",
        "export_jobs",
        ["status", "available_at"],
        postgresql_where=sa.text("status IN ('queued', 'failed')"),
    )
    op.create_index(
        "ix_export_jobs_expiration",
        "export_jobs",
        ["status", "expires_at"],
    )

    op.create_table(
        "export_download_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("export_job_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.CheckConstraint(
            "char_length(token_hash) = 64 AND token_hash ~ '^[0-9a-f]{64}$'",
            name="ck_export_download_grants_token_hash",
        ),
        sa.ForeignKeyConstraint(
            ["export_job_id"],
            ["export_jobs.id"],
            name="fk_export_download_grants_export_job_id_export_jobs",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_export_download_grants_user_id_user_profiles",
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_export_download_grants"),
        sa.UniqueConstraint("token_hash", name="uq_export_download_grants_token_hash"),
    )
    op.create_index(
        "ix_export_download_grants_export_job_id",
        "export_download_grants",
        ["export_job_id"],
    )
    op.create_index(
        "ix_export_download_grants_user_id",
        "export_download_grants",
        ["user_id"],
    )
    op.create_index(
        "ix_export_download_grants_job_created",
        "export_download_grants",
        ["export_job_id", "created_at"],
    )
    op.create_index(
        "ix_export_download_grants_expiration",
        "export_download_grants",
        ["expires_at", "used_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_export_download_grants_expiration", table_name="export_download_grants")
    op.drop_index("ix_export_download_grants_job_created", table_name="export_download_grants")
    op.drop_index(
        "ix_export_download_grants_user_id",
        table_name="export_download_grants",
    )
    op.drop_index(
        "ix_export_download_grants_export_job_id",
        table_name="export_download_grants",
    )
    op.drop_table("export_download_grants")
    op.drop_index("ix_export_jobs_expiration", table_name="export_jobs")
    op.drop_index("ix_export_jobs_dispatchable", table_name="export_jobs")
    op.drop_index("ix_export_jobs_owner_created", table_name="export_jobs")
    op.drop_index("ix_export_jobs_requested_by_member_id", table_name="export_jobs")
    op.drop_index("ix_export_jobs_requested_by_user_id", table_name="export_jobs")
    op.drop_index("ix_export_jobs_community_id", table_name="export_jobs")
    op.drop_index("ix_export_jobs_tenant_id", table_name="export_jobs")
    op.drop_table("export_jobs")
