import os
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_session_token_manager
from app.api.v1.billing import get_file_storage
from app.api.v1.people import get_subject_data_protector
from app.api.v1.shops import get_shop_data_protector
from app.api.v1.utilities import get_utility_file_storage
from app.dev.build_h5_e2e_fixtures import VALID_PAYMENT_PROOF_PNG
from app.domains.identity.security import SessionTokenManager
from app.domains.people.security import SubjectDataProtector
from app.domains.shops.security import ShopDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.file_storage import FileStorage
from app.main import create_app
from app.models.buildings import Building
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Session,
    Tenant,
    UserProfile,
)
from app.models.workspace_persistence import Plan, Subscription


async def _create_actor(
    session: AsyncSession,
    *,
    manager: SessionTokenManager,
    role_code: str,
    plan_code: str,
    tenant_name: str,
    community_name: str,
    data_scope_type: str = "TENANT_ALL",
    data_scope_json: dict[str, object] | None = None,
) -> tuple[dict[str, str], GroupMember, Tenant, Community]:
    role = await session.scalar(
        select(Role).where(Role.code == role_code, Role.is_system.is_(True))
    )
    plan = await session.scalar(select(Plan).where(Plan.code == plan_code))
    assert role is not None and plan is not None
    user = UserProfile(
        id=uuid4(),
        wechat_openid_hash=uuid4().hex * 2,
        wechat_openid_ciphertext=b"shop-api-user",
        nickname=tenant_name,
        status="active",
    )
    session.add(user)
    await session.flush()
    tenant = Tenant(
        id=uuid4(),
        name=tenant_name,
        owner_user_id=user.id,
        status="active",
    )
    session.add(tenant)
    await session.flush()
    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name=community_name,
        status="active",
    )
    session.add(community)
    await session.flush()
    group = Group(
        id=uuid4(),
        tenant_id=tenant.id,
        primary_community_id=community.id,
        name=f"{community_name}运营组",
        status="active",
    )
    session.add(group)
    await session.flush()
    member = GroupMember(
        id=uuid4(),
        tenant_id=tenant.id,
        group_id=group.id,
        user_id=user.id,
        role_id=role.id,
        data_scope_type=data_scope_type,
        data_scope_json=data_scope_json or {},
        status="active",
    )
    session.add(member)
    now = datetime.now(UTC)
    session.add(
        Subscription(
            id=uuid4(),
            tenant_id=tenant.id,
            plan_id=plan.id,
            status="active",
            source="admin",
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=365),
            entitlement_snapshot_json=dict(plan.entitlements_json),
        )
    )
    tokens = manager.issue(now)
    session.add(
        Session(
            id=uuid4(),
            user_id=user.id,
            tenant_id=tenant.id,
            community_id=community.id,
            access_token_hash=manager.hash_token(tokens.access_token),
            refresh_token_hash=manager.hash_token(tokens.refresh_token),
            status="active",
            issued_at=tokens.issued_at,
            expires_at=tokens.expires_at,
            refresh_expires_at=tokens.refresh_expires_at,
        )
    )
    await session.flush()
    return (
        {"Authorization": f"Bearer {tokens.access_token.get_secret_value()}"},
        member,
        tenant,
        community,
    )


def _building(
    *,
    tenant_id: UUID,
    community_id: UUID,
    name: str,
    status: str = "active",
) -> Building:
    return Building(
        id=uuid4(),
        tenant_id=tenant_id,
        community_id=community_id,
        name=name,
        unit_count=1,
        start_floor=1,
        highest_floor=3,
        rooms_per_floor=1,
        generation_config={},
        status=status,
    )


def _shop_payload(*, building_id: UUID | None, shop_no: str) -> dict[str, object]:
    return {
        "building_id": str(building_id) if building_id else None,
        "shop_no": shop_no,
        "name": "虚构社区便利店",
        "floor_no": 1,
        "area_sqm": "88.50",
        "business_type": "retail",
        "operation_status": "vacant",
        "contact_name": "王店主",
        "contact_phone": "13800138000",
        "business_hours": "09:00-22:00",
        "address": "虚构市幸福区商业街 1 层",
        "remark": "虚构商铺备注，仅用于自动化验收",
    }


