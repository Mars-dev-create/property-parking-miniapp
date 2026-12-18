"""Allow community logos in already-stamped file binding constraints."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260908_0047"
down_revision: str | None = "20260907_0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


RESOURCE_TYPE_CHECK = (
    "resource_type IN "
    "('shop', 'payment', 'utility_record', 'profile', 'community', 'vehicle', 'parking')"
)
BINDING_TYPE_CHECK = (
    "binding_type IN ('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document')"
)


def _is_enum_check(sqltext: str, column: str) -> bool:
    return (
        f"{column} IN" in sqltext
        or f"{column})::text = ANY" in sqltext
        or f"{column}::text = ANY" in sqltext
    )


def _replace_enum_check(table: str, column: str, expression: str, constraint_name: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    inspector.clear_cache()
    matching = [
        constraint
        for constraint in inspector.get_check_constraints(table)
        if _is_enum_check(constraint.get("sqltext") or "", column)
    ]
    preparer = bind.dialect.identifier_preparer
    quoted_table = preparer.quote(table)
    for constraint in matching:
        name = constraint.get("name")
        if name:
            op.execute(
                sa.text(f"ALTER TABLE {quoted_table} DROP CONSTRAINT {preparer.quote(name)}")
            )
    op.execute(
        sa.text(
            f"ALTER TABLE {quoted_table} ADD CONSTRAINT {preparer.quote(constraint_name)} "
            f"CHECK ({expression})"
        )
    )


def upgrade() -> None:
    _replace_enum_check(
        "file_bindings",
        "resource_type",
        RESOURCE_TYPE_CHECK,
        "ck_file_bindings_file_binding_resource_type",
    )
    _replace_enum_check(
        "file_bindings",
        "binding_type",
        BINDING_TYPE_CHECK,
        "ck_file_bindings_file_binding_type",
    )


def downgrade() -> None:
    raise NotImplementedError(
        "community logo file binding repair is irreversible; restore the pre-migration backup"
    )
