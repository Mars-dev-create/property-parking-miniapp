from __future__ import annotations

from dataclasses import dataclass
from uuid import UUID

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.resident.schemas import (
    ResidentBillData,
    ResidentDashboardData,
    ResidentMessagePreviewData,
    ResidentParkingData,
    ResidentRoomData,
    ResidentShopData,
    ResidentUtilityData,
    ResidentVehicleData,
)
from app.domains.vehicles.security import VehicleDataProtector
from app.models.billing import ParkingFeeBill, PropertyFeeBill, ShopFeeBill
from app.models.buildings import Building, BuildingUnit, Room
from app.models.identity_organization import UserSubjectBinding
from app.models.notifications import Notification
from app.models.parking import (
    ParkingLedger,
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
)
from app.models.people import RoomSubjectBinding, Subject
from app.models.shops import Shop, ShopSubjectBinding
from app.models.utilities import UtilityRecord
from app.models.vehicles import RoomVehicleBinding, Vehicle


class ResidentIdentityNotFoundError(LookupError):
    pass


@dataclass(frozen=True)
class ResidentActorScope:
    user_id: UUID
    tenant_id: UUID
    community_id: UUID
    shop_available: bool
    parking_available: bool


class PostgresResidentRepository:
    def __init__(self, session: AsyncSession, vehicle_protector: VehicleDataProtector) -> None:
        self.session = session
        self.vehicle_protector = vehicle_protector

    async def dashboard(self, *, actor: ResidentActorScope) -> ResidentDashboardData:
        subject = await self.session.scalar(
            select(Subject)
            .join(
                UserSubjectBinding,
                (UserSubjectBinding.tenant_id == Subject.tenant_id)
                & (UserSubjectBinding.subject_id == Subject.id),
            )
            .where(
                UserSubjectBinding.tenant_id == actor.tenant_id,
                UserSubjectBinding.user_id == actor.user_id,
                UserSubjectBinding.status == "active",
                UserSubjectBinding.deleted_at.is_(None),
                Subject.status == "active",
                Subject.deleted_at.is_(None),
            )
        )
        if subject is None:
            raise ResidentIdentityNotFoundError("resident identity is not verified")

        room_rows = (
            await self.session.execute(
                select(Room, Building.name, BuildingUnit.name, RoomSubjectBinding.relation_type)
                .join(RoomSubjectBinding, RoomSubjectBinding.room_id == Room.id)
                .join(Building, Building.id == Room.building_id)
                .join(BuildingUnit, BuildingUnit.id == Room.unit_id)
                .where(
                    Room.tenant_id == actor.tenant_id,
                    Room.community_id == actor.community_id,
                    Room.deleted_at.is_(None),
                    RoomSubjectBinding.tenant_id == actor.tenant_id,
                    RoomSubjectBinding.community_id == actor.community_id,
                    RoomSubjectBinding.subject_id == subject.id,
                    RoomSubjectBinding.status == "active",
                    RoomSubjectBinding.ended_at.is_(None),
                    RoomSubjectBinding.deleted_at.is_(None),
                )
                .order_by(
                    Building.name,
                    BuildingUnit.sort_order,
                    Room.floor_no,
                    Room.position_order,
                )
            )
        ).all()
        rooms = [
            ResidentRoomData(
                room_id=room.id,
                building_name=building_name,
                unit_name=unit_name,
                display_name=room.display_name,
                relation_type=relation_type,
                area_sqm=room.area_sqm,
                living_status=room.living_status,
                status=room.status,
            )
            for room, building_name, unit_name, relation_type in room_rows
        ]
        room_ids = {item.room_id for item in rooms}

        shop_rows = []
        if actor.shop_available:
            shop_rows = (
                await self.session.execute(
                    select(Shop, Building.name, ShopSubjectBinding.relation_type)
                    .join(ShopSubjectBinding, ShopSubjectBinding.shop_id == Shop.id)
                    .outerjoin(Building, Building.id == Shop.building_id)
                    .where(
                        Shop.tenant_id == actor.tenant_id,
                        Shop.community_id == actor.community_id,
                        Shop.deleted_at.is_(None),
                        ShopSubjectBinding.tenant_id == actor.tenant_id,
                        ShopSubjectBinding.community_id == actor.community_id,
                        ShopSubjectBinding.subject_id == subject.id,
                        ShopSubjectBinding.status == "active",
                        ShopSubjectBinding.ended_at.is_(None),
                        ShopSubjectBinding.deleted_at.is_(None),
                    )
                    .order_by(Shop.shop_no, Shop.id)
                )
            ).all()
        shops = [
            ResidentShopData(
                shop_id=shop.id,
                shop_no=shop.shop_no,
                building_name=building_name,
                floor_no=shop.floor_no,
                area_sqm=shop.area_sqm,
                operation_status=shop.operation_status,
                relation_type=relation_type,
                status=shop.status,
            )
            for shop, building_name, relation_type in shop_rows
        ]
        parking_rows = []
        if actor.parking_available:
            parking_rows = (
                await self.session.execute(
                    select(
                        ParkingSpace,
                        ParkingLedger.name,
                        ParkingSubjectBinding.relation_type,
                    )
                    .join(ParkingSubjectBinding, ParkingSubjectBinding.space_id == ParkingSpace.id)
                    .join(ParkingLedger, ParkingLedger.id == ParkingSpace.ledger_id)
                    .where(
                        ParkingSpace.tenant_id == actor.tenant_id,
                        ParkingSpace.community_id == actor.community_id,
                        ParkingSpace.deleted_at.is_(None),
                        ParkingSubjectBinding.tenant_id == actor.tenant_id,
                        ParkingSubjectBinding.community_id == actor.community_id,
                        ParkingSubjectBinding.subject_id == subject.id,
                        ParkingSubjectBinding.status == "active",
                        ParkingSubjectBinding.ended_at.is_(None),
                        ParkingSubjectBinding.deleted_at.is_(None),
                    )
                    .order_by(ParkingLedger.name, ParkingSpace.space_no, ParkingSpace.id)
                )
            ).all()
        parking_spaces = [
            ResidentParkingData(
                space_id=space.id,
                ledger_id=space.ledger_id,
                ledger_name=ledger_name,
                space_no=space.space_no,
                floor_label=space.floor_label,
                zone_name=space.zone_name,
                charging_enabled=space.charging_enabled,
                relation_type=relation_type,
                status=space.status,
            )
            for space, ledger_name, relation_type in parking_rows
        ]
        parking_space_ids = {item.space_id for item in parking_spaces}

        vehicle_asset_labels: dict[UUID, set[str]] = {}
        if room_ids:
            rows = await self.session.execute(
                select(RoomVehicleBinding.vehicle_id, Room.display_name)
                .join(Room, Room.id == RoomVehicleBinding.room_id)
                .where(
                    RoomVehicleBinding.tenant_id == actor.tenant_id,
                    RoomVehicleBinding.community_id == actor.community_id,
                    RoomVehicleBinding.room_id.in_(room_ids),
                    RoomVehicleBinding.status == "active",
                    RoomVehicleBinding.ended_at.is_(None),
                    RoomVehicleBinding.deleted_at.is_(None),
                )
            )
            for vehicle_id, room_name in rows:
                vehicle_asset_labels.setdefault(vehicle_id, set()).add(room_name)
        if parking_space_ids:
            rows = await self.session.execute(
                select(ParkingVehicleBinding.vehicle_id, ParkingSpace.space_no)
                .join(ParkingSpace, ParkingSpace.id == ParkingVehicleBinding.space_id)
                .where(
                    ParkingVehicleBinding.tenant_id == actor.tenant_id,
                    ParkingVehicleBinding.community_id == actor.community_id,
                    ParkingVehicleBinding.space_id.in_(parking_space_ids),
                    ParkingVehicleBinding.status == "active",
                    ParkingVehicleBinding.ended_at.is_(None),
                    ParkingVehicleBinding.deleted_at.is_(None),
                )
            )
            for vehicle_id, space_no in rows:
                vehicle_asset_labels.setdefault(vehicle_id, set()).add(f"车位 {space_no}")
        vehicles = []
        if vehicle_asset_labels:
            vehicle_rows = await self.session.scalars(
                select(Vehicle).where(
                    Vehicle.tenant_id == actor.tenant_id,
                    Vehicle.id.in_(vehicle_asset_labels),
                    Vehicle.status == "active",
                    Vehicle.deleted_at.is_(None),
                )
            )
            vehicles = [
                ResidentVehicleData(
                    vehicle_id=vehicle.id,
                    plate_number=self.vehicle_protector.decrypt_plate_number(
                        vehicle.plate_number_ciphertext
                    ).get_secret_value(),
                    plate_color=vehicle.plate_color,
                    vehicle_type=vehicle.vehicle_type,
                    brand=vehicle.brand,
                    linked_assets=sorted(vehicle_asset_labels[vehicle.id]),
                )
                for vehicle in vehicle_rows
            ]
            vehicles.sort(key=lambda item: item.plate_number)

        bills = await self._bills(
            actor=actor,
            rooms=rooms,
            shops=shops,
            parking_spaces=parking_spaces,
        )
        utilities = await self._utilities(
            actor=actor,
            rooms=rooms,
            shops=shops,
            parking_spaces=parking_spaces,
        )
        unread_count = int(
            await self.session.scalar(
                select(func.count(Notification.id)).where(
                    Notification.user_id == actor.user_id,
                    Notification.tenant_id == actor.tenant_id,
                    Notification.community_id == actor.community_id,
                    Notification.delivery_status == "ready",
                    Notification.read_at.is_(None),
                )
            )
            or 0
        )
        notification_rows = list(
            await self.session.scalars(
                select(Notification)
                .where(
                    Notification.user_id == actor.user_id,
                    Notification.tenant_id == actor.tenant_id,
                    Notification.community_id == actor.community_id,
                    Notification.delivery_status == "ready",
                )
                .order_by(Notification.created_at.desc(), Notification.id.desc())
                .limit(3)
            )
        )
        return ResidentDashboardData(
            subject_name=self._subject_display_name(subject),
            rooms=rooms,
            shops=shops,
            parking_spaces=parking_spaces,
            vehicles=vehicles,
            bills=bills,
            utilities=utilities,
            unread_notification_count=unread_count,
            message_preview=[
                ResidentMessagePreviewData(
                    notification_id=item.id,
                    title=item.title,
                    content_summary=item.content_summary,
                    is_read=item.read_at is not None,
                    created_at=item.created_at,
                )
                for item in notification_rows
            ],
            outstanding_cents=sum(item.outstanding_cents for item in [*bills, *utilities]),
            relationship_notice="产权、使用关系、车辆绑定或账单信息如需变更，请联系物业核验。",
        )

    async def _bills(
        self,
        *,
        actor: ResidentActorScope,
        rooms: list[ResidentRoomData],
        shops: list[ResidentShopData],
        parking_spaces: list[ResidentParkingData],
    ) -> list[ResidentBillData]:
        labels = {
            **{item.room_id: item.display_name for item in rooms},
            **{item.shop_id: f"商铺 {item.shop_no}" for item in shops},
            **{item.space_id: f"车位 {item.space_no}" for item in parking_spaces},
        }
        items: list[ResidentBillData] = []
        models = (
            (
                "property",
                PropertyFeeBill,
                PropertyFeeBill.room_id,
                [item.room_id for item in rooms],
            ),
            ("shop", ShopFeeBill, ShopFeeBill.shop_id, [item.shop_id for item in shops]),
            (
                "parking",
                ParkingFeeBill,
                ParkingFeeBill.space_id,
                [item.space_id for item in parking_spaces],
            ),
        )
        for asset_type, model, asset_column, asset_ids in models:
            if not asset_ids:
                continue
            rows = list(
                await self.session.scalars(
                    select(model)
                    .where(
                        model.tenant_id == actor.tenant_id,
                        model.community_id == actor.community_id,
                        asset_column.in_(asset_ids),
                        model.status != "void",
                    )
                    .order_by(model.due_date.desc(), model.id.desc())
                )
            )
            for bill in rows:
                asset_id = getattr(bill, asset_column.key)
                items.append(
                    ResidentBillData(
                        bill_id=bill.id,
                        asset_type=asset_type,
                        asset_id=asset_id,
                        asset_label=labels[asset_id],
                        billing_year=bill.billing_year,
                        amount_payable_cents=bill.amount_payable_cents,
                        amount_paid_cents=bill.amount_paid_cents,
                        outstanding_cents=max(
                            0, bill.amount_payable_cents - bill.amount_paid_cents
                        ),
                        due_date=bill.due_date,
                        status=bill.status,
                    )
                )
        return sorted(items, key=lambda item: (item.due_date, str(item.bill_id)), reverse=True)

    async def _utilities(
        self,
        *,
        actor: ResidentActorScope,
        rooms: list[ResidentRoomData],
        shops: list[ResidentShopData],
        parking_spaces: list[ResidentParkingData],
    ) -> list[ResidentUtilityData]:
        labels = {
            **{item.room_id: item.display_name for item in rooms},
            **{item.shop_id: f"商铺 {item.shop_no}" for item in shops},
            **{item.space_id: f"车位 {item.space_no}" for item in parking_spaces},
        }
        asset_ids = set(labels)
        if not asset_ids:
            return []
        rows = list(
            await self.session.scalars(
                select(UtilityRecord)
                .where(
                    UtilityRecord.tenant_id == actor.tenant_id,
                    UtilityRecord.community_id == actor.community_id,
                    UtilityRecord.reading_status.in_(("issued", "corrected")),
                    or_(
                        UtilityRecord.room_id.in_([item.room_id for item in rooms]),
                        UtilityRecord.shop_id.in_([item.shop_id for item in shops]),
                        UtilityRecord.parking_space_id.in_(
                            [item.space_id for item in parking_spaces]
                        ),
                    ),
                )
                .order_by(
                    UtilityRecord.billing_year.desc(),
                    UtilityRecord.billing_month.desc(),
                    UtilityRecord.id.desc(),
                )
            )
        )
        items = []
        for record in rows:
            if record.room_id is not None:
                asset_type = "property"
                asset_id = record.room_id
            elif record.shop_id is not None:
                asset_type = "shop"
                asset_id = record.shop_id
            else:
                asset_type = "parking"
                assert record.parking_space_id is not None
                asset_id = record.parking_space_id
            items.append(
                ResidentUtilityData(
                    record_id=record.id,
                    asset_type=asset_type,
                    asset_id=asset_id,
                    asset_label=labels[asset_id],
                    utility_type=record.utility_type,
                    billing_year=record.billing_year,
                    billing_month=record.billing_month,
                    usage_amount=record.usage_amount,
                    amount_payable_cents=record.amount_payable_cents,
                    amount_paid_cents=record.amount_paid_cents,
                    outstanding_cents=max(
                        0, record.amount_payable_cents - record.amount_paid_cents
                    ),
                    due_date=record.due_date,
                    status=record.reading_status,
                )
            )
        return items

    @staticmethod
    def _subject_display_name(subject: Subject) -> str:
        return subject.individual_name or subject.organization_name or "未命名主体"
