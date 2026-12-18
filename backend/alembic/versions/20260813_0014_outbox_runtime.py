"""Add Outbox runtime projections, failure summaries, and worker heartbeats.

Revision ID: 20260813_0014
Revises: 20260812_0013
Create Date: 2026-08-13
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260813_0014"
down_revision: str | None = "20260812_0013"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("outbox_events", sa.Column("last_error_summary", sa.Text(), nullable=True))
    op.execute(
        "UPDATE outbox_events SET last_error_summary = "
        "'历史事件处理失败，具体原始异常未保留。' "
        "WHERE status IN ('failed', 'dead_letter') AND last_error_summary IS NULL"
    )
    op.create_check_constraint(
        "ck_outbox_events_outbox_event_error_detail",
        "outbox_events",
        "(status IN ('failed', 'dead_letter') AND last_error_summary IS NOT NULL) "
        "OR (status NOT IN ('failed', 'dead_letter') AND last_error_code IS NULL "
        "AND last_error_summary IS NULL)",
    )

    op.create_table(
        "notifications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("notification_type", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=120), nullable=False),
        sa.Column("content_summary", sa.Text(), nullable=False),
        sa.Column("business_type", sa.String(length=64), nullable=False),
        sa.Column("business_id", sa.Uuid(), nullable=True),
        sa.Column(
            "delivery_status",
            sa.String(length=20),
            server_default="ready",
            nullable=False,
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("dedup_key", sa.String(length=128), nullable=False),
        sa.Column("source_event_id", sa.Uuid(), nullable=False),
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
            "notification_type IN ('system', 'payment', 'team')",
            name="ck_notifications_notification_type",
        ),
        sa.CheckConstraint(
            "delivery_status IN ('ready', 'suppressed')",
            name="ck_notifications_notification_delivery_status",
        ),
        sa.CheckConstraint(
            "char_length(dedup_key) BETWEEN 1 AND 128",
            name="ck_notifications_notification_dedup_key",
        ),
        sa.ForeignKeyConstraint(
            ["source_event_id"],
            ["outbox_events.id"],
            name="fk_notifications_source_event_id_outbox_events",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_notifications_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_notifications_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["user_profiles.id"],
            name="fk_notifications_user_id_user_profiles",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_notifications"),
        sa.UniqueConstraint(
            "source_event_id",
            "user_id",
            name="uq_notifications_source_event_user",
        ),
    )
    op.create_index("ix_notifications_tenant_id", "notifications", ["tenant_id"])
    op.create_index("ix_notifications_community_id", "notifications", ["community_id"])
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])
    op.create_index("ix_notifications_source_event_id", "notifications", ["source_event_id"])
    op.create_index(
        "ix_notifications_user_created",
        "notifications",
        ["user_id", "created_at"],
    )
    op.create_index(
        "ix_notifications_user_unread",
        "notifications",
        ["user_id", "read_at"],
        postgresql_where=sa.text("read_at IS NULL"),
    )

    op.create_table(
        "statistics_invalidations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=True),
        sa.Column("projection_key", sa.String(length=128), nullable=False),
        sa.Column("source_event_id", sa.Uuid(), nullable=False),
        sa.Column(
            "invalidated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "projection_key ~ '^[a-z][a-z0-9_.-]{2,127}$'",
            name="ck_statistics_invalidations_statistics_invalidation_projection_key",
        ),
        sa.ForeignKeyConstraint(
            ["source_event_id"],
            ["outbox_events.id"],
            name="fk_statistics_invalidations_source_event_id_outbox_events",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_invalidations_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_statistics_invalidations_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_statistics_invalidations"),
        sa.UniqueConstraint(
            "source_event_id",
            "projection_key",
            name="uq_statistics_invalidations_event_projection",
        ),
    )
    op.create_index(
        "ix_statistics_invalidations_tenant_id",
        "statistics_invalidations",
        ["tenant_id"],
    )
    op.create_index(
        "ix_statistics_invalidations_community_id",
        "statistics_invalidations",
        ["community_id"],
    )
    op.create_index(
        "ix_statistics_invalidations_source_event_id",
        "statistics_invalidations",
        ["source_event_id"],
    )
    op.create_index(
        "ix_statistics_invalidations_scope_created",
        "statistics_invalidations",
        ["tenant_id", "community_id", "invalidated_at"],
    )

    op.create_table(
        "outbox_worker_heartbeats",
        sa.Column("worker_id", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
        sa.CheckConstraint(
            "status IN ('running', 'idle', 'error', 'stopped')",
            name="ck_outbox_worker_heartbeats_outbox_worker_heartbeat_status",
        ),
        sa.CheckConstraint(
            "char_length(worker_id) BETWEEN 1 AND 128",
            name="ck_outbox_worker_heartbeats_outbox_worker_heartbeat_worker_id",
        ),
        sa.PrimaryKeyConstraint("worker_id", name="pk_outbox_worker_heartbeats"),
    )


def downgrade() -> None:
    op.drop_table("outbox_worker_heartbeats")
    op.drop_table("statistics_invalidations")
    op.drop_table("notifications")
    op.drop_constraint(
        "ck_outbox_events_outbox_event_error_detail",
        "outbox_events",
        type_="check",
    )
    op.drop_column("outbox_events", "last_error_summary")
