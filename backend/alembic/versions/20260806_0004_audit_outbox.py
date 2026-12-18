"""Add immutable audit logs and governed outbox events.

Revision ID: 20260806_0004
Revises: 20260806_0003
Create Date: 2026-08-06
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260806_0004"
down_revision: str | None = "20260806_0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_check_constraint(
        "ck_idempotency_records_idempotency_record_request_fingerprint",
        "idempotency_records",
        "char_length(request_fingerprint) = 64 AND request_fingerprint ~ '^[0-9a-f]{64}$'",
    )
    op.create_check_constraint(
        "ck_idempotency_records_idempotency_record_expiry",
        "idempotency_records",
        "expires_at > created_at",
    )
    op.create_check_constraint(
        "ck_idempotency_records_idempotency_record_resource_reference",
        "idempotency_records",
        "(resource_type IS NULL AND resource_id IS NULL) "
        "OR (resource_type IS NOT NULL AND resource_id IS NOT NULL)",
    )

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=True),
        sa.Column("request_id", sa.String(length=128), nullable=False),
        sa.Column("trace_id", sa.String(length=128), nullable=True),
        sa.Column("actor_user_id", sa.Uuid(), nullable=False),
        sa.Column("actor_member_id", sa.Uuid(), nullable=True),
        sa.Column("action", sa.String(length=128), nullable=False),
        sa.Column("resource_type", sa.String(length=64), nullable=False),
        sa.Column("resource_id", sa.Uuid(), nullable=False),
        sa.Column(
            "before_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "after_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("ip_hash", sa.String(length=64), nullable=True),
        sa.Column("device_hash", sa.String(length=64), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "request_id ~ '^[A-Za-z0-9._:-]{1,128}$'",
            name="ck_audit_logs_audit_log_request_id",
        ),
        sa.CheckConstraint(
            "trace_id IS NULL OR trace_id ~ '^[A-Za-z0-9._:-]{1,128}$'",
            name="ck_audit_logs_audit_log_trace_id",
        ),
        sa.CheckConstraint(
            "action ~ '^[a-z][a-z0-9_.-]{2,127}$'",
            name="ck_audit_logs_audit_log_action",
        ),
        sa.CheckConstraint(
            "resource_type ~ '^[a-z][a-z0-9_.-]{1,63}$'",
            name="ck_audit_logs_audit_log_resource_type",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(before_json) = 'object' AND jsonb_typeof(after_json) = 'object'",
            name="ck_audit_logs_audit_log_snapshots",
        ),
        sa.CheckConstraint(
            "reason IS NULL OR char_length(reason) BETWEEN 1 AND 500",
            name="ck_audit_logs_audit_log_reason",
        ),
        sa.CheckConstraint(
            "ip_hash IS NULL OR (char_length(ip_hash) = 64 AND ip_hash ~ '^[0-9a-f]{64}$')",
            name="ck_audit_logs_audit_log_ip_hash",
        ),
        sa.CheckConstraint(
            "device_hash IS NULL OR "
            "(char_length(device_hash) = 64 AND device_hash ~ '^[0-9a-f]{64}$')",
            name="ck_audit_logs_audit_log_device_hash",
        ),
        sa.ForeignKeyConstraint(
            ["actor_member_id"],
            ["group_members.id"],
            name="fk_audit_logs_actor_member_id_group_members",
        ),
        sa.ForeignKeyConstraint(
            ["actor_user_id"],
            ["user_profiles.id"],
            name="fk_audit_logs_actor_user_id_user_profiles",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_audit_logs_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_audit_logs_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_audit_logs"),
    )
    op.create_index("ix_audit_logs_tenant_id", "audit_logs", ["tenant_id"])
    op.create_index("ix_audit_logs_community_id", "audit_logs", ["community_id"])
    op.create_index("ix_audit_logs_actor_user_id", "audit_logs", ["actor_user_id"])
    op.create_index("ix_audit_logs_actor_member_id", "audit_logs", ["actor_member_id"])
    op.create_index("ix_audit_logs_request_id", "audit_logs", ["request_id"])
    op.create_index(
        "ix_audit_logs_tenant_resource_created",
        "audit_logs",
        ["tenant_id", "resource_type", "resource_id", "created_at"],
    )
    op.create_index(
        "ix_audit_logs_tenant_actor_created",
        "audit_logs",
        ["tenant_id", "actor_user_id", "created_at"],
    )

    op.execute(
        """
        CREATE FUNCTION enforce_audit_actor_scope()
        RETURNS trigger AS $$
        DECLARE member_tenant uuid;
        DECLARE member_user uuid;
        BEGIN
            IF NEW.actor_member_id IS NULL THEN
                RETURN NEW;
            END IF;

            SELECT tenant_id, user_id INTO member_tenant, member_user
            FROM group_members
            WHERE id = NEW.actor_member_id;

            IF NOT FOUND THEN
                RAISE EXCEPTION 'audit actor member is missing';
            END IF;

            IF member_tenant IS DISTINCT FROM NEW.tenant_id
               OR member_user IS DISTINCT FROM NEW.actor_user_id THEN
                RAISE EXCEPTION 'audit actor member does not match tenant and user';
            END IF;

            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_actor_scope
        BEFORE INSERT ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION enforce_audit_actor_scope()
        """
    )
    op.execute(
        """
        CREATE FUNCTION prevent_audit_log_mutation()
        RETURNS trigger AS $$
        BEGIN
            RAISE EXCEPTION 'audit logs are append-only';
        END;
        $$ LANGUAGE plpgsql;
        """
    )
    op.execute(
        """
        CREATE TRIGGER trg_audit_logs_append_only
        BEFORE UPDATE OR DELETE ON audit_logs
        FOR EACH ROW EXECUTE FUNCTION prevent_audit_log_mutation()
        """
    )

    op.create_table(
        "outbox_events",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=True),
        sa.Column("aggregate_type", sa.String(length=64), nullable=False),
        sa.Column("aggregate_id", sa.Uuid(), nullable=False),
        sa.Column("event_type", sa.String(length=128), nullable=False),
        sa.Column("schema_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column(
            "payload_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column(
            "headers_json",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("dedup_key", sa.String(length=128), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="pending", nullable=False),
        sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False),
        sa.Column(
            "available_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("locked_by", sa.String(length=128), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_code", sa.String(length=64), nullable=True),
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
            "aggregate_type ~ '^[a-z][a-z0-9_.-]{1,63}$'",
            name="ck_outbox_events_outbox_event_aggregate_type",
        ),
        sa.CheckConstraint(
            "event_type ~ '^[a-z][a-z0-9_.-]{2,127}$'",
            name="ck_outbox_events_outbox_event_type",
        ),
        sa.CheckConstraint(
            "char_length(dedup_key) BETWEEN 1 AND 128",
            name="ck_outbox_events_outbox_event_dedup_key",
        ),
        sa.CheckConstraint(
            "schema_version BETWEEN 1 AND 100",
            name="ck_outbox_events_outbox_event_schema_version",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(payload_json) = 'object' AND jsonb_typeof(headers_json) = 'object'",
            name="ck_outbox_events_outbox_event_payloads",
        ),
        sa.CheckConstraint(
            "status IN ('pending', 'processing', 'published', 'failed', 'dead_letter')",
            name="ck_outbox_events_outbox_event_status",
        ),
        sa.CheckConstraint(
            "attempt_count BETWEEN 0 AND 20",
            name="ck_outbox_events_outbox_event_attempt_count",
        ),
        sa.CheckConstraint(
            "(status = 'processing' AND locked_at IS NOT NULL AND locked_by IS NOT NULL) "
            "OR (status <> 'processing' AND locked_at IS NULL AND locked_by IS NULL)",
            name="ck_outbox_events_outbox_event_lock",
        ),
        sa.CheckConstraint(
            "(status = 'published' AND published_at IS NOT NULL) "
            "OR (status <> 'published' AND published_at IS NULL)",
            name="ck_outbox_events_outbox_event_publication",
        ),
        sa.CheckConstraint(
            "status NOT IN ('failed', 'dead_letter') OR last_error_code IS NOT NULL",
            name="ck_outbox_events_outbox_event_failure",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_outbox_events_scope_communities",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_outbox_events_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_outbox_events"),
        sa.UniqueConstraint(
            "tenant_id",
            "event_type",
            "dedup_key",
            name="uq_outbox_events_tenant_type_dedup",
        ),
    )
    op.create_index("ix_outbox_events_tenant_id", "outbox_events", ["tenant_id"])
    op.create_index("ix_outbox_events_community_id", "outbox_events", ["community_id"])
    op.create_index(
        "ix_outbox_events_dispatchable",
        "outbox_events",
        ["status", "available_at"],
        postgresql_where=sa.text("status IN ('pending', 'failed')"),
    )
    op.create_index(
        "ix_outbox_events_tenant_aggregate",
        "outbox_events",
        ["tenant_id", "aggregate_type", "aggregate_id"],
    )


def downgrade() -> None:
    op.drop_table("outbox_events")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_append_only ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS prevent_audit_log_mutation()")
    op.execute("DROP TRIGGER IF EXISTS trg_audit_logs_actor_scope ON audit_logs")
    op.execute("DROP FUNCTION IF EXISTS enforce_audit_actor_scope()")
    op.drop_table("audit_logs")
    op.drop_constraint(
        "ck_idempotency_records_idempotency_record_resource_reference",
        "idempotency_records",
        type_="check",
    )
    op.drop_constraint(
        "ck_idempotency_records_idempotency_record_expiry",
        "idempotency_records",
        type_="check",
    )
    op.drop_constraint(
        "ck_idempotency_records_idempotency_record_request_fingerprint",
        "idempotency_records",
        type_="check",
    )
