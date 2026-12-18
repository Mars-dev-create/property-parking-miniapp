from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import and_, exists, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.assets.cascade import delete_shop_cascade
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import ResourceScope, shop_scope_condition
from app.domains.shops.schemas import (
    BusinessType,
    CreateShopRequest,
    DeleteShopRequest,
    OperationStatus,
    ShopDeletedData,
    ShopDetailData,
    ShopListData,
    ShopListItem,
    ShopListSummary,
    ShopMutationData,
    UpdateShopRequest,
)
from app.domains.shops.security import ShopDataProtector
from app.domains.shops.service import (
    ShopDuplicateError,
    ShopNotFoundError,
    ShopStateConflictError,
    assert_shop_operation_relationships,
    build_shop_action_fingerprint,
)
from app.models.billing import Payment, ShopFeeBill
from app.models.buildings import Building
from app.models.files import FileBinding
from app.models.shops import Shop, ShopSubjectBinding
from app.models.utilities import UtilityRecord


class ShopDeletionBlockedError(RuntimeError):
    """商铺仍有账单、缴费、关系、附件或水电记录，不能级联删除。"""


@dataclass(frozen=True)
class ShopActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope


def _shop_scope_condition(scope: ResourceScope):
    return shop_scope_condition(
        scope,
        shop_column=Shop.id,
        building_column=Shop.building_id,
    )


