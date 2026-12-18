"""Add room utility meters, replacements, and monthly records.

Revision ID: 20260812_0013
Revises: 20260812_0012
Create Date: 2026-08-12
"""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "20260812_0013"
down_revision: str | None = "20260812_0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def lifecycle_columns(*, versioned: bool = True) -> list[sa.Column]:
    columns = [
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
    ]
    if versioned:
        columns.append(sa.Column("version", sa.Integer(), server_default="1", nullable=False))
    return columns


def upgrade() -> None:
    op.create_table(
        "utility_meters",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("utility_type", sa.String(length=20), nullable=False),
        sa.Column("meter_kind", sa.String(length=20), nullable=False),
        sa.Column("meter_number", sa.String(length=64), nullable=True),
        sa.Column("installed_on", sa.Date(), nullable=True),
        sa.Column("initial_reading", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("status", sa.String(length=20), server_default="active", nullable=False),
        sa.Column("deactivated_at", sa.DateTime(timezone=True), nullable=True),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "utility_type IN ('water', 'electricity')",
            name="ck_utility_meters_utility_meter_type",
        ),
        sa.CheckConstraint(
            "meter_kind IN ('fixed', 'manual', 'property')",
            name="ck_utility_meters_utility_meter_kind",
        ),
        sa.CheckConstraint(
            "meter_kind = 'property' OR meter_number IS NOT NULL",
            name="ck_utility_meters_utility_meter_number_required",
        ),
        sa.CheckConstraint(
            "initial_reading >= 0",
            name="ck_utility_meters_utility_meter_initial_reading",
        ),
        sa.CheckConstraint(
            "status IN ('active', 'inactive')",
            name="ck_utility_meters_utility_meter_status",
        ),
        sa.CheckConstraint(
            "(status = 'active' AND deactivated_at IS NULL) OR "
            "(status = 'inactive' AND deactivated_at IS NOT NULL)",
            name="ck_utility_meters_utility_meter_lifecycle",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_utility_meters_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_utility_meters_scope_room_rooms",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_utility_meters"),
        sa.UniqueConstraint("tenant_id", "community_id", "id", name="uq_utility_meters_scope_id"),
    )
    op.create_index("ix_utility_meters_tenant_id", "utility_meters", ["tenant_id"])
    op.create_index("ix_utility_meters_community_id", "utility_meters", ["community_id"])
    op.create_index("ix_utility_meters_room_id", "utility_meters", ["room_id"])
    op.create_index(
        "uq_utility_meters_room_type_active",
        "utility_meters",
        ["room_id", "utility_type"],
        unique=True,
        postgresql_where=sa.text("status = 'active'"),
    )
    op.create_index(
        "ix_utility_meters_room_type",
        "utility_meters",
        ["room_id", "utility_type", "installed_on"],
    )

    op.create_table(
        "utility_meter_replacements",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("utility_type", sa.String(length=20), nullable=False),
        sa.Column("old_meter_id", sa.Uuid(), nullable=False),
        sa.Column("new_meter_id", sa.Uuid(), nullable=False),
        sa.Column("old_final_reading", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("new_initial_reading", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("reason", sa.Text(), nullable=False),
        sa.Column("replaced_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("operator_member_id", sa.Uuid(), nullable=False),
        *lifecycle_columns(versioned=False),
        sa.CheckConstraint(
            "utility_type IN ('water', 'electricity')",
            name="ck_utility_meter_replacements_utility_replacement_type",
        ),
        sa.CheckConstraint(
            "old_meter_id <> new_meter_id",
            name="ck_utility_meter_replacements_utility_replacement_distinct_meters",
        ),
        sa.CheckConstraint(
            "old_final_reading >= 0 AND new_initial_reading >= 0",
            name="ck_utility_meter_replacements_utility_replacement_readings",
        ),
        sa.CheckConstraint(
            "char_length(reason) BETWEEN 2 AND 500",
            name="ck_utility_meter_replacements_utility_replacement_reason",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_utility_meter_replacements_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_utility_replacements_scope_room_rooms",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "old_meter_id"],
            ["utility_meters.tenant_id", "utility_meters.community_id", "utility_meters.id"],
            name="fk_utility_replacements_scope_old_meter",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "new_meter_id"],
            ["utility_meters.tenant_id", "utility_meters.community_id", "utility_meters.id"],
            name="fk_utility_replacements_scope_new_meter",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["operator_member_id"],
            ["group_members.id"],
            name="fk_utility_replacements_operator_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_utility_meter_replacements"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_utility_meter_replacements_scope_id",
        ),
    )
    for column in (
        "tenant_id",
        "community_id",
        "room_id",
        "old_meter_id",
        "new_meter_id",
        "operator_member_id",
    ):
        op.create_index(
            f"ix_utility_meter_replacements_{column}",
            "utility_meter_replacements",
            [column],
        )
    op.create_index(
        "ix_utility_replacements_room_replaced",
        "utility_meter_replacements",
        ["room_id", "replaced_at"],
    )

    op.create_table(
        "utility_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("meter_id", sa.Uuid(), nullable=False),
        sa.Column("utility_type", sa.String(length=20), nullable=False),
        sa.Column("billing_year", sa.Integer(), nullable=False),
        sa.Column("billing_month", sa.Integer(), nullable=False),
        sa.Column("previous_reading", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("current_reading", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("usage_amount", sa.Numeric(precision=14, scale=3), nullable=False),
        sa.Column("unit_price", sa.Numeric(precision=12, scale=4), nullable=False),
        sa.Column("amount_payable_cents", sa.BigInteger(), server_default="0", nullable=False),
        sa.Column("due_date", sa.Date(), nullable=False),
        sa.Column("reading_status", sa.String(length=20), server_default="draft", nullable=False),
        sa.Column("payment_status", sa.String(length=20), server_default="unpaid", nullable=False),
        sa.Column(
            "pricing_snapshot",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        sa.Column("supersedes_id", sa.Uuid(), nullable=True),
        sa.Column("issued_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("corrected_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("voided_at", sa.DateTime(timezone=True), nullable=True),
        *lifecycle_columns(),
        sa.CheckConstraint(
            "utility_type IN ('water', 'electricity')",
            name="ck_utility_records_utility_record_type",
        ),
        sa.CheckConstraint(
            "billing_year BETWEEN 2000 AND 2100",
            name="ck_utility_records_utility_record_year",
        ),
        sa.CheckConstraint(
            "billing_month BETWEEN 1 AND 12",
            name="ck_utility_records_utility_record_month",
        ),
        sa.CheckConstraint(
            "previous_reading >= 0 AND current_reading >= previous_reading "
            "AND usage_amount = current_reading - previous_reading",
            name="ck_utility_records_utility_record_readings",
        ),
        sa.CheckConstraint(
            "unit_price > 0 AND amount_payable_cents >= 0",
            name="ck_utility_records_utility_record_amounts",
        ),
        sa.CheckConstraint(
            "reading_status IN ('draft', 'calculated', 'issued', 'corrected', 'void')",
            name="ck_utility_records_utility_record_status",
        ),
        sa.CheckConstraint(
            "payment_status IN ('unpaid', 'paid', 'overdue')",
            name="ck_utility_records_utility_record_payment_status",
        ),
        sa.CheckConstraint(
            "jsonb_typeof(pricing_snapshot) = 'object'",
            name="ck_utility_records_utility_record_snapshot",
        ),
        sa.CheckConstraint(
            "(reading_status IN ('draft', 'calculated') AND issued_at IS NULL "
            "AND corrected_at IS NULL AND voided_at IS NULL) OR "
            "(reading_status = 'issued' AND issued_at IS NOT NULL "
            "AND corrected_at IS NULL AND voided_at IS NULL) OR "
            "(reading_status = 'corrected' AND issued_at IS NOT NULL "
            "AND corrected_at IS NOT NULL AND voided_at IS NULL) OR "
            "(reading_status = 'void' AND voided_at IS NOT NULL)",
            name="ck_utility_records_utility_record_lifecycle",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_utility_records_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_utility_records_scope_room_rooms",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "meter_id"],
            ["utility_meters.tenant_id", "utility_meters.community_id", "utility_meters.id"],
            name="fk_utility_records_scope_meter",
            ondelete="RESTRICT",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "supersedes_id"],
            ["utility_records.tenant_id", "utility_records.community_id", "utility_records.id"],
            name="fk_utility_records_scope_supersedes",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_utility_records"),
        sa.UniqueConstraint("tenant_id", "community_id", "id", name="uq_utility_records_scope_id"),
    )
    for column in ("tenant_id", "community_id", "room_id", "meter_id", "supersedes_id"):
        op.create_index(f"ix_utility_records_{column}", "utility_records", [column])
    op.create_index(
        "uq_utility_records_room_type_period_current",
        "utility_records",
        ["room_id", "utility_type", "billing_year", "billing_month"],
        unique=True,
        postgresql_where=sa.text("reading_status NOT IN ('corrected', 'void')"),
    )
    op.create_index(
        "ix_utility_records_room_period",
        "utility_records",
        ["room_id", "utility_type", "billing_year", "billing_month"],
    )


def downgrade() -> None:
    op.drop_table("utility_records")
    op.drop_table("utility_meter_replacements")
    op.drop_table("utility_meters")
