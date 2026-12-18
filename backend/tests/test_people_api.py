import os
from pathlib import Path
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.api.v1.auth import get_identity_protector, get_session_token_manager
from app.api.v1.people import get_subject_data_protector
from app.domains.identity.schemas import WechatIdentity
from app.domains.identity.security import IdentityProtector, SessionTokenManager
from app.domains.people.security import SubjectDataProtector
from app.infrastructure.database import get_session
from app.infrastructure.wechat import get_wechat_auth_provider
from app.main import create_app
from tests.api_evidence import ApiEvidenceRecorder
from tests.building_api_helpers import building_plan, preview_and_create_building

OWNER_ROLE_ID = UUID("e25d4021-8299-54ca-840a-1d65f1394be6")
SECURITY_CLEANER_ROLE_ID = UUID("ef439689-460c-5374-afe9-9e1fecba8ba2")
EVIDENCE_PATH = (
    Path(__file__).resolve().parents[2] / "harness/evidence/runs/PHASE-1M-A/api/API验收记录.md"
)


class PeopleWechatProvider:
    async def exchange_code(self, code: str) -> WechatIdentity:
        return WechatIdentity(
            openid=f"subjects-openid-{code}",
            unionid=None,
            session_key=SecretStr("subjects-provider-session-key"),
        )


def login_payload(code: str) -> dict[str, object]:
    return {
        "code": code,
        "privacy_consent": {
            "privacy_policy_version": "2026-08-04-v1",
            "service_terms_version": "2026-08-04-v1",
            "agreed": True,
            "consented_at": "2026-08-11T12:00:00+08:00",
        },
    }


async def create_workspace(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    auth: dict[str, str],
    title: str,
    tenant_name: str,
    community_name: str,
) -> dict[str, object]:
    response = await recorder.request(
        client,
        title=title,
        method="POST",
        path="/api/v1/tenants",
        headers={**auth, "Idempotency-Key": str(uuid4())},
        json_body={"tenant_name": tenant_name, "community_name": community_name},
    )
    assert response.status_code == 201
    return response.json()["data"]


async def create_room(
    recorder: ApiEvidenceRecorder,
    client: AsyncClient,
    *,
    auth: dict[str, str],
) -> tuple[str, str]:
    created = await preview_and_create_building(
        recorder,
        client,
        auth=auth,
        title="创建主体关系验收楼栋",
        plan=building_plan("主体关系验收楼"),
    )
    assert created.status_code == 201
    building_id = created.json()["data"]["building_id"]
    detail = await recorder.request(
        client,
        title="读取楼栋取得真实单元",
        method="GET",
        path=f"/api/v1/buildings/{building_id}",
        headers=auth,
    )
    assert detail.status_code == 200
    unit_id = detail.json()["data"]["units"][0]["unit_id"]
    rooms = await recorder.request(
        client,
        title="读取单元取得真实户号",
        method="GET",
        path=f"/api/v1/units/{unit_id}/rooms",
        headers=auth,
    )
    assert rooms.status_code == 200
    room_id = rooms.json()["data"]["items"][0]["room_id"]
    return building_id, room_id


