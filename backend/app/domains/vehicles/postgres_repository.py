from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import and_, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import (
    ResourceScope,
    parking_ledger_scope_condition,
    room_scope_condition,
)
from app.domains.vehicles.schemas import (
    BindRoomVehicleRequest,
    NewVehicleInput,
    RoomVehicleBindingData,
    RoomVehiclesListData,
    RoomVehicleUnboundData,
    UnbindRoomVehicleRequest,
    VehicleData,
    VehicleSearchData,
    VehicleSearchItemData,
)
from app.domains.vehicles.security import ProtectedPlateNumber, VehicleDataProtector
from app.domains.vehicles.service import (
    RoomVehicleBindingNotFoundError,
    RoomVehicleDuplicateError,
    VehicleDuplicateError,
    VehicleMetadataConflictError,
    VehicleNotFoundError,
    VehicleStateConflictError,
    build_vehicle_action_fingerprint,
)
from app.models.buildings import Building, BuildingUnit, Room
from app.models.parking import ParkingSpace, ParkingVehicleBinding
from app.models.vehicles import RoomVehicleBinding, Vehicle


@dataclass(frozen=True)
class VehicleActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope


class PostgresVehicleRepository:
    def __init__(self, session: AsyncSession, protector: VehicleDataProtector) -> None:
        self.session = session
        self.protector = protector

    async def list_room_vehicles(
        self,
        *,
        actor: VehicleActorScope,
        room_id: UUID,
        include_sensitive: bool,
    ) -> RoomVehiclesListData:
        await self._room(
            self.session,
            actor=actor,
            room_id=room_id,
            lock=False,
        )
        bindings = list(
            (
                await self.session.scalars(
                    select(RoomVehicleBinding)
                    .where(
                        RoomVehicleBinding.tenant_id == actor.tenant_id,
                        RoomVehicleBinding.community_id == actor.community_id,
                        RoomVehicleBinding.room_id == room_id,
                        RoomVehicleBinding.status == "active",
                        RoomVehicleBinding.deleted_at.is_(None),
                    )
                    .order_by(
                        RoomVehicleBinding.created_at,
                        RoomVehicleBinding.id,
                    )
                )
            ).all()
        )
        items = [
            await self._binding_data(
                self.session,
                binding=binding,
                include_sensitive=include_sensitive,
            )
            for binding in bindings
        ]
        return RoomVehiclesListData(room_id=room_id, items=items, total=len(items))

    async def search_vehicles(
        self,
        *,
        actor: VehicleActorScope,
        plate_number: SecretStr | None,
        brand: str | None,
        cursor: str | None,
        page_size: int,
    ) -> VehicleSearchData:
        normalized_brand = (brand or "").strip()
        plate_hash = (
            self.protector.protect_plate_number(plate_number).plate_number_hash
            if plate_number is not None
            else None
        )
        filter_signature = f"{plate_hash or ''}|{normalized_brand}"
        visible_binding = (
            select(RoomVehicleBinding.id)
            .where(
                RoomVehicleBinding.tenant_id == actor.tenant_id,
                RoomVehicleBinding.community_id == actor.community_id,
                RoomVehicleBinding.vehicle_id == Vehicle.id,
                RoomVehicleBinding.status == "active",
                RoomVehicleBinding.deleted_at.is_(None),
                RoomVehicleBinding.room_id.in_(
                    select(Room.id).where(
                        Room.tenant_id == actor.tenant_id,
                        Room.community_id == actor.community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                ),
            )
            .exists()
        )
        visible_parking_binding = (
            select(ParkingVehicleBinding.id)
            .join(ParkingSpace, ParkingSpace.id == ParkingVehicleBinding.space_id)
            .where(
                ParkingVehicleBinding.tenant_id == actor.tenant_id,
                ParkingVehicleBinding.community_id == actor.community_id,
                ParkingVehicleBinding.vehicle_id == Vehicle.id,
                ParkingVehicleBinding.status == "active",
                ParkingVehicleBinding.deleted_at.is_(None),
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(
                    actor.resource_scope,
                    ParkingSpace.ledger_id,
                ),
            )
            .exists()
        )
        conditions = [
            Vehicle.tenant_id == actor.tenant_id,
            Vehicle.status == "active",
            Vehicle.deleted_at.is_(None),
            visible_binding | visible_parking_binding,
        ]
        if plate_number is not None:
            conditions.append(Vehicle.plate_number_hash == plate_hash)
        if normalized_brand:
            escaped_brand = (
                normalized_brand.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            conditions.append(Vehicle.brand.ilike(f"%{escaped_brand}%", escape="\\"))

        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("vehicle search cursor is invalid") from error
            if cursor_created_at.tzinfo is None or cursor_filter != filter_signature:
                raise InvalidCursorError("vehicle search cursor does not match current filters")
            conditions.append(
                or_(
                    Vehicle.created_at < cursor_created_at,
                    and_(Vehicle.created_at == cursor_created_at, Vehicle.id < cursor_id),
                )
            )
        page = list(
            (
                await self.session.scalars(
                    select(Vehicle)
                    .where(*conditions)
                    .order_by(Vehicle.created_at.desc(), Vehicle.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        vehicles = page[:page_size]
        items = [
            VehicleSearchItemData(
                vehicle=self._vehicle_data(vehicle, include_sensitive=False),
                room_labels=await self._vehicle_room_labels(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    resource_scope=actor.resource_scope,
                    vehicle_id=vehicle.id,
                ),
            )
            for vehicle in vehicles
        ]
        next_cursor = None
        if has_more and vehicles:
            last_vehicle = vehicles[-1]
            next_cursor = encode_cursor(
                {
                    "created_at": last_vehicle.created_at.isoformat(),
                    "id": str(last_vehicle.id),
                    "filter": filter_signature,
                }
            )
        return VehicleSearchData(items=items, next_cursor=next_cursor, has_more=has_more)

    async def bind_room_vehicle(
        self,
        *,
        actor: VehicleActorScope,
        room_id: UUID,
        payload: BindRoomVehicleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomVehicleBindingData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._room(
                session,
                actor=actor,
                room_id=room_id,
                lock=True,
            )
            self._assert_room_writable(room)
            created_vehicle = False
            reused_by_plate = False
            if payload.vehicle is not None:
                vehicle, created_vehicle = await self._create_or_reuse_vehicle(
                    session,
                    actor=actor,
                    payload=payload.vehicle,
                )
                reused_by_plate = not created_vehicle
            else:
                assert payload.vehicle_id is not None
                vehicle = await self._visible_vehicle(
                    session,
                    actor=actor,
                    vehicle_id=payload.vehicle_id,
                    lock=True,
                )

            duplicate = await session.scalar(
                select(RoomVehicleBinding.id).where(
                    RoomVehicleBinding.room_id == room_id,
                    RoomVehicleBinding.vehicle_id == vehicle.id,
                    RoomVehicleBinding.status == "active",
                    RoomVehicleBinding.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise RoomVehicleDuplicateError("vehicle already has an active room binding")

            binding = RoomVehicleBinding(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room_id,
                vehicle_id=vehicle.id,
                relation_type=payload.relation_type,
                source=payload.source,
                reviewed_by_member_id=actor.member_id,
                started_at=payload.started_at or current_time,
                status="active",
            )
            session.add(binding)
            await session.flush()
            data = await self._binding_data(
                session,
                binding=binding,
                include_sensitive=False,
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="room_vehicle_binding",
                resource_id=binding.id,
                before={"room_id": str(room_id)},
                after={
                    "room_id": str(room_id),
                    "vehicle_id": str(vehicle.id),
                    "relation_type": binding.relation_type,
                    "source": binding.source,
                    "status": binding.status,
                    "version": binding.version,
                    "created_vehicle": created_vehicle,
                    "reused_by_plate": reused_by_plate,
                },
                event_type=(
                    "vehicle.created_and_bound" if created_vehicle else "room_vehicle.bound"
                ),
                event_payload={
                    "binding_id": str(binding.id),
                    "room_id": str(room_id),
                    "vehicle_id": str(vehicle.id),
                    "relation_type": binding.relation_type,
                    "source": binding.source,
                    "version": binding.version,
                },
                reason="创建或绑定户号车辆关系",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="room_vehicle.bind",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_vehicle_action_fingerprint(
                        resource_id=room_id,
                        action="room_vehicle.bind",
                        payload=self._bind_fingerprint_payload(payload),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return RoomVehicleBindingData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def unbind_room_vehicle(
        self,
        *,
        actor: VehicleActorScope,
        room_id: UUID,
        binding_id: UUID,
        payload: UnbindRoomVehicleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomVehicleUnboundData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._room(
                session,
                actor=actor,
                room_id=room_id,
                lock=True,
            )
            self._assert_room_writable(room)
            binding = await self._binding(
                session,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room_id,
                binding_id=binding_id,
                lock=True,
            )
            self._assert_version(binding.version, payload.version)
            if binding.status != "active":
                raise VehicleStateConflictError("binding is already inactive")
            binding.status = "inactive"
            binding.ended_at = current_time
            binding.reviewed_by_member_id = actor.member_id
            binding.version += 1
            await session.flush()
            response_data = {
                "binding_id": str(binding.id),
                "room_id": str(binding.room_id),
                "vehicle_id": str(binding.vehicle_id),
                "status": "inactive",
                "ended_at": current_time.isoformat(),
                "version": binding.version,
            }
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="room_vehicle_binding",
                resource_id=binding.id,
                before={
                    "relation_type": binding.relation_type,
                    "status": "active",
                    "version": payload.version,
                },
                after={
                    "relation_type": binding.relation_type,
                    "status": "inactive",
                    "version": binding.version,
                },
                event_type="room_vehicle.unbound",
                event_payload={
                    "binding_id": str(binding.id),
                    "room_id": str(binding.room_id),
                    "vehicle_id": str(binding.vehicle_id),
                    "version": binding.version,
                },
                reason=payload.reason,
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="room_vehicle.unbind",
                idempotency_key=idempotency_key,
                request_fingerprint=build_vehicle_action_fingerprint(
                    resource_id=binding_id,
                    action="room_vehicle.unbind",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return RoomVehicleUnboundData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def _create_or_reuse_vehicle(
        self,
        session: AsyncSession,
        *,
        actor: VehicleActorScope,
        payload: NewVehicleInput,
    ) -> tuple[Vehicle, bool]:
        protected = self.protector.protect_plate_number(payload.plate_number)
        existing = await session.scalar(
            select(Vehicle)
            .where(
                Vehicle.tenant_id == actor.tenant_id,
                Vehicle.plate_number_hash == protected.plate_number_hash,
                Vehicle.status == "active",
                Vehicle.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if existing is not None:
            if not await self._is_vehicle_visible(
                session,
                actor=actor,
                vehicle_id=existing.id,
            ):
                raise VehicleDuplicateError("plate already exists outside current scope")
            self._assert_vehicle_metadata(existing, payload)
            return existing, False
        vehicle = Vehicle(
            id=uuid4(),
            tenant_id=actor.tenant_id,
            plate_number_hash=protected.plate_number_hash,
            plate_number_ciphertext=protected.plate_number_ciphertext,
            plate_color=payload.plate_color,
            vehicle_type=payload.vehicle_type,
            brand=payload.brand,
            status="active",
        )
        session.add(vehicle)
        await session.flush()
        return vehicle, True

    async def _room(
        self,
        session: AsyncSession,
        *,
        actor: VehicleActorScope,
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
            raise RoomVehicleBindingNotFoundError("room is unavailable in current scope")
        return room

    async def _visible_vehicle(
        self,
        session: AsyncSession,
        *,
        actor: VehicleActorScope,
        vehicle_id: UUID,
        lock: bool,
    ) -> Vehicle:
        visible_binding = (
            select(RoomVehicleBinding.id)
            .where(
                RoomVehicleBinding.tenant_id == actor.tenant_id,
                RoomVehicleBinding.community_id == actor.community_id,
                RoomVehicleBinding.vehicle_id == vehicle_id,
                RoomVehicleBinding.deleted_at.is_(None),
                RoomVehicleBinding.room_id.in_(
                    select(Room.id).where(
                        Room.tenant_id == actor.tenant_id,
                        Room.community_id == actor.community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                ),
            )
            .exists()
        )
        statement = select(Vehicle).where(
            Vehicle.id == vehicle_id,
            Vehicle.tenant_id == actor.tenant_id,
            Vehicle.status == "active",
            Vehicle.deleted_at.is_(None),
            visible_binding
            | select(ParkingVehicleBinding.id)
            .join(ParkingSpace, ParkingSpace.id == ParkingVehicleBinding.space_id)
            .where(
                ParkingVehicleBinding.tenant_id == actor.tenant_id,
                ParkingVehicleBinding.community_id == actor.community_id,
                ParkingVehicleBinding.vehicle_id == vehicle_id,
                ParkingVehicleBinding.deleted_at.is_(None),
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(
                    actor.resource_scope,
                    ParkingSpace.ledger_id,
                ),
            )
            .exists(),
        )
        if lock:
            statement = statement.with_for_update()
        vehicle = await session.scalar(statement)
        if vehicle is None:
            raise VehicleNotFoundError("vehicle is unavailable in current scope")
        return vehicle

    async def _vehicle_room_labels(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        vehicle_id: UUID,
        resource_scope: ResourceScope,
    ) -> list[str]:
        rows = (
            await self.session.execute(
                select(Building.name, BuildingUnit.name, Room.display_name)
                .select_from(RoomVehicleBinding)
                .join(Room, Room.id == RoomVehicleBinding.room_id)
                .join(BuildingUnit, BuildingUnit.id == Room.unit_id)
                .join(Building, Building.id == Room.building_id)
                .where(
                    RoomVehicleBinding.tenant_id == tenant_id,
                    RoomVehicleBinding.community_id == community_id,
                    RoomVehicleBinding.vehicle_id == vehicle_id,
                    RoomVehicleBinding.status == "active",
                    RoomVehicleBinding.deleted_at.is_(None),
                    Room.deleted_at.is_(None),
                    BuildingUnit.deleted_at.is_(None),
                    Building.deleted_at.is_(None),
                    room_scope_condition(resource_scope, Room.building_id, Room.id),
                )
                .order_by(Building.name, BuildingUnit.sort_order, Room.position_order)
                .limit(3)
            )
        ).all()
        labels = [f"{building} · {unit} · {room}" for building, unit, room in rows]
        remaining = max(0, 3 - len(labels))
        if remaining:
            parking_rows = (
                await self.session.execute(
                    select(ParkingSpace.space_no, ParkingSpace.floor_label)
                    .select_from(ParkingVehicleBinding)
                    .join(ParkingSpace, ParkingSpace.id == ParkingVehicleBinding.space_id)
                    .where(
                        ParkingVehicleBinding.tenant_id == tenant_id,
                        ParkingVehicleBinding.community_id == community_id,
                        ParkingVehicleBinding.vehicle_id == vehicle_id,
                        ParkingVehicleBinding.status == "active",
                        ParkingVehicleBinding.deleted_at.is_(None),
                        ParkingSpace.deleted_at.is_(None),
                        parking_ledger_scope_condition(
                            resource_scope,
                            ParkingSpace.ledger_id,
                        ),
                    )
                    .order_by(ParkingSpace.floor_label, ParkingSpace.position_order)
                    .limit(remaining)
                )
            ).all()
            labels.extend(
                f"车位 {floor_label} · {space_no}" for space_no, floor_label in parking_rows
            )
        return labels

    async def _is_vehicle_visible(
        self,
        session: AsyncSession,
        *,
        actor: VehicleActorScope,
        vehicle_id: UUID,
    ) -> bool:
        binding_id = await session.scalar(
            select(RoomVehicleBinding.id).where(
                RoomVehicleBinding.tenant_id == actor.tenant_id,
                RoomVehicleBinding.community_id == actor.community_id,
                RoomVehicleBinding.vehicle_id == vehicle_id,
                RoomVehicleBinding.deleted_at.is_(None),
                RoomVehicleBinding.room_id.in_(
                    select(Room.id).where(
                        Room.tenant_id == actor.tenant_id,
                        Room.community_id == actor.community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                ),
            )
        )
        if binding_id is not None:
            return True
        parking_binding_id = await session.scalar(
            select(ParkingVehicleBinding.id)
            .join(ParkingSpace, ParkingSpace.id == ParkingVehicleBinding.space_id)
            .where(
                ParkingVehicleBinding.tenant_id == actor.tenant_id,
                ParkingVehicleBinding.community_id == actor.community_id,
                ParkingVehicleBinding.vehicle_id == vehicle_id,
                ParkingVehicleBinding.deleted_at.is_(None),
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(
                    actor.resource_scope,
                    ParkingSpace.ledger_id,
                ),
            )
        )
        return parking_binding_id is not None

    async def _binding(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        community_id: UUID,
        room_id: UUID,
        binding_id: UUID,
        lock: bool,
    ) -> RoomVehicleBinding:
        statement = select(RoomVehicleBinding).where(
            RoomVehicleBinding.id == binding_id,
            RoomVehicleBinding.tenant_id == tenant_id,
            RoomVehicleBinding.community_id == community_id,
            RoomVehicleBinding.room_id == room_id,
            RoomVehicleBinding.deleted_at.is_(None),
        )
        if lock:
            statement = statement.with_for_update()
        binding = await session.scalar(statement)
        if binding is None:
            raise RoomVehicleBindingNotFoundError("room vehicle binding is unavailable")
        return binding

    async def _binding_data(
        self,
        session: AsyncSession,
        *,
        binding: RoomVehicleBinding,
        include_sensitive: bool,
    ) -> RoomVehicleBindingData:
        vehicle = await session.scalar(
            select(Vehicle).where(
                Vehicle.id == binding.vehicle_id,
                Vehicle.tenant_id == binding.tenant_id,
                Vehicle.deleted_at.is_(None),
            )
        )
        if vehicle is None:
            raise VehicleNotFoundError("binding vehicle is unavailable")
        return RoomVehicleBindingData(
            binding_id=binding.id,
            room_id=binding.room_id,
            vehicle=self._vehicle_data(vehicle, include_sensitive=include_sensitive),
            relation_type=binding.relation_type,
            source=binding.source,
            status=binding.status,
            started_at=binding.started_at,
            ended_at=binding.ended_at,
            version=binding.version,
        )

    def _vehicle_data(self, vehicle: Vehicle, *, include_sensitive: bool) -> VehicleData:
        normalized = self.protector.decrypt_plate_number(vehicle.plate_number_ciphertext)
        return VehicleData(
            vehicle_id=vehicle.id,
            tenant_id=vehicle.tenant_id,
            display_plate_number=self.protector.mask_plate_number(normalized),
            full_plate_number=(normalized.get_secret_value() if include_sensitive else None),
            plate_color=vehicle.plate_color,
            vehicle_type=vehicle.vehicle_type,
            brand=vehicle.brand,
            status=vehicle.status,
            version=vehicle.version,
        )

    def _bind_fingerprint_payload(self, payload: BindRoomVehicleRequest) -> dict[str, object]:
        data: dict[str, object] = {
            "vehicle_id": str(payload.vehicle_id) if payload.vehicle_id else None,
            "relation_type": payload.relation_type,
            "source": payload.source,
            "started_at": payload.started_at.isoformat() if payload.started_at else None,
        }
        if payload.vehicle is not None:
            protected: ProtectedPlateNumber = self.protector.protect_plate_number(
                payload.vehicle.plate_number
            )
            data["vehicle"] = {
                "plate_number_hash": protected.plate_number_hash,
                "plate_color": payload.vehicle.plate_color,
                "vehicle_type": payload.vehicle.vehicle_type,
                "brand": payload.vehicle.brand,
            }
        return data

    @staticmethod
    def _assert_vehicle_metadata(vehicle: Vehicle, payload: NewVehicleInput) -> None:
        if (
            vehicle.plate_color != payload.plate_color
            or vehicle.vehicle_type != payload.vehicle_type
            or vehicle.brand != payload.brand
        ):
            raise VehicleMetadataConflictError("existing vehicle metadata differs")

    @staticmethod
    def _assert_room_writable(room: Room) -> None:
        if room.status != "active":
            raise VehicleStateConflictError(
                f"room vehicles cannot be edited while room is {room.status}"
            )

    @staticmethod
    def _assert_version(actual: int, expected: int) -> None:
        if actual != expected:
            raise GovernedVersionConflictError("resource version changed")

    @staticmethod
    def _raise_integrity_error(error: IntegrityError) -> None:
        constraint_name = getattr(error.orig, "constraint_name", None)
        if constraint_name == "uq_vehicles_tenant_plate_hash_active":
            raise VehicleDuplicateError("vehicle plate already exists") from error
        if constraint_name == "uq_room_vehicle_bindings_active_vehicle":
            raise RoomVehicleDuplicateError("room vehicle relation conflicts") from error
        raise error
