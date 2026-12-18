"""按户号一次性结清全部欠费的收款批次。

现有 payments 表有硬约束 num_nonnulls(property_fee_bill_id, ...) = 1，
即一笔流水只能对应一张账单。跨年合并缴纳不能破坏这个约束，因此新增
payment_batches 记录「本次实收」，payments 通过 batch_id 归属批次，
每张账单仍各自产生一条 payments 行并各自绑定凭证。
"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "20261213_0079"
down_revision: str | None = "20261213_0078"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "payment_batches",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("tenant_id", sa.Uuid(), nullable=False),
        sa.Column("community_id", sa.Uuid(), nullable=False),
        sa.Column("room_id", sa.Uuid(), nullable=False),
        sa.Column("total_amount_cents", sa.BigInteger(), nullable=False),
        sa.Column("method", sa.String(length=20), nullable=False),
        sa.Column("paid_at", sa.Date(), nullable=False),
        sa.Column("operator_member_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default=sa.text("'succeeded'")),
        sa.Column("note", sa.String(length=500), nullable=False, server_default=sa.text("''")),
        sa.Column("version", sa.Integer(), nullable=False, server_default=sa.text("1")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "tenant_id",
            "community_id",
            "id",
            name="uq_payment_batches_scope_id",
        ),
        sa.CheckConstraint(
            "total_amount_cents > 0",
            name="payment_batch_amount_positive",
        ),
        sa.CheckConstraint(
            "method IN ('cash', 'bank_transfer', 'wechat', 'other')",
            name="payment_batch_method",
        ),
        sa.CheckConstraint(
            "status IN ('succeeded', 'reversed')",
            name="payment_batch_status",
        ),
        sa.ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_payment_batches_scope_room_rooms",
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        "ix_payment_batches_room_paid",
        "payment_batches",
        ["room_id", "paid_at"],
    )
    op.create_index(
        "ix_payment_batches_tenant_id",
        "payment_batches",
        ["tenant_id"],
    )

    # payments 增加批次归属：同一批次内的多条流水共享 batch_id，各自仍绑定一张账单。
    op.add_column(
        "payments",
        sa.Column("batch_id", sa.Uuid(), nullable=True),
    )
    op.create_index(
        "ix_payments_batch_id",
        "payments",
        ["batch_id"],
    )


def downgrade() -> None:
    op.drop_index("ix_payments_batch_id", table_name="payments")
    op.drop_column("payments", "batch_id")
    op.drop_index("ix_payment_batches_tenant_id", table_name="payment_batches")
    op.drop_index("ix_payment_batches_room_paid", table_name="payment_batches")
    op.drop_table("payment_batches")
