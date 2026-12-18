"""Add structured room-feature facts and statistics projections.

Revision ID: 20260816_0034
Revises: 20260816_0033
Create Date: 2026-08-16 23:30:00.000000
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260816_0034"
down_revision: str | None = "20260816_0033"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    connection = op.get_bind()
    op.create_table(
        "room_feature_records",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("feature_code", sa.String(length=32), nullable=False),
        sa.Column(
            "presence_state",
            sa.String(length=20),
            server_default=sa.text("'unregistered'"),
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("flag_value", sa.Boolean(), nullable=True),
        sa.Column("note_ciphertext", sa.LargeBinary(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_by_member_id", sa.Uuid(), nullable=True),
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
            "feature_code IN ("
            "'elderly', 'child', 'disabled', 'party_member', "
            "'low_income_household', 'pet', 'pet_cat', 'pet_dog', 'pet_other', "
            "'for_sale', 'vehicle'"
            ")",
            name="ck_room_feature_records_room_feature_record_code",
        ),
        sa.CheckConstraint(
            "presence_state IN ('unregistered', 'none', 'present')",
            name="ck_room_feature_records_room_feature_record_presence",
        ),
        sa.CheckConstraint(
            "(presence_state = 'unregistered' AND quantity IS NULL "
            "AND flag_value IS NULL AND note_ciphertext IS NULL "
            "AND verified_at IS NULL AND verified_by_member_id IS NULL) OR "
            "(presence_state IN ('none', 'present') "
            "AND verified_at IS NOT NULL AND verified_by_member_id IS NOT NULL)",
            name="ck_room_feature_records_room_feature_record_verification",
        ),
        sa.CheckConstraint(
            "(feature_code IN ("
            "'elderly', 'child', 'disabled', 'party_member', "
            "'pet_cat', 'pet_dog', 'pet_other'"
            ") AND flag_value IS NULL AND ("
            "(presence_state = 'unregistered' AND quantity IS NULL) OR "
            "(presence_state = 'none' AND quantity = 0) OR "
            "(presence_state = 'present' AND quantity BETWEEN 1 AND 99)"
            ")) OR "
            "(feature_code IN ('low_income_household', 'pet', 'for_sale', 'vehicle') "
            "AND quantity IS NULL AND ("
            "(presence_state = 'unregistered' AND flag_value IS NULL) OR "
            "(presence_state = 'none' AND flag_value IS FALSE) OR "
            "(presence_state = 'present' AND flag_value IS TRUE)"
            "))",
            name="ck_room_feature_records_room_feature_record_value",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_feature_records_scope_room_rooms",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_room_feature_records_tenant_id_tenants",
        ),
        sa.ForeignKeyConstraint(
            ["verified_by_member_id"],
            ["group_members.id"],
            name="fk_room_feature_records_verified_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_room_feature_records"),
        sa.UniqueConstraint(
            "room_id",
            "feature_code",
            name="uq_room_feature_records_room_code",
        ),
    )
    op.create_index(
        "ix_room_feature_records_community_id",
        "room_feature_records",
        ["community_id"],
    )
    op.create_index(
        "ix_room_feature_records_room_id",
        "room_feature_records",
        ["room_id"],
    )
    op.create_index(
        "ix_room_feature_records_room_updated",
        "room_feature_records",
        ["room_id", "updated_at"],
    )
    op.create_index(
        "ix_room_feature_records_scope_code_presence",
        "room_feature_records",
        ["tenant_id", "community_id", "feature_code", "presence_state"],
    )
    op.create_index(
        "ix_room_feature_records_tenant_id",
        "room_feature_records",
        ["tenant_id"],
    )
    op.create_index(
        "ix_room_feature_records_verified_by_member_id",
        "room_feature_records",
        ["verified_by_member_id"],
    )
    op.create_table(
        "statistics_room_feature_projections",
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("feature_code", sa.String(length=32), nullable=False),
        sa.Column("building_id", sa.Uuid(), nullable=False),
        sa.Column("unit_id", sa.Uuid(), nullable=False),
        sa.Column("presence_state", sa.String(length=20), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("flag_value", sa.Boolean(), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source_version", sa.Integer(), nullable=False),
        sa.Column("refreshed_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "feature_code IN ("
            "'elderly', 'child', 'disabled', 'party_member', "
            "'low_income_household', 'pet', 'pet_cat', 'pet_dog', 'pet_other', "
            "'for_sale', 'vehicle'"
            ")",
            name=("ck_statistics_room_feature_projections_statistics_room_feature_projection_code"),
        ),
        sa.CheckConstraint(
            "presence_state IN ('none', 'present')",
            name=(
                "ck_statistics_room_feature_projections_statistics_room_feature_projection_presence"
            ),
        ),
        sa.CheckConstraint(
            "(feature_code IN ("
            "'elderly', 'child', 'disabled', 'party_member', "
            "'pet_cat', 'pet_dog', 'pet_other'"
            ") AND flag_value IS NULL AND ("
            "(presence_state = 'none' AND quantity = 0) OR "
            "(presence_state = 'present' AND quantity BETWEEN 1 AND 99)"
            ")) OR "
            "(feature_code IN ('low_income_household', 'pet', 'for_sale', 'vehicle') "
            "AND quantity IS NULL AND ("
            "(presence_state = 'none' AND flag_value IS FALSE) OR "
            "(presence_state = 'present' AND flag_value IS TRUE)"
            "))",
            name=(
                "ck_statistics_room_feature_projections_statistics_room_feature_projection_value"
            ),
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id"],
            ["communities.tenant_id", "communities.id"],
            name="fk_statistics_room_feature_projections_scope_communities",
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id"],
            ["tenants.id"],
            name="fk_statistics_room_feature_projections_tenant_id_tenants",
        ),
        sa.PrimaryKeyConstraint(
            "tenant_id",
            "community_id",
            "room_id",
            "feature_code",
            name="pk_statistics_room_feature_projections",
        ),
    )
    op.create_index(
        "ix_statistics_room_feature_projections_building_id",
        "statistics_room_feature_projections",
        ["building_id"],
    )
    op.create_index(
        "ix_statistics_room_feature_projections_dashboard",
        "statistics_room_feature_projections",
        ["tenant_id", "community_id", "feature_code", "building_id"],
    )
    op.create_index(
        "ix_statistics_room_feature_projections_room",
        "statistics_room_feature_projections",
        ["tenant_id", "community_id", "room_id"],
    )
    op.create_index(
        "ix_statistics_room_feature_projections_unit_id",
        "statistics_room_feature_projections",
        ["unit_id"],
    )
    connection.execute(
        sa.text(
            """
            INSERT INTO permissions (code, name, description, risk_level)
            VALUES
                (
                    'room_feature.read',
                    '户号特征查看',
                    '查看当前作用域内户号的结构化居住人员和宠物特征。',
                    'medium'
                ),
                (
                    'room_feature.write',
                    '户号特征编辑',
                    '登记、核实和修改当前作用域内户号的敏感居住特征。',
                    'high'
                ),
                (
                    'room_feature.statistics',
                    '户号特征统计',
                    '查看当前作用域内户号特征的聚合统计与受控下钻。',
                    'high'
                )
            ON CONFLICT (code) DO UPDATE SET
                name = EXCLUDED.name,
                description = EXCLUDED.description,
                risk_level = EXCLUDED.risk_level
            """
        )
    )
    connection.execute(
        sa.text(
            """
            INSERT INTO role_permissions (role_id, permission_code, allowed)
            SELECT roles.id, permissions.code, roles.code = 'OWNER'
            FROM roles
            CROSS JOIN permissions
            WHERE roles.is_system IS TRUE
              AND roles.deleted_at IS NULL
              AND permissions.code IN (
                  'room_feature.read',
                  'room_feature.write',
                  'room_feature.statistics'
              )
            ON CONFLICT (role_id, permission_code) DO UPDATE SET
                allowed = EXCLUDED.allowed
            """
        )
    )


def downgrade() -> None:
    connection = op.get_bind()
    op.drop_index(
        "ix_statistics_room_feature_projections_unit_id",
        table_name="statistics_room_feature_projections",
    )
    op.drop_index(
        "ix_statistics_room_feature_projections_room",
        table_name="statistics_room_feature_projections",
    )
    op.drop_index(
        "ix_statistics_room_feature_projections_dashboard",
        table_name="statistics_room_feature_projections",
    )
    op.drop_index(
        "ix_statistics_room_feature_projections_building_id",
        table_name="statistics_room_feature_projections",
    )
    op.drop_table("statistics_room_feature_projections")
    connection.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_code IN ("
            "'room_feature.read', 'room_feature.write', 'room_feature.statistics'"
            ")"
        )
    )
    connection.execute(
        sa.text(
            "DELETE FROM permissions WHERE code IN ("
            "'room_feature.read', 'room_feature.write', 'room_feature.statistics'"
            ")"
        )
    )
    op.drop_index(
        "ix_room_feature_records_verified_by_member_id",
        table_name="room_feature_records",
    )
    op.drop_index("ix_room_feature_records_tenant_id", table_name="room_feature_records")
    op.drop_index(
        "ix_room_feature_records_scope_code_presence",
        table_name="room_feature_records",
    )
    op.drop_index(
        "ix_room_feature_records_room_updated",
        table_name="room_feature_records",
    )
    op.drop_index("ix_room_feature_records_room_id", table_name="room_feature_records")
    op.drop_index(
        "ix_room_feature_records_community_id",
        table_name="room_feature_records",
    )
    op.drop_table("room_feature_records")
