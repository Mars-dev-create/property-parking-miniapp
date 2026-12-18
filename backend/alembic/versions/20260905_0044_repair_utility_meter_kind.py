"""Repair the missing utility meter kind column in an already-stamped database.

Revision ID: 20260905_0044
Revises: 20260904_0043
Create Date: 2026-09-05
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260905_0044"
down_revision: str | None = "20260904_0043"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"]: column for column in inspector.get_columns("utility_meters")}
    if "meter_kind" not in columns:
        op.add_column(
            "utility_meters",
            sa.Column("meter_kind", sa.String(length=20), nullable=True),
        )
    # The sole legacy production record was explicitly approved for this one-time
    # backfill. Do not retain a server default: every future meter must provide
    # its business classification explicitly.
    op.execute(sa.text("UPDATE utility_meters SET meter_kind = 'fixed' WHERE meter_kind IS NULL"))
    if columns.get("meter_kind", {}).get("nullable", True):
        op.alter_column(
            "utility_meters",
            "meter_kind",
            existing_type=sa.String(length=20),
            nullable=False,
        )
    op.alter_column(
        "utility_meters",
        "meter_number",
        existing_type=sa.String(length=64),
        nullable=True,
    )
    op.alter_column(
        "utility_meters",
        "installed_on",
        existing_type=sa.Date(),
        nullable=True,
    )
    KIND_CHECK = "meter_kind IN ('fixed', 'manual', 'property')"
    NUMBER_REQUIRED_CHECK = "meter_kind = 'property' OR meter_number IS NOT NULL"

    def replace_check(markers: tuple[str, ...], expression: str, constraint_name: str) -> None:
        bind = op.get_bind()
        check_inspector = sa.inspect(bind)
        check_inspector.clear_cache()
        preparer = bind.dialect.identifier_preparer
        quoted_table = preparer.quote("utility_meters")
        for constraint in check_inspector.get_check_constraints("utility_meters"):
            sqltext = constraint.get("sqltext") or ""
            existing_name = constraint.get("name")
            if existing_name and all(marker in sqltext for marker in markers):
                op.execute(
                    sa.text(
                        f"ALTER TABLE {quoted_table} "
                        f"DROP CONSTRAINT {preparer.quote(existing_name)}"
                    )
                )
        op.create_check_constraint(constraint_name, "utility_meters", expression)

    replace_check(
        ("'fixed'", "'manual'"),
        KIND_CHECK,
        "ck_utility_meters_utility_meter_kind",
    )
    replace_check(
        ("meter_number IS NOT NULL",),
        NUMBER_REQUIRED_CHECK,
        "ck_utility_meters_utility_meter_number_required",
    )


def downgrade() -> None:
    raise NotImplementedError(
        "utility meter kind repair is irreversible; restore the pre-migration backup"
    )
