from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import ResourceScope, room_scope_condition
from app.domains.people.security import SubjectDataProtector
from app.domains.room_features.catalog import ROOM_FEATURE_CATALOG, room_feature_definition
from app.domains.room_features.schemas import (
    RoomFeatureItemData,
    RoomFeaturesListData,
    RoomFeaturesUpdatedData,
    UpdatedRoomFeatureItemData,
    UpdateRoomFeatureItem,
    UpdateRoomFeaturesRequest,
)
from app.domains.room_features.service import (
    RoomFeatureRoomNotFoundError,
    RoomFeatureStateConflictError,
    build_room_feature_fingerprint,
)
from app.models.buildings import Building, Room
from app.models.identity_organization import GroupMember, UserProfile
from app.models.room_features import RoomFeatureRecord


@dataclass(frozen=True)
class RoomFeaturesActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope


class PostgresRoomFeaturesRepository:
    def __init__(self, session: AsyncSession, protector: SubjectDataProtector) -> None:
        self.session = session
        self.protector = protector

    async def list_room_features(
        self,
        *,
        actor: RoomFeaturesActorScope,
        room_id: UUID,
        include_sensitive: bool,
    ) -> RoomFeaturesListData:
        await self._room(self.session, actor=actor, room_id=room_id, lock=False)
        rows = list(
            (
                await self.session.execute(
                    select(RoomFeatureRecord, UserProfile.nickname)
                    .outerjoin(
                        GroupMember,
                        GroupMember.id == RoomFeatureRecord.verified_by_member_id,
                    )
                    .outerjoin(UserProfile, UserProfile.id == GroupMember.user_id)
                    .where(
                        RoomFeatureRecord.tenant_id == actor.tenant_id,
                        RoomFeatureRecord.community_id == actor.community_id,
                        RoomFeatureRecord.room_id == room_id,
                    )
                )
            ).all()
        )
        by_code = {record.feature_code: (record, nickname) for record, nickname in rows}
        items: list[RoomFeatureItemData] = []
        for definition in ROOM_FEATURE_CATALOG:
            current = by_code.get(definition.code)
            if current is None:
                items.append(
                    RoomFeatureItemData(
                        code=definition.code,
                        label=definition.label,
                        group=definition.group,
                        value_kind=definition.value_kind,
                        unit=definition.unit,
                        definition=definition.definition,
                        display_order=definition.display_order,
                        grid_visible=definition.grid_visible,
                        presence="unregistered",
                        has_note=False,
                        version=0,
                    )
                )
                continue
            record, nickname = current
            note = None
            if include_sensitive and record.note_ciphertext is not None:
                note = self.protector.decrypt_note(record.note_ciphertext).get_secret_value()
            items.append(
                RoomFeatureItemData(
                    code=definition.code,
                    label=definition.label,
                    group=definition.group,
                    value_kind=definition.value_kind,
                    unit=definition.unit,
                    definition=definition.definition,
                    display_order=definition.display_order,
                    grid_visible=definition.grid_visible,
                    presence=record.presence_state,
                    quantity=record.quantity,
                    flag_value=record.flag_value,
                    has_note=record.note_ciphertext is not None,
                    note=note,
                    verified_at=record.verified_at,
                    verified_by_member_id=record.verified_by_member_id,
                    verified_by_name=nickname,
                    version=record.version,
                )
            )
        return RoomFeaturesListData(room_id=room_id, items=items, total=len(items))

    async def update_room_features(
        self,
        *,
        actor: RoomFeaturesActorScope,
        room_id: UUID,
        payload: UpdateRoomFeaturesRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomFeaturesUpdatedData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._room(session, actor=actor, room_id=room_id, lock=True)
            building = await session.scalar(
                select(Building).where(
                    Building.id == room.building_id,
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == actor.community_id,
                    Building.deleted_at.is_(None),
                )
            )
            if building is None:
                raise RoomFeatureRoomNotFoundError("room building is unavailable")
            if building.status != "active" or room.status != "active":
                raise RoomFeatureStateConflictError(
                    "room features cannot be edited for inactive or archived resources"
                )

            codes = [item.code for item in payload.items]
            existing = list(
                (
                    await session.scalars(
                        select(RoomFeatureRecord)
                        .where(
                            RoomFeatureRecord.tenant_id == actor.tenant_id,
                            RoomFeatureRecord.community_id == actor.community_id,
                            RoomFeatureRecord.room_id == room_id,
                            RoomFeatureRecord.feature_code.in_(codes),
                        )
                        .with_for_update()
                    )
                ).all()
            )
            by_code = {record.feature_code: record for record in existing}
            before_items: list[dict[str, object]] = []
            after_items: list[dict[str, object]] = []
            response_items: list[UpdatedRoomFeatureItemData] = []
            for item in payload.items:
                record = by_code.get(item.code)
                current_version = record.version if record is not None else 0
                if current_version != item.version:
                    raise GovernedVersionConflictError(
                        f"expected feature version {item.version}, current {current_version}"
                    )
                before_items.append(self._audit_item(item.code, record))
                if record is None:
                    record = RoomFeatureRecord(
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        room_id=room_id,
                        feature_code=item.code,
                        presence_state="unregistered",
                        version=1,
                    )
                    session.add(record)
                else:
                    record.version += 1
                self._apply_update(record=record, item=item, actor=actor, now=current_time)
                await session.flush()
                after_items.append(self._audit_item(item.code, record))
                response_items.append(self._updated_item(record))

            data = RoomFeaturesUpdatedData(
                room_id=room_id,
                items=response_items,
                total=len(response_items),
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="room_feature_profile",
                resource_id=room_id,
                before={"items": before_items},
                after={"items": after_items},
                event_type="room_features.updated",
                event_payload={
                    "room_id": str(room_id),
                    "building_id": str(room.building_id),
                    "community_id": str(room.community_id),
                    "changed_codes": sorted(codes),
                    "versions": {item.code: item.version for item in response_items},
                },
                reason="更新户号居住特征",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="room_features.update",
                idempotency_key=idempotency_key,
                request_fingerprint=build_room_feature_fingerprint(
                    room_id=room_id,
                    payload=payload,
                    protector=self.protector,
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        data = RoomFeaturesUpdatedData.model_validate(result.response_data)
        return data.model_copy(update={"idempotency_replayed": result.idempotency_replayed})

    def _apply_update(
        self,
        *,
        record: RoomFeatureRecord,
        item: UpdateRoomFeatureItem,
        actor: RoomFeaturesActorScope,
        now: datetime,
    ) -> None:
        definition = room_feature_definition(item.code)
        record.presence_state = item.presence
        if item.presence == "unregistered":
            record.quantity = None
            record.flag_value = None
            record.note_ciphertext = None
            record.verified_at = None
            record.verified_by_member_id = None
            return
        record.quantity = item.quantity if definition.value_kind == "quantity" else None
        record.flag_value = item.flag_value if definition.value_kind == "flag" else None
        record.note_ciphertext = (
            self.protector.encrypt_note(item.note) if item.note is not None else None
        )
        record.verified_at = now
        record.verified_by_member_id = actor.member_id

    @staticmethod
    def _audit_item(code: str, record: RoomFeatureRecord | None) -> dict[str, object]:
        if record is None:
            return {
                "code": code,
                "presence": "unregistered",
                "quantity": None,
                "flag_value": None,
                "has_note": False,
                "verified_at": None,
                "verified_by_member_id": None,
                "version": 0,
            }
        return {
            "code": code,
            "presence": record.presence_state,
            "quantity": record.quantity,
            "flag_value": record.flag_value,
            "has_note": record.note_ciphertext is not None,
            "verified_at": record.verified_at.isoformat() if record.verified_at else None,
            "verified_by_member_id": (
                str(record.verified_by_member_id) if record.verified_by_member_id else None
            ),
            "version": record.version,
        }

    @staticmethod
    def _updated_item(record: RoomFeatureRecord) -> UpdatedRoomFeatureItemData:
        return UpdatedRoomFeatureItemData(
            code=record.feature_code,
            presence=record.presence_state,
            quantity=record.quantity,
            flag_value=record.flag_value,
            has_note=record.note_ciphertext is not None,
            verified_at=record.verified_at,
            verified_by_member_id=record.verified_by_member_id,
            version=record.version,
        )

    @staticmethod
    async def _room(
        session: AsyncSession,
        *,
        actor: RoomFeaturesActorScope,
        room_id: UUID,
        lock: bool,
    ) -> Room:
        statement = select(Room).where(
            Room.id == room_id,
            Room.tenant_id == actor.tenant_id,
            Room.community_id == actor.community_id,
            Room.deleted_at.is_(None),
            room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
        )
        if lock:
            statement = statement.with_for_update()
        room = await session.scalar(statement)
        if room is None:
            raise RoomFeatureRoomNotFoundError("room is unavailable in current scope")
        return room


__all__ = ["PostgresRoomFeaturesRepository", "RoomFeaturesActorScope"]
