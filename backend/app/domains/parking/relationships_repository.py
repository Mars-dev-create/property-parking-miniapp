from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import parking_ledger_scope_condition
from app.domains.parking.postgres_repository import ParkingActorScope
from app.domains.parking.schemas import (
    BindParkingSubjectRequest,
    BindParkingVehicleRequest,
    ParkingRelationshipUnboundData,
    ParkingSubjectBindingData,
    ParkingSubjectsListData,
    ParkingVehicleBindingData,
    ParkingVehiclesListData,
    UnbindParkingRelationshipRequest,
)
from app.domains.parking.service import (
    ParkingPrimaryRelationshipConflictError,
    ParkingRelationshipDuplicateError,
    ParkingRelationshipNotFoundError,
    ParkingSpaceNotFoundError,
    ParkingStateConflictError,
    build_parking_action_fingerprint,
)
from app.domains.people.postgres_repository import (
    PostgresSubjectsRepository,
    SubjectsActorScope,
)
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.postgres_repository import (
    PostgresVehicleRepository,
    VehicleActorScope,
)
from app.domains.vehicles.security import VehicleDataProtector
from app.models.parking import (
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
)
from app.models.people import Subject
from app.models.vehicles import Vehicle


class PostgresParkingRelationshipsRepository:
    def __init__(
        self,
        session: AsyncSession,
        subject_protector: SubjectDataProtector,
        vehicle_protector: VehicleDataProtector,
    ) -> None:
        self.session = session
        self.subjects = PostgresSubjectsRepository(session, subject_protector)
        self.vehicles = PostgresVehicleRepository(session, vehicle_protector)

    async def list_subjects(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        include_sensitive: bool,
    ) -> ParkingSubjectsListData:
        await self._space(
            self.session,
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            lock=False,
        )
        bindings = list(
            (
                await self.session.scalars(
                    select(ParkingSubjectBinding)
                    .where(
                        ParkingSubjectBinding.tenant_id == actor.tenant_id,
                        ParkingSubjectBinding.community_id == actor.community_id,
                        ParkingSubjectBinding.ledger_id == ledger_id,
                        ParkingSubjectBinding.space_id == space_id,
                        ParkingSubjectBinding.status == "active",
                        ParkingSubjectBinding.deleted_at.is_(None),
                    )
                    .order_by(
                        ParkingSubjectBinding.is_primary.desc(),
                        ParkingSubjectBinding.relation_type,
                        ParkingSubjectBinding.started_at,
                        ParkingSubjectBinding.id,
                    )
                )
            ).all()
        )
        items = [
            await self._subject_binding_data(
                binding,
                include_sensitive=include_sensitive,
            )
            for binding in bindings
        ]
        return ParkingSubjectsListData(
            ledger_id=ledger_id,
            space_id=space_id,
            items=items,
            total=len(items),
        )

    async def bind_subject(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        payload: BindParkingSubjectRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingSubjectBindingData:
        current_time = now or datetime.now(UTC)
        fingerprint = self.subjects._bind_fingerprint_payload(payload)  # noqa: SLF001
        fingerprint["is_primary"] = payload.is_primary

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            space = await self._space(
                session,
                actor=actor,
                ledger_id=ledger_id,
                space_id=space_id,
                lock=True,
            )
            self._assert_space_writable(space)
            created_subject = payload.subject is not None
            if payload.subject is not None:
                subject = await self.subjects._create_subject(  # noqa: SLF001
                    session,
                    tenant_id=actor.tenant_id,
                    payload=payload.subject,
                )
            else:
                assert payload.subject_id is not None
                subject = await self.subjects._visible_subject(  # noqa: SLF001
                    session,
                    actor=self._subject_actor(actor),
                    subject_id=payload.subject_id,
                    lock=True,
                )
            duplicate = await session.scalar(
                select(ParkingSubjectBinding.id).where(
                    ParkingSubjectBinding.space_id == space_id,
                    ParkingSubjectBinding.subject_id == subject.id,
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise ParkingRelationshipDuplicateError(
                    "subject already has an active parking binding"
                )
            started_at = payload.started_at or current_time
            if payload.is_primary:
                await self._assert_subject_primary_interval(
                    session,
                    space_id=space_id,
                    started_at=started_at,
                )
            binding = ParkingSubjectBinding(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                ledger_id=ledger_id,
                space_id=space_id,
                subject_id=subject.id,
                relation_type=payload.relation_type,
                is_primary=payload.is_primary,
                source=payload.source,
                reviewed_by_member_id=actor.member_id,
                started_at=started_at,
                status="active",
            )
            session.add(binding)
            await session.flush()
            data = await self._subject_binding_data(binding, include_sensitive=False)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="parking_subject_binding",
                resource_id=binding.id,
                before={"ledger_id": str(ledger_id), "space_id": str(space_id)},
                after={
                    "subject_id": str(subject.id),
                    "relation_type": binding.relation_type,
                    "is_primary": binding.is_primary,
                    "status": binding.status,
                    "version": binding.version,
                },
                event_type=(
                    "subject.created_and_bound_to_parking"
                    if created_subject
                    else "parking_subject.bound"
                ),
                event_payload={
                    "binding_id": str(binding.id),
                    "ledger_id": str(ledger_id),
                    "space_id": str(space_id),
                    "subject_id": str(subject.id),
                    "is_primary": binding.is_primary,
                    "version": binding.version,
                },
                reason="创建或绑定车位主体关系",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="parking_subject.bind",
                resource_id=space_id,
                payload=fingerprint,
                idempotency_key=idempotency_key,
                request_id=request_id,
                mutation=mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return ParkingSubjectBindingData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def unbind_subject(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        binding_id: UUID,
        payload: UnbindParkingRelationshipRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingRelationshipUnboundData:
        return await self._unbind(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
            relation_kind="subject",
        )

    async def list_vehicles(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        include_sensitive: bool,
    ) -> ParkingVehiclesListData:
        await self._space(
            self.session,
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            lock=False,
        )
        bindings = list(
            (
                await self.session.scalars(
                    select(ParkingVehicleBinding)
                    .where(
                        ParkingVehicleBinding.tenant_id == actor.tenant_id,
                        ParkingVehicleBinding.community_id == actor.community_id,
                        ParkingVehicleBinding.ledger_id == ledger_id,
                        ParkingVehicleBinding.space_id == space_id,
                        ParkingVehicleBinding.status == "active",
                        ParkingVehicleBinding.deleted_at.is_(None),
                    )
                    .order_by(
                        ParkingVehicleBinding.is_primary.desc(),
                        ParkingVehicleBinding.started_at,
                        ParkingVehicleBinding.id,
                    )
                )
            ).all()
        )
        items = [
            await self._vehicle_binding_data(
                binding,
                include_sensitive=include_sensitive,
            )
            for binding in bindings
        ]
        return ParkingVehiclesListData(
            ledger_id=ledger_id,
            space_id=space_id,
            items=items,
            total=len(items),
        )

    async def bind_vehicle(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        payload: BindParkingVehicleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingVehicleBindingData:
        current_time = now or datetime.now(UTC)
        fingerprint = self.vehicles._bind_fingerprint_payload(payload)  # noqa: SLF001
        fingerprint["is_primary"] = payload.is_primary

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            space = await self._space(
                session,
                actor=actor,
                ledger_id=ledger_id,
                space_id=space_id,
                lock=True,
            )
            self._assert_space_writable(space)
            created_vehicle = False
            if payload.vehicle is not None:
                vehicle, created_vehicle = await self.vehicles._create_or_reuse_vehicle(  # noqa: SLF001
                    session,
                    actor=self._vehicle_actor(actor),
                    payload=payload.vehicle,
                )
            else:
                assert payload.vehicle_id is not None
                vehicle = await self.vehicles._visible_vehicle(  # noqa: SLF001
                    session,
                    actor=self._vehicle_actor(actor),
                    vehicle_id=payload.vehicle_id,
                    lock=True,
                )
            await session.scalar(
                select(Vehicle.id)
                .where(Vehicle.id == vehicle.id, Vehicle.tenant_id == actor.tenant_id)
                .with_for_update()
            )
            duplicate = await session.scalar(
                select(ParkingVehicleBinding.id).where(
                    ParkingVehicleBinding.space_id == space_id,
                    ParkingVehicleBinding.vehicle_id == vehicle.id,
                    ParkingVehicleBinding.status == "active",
                    ParkingVehicleBinding.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise ParkingRelationshipDuplicateError(
                    "vehicle already has an active parking binding"
                )
            started_at = payload.started_at or current_time
            if payload.is_primary:
                await self._assert_vehicle_primary_interval(
                    session,
                    vehicle_id=vehicle.id,
                    started_at=started_at,
                )
            binding = ParkingVehicleBinding(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                ledger_id=ledger_id,
                space_id=space_id,
                vehicle_id=vehicle.id,
                relation_type=payload.relation_type,
                is_primary=payload.is_primary,
                source=payload.source,
                reviewed_by_member_id=actor.member_id,
                started_at=started_at,
                status="active",
            )
            session.add(binding)
            await session.flush()
            data = await self._vehicle_binding_data(binding, include_sensitive=False)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="parking_vehicle_binding",
                resource_id=binding.id,
                before={"ledger_id": str(ledger_id), "space_id": str(space_id)},
                after={
                    "vehicle_id": str(vehicle.id),
                    "relation_type": binding.relation_type,
                    "is_primary": binding.is_primary,
                    "status": binding.status,
                    "version": binding.version,
                },
                event_type=(
                    "vehicle.created_and_bound_to_parking"
                    if created_vehicle
                    else "parking_vehicle.bound"
                ),
                event_payload={
                    "binding_id": str(binding.id),
                    "ledger_id": str(ledger_id),
                    "space_id": str(space_id),
                    "vehicle_id": str(vehicle.id),
                    "is_primary": binding.is_primary,
                    "version": binding.version,
                },
                reason="创建或绑定车位车辆关系",
            )

        try:
            result = await self._execute(
                actor=actor,
                action="parking_vehicle.bind",
                resource_id=space_id,
                payload=fingerprint,
                idempotency_key=idempotency_key,
                request_id=request_id,
                mutation=mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return ParkingVehicleBindingData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def unbind_vehicle(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        binding_id: UUID,
        payload: UnbindParkingRelationshipRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingRelationshipUnboundData:
        return await self._unbind(
            actor=actor,
            ledger_id=ledger_id,
            space_id=space_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
            relation_kind="vehicle",
        )

    async def _unbind(
        self,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        binding_id: UUID,
        payload: UnbindParkingRelationshipRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None,
        relation_kind: str,
    ) -> ParkingRelationshipUnboundData:
        current_time = now or datetime.now(UTC)
        model = ParkingSubjectBinding if relation_kind == "subject" else ParkingVehicleBinding
        related_column = model.subject_id if relation_kind == "subject" else model.vehicle_id

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            space = await self._space(
                session,
                actor=actor,
                ledger_id=ledger_id,
                space_id=space_id,
                lock=True,
            )
            self._assert_space_writable(space)
            binding = await session.scalar(
                select(model)
                .where(
                    model.id == binding_id,
                    model.tenant_id == actor.tenant_id,
                    model.community_id == actor.community_id,
                    model.ledger_id == ledger_id,
                    model.space_id == space_id,
                    model.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if binding is None:
                raise ParkingRelationshipNotFoundError("parking binding is unavailable")
            if binding.version != payload.version:
                raise GovernedVersionConflictError(
                    expected_version=payload.version,
                    current_version=binding.version,
                )
            if binding.status != "active":
                raise ParkingStateConflictError("parking binding is already inactive")
            if current_time <= binding.started_at:
                raise ParkingStateConflictError("parking binding cannot end before it starts")
            related_id = getattr(binding, related_column.key)
            was_primary = binding.is_primary
            binding.status = "inactive"
            binding.is_primary = False
            binding.ended_at = current_time
            binding.ended_reason = payload.reason or None
            binding.reviewed_by_member_id = actor.member_id
            binding.version += 1
            await session.flush()
            occupancy = await self.occupancy(
                session,
                space=space,
            )
            response = ParkingRelationshipUnboundData(
                binding_id=binding.id,
                ledger_id=ledger_id,
                space_id=space_id,
                related_id=related_id,
                status="inactive",
                occupancy=occupancy,
                ended_at=current_time,
                version=binding.version,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type=f"parking_{relation_kind}_binding",
                resource_id=binding.id,
                before={
                    "status": "active",
                    "is_primary": was_primary,
                    "version": payload.version,
                },
                after={
                    "status": "inactive",
                    "is_primary": False,
                    "occupancy": occupancy,
                    "version": binding.version,
                },
                event_type=f"parking_{relation_kind}.unbound",
                event_payload={
                    "binding_id": str(binding.id),
                    "ledger_id": str(ledger_id),
                    "space_id": str(space_id),
                    "related_id": str(related_id),
                    "occupancy": occupancy,
                    "version": binding.version,
                },
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            action=f"parking_{relation_kind}.unbind",
            resource_id=binding_id,
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            mutation=mutation,
            now=current_time,
        )
        return ParkingRelationshipUnboundData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def occupancy(self, session: AsyncSession, *, space: ParkingSpace) -> str:
        if space.status in {"inactive", "archived"}:
            return "disabled"
        primary_subject = await session.scalar(
            select(ParkingSubjectBinding.relation_type).where(
                ParkingSubjectBinding.space_id == space.id,
                ParkingSubjectBinding.is_primary.is_(True),
                ParkingSubjectBinding.status == "active",
                ParkingSubjectBinding.deleted_at.is_(None),
            )
        )
        primary_vehicle = await session.scalar(
            select(ParkingVehicleBinding.id).where(
                ParkingVehicleBinding.space_id == space.id,
                ParkingVehicleBinding.is_primary.is_(True),
                ParkingVehicleBinding.status == "active",
                ParkingVehicleBinding.deleted_at.is_(None),
            )
        )
        if primary_vehicle is not None or primary_subject in {"tenant", "user"}:
            return "occupied"
        if primary_subject is not None:
            return "reserved"
        return "vacant"

    async def _space(
        self,
        session: AsyncSession,
        *,
        actor: ParkingActorScope,
        ledger_id: UUID,
        space_id: UUID,
        lock: bool,
    ) -> ParkingSpace:
        statement = select(ParkingSpace).where(
            ParkingSpace.id == space_id,
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.ledger_id == ledger_id,
            ParkingSpace.deleted_at.is_(None),
            parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
        )
        if lock:
            statement = statement.with_for_update()
        space = await session.scalar(statement)
        if space is None:
            raise ParkingSpaceNotFoundError("parking space is unavailable in current scope")
        return space

    async def _subject_binding_data(
        self,
        binding: ParkingSubjectBinding,
        *,
        include_sensitive: bool,
    ) -> ParkingSubjectBindingData:
        subject = await self.session.scalar(
            select(Subject).where(
                Subject.id == binding.subject_id,
                Subject.tenant_id == binding.tenant_id,
                Subject.deleted_at.is_(None),
            )
        )
        if subject is None:
            raise ParkingRelationshipNotFoundError("binding subject is unavailable")
        return ParkingSubjectBindingData(
            binding_id=binding.id,
            ledger_id=binding.ledger_id,
            space_id=binding.space_id,
            subject=await self.subjects._subject_data(  # noqa: SLF001
                self.session,
                subject=subject,
                include_sensitive=include_sensitive,
            ),
            relation_type=binding.relation_type,
            is_primary=binding.is_primary,
            source=binding.source,
            status=binding.status,
            started_at=binding.started_at,
            ended_at=binding.ended_at,
            version=binding.version,
        )

    async def _vehicle_binding_data(
        self,
        binding: ParkingVehicleBinding,
        *,
        include_sensitive: bool,
    ) -> ParkingVehicleBindingData:
        vehicle = await self.session.scalar(
            select(Vehicle).where(
                Vehicle.id == binding.vehicle_id,
                Vehicle.tenant_id == binding.tenant_id,
                Vehicle.deleted_at.is_(None),
            )
        )
        if vehicle is None:
            raise ParkingRelationshipNotFoundError("binding vehicle is unavailable")
        return ParkingVehicleBindingData(
            binding_id=binding.id,
            ledger_id=binding.ledger_id,
            space_id=binding.space_id,
            vehicle=self.vehicles._vehicle_data(  # noqa: SLF001
                vehicle,
                include_sensitive=include_sensitive,
            ),
            relation_type=binding.relation_type,
            is_primary=binding.is_primary,
            source=binding.source,
            status=binding.status,
            started_at=binding.started_at,
            ended_at=binding.ended_at,
            version=binding.version,
        )

    @staticmethod
    async def _assert_subject_primary_interval(
        session: AsyncSession,
        *,
        space_id: UUID,
        started_at: datetime,
    ) -> None:
        conflict = await session.scalar(
            select(ParkingSubjectBinding.id).where(
                ParkingSubjectBinding.space_id == space_id,
                ParkingSubjectBinding.is_primary.is_(True),
                ParkingSubjectBinding.deleted_at.is_(None),
                or_(
                    ParkingSubjectBinding.ended_at.is_(None),
                    ParkingSubjectBinding.ended_at > started_at,
                ),
            )
        )
        if conflict is not None:
            raise ParkingPrimaryRelationshipConflictError(
                "parking space already has an overlapping primary subject"
            )

    @staticmethod
    async def _assert_vehicle_primary_interval(
        session: AsyncSession,
        *,
        vehicle_id: UUID,
        started_at: datetime,
    ) -> None:
        conflict = await session.scalar(
            select(ParkingVehicleBinding.id).where(
                ParkingVehicleBinding.vehicle_id == vehicle_id,
                ParkingVehicleBinding.is_primary.is_(True),
                ParkingVehicleBinding.deleted_at.is_(None),
                or_(
                    ParkingVehicleBinding.ended_at.is_(None),
                    ParkingVehicleBinding.ended_at > started_at,
                ),
            )
        )
        if conflict is not None:
            raise ParkingPrimaryRelationshipConflictError(
                "vehicle already has an overlapping primary parking space"
            )

    @staticmethod
    async def counts(
        session: AsyncSession,
        *,
        space_id: UUID,
    ) -> tuple[int, int, int]:
        subject_count = int(
            await session.scalar(
                select(func.count(ParkingSubjectBinding.id)).where(
                    ParkingSubjectBinding.space_id == space_id,
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                )
            )
            or 0
        )
        vehicle_count = int(
            await session.scalar(
                select(func.count(ParkingVehicleBinding.id)).where(
                    ParkingVehicleBinding.space_id == space_id,
                    ParkingVehicleBinding.status == "active",
                    ParkingVehicleBinding.deleted_at.is_(None),
                )
            )
            or 0
        )
        primary_count = int(
            await session.scalar(
                select(func.count()).select_from(
                    select(ParkingSubjectBinding.id)
                    .where(
                        ParkingSubjectBinding.space_id == space_id,
                        ParkingSubjectBinding.is_primary.is_(True),
                        ParkingSubjectBinding.status == "active",
                        ParkingSubjectBinding.deleted_at.is_(None),
                    )
                    .union_all(
                        select(ParkingVehicleBinding.id).where(
                            ParkingVehicleBinding.space_id == space_id,
                            ParkingVehicleBinding.is_primary.is_(True),
                            ParkingVehicleBinding.status == "active",
                            ParkingVehicleBinding.deleted_at.is_(None),
                        )
                    )
                    .subquery()
                )
            )
            or 0
        )
        return subject_count, vehicle_count, primary_count

    @staticmethod
    def _assert_space_writable(space: ParkingSpace) -> None:
        if space.status == "archived":
            raise ParkingStateConflictError("archived parking space is read-only")

    @staticmethod
    def _subject_actor(actor: ParkingActorScope) -> SubjectsActorScope:
        return SubjectsActorScope(
            user_id=actor.user_id,
            member_id=actor.member_id,
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            resource_scope=actor.resource_scope,
        )

    @staticmethod
    def _vehicle_actor(actor: ParkingActorScope) -> VehicleActorScope:
        return VehicleActorScope(
            user_id=actor.user_id,
            member_id=actor.member_id,
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            resource_scope=actor.resource_scope,
        )

    @staticmethod
    def _raise_integrity_error(error: IntegrityError) -> None:
        constraint_name = getattr(error.orig, "constraint_name", None)
        if constraint_name in {
            "uq_parking_subject_bindings_active_primary",
            "uq_parking_vehicle_bindings_active_primary_vehicle",
        }:
            raise ParkingPrimaryRelationshipConflictError(
                "parking primary relationship conflicts"
            ) from error
        if constraint_name in {
            "uq_parking_subject_bindings_active_subject",
            "uq_parking_vehicle_bindings_active_vehicle",
        }:
            raise ParkingRelationshipDuplicateError(
                "parking relationship already exists"
            ) from error
        raise error

    async def _execute(
        self,
        *,
        actor: ParkingActorScope,
        action: str,
        resource_id: UUID,
        payload: dict[str, object],
        idempotency_key: UUID,
        request_id: str,
        mutation,
        now: datetime,
    ):
        return await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action=action,
                idempotency_key=idempotency_key,
                request_fingerprint=build_parking_action_fingerprint(
                    resource_id=resource_id,
                    action=action,
                    payload=payload,
                ),
                expires_at=now + timedelta(days=1),
            ),
            mutation,
            now=now,
        )
