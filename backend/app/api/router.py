from fastapi import APIRouter

from app.api.responses import COMMON_ERROR_RESPONSES
from app.api.v1.audit import router as audit_router
from app.api.v1.auth import router as auth_router
from app.api.v1.billing import (
    billing_router,
    bills_router,
    parking_fee_bills_router,
    parking_payment_proofs_router,
    parking_payments_router,
    parking_space_bills_router,
    payments_router,
    room_bills_router,
    shop_bills_router,
    shop_fee_bills_router,
    shop_payments_router,
)
from app.api.v1.buildings import rooms_router, units_router
from app.api.v1.buildings import router as buildings_router
from app.api.v1.chat import group_router as group_chat_router
from app.api.v1.chat import router as chat_router
from app.api.v1.communities import router as communities_router
from app.api.v1.exports import router as exports_router
from app.api.v1.groups import router as groups_router
from app.api.v1.health import router as health_router
from app.api.v1.imports import router as imports_router
from app.api.v1.invitations import router as invitations_router
from app.api.v1.members import router as members_router
from app.api.v1.notifications import router as notifications_router
from app.api.v1.parking import (
    parking_reservation_actions_router,
    parking_reservations_router,
)
from app.api.v1.parking import (
    router as parking_router,
)
from app.api.v1.parking_maps import router as parking_maps_router
from app.api.v1.people import room_subjects_router, subjects_router
from app.api.v1.profile import profile_router, settings_router
from app.api.v1.resident import router as resident_router
from app.api.v1.roles import router as roles_router
from app.api.v1.room_features import router as room_features_router
from app.api.v1.shops import router as shops_router
from app.api.v1.statistics import router as statistics_router
from app.api.v1.subscriptions import (
    entitlements_router,
    huifu_callback_router,
    orders_router,
    plans_router,
    subscription_router,
)
from app.api.v1.tenants import router as tenants_router
from app.api.v1.utilities import (
    parking_utilities_router,
    room_utilities_router,
    shop_utilities_router,
    unit_utilities_router,
    utility_meters_router,
    utility_payment_proofs_router,
    utility_payments_router,
    utility_records_router,
)
from app.api.v1.vehicles import room_vehicles_router, vehicles_router

api_router = APIRouter(responses=COMMON_ERROR_RESPONSES)
api_router.include_router(health_router, prefix="/health", tags=["health"])
api_router.include_router(auth_router, prefix="/auth", tags=["auth"])
api_router.include_router(plans_router, prefix="/plans", tags=["subscriptions"])
api_router.include_router(
    subscription_router,
    prefix="/subscription",
    tags=["subscriptions"],
)
api_router.include_router(
    entitlements_router,
    prefix="/entitlements",
    tags=["subscriptions"],
)
api_router.include_router(
    orders_router,
    prefix="/subscriptions/orders",
    tags=["subscriptions"],
)
api_router.include_router(
    huifu_callback_router,
    prefix="/payments/huifu",
    tags=["payments"],
)
api_router.include_router(tenants_router, prefix="/tenants", tags=["tenants"])
api_router.include_router(communities_router, prefix="/communities", tags=["communities"])
api_router.include_router(invitations_router, prefix="/invites", tags=["invitations"])
api_router.include_router(imports_router, prefix="/imports", tags=["imports"])
api_router.include_router(members_router, prefix="/members", tags=["members"])
api_router.include_router(groups_router, prefix="/groups", tags=["groups"])
api_router.include_router(group_chat_router, prefix="/groups", tags=["chat"])
api_router.include_router(chat_router, prefix="/chat", tags=["chat"])
api_router.include_router(roles_router, prefix="/roles", tags=["roles"])
api_router.include_router(buildings_router, prefix="/buildings", tags=["buildings"])
api_router.include_router(shops_router, prefix="/shops", tags=["shops"])
api_router.include_router(parking_router, prefix="/parking-ledgers", tags=["parking"])
api_router.include_router(
    parking_reservations_router,
    prefix="/parking-spaces",
    tags=["parking"],
)
api_router.include_router(
    parking_reservation_actions_router,
    prefix="/parking-reservations",
    tags=["parking"],
)
api_router.include_router(parking_maps_router, prefix="/parking-maps", tags=["parking-maps"])
api_router.include_router(statistics_router, prefix="/statistics", tags=["statistics"])
api_router.include_router(exports_router, prefix="/exports", tags=["exports"])
api_router.include_router(profile_router, prefix="/profile", tags=["profile"])
api_router.include_router(resident_router, prefix="/resident", tags=["resident"])
api_router.include_router(settings_router, prefix="/settings", tags=["settings"])
api_router.include_router(
    notifications_router,
    prefix="/notifications",
    tags=["notifications"],
)
api_router.include_router(
    parking_space_bills_router,
    prefix="/parking-spaces",
    tags=["parking-billing"],
)
api_router.include_router(rooms_router, prefix="/rooms", tags=["rooms"])
api_router.include_router(room_features_router, prefix="/rooms", tags=["room-features"])
api_router.include_router(room_subjects_router, prefix="/rooms", tags=["room-subjects"])
api_router.include_router(room_vehicles_router, prefix="/rooms", tags=["room-vehicles"])
api_router.include_router(vehicles_router, prefix="/vehicles", tags=["vehicles"])
api_router.include_router(room_bills_router, prefix="/rooms", tags=["room-billing"])
api_router.include_router(shop_bills_router, prefix="/shops", tags=["shop-billing"])
api_router.include_router(room_utilities_router, prefix="/rooms", tags=["room-utilities"])
api_router.include_router(unit_utilities_router, prefix="/units", tags=["room-utilities"])
api_router.include_router(shop_utilities_router, prefix="/shops", tags=["shop-utilities"])
api_router.include_router(
    parking_utilities_router,
    prefix="/parking-spaces",
    tags=["parking-utilities"],
)
api_router.include_router(subjects_router, prefix="/subjects", tags=["subjects"])
api_router.include_router(units_router, prefix="/units", tags=["units"])
api_router.include_router(billing_router, prefix="/billing", tags=["billing"])
api_router.include_router(bills_router, prefix="/bills", tags=["billing"])
api_router.include_router(payments_router, prefix="/payments", tags=["billing"])
api_router.include_router(shop_fee_bills_router, prefix="/shop-bills", tags=["shop-billing"])
api_router.include_router(shop_payments_router, prefix="/shop-payments", tags=["shop-billing"])
api_router.include_router(
    parking_fee_bills_router,
    prefix="/parking-bills",
    tags=["parking-billing"],
)
api_router.include_router(
    parking_payments_router,
    prefix="/parking-payments",
    tags=["parking-billing"],
)
api_router.include_router(
    parking_payment_proofs_router,
    prefix="/parking-payment-proofs",
    tags=["parking-billing"],
)
api_router.include_router(utility_meters_router, prefix="/utility-meters", tags=["utilities"])
api_router.include_router(utility_records_router, prefix="/utility-records", tags=["utilities"])
api_router.include_router(utility_payments_router, prefix="/utility-payments", tags=["utilities"])
api_router.include_router(
    utility_payment_proofs_router,
    prefix="/utility-payment-proofs",
    tags=["utilities"],
)
api_router.include_router(audit_router, prefix="/audit-logs", tags=["audit"])