class PostgresShopRepository:
    def __init__(self, session: AsyncSession, protector: ShopDataProtector) -> None:
        self.session = session
        self.protector = protector

    async def create(
        self,
        *,
        actor: ShopActorScope,
        payload: CreateShopRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopMutationData:
        current_time = now or datetime.now(UTC)
        shop_id = uuid4()
        remark_fingerprint = (
            self.protector.fingerprint_remark(payload.remark)
            if payload.remark is not None
            else None
        )
        contact_phone_fingerprint = (
            self.protector.fingerprint_phone(payload.contact_phone)
            if payload.contact_phone is not None
            else None
        )

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._assert_shop_number_available(
                session,
                actor=actor,
                shop_no=payload.shop_no,
            )
            if payload.building_id is not None:
                await self._require_building(
                    session,
                    actor=actor,
                    building_id=payload.building_id,
                )
            shop = Shop(
                id=shop_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                building_id=payload.building_id,
                shop_no=payload.shop_no,
                name=payload.name,
                floor_no=payload.floor_no,
                area_sqm=payload.area_sqm,
                business_type=payload.business_type,
                operation_status=payload.operation_status,
                contact_name=payload.contact_name,
                contact_phone_ciphertext=(
                    self.protector.encrypt_phone(payload.contact_phone)
                    if payload.contact_phone is not None
                    else None
                ),
                business_hours=payload.business_hours,
                address=payload.address,
                remark_ciphertext=(
                    self.protector.encrypt_remark(payload.remark)
                    if payload.remark is not None
                    else None
                ),
                status="active",
            )
            await self._assert_operation_relationships(session, shop=shop)
            session.add(shop)
            await session.flush()
            response_data = self._mutation_response(shop)
            return GovernedActionOutcome(
                response_status=201,
                response_data=response_data,
                resource_type="shop",
                resource_id=shop.id,
                before={},
                after=self._safe_snapshot(shop),
                event_type="shop.created",
                event_payload={
                    "shop_id": str(shop.id),
                    "community_id": str(shop.community_id),
                    "building_id": str(shop.building_id) if shop.building_id else None,
                    "status": shop.status,
                    "version": shop.version,
                },
                reason="创建商铺台账并立即可用",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="shop.create",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_shop_action_fingerprint(
                        resource_id=None,
                        action="shop.create",
                        payload={
                            **payload.model_dump(mode="json", exclude={"remark", "contact_phone"}),
                            "remark_fingerprint": remark_fingerprint,
                            "contact_phone_fingerprint": contact_phone_fingerprint,
                        },
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return ShopMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list(
        self,
        *,
        actor: ShopActorScope,
        building_id: UUID | None = None,
        operation_status: OperationStatus | None = None,
        business_type: BusinessType | None = None,
        keyword: str | None = None,
        overdue_only: bool = False,
        cursor: str | None = None,
        page_size: int = 20,
    ) -> ShopListData:
        normalized_keyword = (keyword or "").strip()
        filter_signature = (
            f"{building_id or ''}|{operation_status or ''}|"
            f"{business_type or ''}|{normalized_keyword}|{int(overdue_only)}"
        )
        base_conditions = [
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.deleted_at.is_(None),
            _shop_scope_condition(actor.resource_scope),
        ]
        search_conditions = list(base_conditions)
        if building_id is not None:
            search_conditions.append(Shop.building_id == building_id)
        if business_type is not None:
            search_conditions.append(Shop.business_type == business_type)
        if normalized_keyword:
            keyword_pattern = f"%{normalized_keyword}%"
            search_conditions.append(
                or_(
                    Shop.shop_no.ilike(keyword_pattern),
                    Shop.name.ilike(keyword_pattern),
                    Shop.contact_name.ilike(keyword_pattern),
                    Building.name.ilike(keyword_pattern),
                )
            )
        arrears_exists = exists(
            select(ShopFeeBill.id)
            .where(
                ShopFeeBill.tenant_id == Shop.tenant_id,
                ShopFeeBill.community_id == Shop.community_id,
                ShopFeeBill.shop_id == Shop.id,
                ShopFeeBill.status != "void",
                ShopFeeBill.amount_paid_cents < ShopFeeBill.amount_payable_cents,
            )
            .correlate(Shop)
        )
        conditions = list(search_conditions)
        if operation_status is not None:
            conditions.append(Shop.operation_status == operation_status)
        if overdue_only:
            conditions.append(arrears_exists)
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_updated_at = datetime.fromisoformat(str(payload["updated_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("shop cursor is invalid") from error
            if cursor_updated_at.tzinfo is None or cursor_filter != filter_signature:
                raise InvalidCursorError("shop cursor does not match current filters")
            conditions.append(
                or_(
                    Shop.updated_at < cursor_updated_at,
                    and_(Shop.updated_at == cursor_updated_at, Shop.id < cursor_id),
                )
            )
        page = list(
            (
                await self.session.execute(
                    select(Shop, Building.name)
                    .outerjoin(
                        Building,
                        (Building.id == Shop.building_id)
                        & (Building.tenant_id == Shop.tenant_id)
                        & (Building.community_id == Shop.community_id),
                    )
                    .where(*conditions)
                    .order_by(Shop.updated_at.desc(), Shop.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        rows = page[:page_size]
        next_cursor = None
        if has_more and rows:
            last_shop = rows[-1][0]
            next_cursor = encode_cursor(
                {
                    "updated_at": last_shop.updated_at.isoformat(),
                    "id": str(last_shop.id),
                    "filter": filter_signature,
                }
            )
        row_ids = [shop.id for shop, _ in rows]
        arrears_ids: set[UUID] = set()
        if row_ids:
            arrears_ids = set(
                (
                    await self.session.execute(
                        select(ShopFeeBill.shop_id)
                        .where(
                            ShopFeeBill.tenant_id == actor.tenant_id,
                            ShopFeeBill.community_id == actor.community_id,
                            ShopFeeBill.shop_id.in_(row_ids),
                            ShopFeeBill.status != "void",
                            ShopFeeBill.amount_paid_cents < ShopFeeBill.amount_payable_cents,
                        )
                        .distinct()
                    )
                ).scalars()
            )
        summary_from = (
            select(Shop.operation_status, func.count())
            .select_from(Shop)
            .outerjoin(
                Building,
                (Building.id == Shop.building_id)
                & (Building.tenant_id == Shop.tenant_id)
                & (Building.community_id == Shop.community_id),
            )
            .where(*search_conditions)
        )
        status_rows = (
            await self.session.execute(summary_from.group_by(Shop.operation_status))
        ).all()
        status_counts = {str(status): int(count) for status, count in status_rows}
        arrears_count = int(
            await self.session.scalar(
                select(func.count(func.distinct(Shop.id)))
                .select_from(Shop)
                .outerjoin(
                    Building,
                    (Building.id == Shop.building_id)
                    & (Building.tenant_id == Shop.tenant_id)
                    & (Building.community_id == Shop.community_id),
                )
                .where(*search_conditions, arrears_exists)
            )
            or 0
        )
        summary = ShopListSummary(
            total=sum(status_counts.values()),
            vacant=status_counts.get("vacant", 0),
            leased=status_counts.get("leased", 0),
            self_operated=status_counts.get("self_operated", 0),
            renovating=status_counts.get("renovating", 0),
            unverified=status_counts.get("unverified", 0),
            arrears=arrears_count,
        )
        return ShopListData(
            items=[
                self._list_item(
                    shop,
                    building_name,
                    has_arrears=shop.id in arrears_ids,
                )
                for shop, building_name in rows
            ],
            summary=summary,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get(self, *, actor: ShopActorScope, shop_id: UUID) -> ShopDetailData:
        row = (
            await self.session.execute(
                select(Shop, Building.name)
                .outerjoin(
                    Building,
                    (Building.id == Shop.building_id)
                    & (Building.tenant_id == Shop.tenant_id)
                    & (Building.community_id == Shop.community_id),
                )
                .where(
                    Shop.id == shop_id,
                    Shop.tenant_id == actor.tenant_id,
                    Shop.community_id == actor.community_id,
                    Shop.deleted_at.is_(None),
                    _shop_scope_condition(actor.resource_scope),
                )
            )
        ).one_or_none()
        if row is None:
            raise ShopNotFoundError("shop is not visible in current scope")
        shop, building_name = row
        remark = (
            self.protector.decrypt_remark(shop.remark_ciphertext).get_secret_value()
            if shop.remark_ciphertext is not None
            else None
        )
        return ShopDetailData(
            **self._list_item(shop, building_name).model_dump(),
            tenant_id=shop.tenant_id,
            community_id=shop.community_id,
            remark=remark,
            created_at=shop.created_at,
            updated_at=shop.updated_at,
        )

    async def update(
        self,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        payload: UpdateShopRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopMutationData:
        current_time = now or datetime.now(UTC)
        fields = payload.model_fields_set - {"version"}
        remark_fingerprint = (
            self.protector.fingerprint_remark(payload.remark)
            if "remark" in fields and payload.remark is not None
            else None
        )
        contact_phone_fingerprint = (
            self.protector.fingerprint_phone(payload.contact_phone)
            if "contact_phone" in fields and payload.contact_phone is not None
            else None
        )

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._locked_shop(session, actor=actor, shop_id=shop_id)
            self._assert_version(shop.version, payload.version)
            if shop.status != "active":
                raise ShopStateConflictError("only active shops can be edited")
            if "shop_no" in fields and payload.shop_no is not None:
                await self._assert_shop_number_available(
                    session,
                    actor=actor,
                    shop_no=payload.shop_no,
                    exclude_shop_id=shop.id,
                )
            if "building_id" in fields and payload.building_id is not None:
                if not actor.resource_scope.allows_shop(
                    shop_id=shop.id,
                    building_id=payload.building_id,
                ):
                    raise ShopNotFoundError("building is outside current shop scope")
                await self._require_building(
                    session,
                    actor=actor,
                    building_id=payload.building_id,
                )
            before = self._safe_snapshot(shop)
            if "building_id" in fields:
                shop.building_id = payload.building_id
            for field in (
                "shop_no",
                "name",
                "floor_no",
                "area_sqm",
                "business_type",
                "operation_status",
                "contact_name",
                "business_hours",
                "address",
            ):
                if field in fields:
                    setattr(shop, field, getattr(payload, field))
            if shop.status == "active" and "operation_status" in fields:
                await self._assert_operation_relationships(session, shop=shop)
            if "remark" in fields:
                shop.remark_ciphertext = (
                    self.protector.encrypt_remark(payload.remark)
                    if payload.remark is not None
                    else None
                )
            if "contact_phone" in fields:
                shop.contact_phone_ciphertext = (
                    self.protector.encrypt_phone(payload.contact_phone)
                    if payload.contact_phone is not None
                    else None
                )
            shop.version += 1
            await session.flush()
            response_data = self._mutation_response(shop)
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="shop",
                resource_id=shop.id,
                before=before,
                after=self._safe_snapshot(shop),
                event_type="shop.updated",
                event_payload={
                    "shop_id": str(shop.id),
                    "community_id": str(shop.community_id),
                    "status": shop.status,
                    "version": shop.version,
                },
                reason="编辑商铺台账资料",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="shop.update",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_shop_action_fingerprint(
                        resource_id=shop_id,
                        action="shop.update",
                        payload={
                            **payload.model_dump(mode="json", exclude={"remark", "contact_phone"}),
                            "fields_changed": sorted(fields),
                            "remark_changed": "remark" in fields,
                            "remark_fingerprint": remark_fingerprint,
                            "contact_phone_changed": "contact_phone" in fields,
                            "contact_phone_fingerprint": contact_phone_fingerprint,
                        },
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return ShopMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def delete(
        self,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        payload: DeleteShopRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopDeletedData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._locked_shop(session, actor=actor, shop_id=shop_id)
            self._assert_version(shop.version, payload.version)
            await self._assert_deletable(session, shop=shop)
            before = self._safe_snapshot(shop)
            cascade = await delete_shop_cascade(session, shop=shop)
            response_data = {"shop_id": str(shop_id), "deleted": True}
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="shop",
                resource_id=shop_id,
                before=before,
                after={"deleted": True, "cascade_counts": cascade.deleted_counts},
                event_type="shop.deleted",
                event_payload={
                    "shop_id": str(shop_id),
                    "community_id": str(actor.community_id),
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
                action="shop.delete",
                idempotency_key=idempotency_key,
                request_fingerprint=build_shop_action_fingerprint(
                    resource_id=shop_id,
                    action="shop.delete",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ShopDeletedData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def _locked_shop(
        self,
        session: AsyncSession,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
    ) -> Shop:
        shop = await session.scalar(
            select(Shop)
            .where(
                Shop.id == shop_id,
                Shop.tenant_id == actor.tenant_id,
                Shop.community_id == actor.community_id,
                Shop.deleted_at.is_(None),
                _shop_scope_condition(actor.resource_scope),
            )
            .with_for_update()
        )
        if shop is None:
            raise ShopNotFoundError("shop is not visible in current scope")
        return shop

    @staticmethod
    async def _require_building(
        session: AsyncSession,
        *,
        actor: ShopActorScope,
        building_id: UUID,
    ) -> Building:
        building = await session.scalar(
            select(Building).where(
                Building.id == building_id,
                Building.tenant_id == actor.tenant_id,
                Building.community_id == actor.community_id,
                Building.deleted_at.is_(None),
            )
        )
        if building is None:
            raise ShopNotFoundError("building is not available in current shop scope")
        return building

    @staticmethod
    async def _assert_shop_number_available(
        session: AsyncSession,
        *,
        actor: ShopActorScope,
        shop_no: str,
        exclude_shop_id: UUID | None = None,
    ) -> None:
        conditions = [
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.shop_no == shop_no,
            Shop.deleted_at.is_(None),
        ]
        if exclude_shop_id is not None:
            conditions.append(Shop.id != exclude_shop_id)
        duplicate = await session.scalar(select(Shop.id).where(*conditions))
        if duplicate is not None:
            raise ShopDuplicateError("shop number already exists in community")

    @staticmethod
    def _assert_version(current: int, expected: int) -> None:
        if current != expected:
            raise GovernedVersionConflictError("shop version no longer matches")

    @staticmethod
    async def _assert_operation_relationships(session: AsyncSession, *, shop: Shop) -> None:
        relation_types = set(
            (
                await session.scalars(
                    select(ShopSubjectBinding.relation_type).where(
                        ShopSubjectBinding.shop_id == shop.id,
                        ShopSubjectBinding.status == "active",
                        ShopSubjectBinding.deleted_at.is_(None),
                    )
                )
            ).all()
        )
        assert_shop_operation_relationships(shop.operation_status, relation_types)

    @staticmethod
    async def _assert_deletable(session: AsyncSession, *, shop: Shop) -> None:
        blockers: list[str] = []
        if await session.scalar(
            select(ShopFeeBill.id)
            .where(
                ShopFeeBill.tenant_id == shop.tenant_id,
                ShopFeeBill.community_id == shop.community_id,
                ShopFeeBill.shop_id == shop.id,
                ShopFeeBill.status != "void",
            )
            .limit(1)
        ):
            blockers.append("有效账单")
        if await session.scalar(
            select(Payment.id)
            .join(ShopFeeBill, ShopFeeBill.id == Payment.shop_fee_bill_id)
            .where(ShopFeeBill.shop_id == shop.id)
            .limit(1)
        ):
            blockers.append("缴费流水")
        if await session.scalar(
            select(Payment.id)
            .join(UtilityRecord, UtilityRecord.id == Payment.utility_record_id)
            .where(UtilityRecord.shop_id == shop.id)
            .limit(1)
        ):
            blockers.append("缴费流水")
        if await session.scalar(
            select(ShopSubjectBinding.id)
            .where(
                ShopSubjectBinding.tenant_id == shop.tenant_id,
                ShopSubjectBinding.community_id == shop.community_id,
                ShopSubjectBinding.shop_id == shop.id,
            )
            .limit(1)
        ):
            blockers.append("主体关系")
        if await session.scalar(
            select(FileBinding.id)
            .where(
                FileBinding.tenant_id == shop.tenant_id,
                FileBinding.community_id == shop.community_id,
                FileBinding.resource_type == "shop",
                FileBinding.resource_id == shop.id,
            )
            .limit(1)
        ):
            blockers.append("附件")
        if await session.scalar(
            select(UtilityRecord.id)
            .where(
                UtilityRecord.tenant_id == shop.tenant_id,
                UtilityRecord.community_id == shop.community_id,
                UtilityRecord.shop_id == shop.id,
            )
            .limit(1)
        ):
            blockers.append("水电记录")
        if blockers:
            raise ShopDeletionBlockedError(
                f"商铺存在{'、'.join(dict.fromkeys(blockers))}，请先处理后再删除"
            )

    @staticmethod
    def _raise_integrity_error(error: IntegrityError) -> None:
        constraint_name = getattr(error.orig, "constraint_name", None) or getattr(
            getattr(error.orig, "__cause__", None), "constraint_name", None
        )
        if constraint_name == "uq_shops_scope_number_active":
            raise ShopDuplicateError("shop number already exists in community") from error
        if constraint_name == "fk_shops_scope_building_buildings":
            raise ShopNotFoundError("building is not available in current shop scope") from error
        raise error

    @staticmethod
    def _safe_snapshot(shop: Shop) -> dict[str, object]:
        return {
            "shop_no": shop.shop_no,
            "name": shop.name,
            "building_id": str(shop.building_id) if shop.building_id else None,
            "floor_no": shop.floor_no,
            "area_sqm": str(shop.area_sqm),
            "business_type": shop.business_type,
            "operation_status": shop.operation_status,
            "contact_name": shop.contact_name,
            "has_contact_phone": shop.contact_phone_ciphertext is not None,
            "business_hours": shop.business_hours,
            "address": shop.address,
            "status": shop.status,
            "has_remark": shop.remark_ciphertext is not None,
            "version": shop.version,
        }

    @staticmethod
    def _mutation_response(shop: Shop) -> dict[str, object]:
        return {
            "shop_id": str(shop.id),
            "shop_no": shop.shop_no,
            "status": shop.status,
            "version": shop.version,
        }

    def _list_item(
        self,
        shop: Shop,
        building_name: str | None,
        *,
        has_arrears: bool = False,
    ) -> ShopListItem:
        return ShopListItem(
            shop_id=shop.id,
            building_id=shop.building_id,
            building_name=building_name,
            shop_no=shop.shop_no,
            name=shop.name,
            floor_no=shop.floor_no,
            area_sqm=Decimal(shop.area_sqm),
            business_type=shop.business_type,
            operation_status=shop.operation_status,
            contact_name=shop.contact_name,
            contact_phone=(
                self.protector.decrypt_phone(shop.contact_phone_ciphertext).get_secret_value()
                if shop.contact_phone_ciphertext is not None
                else None
            ),
            business_hours=shop.business_hours,
            address=shop.address,
            status=shop.status,
            version=shop.version,
            has_remark=shop.remark_ciphertext is not None,
            has_arrears=has_arrears,
        )
