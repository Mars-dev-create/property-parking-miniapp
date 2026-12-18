"""Allow community logos in the governed file purpose constraint."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260906_0045"
down_revision: str | None = "20260905_0044"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


PURPOSE_CHECK = (
    "purpose IN ('shop_image', 'payment_proof', 'avatar', 'community_logo', 'asset_document')"
)


def _is_purpose_check(sqltext: str) -> bool:
    return (
        "purpose IN" in sqltext
        or "purpose)::text = ANY" in sqltext
        or "purpose::text = ANY" in sqltext
    )


def _replace_purpose_check(expression: str) -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    inspector.clear_cache()
    purpose_constraint = next(
        (
            constraint
            for constraint in inspector.get_check_constraints("files")
            if _is_purpose_check(constraint.get("sqltext") or "")
        ),
        None,
    )
    if purpose_constraint is None:
        op.create_check_constraint("ck_files_file_purpose", "files", expression)
        return
    name = purpose_constraint.get("name")
    if not name:
        raise RuntimeError("files purpose check constraint has no name")
    preparer = bind.dialect.identifier_preparer
    quoted_table = preparer.quote("files")
    op.execute(sa.text(f"ALTER TABLE {quoted_table} DROP CONSTRAINT {preparer.quote(name)}"))
    op.execute(
        sa.text(
            f"ALTER TABLE {quoted_table} ADD CONSTRAINT {preparer.quote(name)} CHECK ({expression})"
        )
    )


def upgrade() -> None:
    _replace_purpose_check(PURPOSE_CHECK)


def downgrade() -> None:
    _replace_purpose_check("purpose IN ('shop_image', 'payment_proof', 'avatar', 'asset_document')")
