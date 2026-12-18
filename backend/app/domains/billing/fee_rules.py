"""物业费公式规则的读写与试算。"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.billing.formula import FormulaError, evaluate_formula
from app.domains.billing.postgres_repository import BillingActorScope
from app.domains.billing.schemas import (
    CreatePropertyFeeRuleRequest,
    DeletePropertyFeeRuleRequest,
    PreviewPropertyFeeRuleData,
    PreviewPropertyFeeRuleLineData,
    PreviewPropertyFeeRuleRequest,
    PropertyFeeRuleData,
    PropertyFeeRuleListData,
    UpdatePropertyFeeRuleRequest,
)
from app.domains.billing.service import (
    BillingRuleViolationError,
    build_billing_fingerprint,
    cents_to_money,
    money_to_cents,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.models.billing import PropertyFeeRule
from app.models.buildings import Building, Room
from app.models.vehicles import RoomVehicleBinding

CENT = Decimal("0.01")


class PropertyFeeRuleNotFoundError(RuntimeError):
    pass


class PropertyFeeRuleScopeError(RuntimeError):
    pass


def _rule_data(rule: PropertyFeeRule) -> PropertyFeeRuleData:
    return PropertyFeeRuleData(
        rule_id=rule.id,
        scope_type=rule.scope_type,  # type: ignore[arg-type]
        building_id=rule.building_id,
        room_id=rule.room_id,
        name=rule.name,
        expression=rule.expression,
        status=rule.status,  # type: ignore[arg-type]
        effective_from=rule.effective_from,
        version=rule.version,
        created_at=rule.created_at,
        updated_at=rule.updated_at,
    )


class PostgresPropertyFeeRuleRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def _count_room_vehicles(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        room_ids: list[UUID],
    ) -> dict[UUID, int]:
        """按户统计有效车辆绑定数，供公式变量 vehicles 使用。

        一次聚合查询覆盖全部目标户号，避免逐户查询；没有车辆记录的户号不在返回字典里，
        调用方用 .get(room_id, 0) 取默认值。
        """

        if not room_ids:
            return {}
        rows = (
            await self.session.execute(
                select(RoomVehicleBinding.room_id, func.count(RoomVehicleBinding.id))
                .where(
                    RoomVehicleBinding.tenant_id == tenant_id,
                    RoomVehicleBinding.community_id == community_id,
                    RoomVehicleBinding.room_id.in_(room_ids),
                    RoomVehicleBinding.status == "active",
                    RoomVehicleBinding.ended_at.is_(None),
                )
                .group_by(RoomVehicleBinding.room_id)
            )
        ).all()
        return {room_id: int(count) for room_id, count in rows}

    async def list_rules(self, *, actor: BillingActorScope) -> PropertyFeeRuleListData:
        rows = (
            await self.session.scalars(
                select(PropertyFeeRule)
                .where(
                    PropertyFeeRule.tenant_id == actor.tenant_id,
                    PropertyFeeRule.community_id == actor.community_id,
                )
                .order_by(
                    PropertyFeeRule.effective_from.desc(),
                    PropertyFeeRule.created_at.desc(),
                )
            )
        ).all()
        return PropertyFeeRuleListData(items=[_rule_data(rule) for rule in rows])

    async def create_rule(
        self,
        *,
        actor: BillingActorScope,
        payload: CreatePropertyFeeRuleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> PropertyFeeRuleData:
        current_time = now or datetime.now(UTC)
        rule_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._assert_scope_target(session, actor=actor, payload=payload)
            rule = PropertyFeeRule(
                id=rule_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                scope_type=payload.scope_type,
                building_id=payload.building_id,
                room_id=payload.room_id,
                name=payload.name.strip(),
                expression=payload.expression.strip(),
                status=payload.status,
                effective_from=payload.effective_from,
            )
            session.add(rule)
            await session.flush()
            return GovernedActionOutcome(
                response_status=201,
                response_data=_rule_data(rule).model_dump(mode="json"),
                resource_type="property_fee_rule",
                resource_id=rule.id,
                before={},
                after={
                    "scope_type": rule.scope_type,
                    "expression": rule.expression,
                    "effective_from": rule.effective_from.isoformat(),
                    "version": rule.version,
                },
                event_type="property_fee_rule.created",
                event_payload={
                    "rule_id": str(rule.id),
                    "community_id": str(actor.community_id),
                    "scope_type": rule.scope_type,
                },
                reason="新增物业费计费公式",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="property_fee_rule.create",
                idempotency_key=idempotency_key,
                request_fingerprint=build_billing_fingerprint(
                    action="property_fee_rule.create",
                    resource_id=None,
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return PropertyFeeRuleData.model_validate(result.response_data)

    async def update_rule(
        self,
        *,
        actor: BillingActorScope,
        rule_id: UUID,
        payload: UpdatePropertyFeeRuleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> PropertyFeeRuleData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            rule = await self._locked_rule(session, actor=actor, rule_id=rule_id)
            if rule.version != payload.version:
                raise GovernedVersionConflictError(
                    f"expected version {payload.version}, current version is {rule.version}"
                )
            before = {
                "name": rule.name,
                "expression": rule.expression,
                "effective_from": rule.effective_from.isoformat(),
                "status": rule.status,
                "version": rule.version,
            }
            if payload.name is not None:
                rule.name = payload.name.strip()
            if payload.expression is not None:
                rule.expression = payload.expression.strip()
            if payload.effective_from is not None:
                rule.effective_from = payload.effective_from
            if payload.status is not None:
                rule.status = payload.status
            rule.version += 1
            await session.flush()
            await session.refresh(rule)
            return GovernedActionOutcome(
                response_status=200,
                response_data=_rule_data(rule).model_dump(mode="json"),
                resource_type="property_fee_rule",
                resource_id=rule.id,
                before=before,
                after={
                    "name": rule.name,
                    "expression": rule.expression,
                    "effective_from": rule.effective_from.isoformat(),
                    "status": rule.status,
                    "version": rule.version,
                },
                event_type="property_fee_rule.updated",
                event_payload={
                    "rule_id": str(rule.id),
                    "community_id": str(actor.community_id),
                    "version": rule.version,
                },
                reason="修改物业费计费公式",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="property_fee_rule.update",
                idempotency_key=idempotency_key,
                request_fingerprint=build_billing_fingerprint(
                    action="property_fee_rule.update",
                    resource_id=rule_id,
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return PropertyFeeRuleData.model_validate(result.response_data)

    async def delete_rule(
        self,
        *,
        actor: BillingActorScope,
        rule_id: UUID,
        payload: DeletePropertyFeeRuleRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> None:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            rule = await self._locked_rule(session, actor=actor, rule_id=rule_id)
            if rule.version != payload.version:
                raise GovernedVersionConflictError(
                    f"expected version {payload.version}, current version is {rule.version}"
                )
            before = {
                "name": rule.name,
                "expression": rule.expression,
                "version": rule.version,
            }
            await session.delete(rule)
            await session.flush()
            return GovernedActionOutcome(
                response_status=200,
                response_data={"rule_id": str(rule_id), "deleted": True},
                resource_type="property_fee_rule",
                resource_id=rule_id,
                before=before,
                after={"deleted": True},
                event_type="property_fee_rule.deleted",
                event_payload={
                    "rule_id": str(rule_id),
                    "community_id": str(actor.community_id),
                },
                reason="删除物业费计费公式",
            )

        await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="property_fee_rule.delete",
                idempotency_key=idempotency_key,
                request_fingerprint=build_billing_fingerprint(
                    action="property_fee_rule.delete",
                    resource_id=rule_id,
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )

    async def preview(
        self,
        *,
        actor: BillingActorScope,
        payload: PreviewPropertyFeeRuleRequest,
    ) -> PreviewPropertyFeeRuleData:
        rooms = (
            await self.session.scalars(
                select(Room)
                .where(
                    Room.id.in_(payload.room_ids),
                    Room.tenant_id == actor.tenant_id,
                    Room.community_id == actor.community_id,
                    Room.deleted_at.is_(None),
                )
                .order_by(Room.building_id, Room.unit_id, Room.floor_no, Room.position_order)
            )
        ).all()
        if not rooms:
            raise BillingRuleViolationError("没有符合条件的有效户号")

        # 车辆数按户批量查一次，避免逐户 N+1；只统计有效绑定。
        vehicle_counts = await self._count_room_vehicles(
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            room_ids=[room.id for room in rooms],
        )

        lines: list[PreviewPropertyFeeRuleLineData] = []
        issues: list[str] = []
        total_cents = 0
        for room in rooms:
            if room.area_sqm is None:
                lines.append(
                    PreviewPropertyFeeRuleLineData(
                        room_id=room.id,
                        display_name=room.display_name,
                        area_sqm=None,
                        amount_due=None,
                        issue="missing_area",
                    )
                )
                issues.append(f"{room.display_name} 未登记建筑面积")
                continue
            values = {
                "area": Decimal(room.area_sqm),
                "months": Decimal(payload.months),
                "fixed": payload.fixed_amount or Decimal("0"),
                "shared": payload.shared_amount or Decimal("0"),
                # 未登记居住人数按 0 处理：公式里出现 residents 时不会因为缺值整户算不出来。
                "residents": Decimal(room.resident_count or 0),
                "vehicles": Decimal(vehicle_counts.get(room.id, 0)),
            }
            if payload.unit_price is not None:
                values["unit_price"] = payload.unit_price
            try:
                amount = evaluate_formula(payload.expression, values)
            except FormulaError as error:
                lines.append(
                    PreviewPropertyFeeRuleLineData(
                        room_id=room.id,
                        display_name=room.display_name,
                        area_sqm=Decimal(room.area_sqm),
                        amount_due=None,
                        issue="missing_value",
                    )
                )
                issues.append(f"{room.display_name}：{error}")
                continue
            amount_cents = money_to_cents(amount.quantize(CENT, rounding=ROUND_HALF_UP))
            if amount_cents <= 0:
                lines.append(
                    PreviewPropertyFeeRuleLineData(
                        room_id=room.id,
                        display_name=room.display_name,
                        area_sqm=Decimal(room.area_sqm),
                        amount_due=None,
                        issue="missing_value",
                    )
                )
                issues.append(f"{room.display_name} 计算金额不大于 0")
                continue
            total_cents += amount_cents
            lines.append(
                PreviewPropertyFeeRuleLineData(
                    room_id=room.id,
                    display_name=room.display_name,
                    area_sqm=Decimal(room.area_sqm),
                    amount_due=cents_to_money(amount_cents),
                    issue=None,
                )
            )
        return PreviewPropertyFeeRuleData(
            lines=lines,
            total_amount_due=cents_to_money(total_cents),
            issues=issues[:20],
        )

    async def _locked_rule(
        self,
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        rule_id: UUID,
    ) -> PropertyFeeRule:
        rule = await session.scalar(
            select(PropertyFeeRule)
            .where(
                PropertyFeeRule.id == rule_id,
                PropertyFeeRule.tenant_id == actor.tenant_id,
                PropertyFeeRule.community_id == actor.community_id,
            )
            .with_for_update()
        )
        if rule is None:
            raise PropertyFeeRuleNotFoundError("rule does not exist in current community")
        return rule

    async def _assert_scope_target(
        self,
        session: AsyncSession,
        *,
        actor: BillingActorScope,
        payload: CreatePropertyFeeRuleRequest,
    ) -> None:
        if payload.scope_type == "building":
            exists = await session.scalar(
                select(Building.id).where(
                    Building.id == payload.building_id,
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == actor.community_id,
                    Building.deleted_at.is_(None),
                )
            )
            if exists is None:
                raise PropertyFeeRuleScopeError("building does not exist in current community")
        if payload.scope_type == "room":
            exists = await session.scalar(
                select(Room.id).where(
                    Room.id == payload.room_id,
                    Room.tenant_id == actor.tenant_id,
                    Room.community_id == actor.community_id,
                    Room.deleted_at.is_(None),
                )
            )
            if exists is None:
                raise PropertyFeeRuleScopeError("room does not exist in current community")