@pytest.mark.anyio
async def test_shop_crud_lifecycle_scope_and_entitlement_contracts(tmp_path) -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for shop API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    manager = SessionTokenManager(hash_key=SecretStr("shop-api-session-key-at-least-32-bytes"))
    protector = ShopDataProtector(
        secret_key=SecretStr("shop-api-data-key-for-tests-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("shop-subject-data-key-for-tests-at-least-32-bytes")
    )
    file_storage = FileStorage(tmp_path / "files")
    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                setup = AsyncSession(
                    bind=connection,
                    expire_on_commit=False,
                    join_transaction_mode="create_savepoint",
                )
                owner_auth, _, tenant, community = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="PROFESSIONAL",
                    tenant_name="虚构商铺专业物业",
                    community_name="虚构商铺专业小区",
                )
                basic_auth, _, _, _ = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="OWNER",
                    plan_code="BASIC",
                    tenant_name="虚构商铺基础物业",
                    community_name="虚构商铺基础小区",
                )
                readonly_auth, _, _, _ = await _create_actor(
                    setup,
                    manager=manager,
                    role_code="ACCOUNTANT",
                    plan_code="PROFESSIONAL",
                    tenant_name="虚构商铺只读物业",
                    community_name="虚构商铺只读小区",
                )
                first_building = _building(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="商业一号楼",
                )
                second_building = _building(
                    tenant_id=tenant.id,
                    community_id=community.id,
                    name="商业二号楼",
                )
                setup.add_all([first_building, second_building])
                await setup.commit()
                await setup.close()

                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_session_token_manager] = lambda: manager
                app.dependency_overrides[get_shop_data_protector] = lambda: protector
                app.dependency_overrides[get_subject_data_protector] = lambda: subject_protector
                app.dependency_overrides[get_file_storage] = lambda: file_storage
                app.dependency_overrides[get_utility_file_storage] = lambda: file_storage
                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    basic_denied = await client.get("/api/v1/shops", headers=basic_auth)
                    assert basic_denied.status_code == 403
                    assert basic_denied.json()["error"]["code"] == "ENTITLEMENT_REQUIRED"
                    basic_utility_denied = await client.post(
                        f"/api/v1/shops/{uuid4()}/utility-meters",
                        headers={**basic_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "utility_type": "water",
                            "meter_kind": "fixed",
                            "meter_number": "BASIC-W-001",
                            "installed_on": "2026-01-01",
                            "initial_reading": "0.000",
                        },
                    )
                    assert basic_utility_denied.status_code == 403
                    assert basic_utility_denied.json()["error"]["code"] == ("ENTITLEMENT_REQUIRED")
                    readonly_denied = await client.post(
                        "/api/v1/shops",
                        headers={**readonly_auth, "Idempotency-Key": str(uuid4())},
                        json=_shop_payload(building_id=None, shop_no="RO-001"),
                    )
                    assert readonly_denied.status_code == 403
                    assert readonly_denied.json()["error"]["code"] == "PERMISSION_DENIED"

                    created = await client.post(
                        "/api/v1/shops",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json=_shop_payload(building_id=first_building.id, shop_no="A101"),
                    )
                    assert created.status_code == 201
                    shop_id = created.json()["data"]["shop_id"]
                    assert created.json()["data"]["status"] == "active"

                    created_detail = await client.get(
                        f"/api/v1/shops/{shop_id}",
                        headers=owner_auth,
                    )
                    assert created_detail.status_code == 200
                    merchant = created_detail.json()["data"]
                    assert merchant["name"] == "虚构社区便利店"
                    assert merchant["contact_name"] == "王店主"
                    assert merchant["contact_phone"] == "13800138000"
                    assert merchant["business_hours"] == "09:00-22:00"
                    assert merchant["address"] == "虚构市幸福区商业街 1 层"

                    listed_shops = await client.get("/api/v1/shops", headers=owner_auth)
                    assert listed_shops.status_code == 200
                    listed_merchant = next(
                        item
                        for item in listed_shops.json()["data"]["items"]
                        if item["shop_id"] == shop_id
                    )
                    assert listed_merchant["name"] == "虚构社区便利店"
                    assert listed_merchant["contact_phone"] == "13800138000"

                    bad_phone = await client.post(
                        "/api/v1/shops",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            **_shop_payload(building_id=None, shop_no="BADPHONE-001"),
                            "contact_phone": "12345",
                        },
                    )
                    assert bad_phone.status_code == 400

                    default_created = await client.post(
                        "/api/v1/shops",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            **_shop_payload(building_id=None, shop_no="VACANT-001"),
                            "operation_status": "vacant",
                        },
                    )
                    assert default_created.status_code == 201
                    assert default_created.json()["data"]["status"] == "active"
                    default_detail = await client.get(
                        f"/api/v1/shops/{default_created.json()['data']['shop_id']}",
                        headers=owner_auth,
                    )
                    assert default_detail.status_code == 200
                    assert default_detail.json()["data"]["operation_status"] == "vacant"

                    unverified_created = await client.post(
                        "/api/v1/shops",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            **_shop_payload(
                                building_id=first_building.id,
                                shop_no="VERIFY-001",
                            ),
                            "operation_status": "unverified",
                        },
                    )
                    assert unverified_created.status_code == 409
                    assert unverified_created.json()["error"]["code"] == "STATE_CONFLICT"

                    for shop_no, operation_status in (
                        ("SELF-001", "self_operated"),
                        ("LEASE-001", "leased"),
                    ):
                        blocked_creation = await client.post(
                            "/api/v1/shops",
                            headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                            json={
                                **_shop_payload(
                                    building_id=first_building.id,
                                    shop_no=shop_no,
                                ),
                                "operation_status": operation_status,
                            },
                        )
                        assert blocked_creation.status_code == 409
                        assert blocked_creation.json()["error"]["code"] == "STATE_CONFLICT"

                    vacant_shop_id = default_created.json()["data"]["shop_id"]
                    contact_updated = await client.patch(
                        f"/api/v1/shops/{vacant_shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "contact_name": "虚构联系人"},
                    )
                    assert contact_updated.status_code == 200
                    assert contact_updated.json()["data"]["version"] == 2
                    self_operated_without_subject = await client.patch(
                        f"/api/v1/shops/{vacant_shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 2, "operation_status": "self_operated"},
                    )
                    assert self_operated_without_subject.status_code == 409
                    assert self_operated_without_subject.json()["error"]["code"] == "STATE_CONFLICT"

                    duplicate = await client.post(
                        "/api/v1/shops",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json=_shop_payload(building_id=first_building.id, shop_no="A101"),
                    )
                    assert duplicate.status_code == 409
                    assert duplicate.json()["error"]["code"] == "DUPLICATE_RESOURCE"

                    cross_building = await client.post(
                        "/api/v1/shops",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json=_shop_payload(building_id=uuid4(), shop_no="A102"),
                    )
                    assert cross_building.status_code == 404

                    detail = await client.get(f"/api/v1/shops/{shop_id}", headers=owner_auth)
                    assert detail.status_code == 200
                    assert detail.json()["data"]["remark"] == "虚构商铺备注，仅用于自动化验收"

                    natural_owner = await client.post(
                        f"/api/v1/shops/{shop_id}/subjects",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "虚构产权人甲",
                                "contacts": [
                                    {
                                        "value": "13800009101",
                                        "label": "mobile",
                                        "is_primary": True,
                                    }
                                ],
                            },
                            "relation_type": "owner",
                            "is_primary": True,
                        },
                    )
                    assert natural_owner.status_code == 201
                    owner_binding = natural_owner.json()["data"]
                    assert owner_binding["subject"]["display_name"] == "虚构产权人甲"
                    assert owner_binding["subject"]["contacts"][0]["full_value"] is None

                    marked_self_operated = await client.patch(
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "operation_status": "self_operated"},
                    )
                    assert marked_self_operated.status_code == 200
                    assert marked_self_operated.json()["data"]["version"] == 2

                    organization_operator = await client.post(
                        f"/api/v1/shops/{shop_id}/subjects",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "subject": {
                                "subject_type": "organization",
                                "organization_name": "虚构锦云商业有限公司",
                                "credit_code": "91310110MA1G8X2X3A",
                                "contacts": [
                                    {
                                        "value": "13800009102",
                                        "label": "work",
                                        "is_primary": True,
                                    }
                                ],
                            },
                            "relation_type": "tenant",
                            "is_primary": True,
                        },
                    )
                    assert organization_operator.status_code == 201
                    tenant_binding = organization_operator.json()["data"]
                    assert tenant_binding["relation_type"] == "tenant"
                    assert organization_operator.json()["data"]["subject"]["subject_type"] == (
                        "organization"
                    )

                    aggregate = await client.get(
                        f"/api/v1/shops/{shop_id}/aggregate",
                        headers=owner_auth,
                    )
                    assert aggregate.status_code == 200
                    assert aggregate.json()["data"]["subjects"]["total"] == 2
                    assert aggregate.json()["data"]["files"] == []

                    png = VALID_PAYMENT_PROOF_PNG
                    uploaded_image = await client.post(
                        f"/api/v1/shops/{shop_id}/files",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("shop-front.png", png, "image/png")},
                        data={"sort_order": "1"},
                    )
                    assert uploaded_image.status_code == 201
                    uploaded = uploaded_image.json()["data"]
                    assert uploaded["file"]["purpose"] == "shop_image"
                    assert uploaded["binding"]["resource_id"] == shop_id

                    mismatched_image = await client.post(
                        f"/api/v1/shops/{shop_id}/files",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        files={"file": ("fake.png", b"not-a-png", "image/png")},
                    )
                    assert mismatched_image.status_code == 422

                    downloaded_image = await client.get(
                        f"/api/v1/shops/{shop_id}/files/{uploaded['file']['file_id']}/content",
                        headers=owner_auth,
                    )
                    assert downloaded_image.status_code == 200
                    assert downloaded_image.content == png

                    unbound_image = await client.request(
                        "DELETE",
                        f"/api/v1/shops/{shop_id}/files/{uploaded['binding']['binding_id']}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "替换商铺门头照片"},
                    )
                    assert unbound_image.status_code == 200
                    unavailable_image = await client.get(
                        f"/api/v1/shops/{shop_id}/files/{uploaded['file']['file_id']}/content",
                        headers=owner_auth,
                    )
                    assert unavailable_image.status_code == 404

                    vacant_blocked_by_tenant = await client.patch(
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 2, "operation_status": "vacant"},
                    )
                    assert vacant_blocked_by_tenant.status_code == 409
                    assert vacant_blocked_by_tenant.json()["error"]["code"] == "STATE_CONFLICT"
                    unbound_tenant = await client.request(
                        "DELETE",
                        f"/api/v1/shops/{shop_id}/subjects/{tenant_binding['binding_id']}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "承租关系已变更"},
                    )
                    assert unbound_tenant.status_code == 200
                    marked_vacant = await client.patch(
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 2, "operation_status": "vacant"},
                    )
                    assert marked_vacant.status_code == 200
                    assert marked_vacant.json()["data"]["version"] == 3

                    unbound_subject = await client.request(
                        "DELETE",
                        f"/api/v1/shops/{shop_id}/subjects/{owner_binding['binding_id']}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "产权关系已变更"},
                    )
                    assert unbound_subject.status_code == 200
                    subject_history = await client.get(
                        f"/api/v1/shops/{shop_id}/subjects?include_history=true",
                        headers=owner_auth,
                    )
                    assert subject_history.status_code == 200
                    assert subject_history.json()["data"]["total"] == 2
                    assert {item["status"] for item in subject_history.json()["data"]["items"]} == {
                        "inactive"
                    }

                    old_version = await client.patch(
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 999, "area_sqm": "90.00"},
                    )
                    assert old_version.status_code == 409
                    assert old_version.json()["error"]["code"] == "VERSION_CONFLICT"

                    leased_without_tenant = await client.patch(
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 3, "operation_status": "leased"},
                    )
                    assert leased_without_tenant.status_code == 409
                    assert leased_without_tenant.json()["error"]["code"] == "STATE_CONFLICT"

                    updated = await client.patch(
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": 3,
                            "business_type": "service",
                            "remark": None,
                        },
                    )
                    assert updated.status_code == 200
                    assert updated.json()["data"]["version"] == 4

                    filtered = await client.get(
                        "/api/v1/shops?keyword=A101&business_type=service",
                        headers=owner_auth,
                    )
                    assert filtered.status_code == 200
                    filtered_data = filtered.json()["data"]
                    assert len(filtered_data["items"]) == 1
                    assert filtered_data["next_cursor"] is None
                    assert filtered_data["has_more"] is False
                    assert filtered_data["items"][0]["has_remark"] is False
                    assert filtered_data["items"][0]["has_arrears"] is False
                    assert filtered_data["summary"]["total"] == 1
                    assert filtered_data["summary"]["vacant"] == 1
                    assert filtered_data["summary"]["arrears"] == 0

                    overdue_only = await client.get(
                        "/api/v1/shops?overdue_only=true",
                        headers=owner_auth,
                    )
                    assert overdue_only.status_code == 200
                    assert overdue_only.json()["data"]["items"] == []
                    assert overdue_only.json()["data"]["summary"]["arrears"] == 0

                    merchant_cleared = await client.patch(
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": 4,
                            "name": "更新后的社区便利店",
                            "contact_phone": None,
                        },
                    )
                    assert merchant_cleared.status_code == 200
                    assert merchant_cleared.json()["data"]["version"] == 5
                    cleared_detail = await client.get(
                        f"/api/v1/shops/{shop_id}",
                        headers=owner_auth,
                    )
                    assert cleared_detail.status_code == 200
                    assert cleared_detail.json()["data"]["name"] == "更新后的社区便利店"
                    assert cleared_detail.json()["data"]["contact_phone"] is None
                    assert cleared_detail.json()["data"]["contact_name"] == "王店主"
                    assert cleared_detail.json()["data"]["business_hours"] == "09:00-22:00"
                    assert cleared_detail.json()["data"]["address"] == "虚构市幸福区商业街 1 层"

                    named_search = await client.get(
                        "/api/v1/shops",
                        headers=owner_auth,
                        params={"keyword": "更新后的社区便利店"},
                    )
                    assert named_search.status_code == 200
                    assert len(named_search.json()["data"]["items"]) == 1
                    assert named_search.json()["data"]["items"][0]["name"] == "更新后的社区便利店"

                    shop_meter = await client.post(
                        f"/api/v1/shops/{shop_id}/utility-meters",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "utility_type": "electricity",
                            "meter_kind": "fixed",
                            "meter_number": "SHOP-E-001",
                            "installed_on": "2026-01-01",
                            "initial_reading": "10.000",
                        },
                    )
                    assert shop_meter.status_code == 201
                    assert shop_meter.json()["data"]["shop_id"] == shop_id

                    shop_record = await client.post(
                        f"/api/v1/shops/{shop_id}/utility-records",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "utility_type": "electricity",
                            "billing_year": 2026,
                            "billing_month": 8,
                            "current_reading": "20.000",
                            "unit_price": "0.8000",
                            "due_date": "2026-12-31",
                        },
                    )
                    assert shop_record.status_code == 201
                    shop_record_id = shop_record.json()["data"]["record_id"]
                    assert shop_record.json()["data"]["reading_status"] == "issued"
                    assert shop_record.json()["data"]["amount_payable"] == "8.00"
                    shop_proof_content = bytes.fromhex(
                        "89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c489"
                        "0000000d4944415408d763f8cfc0f01f00050001ff89993d1d0000000049454e44"
                        "ae426082"
                    )
                    shop_proof = await client.post(
                        f"/api/v1/utility-records/{shop_record_id}/payment-proofs",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        files={
                            "file": (
                                "shop-utility-receipt.png",
                                shop_proof_content,
                                "image/png",
                            )
                        },
                    )
                    assert shop_proof.status_code == 201
                    shop_payment = await client.post(
                        f"/api/v1/utility-records/{shop_record_id}/actions/record-payment",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": 1,
                            "amount": "8.00",
                            "method": "bank_transfer",
                            "paid_at": "2026-08-13T10:00:00+08:00",
                            "proof_file_id": shop_proof.json()["data"]["proof_file_id"],
                        },
                    )
                    assert shop_payment.status_code == 201
                    assert shop_payment.json()["data"]["record"]["payment_status"] == "paid"
                    shop_proof_download = await client.get(
                        "/api/v1/utility-payment-proofs/"
                        f"{shop_proof.json()['data']['proof_file_id']}/content",
                        headers=owner_auth,
                    )
                    assert shop_proof_download.status_code == 200
                    assert shop_proof_download.headers["content-type"] == "image/png"
                    assert shop_proof_download.content == shop_proof_content
                    shop_payment_id = shop_payment.json()["data"]["payment"]["payment_id"]
                    shop_reversal = await client.post(
                        f"/api/v1/utility-payments/{shop_payment_id}/actions/reverse",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"bill_version": 2, "reason": "商铺转账登记有误"},
                    )
                    assert shop_reversal.status_code == 201
                    assert shop_reversal.json()["data"]["record"]["amount_paid"] == "0.00"
                    shop_correction = await client.post(
                        f"/api/v1/utility-records/{shop_record_id}/actions/correct",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": 3,
                            "current_reading": "21.000",
                            "unit_price": "0.8000",
                            "due_date": "2026-12-31",
                            "reason": "冲正后修正商铺抄表读数",
                        },
                    )
                    assert shop_correction.status_code == 201
                    assert shop_correction.json()["data"]["shop_id"] == shop_id

                    shop_before_delete = await client.get(
                        f"/api/v1/shops/{shop_id}",
                        headers=owner_auth,
                    )
                    blocked_delete = await client.request(
                        "DELETE",
                        f"/api/v1/shops/{shop_id}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={
                            "version": shop_before_delete.json()["data"]["version"],
                            "reason": "验证有业务记录的商铺不能被删除",
                        },
                    )
                    assert blocked_delete.status_code == 409
                    assert blocked_delete.json()["error"]["code"] == "STATE_CONFLICT"
                    assert "请先处理后再删除" in blocked_delete.json()["error"]["message"]

                    draft_shop = await client.post(
                        "/api/v1/shops",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json=_shop_payload(building_id=None, shop_no="D001"),
                    )
                    assert draft_shop.status_code == 201
                    deleted = await client.request(
                        "DELETE",
                        f"/api/v1/shops/{draft_shop.json()['data']['shop_id']}",
                        headers={**owner_auth, "Idempotency-Key": str(uuid4())},
                        json={"version": 1, "reason": "删除误建商铺"},
                    )
                    assert deleted.status_code == 200

                    await connection.execute(
                        text(
                            "UPDATE group_members SET data_scope_type = 'BUILDING_SET', "
                            "data_scope_json = CAST(:scope AS jsonb), version = version + 1 "
                            "WHERE tenant_id = :tenant_id"
                        ),
                        {
                            "scope": '{"building_ids":["' + str(second_building.id) + '"]}',
                            "tenant_id": tenant.id,
                        },
                    )
                    out_of_scope = await client.get(f"/api/v1/shops/{shop_id}", headers=owner_auth)
                    assert out_of_scope.status_code == 404

                app.dependency_overrides.clear()
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
