from datetime import datetime
from uuid import UUID

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    LargeBinary,
    String,
    UniqueConstraint,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import (
    Base,
    TenantScopedMixin,
    TimestampMixin,
    UUIDPrimaryKeyMixin,
    VersionedMixin,
)


class RoomFeatureRecord(
    UUIDPrimaryKeyMixin,
    TenantScopedMixin,
    TimestampMixin,
    VersionedMixin,
    Base,
):
    __tablename__ = "room_feature_records"
    __table_args__ = (
        UniqueConstraint(
            "room_id",
            "feature_code",
            name="uq_room_feature_records_room_code",
        ),
        CheckConstraint(
            "feature_code IN ("
            "'elderly', 'child', 'disabled', 'party_member', "
            "'low_income_household', 'pet', 'pet_cat', 'pet_dog', 'pet_other', "
            "'for_sale', 'vehicle'"
            ")",
            name="room_feature_record_code",
        ),
        CheckConstraint(
            "presence_state IN ('unregistered', 'none', 'present')",
            name="room_feature_record_presence",
        ),
        CheckConstraint(
            "(presence_state = 'unregistered' AND quantity IS NULL "
            "AND flag_value IS NULL AND note_ciphertext IS NULL "
            "AND verified_at IS NULL AND verified_by_member_id IS NULL) OR "
            "(presence_state IN ('none', 'present') "
            "AND verified_at IS NOT NULL AND verified_by_member_id IS NOT NULL)",
            name="room_feature_record_verification",
        ),
        CheckConstraint(
            "(feature_code IN ("
            "'elderly', 'child', 'disabled', 'party_member', "
            "'pet_cat', 'pet_dog', 'pet_other'"
            ") AND flag_value IS NULL AND ("
            "(presence_state = 'unregistered' AND quantity IS NULL) OR "
            "(presence_state = 'none' AND quantity = 0) OR "
            "(presence_state = 'present' AND quantity BETWEEN 1 AND 99)"
            ")) OR "
            "(feature_code IN ('low_income_household', 'pet', 'for_sale', 'vehicle') "
            "AND quantity IS NULL AND ("
            "(presence_state = 'unregistered' AND flag_value IS NULL) OR "
            "(presence_state = 'none' AND flag_value IS FALSE) OR "
            "(presence_state = 'present' AND flag_value IS TRUE)"
            "))",
            name="room_feature_record_value",
        ),
        ForeignKeyConstraint(
            ["tenant_id", "community_id", "room_id"],
            ["rooms.tenant_id", "rooms.community_id", "rooms.id"],
            name="fk_room_feature_records_scope_room_rooms",
            ondelete="CASCADE",
        ),
        Index(
            "ix_room_feature_records_scope_code_presence",
            "tenant_id",
            "community_id",
            "feature_code",
            "presence_state",
        ),
        Index("ix_room_feature_records_room_updated", "room_id", "updated_at"),
    )

    tenant_id: Mapped[UUID] = mapped_column(
        Uuid,
        ForeignKey("tenants.id", name="fk_room_feature_records_tenant_id_tenants"),
        nullable=False,
        index=True,
    )
    community_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    room_id: Mapped[UUID] = mapped_column(Uuid, nullable=False, index=True)
    feature_code: Mapped[str] = mapped_column(String(32), nullable=False)
    presence_state: Mapped[str] = mapped_column(
        String(20),
        nullable=False,
        server_default=text("'unregistered'"),
    )
    quantity: Mapped[int | None] = mapped_column(Integer)
    flag_value: Mapped[bool | None] = mapped_column(Boolean)
    note_ciphertext: Mapped[bytes | None] = mapped_column(LargeBinary)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    verified_by_member_id: Mapped[UUID | None] = mapped_column(
        Uuid,
        ForeignKey(
            "group_members.id",
            name="fk_room_feature_records_verified_by_member_id_group_members",
            ondelete="RESTRICT",
        ),
        index=True,
    )


__all__ = ["RoomFeatureRecord"]
