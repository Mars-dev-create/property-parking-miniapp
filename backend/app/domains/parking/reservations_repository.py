from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import parking_ledger_scope_condition
from app.domains.parking.postgres_repository import ParkingActorScope
from app.domains.parking.schemas import (
    ParkingReservationCancelRequest,
    ParkingReservationCreateRequest,
    ParkingReservationData,
)
from app.domains.parking.service import build_parking_action_fingerprint
from app.models.parking import (
    ParkingReservation,
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
)


class ParkingReservationNotFoundError(RuntimeError):
    pass


class ParkingReservationConflictError(RuntimeError):
    pass


class PostgresParkingReservationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def create(
        self,
        *,
        actor: ParkingActorScope,
        space_id: UUID,
        payload: ParkingReservationCreateRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingReservationData:
        current_time = now or datetime.now(UTC)
        reservation_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            space = await self._space(actor=actor, space_id=space_id, for_update=True)
            if space.status != "active":
                raise ParkingReservationConflictError("只有启用中的车位可以预留")
            if space.version != payload.space_version:
                raise ParkingReservationConflictError("车位已被其他操作更新，请刷新后重试")
            if payload.ends_at <= current_time:
                raise ParkingReservationConflictError("预留结束时间必须晚于当前时间")
            await self._expire_stale_reservations(
                session,
                actor=actor,
                space_id=space.id,
                now=current_time,
            )
            bound = await session.scalar(
                select(ParkingSubjectBinding.id)
                .where(
                    ParkingSubjectBinding.space_id == space.id,
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                )
                .limit(1)
            )
            if bound is None:
                bound = await session.scalar(
                    select(ParkingVehicleBinding.id)
                    .where(
                        ParkingVehicleBinding.space_id == space.id,
                        ParkingVehicleBinding.status == "active",
                        ParkingVehicleBinding.deleted_at.is_(None),
                    )
                    .limit(1)
                )
            if bound is not None:
                raise ParkingReservationConflictError("已有主体或车辆绑定的车位不能预留")
            if await session.scalar(
                select(ParkingReservation.id).where(
                    ParkingReservation.tenant_id == actor.tenant_id,
                    ParkingReservation.community_id == actor.community_id,
                    ParkingReservation.parking_space_id == space.id,
                    ParkingReservation.status == "active",
                    ParkingReservation.deleted_at.is_(None),
                )
            ):
                raise ParkingReservationConflictError("车位已存在有效预留")
            reservation = ParkingReservation(
                id=reservation_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                parking_space_id=space.id,
                reserved_for=payload.reserved_for.strip(),
                contact=payload.contact.strip() if payload.contact else None,
                starts_at=payload.starts_at,
                ends_at=payload.ends_at,
                status="active",
                reason=payload.reason.strip() if payload.reason else None,
                created_by=actor.user_id,
                version=1,
            )
            self.session.add(reservation)
            await session.flush()
            await session.refresh(reservation)
            data = self._data(reservation)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="parking_reservation",
                resource_id=reservation.id,
                before={},
                after={
                    "space_id": str(space.id),
                    "status": "active",
                    "version": reservation.version,
                },
                event_type="parking_reservation.created",
                event_payload={
                    "reservation_id": str(reservation.id),
                    "space_id": str(space.id),
                    "status": reservation.status,
                },
                reason="创建车位预留",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="parking.reservation.create",
                idempotency_key=idempotency_key,
                request_fingerprint=build_parking_action_fingerprint(
                    resource_id=space_id,
                    action="parking.reservation.create",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ParkingReservationData.model_validate(result.response_data)

    async def list(
        self,
        *,
        actor: ParkingActorScope,
        space_id: UUID,
        now: datetime | None = None,
    ) -> list[ParkingReservationData]:
        await self._space(actor=actor, space_id=space_id)
        await self._expire_stale_reservations(
            self.session,
            actor=actor,
            space_id=space_id,
            now=now or datetime.now(UTC),
        )
        rows = await self.session.scalars(
            select(ParkingReservation)
            .where(
                ParkingReservation.tenant_id == actor.tenant_id,
                ParkingReservation.community_id == actor.community_id,
                ParkingReservation.parking_space_id == space_id,
                ParkingReservation.deleted_at.is_(None),
            )
            .order_by(ParkingReservation.created_at.desc())
        )
        return [self._data(row) for row in rows]

    async def cancel(
        self,
        *,
        actor: ParkingActorScope,
        reservation_id: UUID,
        payload: ParkingReservationCancelRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ParkingReservationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            reservation = await session.scalar(
                select(ParkingReservation)
                .where(
                    ParkingReservation.id == reservation_id,
                    ParkingReservation.tenant_id == actor.tenant_id,
                    ParkingReservation.community_id == actor.community_id,
                    ParkingReservation.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if reservation is None:
                raise ParkingReservationNotFoundError("预留记录不存在或不属于当前小区")
            if reservation.version != payload.version:
                raise ParkingReservationConflictError("预留记录已被其他操作更新，请刷新后重试")
            if reservation.status != "active":
                raise ParkingReservationConflictError("只有有效预留可以取消")
            if reservation.ends_at <= current_time:
                raise ParkingReservationConflictError("预留已过期，无需取消")
            space = await self._space(
                actor=actor,
                space_id=reservation.parking_space_id,
                for_update=True,
            )
            if space.version != payload.space_version:
                raise ParkingReservationConflictError("车位已被其他操作更新，请刷新后重试")
            before = {"status": reservation.status, "version": reservation.version}
            reservation.status = "cancelled"
            reservation.cancelled_by = actor.user_id
            reservation.cancelled_at = current_time
            reservation.reason = payload.reason
            reservation.version += 1
            await session.flush()
            await session.refresh(reservation)
            data = self._data(reservation)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="parking_reservation",
                resource_id=reservation.id,
                before=before,
                after={"status": reservation.status, "version": reservation.version},
                event_type="parking_reservation.cancelled",
                event_payload={
                    "reservation_id": str(reservation.id),
                    "space_id": str(reservation.parking_space_id),
                    "status": reservation.status,
                    "version": reservation.version,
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
                action="parking.reservation.cancel",
                idempotency_key=idempotency_key,
                request_fingerprint=build_parking_action_fingerprint(
                    resource_id=reservation_id,
                    action="parking.reservation.cancel",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ParkingReservationData.model_validate(result.response_data)

    @staticmethod
    async def _expire_stale_reservations(
        session: AsyncSession,
        *,
        actor: ParkingActorScope,
        space_id: UUID,
        now: datetime,
    ) -> None:
        await session.execute(
            update(ParkingReservation)
            .where(
                ParkingReservation.tenant_id == actor.tenant_id,
                ParkingReservation.community_id == actor.community_id,
                ParkingReservation.parking_space_id == space_id,
                ParkingReservation.status == "active",
                ParkingReservation.deleted_at.is_(None),
                ParkingReservation.ends_at <= now,
            )
            .values(
                status="expired",
                version=ParkingReservation.version + 1,
            )
        )

    async def _space(
        self,
        *,
        actor: ParkingActorScope,
        space_id: UUID,
        for_update: bool = False,
    ) -> ParkingSpace:
        statement = select(ParkingSpace).where(
            ParkingSpace.id == space_id,
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.deleted_at.is_(None),
            parking_ledger_scope_condition(actor.resource_scope, ParkingSpace.ledger_id),
        )
        if for_update:
            statement = statement.with_for_update()
        space = await self.session.scalar(statement)
        if space is None:
            raise ParkingReservationNotFoundError("车位不存在或不属于当前小区")
        return space

    @staticmethod
    def _data(row: ParkingReservation) -> ParkingReservationData:
        return ParkingReservationData(
            id=row.id,
            parking_space_id=row.parking_space_id,
            reserved_for=row.reserved_for,
            contact=row.contact,
            starts_at=row.starts_at,
            ends_at=row.ends_at,
            status=row.status,
            reason=row.reason,
            version=row.version,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
