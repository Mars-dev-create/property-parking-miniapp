"""Repair the parking map ordering key in already-stamped databases."""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20260907_0046"
down_revision: str | None = "20260906_0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    columns = {column["name"]: column for column in inspector.get_columns("parking_maps")}

    if "zone_key" not in columns:
        op.add_column(
            "parking_maps",
            sa.Column(
                "zone_key",
                sa.String(length=32),
                server_default=sa.text("''"),
                nullable=True,
            ),
        )

    op.execute(
        sa.text(
            "UPDATE parking_maps "
            "SET zone_key = COALESCE(NULLIF(zone_code, ''), '') "
            "WHERE zone_key IS NULL"
        )
    )
    op.alter_column(
        "parking_maps",
        "zone_key",
        existing_type=sa.String(length=32),
        nullable=False,
        server_default=sa.text("''"),
    )

    index_names = {index["name"] for index in inspector.get_indexes("parking_maps")}
    if "uq_parking_maps_ledger_floor_zone" not in index_names:
        op.create_index(
            "uq_parking_maps_ledger_floor_zone",
            "parking_maps",
            ["ledger_id", "floor_no", "zone_key"],
            unique=True,
        )


def downgrade() -> None:
    raise NotImplementedError(
        "parking map zone key repair is irreversible; restore the pre-migration backup"
    )
