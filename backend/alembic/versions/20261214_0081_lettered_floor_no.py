"""Allow lettered floor numbers (J, Z, 3A, 夹层).

现场存在非数字楼层：设备层/夹层常叫 J 层、Z 层、3A。原来 floor_no 是
integer 且带 -20..200 约束，录不进去。改成 varchar(16)，保留纯数字楼层的
范围约束，同时放行字母、数字字母混合与中文。

约束名不能写死：SQLAlchemy 的命名约定会给 CheckConstraint 加表名前缀，
生产实际是 ck_rooms_ck_rooms_room_floor_number 这类名字。这里按
pg_constraint 动态查出「引用了 floor_no 的检查约束」再处理。

Revision ID: 20261214_0081
Revises: 20261213_0080
Create Date: 2026-12-14
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261214_0081"
down_revision: str | None = "20261213_0080"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("rooms", "building_floors")

FLOOR_CHECK = """
char_length(floor_no) BETWEEN 1 AND 16
AND (
    floor_no !~ '^-?[0-9]+$'
    OR (floor_no::int BETWEEN -20 AND 200 AND floor_no::int <> 0)
)
"""

NUMERIC_FLOOR_CHECK = "floor_no BETWEEN -20 AND 200 AND floor_no <> 0"

DROP_FLOOR_CONSTRAINTS = """
DO $$
DECLARE
    target record;
BEGIN
    FOR target IN
        SELECT con.conname, c.relname
        FROM pg_constraint con
        JOIN pg_class c ON c.oid = con.conrelid
        WHERE c.relname IN ('rooms', 'building_floors')
          AND con.contype = 'c'
          AND pg_get_constraintdef(con.oid) LIKE '%floor_no%'
          AND pg_get_constraintdef(con.oid) NOT LIKE '%char_length%'
    LOOP
        EXECUTE format(
            'ALTER TABLE %I DROP CONSTRAINT %I',
            target.relname,
            target.conname
        );
    END LOOP;
END
$$;
"""


def _replace_constraints(check_sql: str, column_type: str, using: str) -> None:
    op.execute(DROP_FLOOR_CONSTRAINTS)
    for table in TABLES:
        op.execute(
            f"ALTER TABLE {table} ALTER COLUMN floor_no TYPE {column_type} "
            f"USING {using}"
        )
        op.execute(
            f"ALTER TABLE {table} ADD CONSTRAINT {table}_floor_number_range "
            f"CHECK ({check_sql})"
        )


def upgrade() -> None:
    _replace_constraints(FLOOR_CHECK, "varchar(16)", "floor_no::text")


def downgrade() -> None:
    # 字母楼层没有数值对应，回退时 Postgres 会直接报错中止，不会静默丢数据。
    _replace_constraints(NUMERIC_FLOOR_CHECK, "integer", "floor_no::integer")