@pytest.mark.anyio
async def test_subjects_phone_masking_primary_replacement_history_and_scope() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for people API checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    identity_protector = IdentityProtector(
        hash_key=SecretStr("subjects-identity-hash-key-at-least-32-bytes"),
        encryption_key=SecretStr("subjects-identity-encryption-key-at-least-32-bytes"),
    )
    token_manager = SessionTokenManager(
        hash_key=SecretStr("subjects-session-token-key-at-least-32-bytes")
    )
    subject_protector = SubjectDataProtector(
        secret_key=SecretStr("subjects-data-protection-key-at-least-32-bytes")
    )
    recorder = ApiEvidenceRecorder(
        heading="Phase 1M-A Subject、手机号保护与户号主体关系 API 自动化验收记录",
        test_file="tests/test_subjects_api.py",
    )
    shared_phone = "13800001234"
    second_phone = "13900005678"
    sensitive_note = "虚构且必须脱敏的家庭备注"

    try:
        async with engine.connect() as connection:
            outer_transaction = await connection.begin()
            try:
                app = create_app()

                async def session_override():
                    async with AsyncSession(
                        bind=connection,
                        expire_on_commit=False,
                        join_transaction_mode="create_savepoint",
                    ) as session:
                        yield session

                app.dependency_overrides[get_session] = session_override
                app.dependency_overrides[get_wechat_auth_provider] = PeopleWechatProvider
                app.dependency_overrides[get_identity_protector] = lambda: identity_protector
                app.dependency_overrides[get_session_token_manager] = lambda: token_manager
                app.dependency_overrides[get_subject_data_protector] = lambda: subject_protector

                async with AsyncClient(
                    transport=ASGITransport(app=app),
                    base_url="http://testserver",
                ) as client:
                    login = await recorder.request(
                        client,
                        title="负责人登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner-one"),
                    )
                    assert login.status_code == 200
                    first_token = login.json()["data"]["access_token"]
                    first_auth = {"Authorization": f"Bearer {first_token}"}
                    workspace = await create_workspace(
                        recorder,
                        client,
                        auth=first_auth,
                        title="创建主体关系验收物业作用域",
                        tenant_name="虚构主体关系物业",
                        community_name="虚构主体关系小区",
                    )
                    membership_id = UUID(str(workspace["membership_id"]))
                    building_id, room_id = await create_room(recorder, client, auth=first_auth)

                    first_key = str(uuid4())
                    first_primary = await recorder.request(
                        client,
                        title="原子创建 Subject 并绑定首位主业主",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers={**first_auth, "Idempotency-Key": first_key},
                        json_body={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "虚构业主甲",
                                "contacts": [
                                    {
                                        "value": shared_phone,
                                        "label": "mobile",
                                        "is_primary": True,
                                    }
                                ],
                                "note": sensitive_note,
                            },
                            "relation_type": "primary_owner",
                            "source": "manual",
                        },
                    )
                    assert first_primary.status_code == 201
                    first_data = first_primary.json()["data"]
                    first_binding_id = first_data["binding_id"]
                    first_subject_id = first_data["subject"]["subject_id"]
                    assert first_data["subject"]["contacts"][0]["full_value"] is None
                    assert first_data["subject"]["contacts"][0]["display_value"] == "+8613****1234"

                    replay = await recorder.request(
                        client,
                        title="创建绑定相同幂等键重放不重复写入",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers={**first_auth, "Idempotency-Key": first_key},
                        json_body={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "虚构业主甲",
                                "contacts": [
                                    {
                                        "value": shared_phone,
                                        "label": "mobile",
                                        "is_primary": True,
                                    }
                                ],
                                "note": sensitive_note,
                            },
                            "relation_type": "primary_owner",
                            "source": "manual",
                        },
                    )
                    assert replay.status_code == 201
                    assert replay.json()["data"]["idempotency_replayed"] is True

                    protected_delete = await recorder.request(
                        client,
                        title="已有主体历史的楼栋草稿禁止物理删除",
                        method="DELETE",
                        path=f"/api/v1/buildings/{building_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "reason": "验证主体依赖删除保护"},
                    )
                    assert protected_delete.status_code == 409
                    assert protected_delete.json()["error"]["code"] == "STATE_CONFLICT"

                    shared_contact = await recorder.request(
                        client,
                        title="不同 Subject 允许共用规范化手机号",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "虚构联系人乙",
                                "contacts": [
                                    {
                                        "value": "+86 138-0000-1234",
                                        "label": "mobile",
                                        "is_primary": True,
                                    }
                                ],
                            },
                            "relation_type": "contact",
                        },
                    )
                    assert shared_contact.status_code == 201

                    second_primary = await recorder.request(
                        client,
                        title="绑定新主业主并原子降级旧主业主",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "subject": {
                                "subject_type": "individual",
                                "individual_name": "虚构业主丙",
                                "contacts": [
                                    {
                                        "value": second_phone,
                                        "label": "mobile",
                                        "is_primary": True,
                                    }
                                ],
                            },
                            "relation_type": "primary_owner",
                        },
                    )
                    assert second_primary.status_code == 201
                    assert second_primary.json()["data"]["relation_type"] == "primary_owner"

                    people = await recorder.request(
                        client,
                        title="查询户号主体关系默认只返回脱敏电话",
                        method="GET",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers=first_auth,
                    )
                    assert people.status_code == 200
                    items = people.json()["data"]["items"]
                    assert len(items) == 3
                    assert sum(item["relation_type"] == "primary_owner" for item in items) == 1
                    old_primary = next(
                        item for item in items if item["binding_id"] == first_binding_id
                    )
                    assert old_primary["relation_type"] == "co_owner"
                    assert old_primary["version"] == 2
                    assert all(
                        phone["full_value"] is None
                        for item in items
                        for phone in item["subject"]["contacts"]
                    )

                    full_people = await recorder.request(
                        client,
                        title="有写权限时户号主体列表返回明文电话",
                        method="GET",
                        path=f"/api/v1/rooms/{room_id}/subjects?include_sensitive=true",
                        headers=first_auth,
                    )
                    assert full_people.status_code == 200
                    assert any(
                        phone["full_value"] == "+8613800001234"
                        for item in full_people.json()["data"]["items"]
                        for phone in item["subject"]["contacts"]
                    )

                    name_search = await recorder.request(
                        client,
                        title="按姓名搜索当前小区主体并返回脱敏结果",
                        method="POST",
                        path="/api/v1/subjects/actions/search",
                        headers=first_auth,
                        json_body={"name": "虚构业主", "page_size": 10},
                    )
                    assert name_search.status_code == 200
                    name_search_data = name_search.json()["data"]
                    assert len(name_search_data["items"]) == 2
                    assert name_search_data["next_cursor"] is None
                    assert name_search_data["has_more"] is False
                    assert all(
                        phone["full_value"] is None
                        for item in name_search_data["items"]
                        for phone in item["subject"]["contacts"]
                    )
                    assert all(item["asset_labels"] for item in name_search_data["items"])

                    phone_search = await recorder.request(
                        client,
                        title="有写权限时按受保护手机号精确搜索主体",
                        method="POST",
                        path="/api/v1/subjects/actions/search",
                        headers=first_auth,
                        json_body={"phone": shared_phone},
                    )
                    assert phone_search.status_code == 200
                    assert len(phone_search.json()["data"]["items"]) == 2
                    assert all(
                        phone["full_value"] is None
                        for item in phone_search.json()["data"]["items"]
                        for phone in item["subject"]["contacts"]
                    )

                    organization_code = "91110108MA01TEWT2X"
                    organization = await recorder.request(
                        client,
                        title="创建企业经营主体且不自动成为产权人",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "subject": {
                                "subject_type": "organization",
                                "organization_name": "虚构蓝海商业运营有限公司",
                                "credit_code": organization_code,
                                "contacts": [
                                    {
                                        "value": "13700004567",
                                        "label": "work",
                                        "is_primary": True,
                                    }
                                ],
                            },
                            "relation_type": "operator",
                        },
                    )
                    assert organization.status_code == 201
                    organization_data = organization.json()["data"]
                    organization_subject_id = organization_data["subject"]["subject_id"]
                    assert organization_data["relation_type"] == "operator"
                    assert organization_data["subject"]["subject_type"] == "organization"
                    assert organization_data["subject"]["full_credit_code"] is None
                    assert organization_data["subject"]["display_credit_code"].startswith("9111")

                    credit_search = await recorder.request(
                        client,
                        title="按受保护统一信用代码精确搜索企业主体",
                        method="POST",
                        path="/api/v1/subjects/actions/search",
                        headers=first_auth,
                        json_body={"credit_code": organization_code},
                    )
                    assert credit_search.status_code == 200
                    assert len(credit_search.json()["data"]["items"]) == 1
                    assert (
                        credit_search.json()["data"]["items"][0]["subject"]["subject_id"]
                        == organization_subject_id
                    )

                    full_organization = await recorder.request(
                        client,
                        title="有写权限时显式读取企业完整敏感标识",
                        method="GET",
                        path=(f"/api/v1/subjects/{organization_subject_id}?include_sensitive=true"),
                        headers=first_auth,
                    )
                    assert full_organization.status_code == 200
                    assert full_organization.json()["data"]["full_credit_code"] == organization_code
                    assert (
                        full_organization.json()["data"]["assets"][0]["relation_type"] == "operator"
                    )

                    full_subject = await recorder.request(
                        client,
                        title="有写权限时显式读取完整电话和备注",
                        method="GET",
                        path=f"/api/v1/subjects/{first_subject_id}?include_sensitive=true",
                        headers=first_auth,
                    )
                    assert full_subject.status_code == 200
                    assert (
                        full_subject.json()["data"]["contacts"][0]["full_value"] == "+8613800001234"
                    )
                    assert full_subject.json()["data"]["note"] == sensitive_note

                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": SECURITY_CLEANER_ROLE_ID, "member_id": membership_id},
                    )
                    denied_sensitive = await recorder.request(
                        client,
                        title="只读成员不能读取完整电话和备注",
                        method="GET",
                        path=f"/api/v1/subjects/{first_subject_id}?include_sensitive=true",
                        headers=first_auth,
                    )
                    assert denied_sensitive.status_code == 403
                    denied_phone_search = await recorder.request(
                        client,
                        title="只读成员不能使用完整手机号精确检索",
                        method="POST",
                        path="/api/v1/subjects/actions/search",
                        headers=first_auth,
                        json_body={"phone": shared_phone},
                    )
                    assert denied_phone_search.status_code == 403
                    denied_credit_search = await recorder.request(
                        client,
                        title="只读成员不能使用统一信用代码精确检索",
                        method="POST",
                        path="/api/v1/subjects/actions/search",
                        headers=first_auth,
                        json_body={"credit_code": organization_code},
                    )
                    assert denied_credit_search.status_code == 403
                    masked_organization = await recorder.request(
                        client,
                        title="只读成员只能读取脱敏企业标识",
                        method="GET",
                        path=f"/api/v1/subjects/{organization_subject_id}",
                        headers=first_auth,
                    )
                    assert masked_organization.status_code == 200
                    assert masked_organization.json()["data"]["full_credit_code"] is None
                    assert organization_code not in masked_organization.text
                    readonly_name_search = await recorder.request(
                        client,
                        title="只读成员仍可按姓名检索脱敏主体",
                        method="POST",
                        path="/api/v1/subjects/actions/search",
                        headers=first_auth,
                        json_body={"name": "虚构业主"},
                    )
                    assert readonly_name_search.status_code == 200
                    masked_subject = await recorder.request(
                        client,
                        title="只读成员仍可读取脱敏主体资料",
                        method="GET",
                        path=f"/api/v1/subjects/{first_subject_id}",
                        headers=first_auth,
                    )
                    assert masked_subject.status_code == 200
                    assert masked_subject.json()["data"]["contacts"][0]["full_value"] is None
                    denied_update = await recorder.request(
                        client,
                        title="只读成员不能编辑 Subject",
                        method="PATCH",
                        path=f"/api/v1/subjects/{first_subject_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "individual_name": "无权修改"},
                    )
                    assert denied_update.status_code == 403
                    await connection.execute(
                        text("UPDATE group_members SET role_id = :role_id WHERE id = :member_id"),
                        {"role_id": OWNER_ROLE_ID, "member_id": membership_id},
                    )

                    updated_subject = await recorder.request(
                        client,
                        title="编辑 Subject 并替换受保护电话列表",
                        method="PATCH",
                        path=f"/api/v1/subjects/{first_subject_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "version": 1,
                            "individual_name": "虚构业主甲（更新）",
                            "contacts": [
                                {
                                    "value": shared_phone,
                                    "label": "home",
                                    "is_primary": True,
                                }
                            ],
                            "note": "虚构更新备注",
                        },
                    )
                    assert updated_subject.status_code == 200
                    assert updated_subject.json()["data"]["version"] == 2
                    assert updated_subject.json()["data"]["contacts"][0]["full_value"] is None

                    stale_subject = await recorder.request(
                        client,
                        title="旧 Subject 版本返回稳定版本冲突",
                        method="PATCH",
                        path=f"/api/v1/subjects/{first_subject_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 1, "individual_name": "过期修改"},
                    )
                    assert stale_subject.status_code == 409
                    assert stale_subject.json()["error"]["code"] == "VERSION_CONFLICT"

                    duplicate_binding = await recorder.request(
                        client,
                        title="同一户号不能重复绑定同一 Subject",
                        method="POST",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={
                            "subject_id": first_subject_id,
                            "relation_type": "co_owner",
                        },
                    )
                    assert duplicate_binding.status_code == 409
                    assert duplicate_binding.json()["error"]["code"] == "DUPLICATE_RESOURCE"

                    unbound = await recorder.request(
                        client,
                        title="填写原因后停用旧主业主关系并保留历史",
                        method="DELETE",
                        path=f"/api/v1/rooms/{room_id}/subjects/{first_binding_id}",
                        headers={**first_auth, "Idempotency-Key": str(uuid4())},
                        json_body={"version": 2, "reason": "产权关系已核验变更"},
                    )
                    assert unbound.status_code == 200
                    assert unbound.json()["data"]["status"] == "inactive"

                    second_login = await recorder.request(
                        client,
                        title="另一物业负责人登录",
                        method="POST",
                        path="/api/v1/auth/wechat/login",
                        json_body=login_payload("owner-two"),
                    )
                    assert second_login.status_code == 200
                    second_token = second_login.json()["data"]["access_token"]
                    second_auth = {"Authorization": f"Bearer {second_token}"}
                    await create_workspace(
                        recorder,
                        client,
                        auth=second_auth,
                        title="创建第二个独立主体作用域",
                        tenant_name="虚构第二主体物业",
                        community_name="虚构第二主体小区",
                    )
                    cross_subject = await recorder.request(
                        client,
                        title="跨租户主体读取按不存在处理",
                        method="GET",
                        path=f"/api/v1/subjects/{first_subject_id}",
                        headers=second_auth,
                    )
                    assert cross_subject.status_code == 404
                    cross_room = await recorder.request(
                        client,
                        title="跨租户户号主体列表按不存在处理",
                        method="GET",
                        path=f"/api/v1/rooms/{room_id}/subjects",
                        headers=second_auth,
                    )
                    assert cross_room.status_code == 404

                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM subject_contacts "
                                "WHERE value_hash = :value_hash"
                            ),
                            {
                                "value_hash": subject_protector.protect_phone(
                                    SecretStr(shared_phone)
                                ).phone_hash
                            },
                        )
                        == 3
                    )
                    stored_ciphertext = await connection.scalar(
                        text(
                            "SELECT value_ciphertext FROM subject_contacts "
                            "WHERE subject_id = :subject_id AND status = 'active'"
                        ),
                        {"subject_id": UUID(first_subject_id)},
                    )
                    assert shared_phone.encode() not in bytes(stored_ciphertext)
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM room_subject_bindings "
                                "WHERE room_id = :room_id AND relation_type = 'primary_owner' "
                                "AND status = 'active'"
                            ),
                            {"room_id": UUID(room_id)},
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM room_subject_bindings "
                                "WHERE id = :binding_id AND status = 'inactive' "
                                "AND ended_at IS NOT NULL"
                            ),
                            {"binding_id": UUID(first_binding_id)},
                        )
                        == 1
                    )
                    assert (
                        await connection.scalar(
                            text(
                                "SELECT count(*) FROM audit_logs "
                                "WHERE action IN ('room_subject.bind', 'subject.update', "
                                "'room_subject.unbind')"
                            )
                        )
                        == 6
                    )

                rendered = recorder.write_markdown(EVIDENCE_PATH)
                assert "请求方法：`POST`" in rendered
                assert "请求方法：`PATCH`" in rendered
                assert "请求方法：`DELETE`" in rendered
                assert "VERSION_CONFLICT" in rendered
                assert "DUPLICATE_RESOURCE" in rendered
                for secret in (
                    first_token,
                    second_token,
                    shared_phone,
                    second_phone,
                    sensitive_note,
                    organization_code,
                ):
                    assert secret not in rendered
            finally:
                await outer_transaction.rollback()
    finally:
        await engine.dispose()
