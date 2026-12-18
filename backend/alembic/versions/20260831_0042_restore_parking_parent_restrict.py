"""Keep the parking-space parent self-reference restrictive."""

from collections.abc import Sequence

from alembic import op

revision: str = "20260831_0042"
down_revision: str | None = "20260831_0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE
            definition text;
        BEGIN
            SELECT pg_get_constraintdef(oid)
              INTO definition
              FROM pg_constraint
             WHERE conname = 'fk_parking_spaces_scope_parent'
               AND conrelid = 'parking_spaces'::regclass;

            IF definition IS NOT NULL
               AND definition ILIKE '%ON DELETE CASCADE%' THEN
                ALTER TABLE parking_spaces
                    DROP CONSTRAINT fk_parking_spaces_scope_parent;
                definition := regexp_replace(
                    definition,
                    '\\s+ON DELETE (NO ACTION|RESTRICT|SET NULL|SET DEFAULT|CASCADE)',
                    '',
                    'gi'
                );
                EXECUTE format(
                    'ALTER TABLE parking_spaces ADD CONSTRAINT '
                    'fk_parking_spaces_scope_parent %s ON DELETE RESTRICT',
                    definition
                );
            END IF;
        END $$;
        """
    )


def downgrade() -> None:
    raise NotImplementedError("parking parent restriction migration is irreversible")
