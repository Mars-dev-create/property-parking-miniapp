"""Allow parking subject/vehicle unbind reasons to be empty.

Revision ID: 20261019_0057
Revises: 20261017_0056
Create Date: 2026-10-19 10:30:00.000000
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20261019_0057"
down_revision: str | None = "20261017_0056"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OPTIONAL_REASON_CHECK = (
    "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
    "(status = 'inactive' AND ended_at IS NOT NULL AND ended_at > started_at "
    "AND (ended_reason IS NULL OR char_length(ended_reason) <= 500))"
)
REQUIRED_REASON_CHECK = (
    "(status = 'active' AND ended_at IS NULL AND ended_reason IS NULL) OR "
    "(status = 'inactive' AND ended_at IS NOT NULL AND ended_at > started_at "
    "AND char_length(ended_reason) BETWEEN 2 AND 500)"
)


def upgrade() -> None:
    for table_name, constraint_name in (
        (
            "parking_subject_bindings",
            "ck_parking_subject_bindings_parking_subject_binding_end_state",
        ),
        (
            "parking_vehicle_bindings",
            "ck_parking_vehicle_bindings_parking_vehicle_binding_end_state",
        ),
    ):
        op.drop_constraint(constraint_name, table_name, type_="check")
        op.create_check_constraint(constraint_name, table_name, OPTIONAL_REASON_CHECK)


def downgrade() -> None:
    for table_name, constraint_name in (
        (
            "parking_subject_bindings",
            "ck_parking_subject_bindings_parking_subject_binding_end_state",
        ),
        (
            "parking_vehicle_bindings",
            "ck_parking_vehicle_bindings_parking_vehicle_binding_end_state",
        ),
    ):
        op.drop_constraint(constraint_name, table_name, type_="check")
        op.create_check_constraint(constraint_name, table_name, REQUIRED_REASON_CHECK)
