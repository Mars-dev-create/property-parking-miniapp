"""Use database FK cascades for direct asset deletion.

Only foreign keys whose parent is an asset or its owned business record are changed;
subject/vehicle master records and tenant/user ownership remain protected.
"""

from collections.abc import Sequence

from alembic import op

revision: str = "20260831_0041"
down_revision: str | None = "20260830_0040"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        """
        DO $$
        DECLARE
            item record;
            definition text;
        BEGIN
            FOR item IN
                SELECT child.relname AS child_table,
                       con.conname AS constraint_name,
                       pg_get_constraintdef(con.oid) AS constraint_def
                FROM pg_constraint con
                JOIN pg_class child ON child.oid = con.conrelid
                JOIN pg_class parent ON parent.oid = con.confrelid
                JOIN pg_namespace ns ON ns.oid = child.relnamespace
                WHERE con.contype = 'f'
                  AND ns.nspname = current_schema()
                  AND parent.relname IN (
                    'buildings', 'building_units', 'building_floors', 'rooms',
                    'shops', 'parking_ledgers', 'parking_spaces',
                    'property_fee_bills', 'shop_fee_bills', 'parking_fee_bills',
                    'utility_records', 'utility_meters', 'parking_maps', 'payments'
                  )
                  -- A parent parking space is not owned business data.  Keep
                  -- the self-reference restrictive so deleting a parent
                  -- cannot silently remove independently managed child spaces.
                  AND NOT (
                    child.relname = 'parking_spaces'
                    AND con.conname = 'fk_parking_spaces_scope_parent'
                  )
            LOOP
                definition := regexp_replace(
                    item.constraint_def,
                    '\\s+ON DELETE (NO ACTION|RESTRICT|SET NULL|SET DEFAULT|CASCADE)',
                    '',
                    'gi'
                );
                EXECUTE format(
                    'ALTER TABLE %I DROP CONSTRAINT %I',
                    item.child_table,
                    item.constraint_name
                );
                EXECUTE format(
                    'ALTER TABLE %I ADD CONSTRAINT %I %s ON DELETE CASCADE',
                    item.child_table,
                    item.constraint_name,
                    definition
                );
            END LOOP;
        END $$;
        """
    )


def downgrade() -> None:
    raise NotImplementedError("asset delete cascade migration is irreversible")
