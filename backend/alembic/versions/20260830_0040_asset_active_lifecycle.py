"""Converge asset/bill/utility status domains to the simplified lifecycle.

- 资产（楼栋/单元/楼层/户号/商铺/车位台账/车位）状态收敛为 `active`。
- 账单状态集合移除 `draft`，默认值收敛为 `issued`。
- 水电读数状态集合移除 `draft/calculated`，默认值收敛为 `issued`。
- 删除车位地图草稿表 `parking_map_drafts`（保存即正式版本）。

历史 `draft/inactive/archived` 数据必须先通过 `scripts/cleanup_legacy_assets.py`
在本地库显式清理，本迁移在存在违例数据时会以明确错误失败。
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260830_0040"
down_revision: str | None = "20260829_0039"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# (table, status_column, new_check_name, new_check_expression)
STATUS_CHECKS: list[tuple[str, str, str, str]] = [
    ("buildings", "status", "building_status", "status = 'active'"),
    ("building_units", "status", "building_unit_status", "status = 'active'"),
    ("building_floors", "status", "building_floor_status", "status = 'active'"),
    ("rooms", "status", "room_status", "status = 'active'"),
    ("shops", "status", "shop_status", "status = 'active'"),
    ("parking_ledgers", "status", "parking_ledger_status", "status = 'active'"),
    ("parking_spaces", "status", "parking_space_status", "status = 'active'"),
    (
        "property_fee_bills",
        "status",
        "property_fee_bill_status",
        "status IN ('issued', 'partially_paid', 'paid', 'overdue', 'void')",
    ),
    (
        "shop_fee_bills",
        "status",
        "shop_fee_bill_status",
        "status IN ('issued', 'partially_paid', 'paid', 'overdue', 'void')",
    ),
    (
        "parking_fee_bills",
        "status",
        "parking_fee_bill_status",
        "status IN ('issued', 'partially_paid', 'paid', 'overdue', 'void')",
    ),
    (
        "utility_records",
        "reading_status",
        "utility_record_status",
        "reading_status IN ('issued', 'corrected', 'void')",
    ),
]

LIFECYCLE_CHECKS: list[tuple[str, str, str]] = [
    (
        "property_fee_bills",
        "property_fee_bill_lifecycle",
        "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
        "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
        "(status = 'void' AND voided_at IS NOT NULL)",
    ),
    (
        "shop_fee_bills",
        "shop_fee_bill_lifecycle",
        "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
        "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
        "(status = 'void' AND voided_at IS NOT NULL)",
    ),
    (
        "parking_fee_bills",
        "parking_fee_bill_lifecycle",
        "(status IN ('issued', 'partially_paid', 'paid', 'overdue') "
        "AND issued_at IS NOT NULL AND voided_at IS NULL) OR "
        "(status = 'void' AND voided_at IS NOT NULL)",
    ),
    (
        "utility_records",
        "utility_record_lifecycle",
        "(reading_status = 'issued' AND issued_at IS NOT NULL "
        "AND corrected_at IS NULL AND voided_at IS NULL) OR "
        "(reading_status = 'corrected' AND issued_at IS NOT NULL "
        "AND corrected_at IS NOT NULL AND voided_at IS NULL) OR "
        "(reading_status = 'void' AND voided_at IS NOT NULL)",
    ),
]

NEW_DEFAULTS: list[tuple[str, str, str]] = [
    ("buildings", "status", "'active'"),
    ("building_units", "status", "'active'"),
    ("building_floors", "status", "'active'"),
    ("rooms", "status", "'active'"),
    ("shops", "status", "'active'"),
    ("parking_ledgers", "status", "'active'"),
    ("parking_spaces", "status", "'active'"),
    ("property_fee_bills", "status", "'issued'"),
    ("shop_fee_bills", "status", "'issued'"),
    ("parking_fee_bills", "status", "'issued'"),
    ("utility_records", "reading_status", "'issued'"),
]


def _drop_draft_checks(table: str) -> None:
    """按定义定位并删除包含 'draft' 的检查约束（避免依赖哈希约束名）。"""
    op.execute(
        f"""
        DO $$
        DECLARE
            constraint_name text;
        BEGIN
            FOR constraint_name IN
                SELECT con.conname
                FROM pg_constraint con
                JOIN pg_class rel ON rel.oid = con.conrelid
                JOIN pg_namespace nsp ON nsp.oid = rel.relnamespace
                WHERE nsp.nspname = current_schema()
                  AND rel.relname = '{table}'
                  AND con.contype = 'c'
                  AND pg_get_constraintdef(con.oid) LIKE '%draft%'
            LOOP
                EXECUTE format('ALTER TABLE {table} DROP CONSTRAINT %I', constraint_name);
            END LOOP;
        END $$;
        """
    )


def upgrade() -> None:
    for table, _column, check_name, expression in STATUS_CHECKS:
        _drop_draft_checks(table)
        op.create_check_constraint(check_name, table, expression)
    for table, check_name, expression in LIFECYCLE_CHECKS:
        # 生命周期检查已在按定义删除时一并移除；这里按模型命名重建。
        _drop_draft_checks(table)
        op.create_check_constraint(check_name, table, expression)
    for table, column, default in NEW_DEFAULTS:
        op.execute(f"ALTER TABLE {table} ALTER COLUMN {column} SET DEFAULT {default}")
    op.drop_table("parking_map_drafts")


def downgrade() -> None:
    raise NotImplementedError(
        "downgrade 不支持：状态收敛不可逆，且删除的草稿数据无法恢复；请回滚整个发布或重建数据库。"
    )
