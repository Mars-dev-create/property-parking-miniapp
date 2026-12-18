"""群内昵称与群备注的集成测试。

需要 TEST_DATABASE_URL（真实 PostgreSQL），否则整体跳过。
覆盖三件事：
1. 群昵称优先于全局昵称出现在消息里
2. 群昵称只在当前群生效，换群仍用自己的全局昵称
3. 群备注只对本人可见，别人的 room 接口拿不到
"""

from __future__ import annotations

import os
from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine

from app.domains.chat.postgres_repository import ChatActorScope, PostgresChatRepository
from app.domains.chat.schemas import UpdateMyMembershipRequest
from app.models.chat import ChatMessage
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Role,
    Tenant,
    UserProfile,
)

pytestmark = pytest.mark.anyio


async def _seed(session: AsyncSession) -> dict[str, Any]:
    owner_role = await session.scalar(
        select(Role).where(Role.code == "OWNER", Role.is_system.is_(True))
    )
    assert owner_role is not None

    def user(nickname: str) -> UserProfile:
        return UserProfile(
            id=uuid4(),
            wechat_openid_hash=uuid4().hex + uuid4().hex,
            wechat_openid_ciphertext=b"test-openid",
            nickname=nickname,
            status="active",
        )

    user_a = user("张三")
    user_b = user("李四")
    session.add_all([user_a, user_b])
    await session.flush()

    tenant = Tenant(
        id=uuid4(),
        name="昵称测试物业",
        owner_user_id=user_a.id,
        status="active",
    )
    session.add(tenant)
    await session.flush()

    community = Community(
        id=uuid4(),
        tenant_id=tenant.id,
        name="昵称测试小区",
        status="active",
        timezone="Asia/Shanghai",
    )
    session.add(community)
    await session.flush()

    def group(name: str) -> Group:
        return Group(
            id=uuid4(),
            tenant_id=tenant.id,
            primary_community_id=community.id,
            name=name,
            created_by_user_id=user_a.id,
            status="active",
            default_role_id=owner_role.id,
        )

    group_one = group("一号群")
    group_two = group("二号群")
    session.add_all([group_one, group_two])
    await session.flush()

    memberships = []
    for target_group in (group_one, group_two):
        for target_user in (user_a, user_b):
            memberships.append(
                GroupMember(
                    id=uuid4(),
                    tenant_id=tenant.id,
                    group_id=target_group.id,
                    user_id=target_user.id,
                    role_id=owner_role.id,
                    data_scope_type="COMMUNITY_SET",
                    data_scope_json={},
                    status="active",
                )
            )
    session.add_all(memberships)
    await session.flush()

    now = datetime.now(UTC)
    messages = []
    for target_group in (group_one, group_two):
        messages.append(
            ChatMessage(
                id=uuid4(),
                tenant_id=tenant.id,
                community_id=community.id,
                group_id=target_group.id,
                client_message_id=uuid4(),
                sender_user_id=user_a.id,
                message_type="text",
                text_content=f"{target_group.name}里的消息",
                moderation_status="approved",
                created_at=now,
            )
        )
    session.add_all(messages)
    await session.flush()

    return {
        "tenant": tenant,
        "community": community,
        "group_one": group_one,
        "group_two": group_two,
        "user_a": user_a,
        "user_b": user_b,
        "messages": {m.group_id: m for m in messages},
        "memberships": {(m.user_id, m.group_id): m for m in memberships},
    }


def _actor(data: dict[str, Any], user_key: str) -> ChatActorScope:
    return ChatActorScope(
        user_id=data[user_key].id,
        tenant_id=data["tenant"].id,
        community_id=data["community"].id,
    )


async def test_group_nickname_and_remark() -> None:
    database_url = os.getenv("TEST_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_DATABASE_URL is required for group nickname integration checks")

    engine = create_async_engine(database_url, pool_pre_ping=True)
    try:
        async with engine.connect() as connection:
            outer = await connection.begin()
            session = AsyncSession(
                bind=connection,
                expire_on_commit=False,
                join_transaction_mode="create_savepoint",
            )
            try:
                data = await _seed(session)
                repository = PostgresChatRepository(
                    session,
                    image_url_prefix="/api/v1/chat/images",
                    token_manager=None,  # type: ignore[arg-type]
                )
                actor_a = _actor(data, "user_a")
                actor_b = _actor(data, "user_b")
                group_one = data["group_one"]
                group_two = data["group_two"]

                # 基线：没有群昵称时，消息用全局昵称
                before = await repository.list_messages(
                    actor=actor_b, group_id=group_one.id, cursor=None, page_size=20
                )
                assert before.items[0].sender_name == "张三"

                # 改一号群的昵称与备注
                room = await repository.update_my_membership(
                    actor=actor_a,
                    group_id=group_one.id,
                    payload=UpdateMyMembershipRequest(
                        nickname="群内张三", remark="我的重点群"
                    ),
                )
                assert room.my_nickname == "群内张三"
                assert room.my_remark == "我的重点群"

                # 一号群消息改用群昵称
                after = await repository.list_messages(
                    actor=actor_b, group_id=group_one.id, cursor=None, page_size=20
                )
                assert after.items[0].sender_name == "群内张三"

                # 二号群不受影响，仍是全局昵称
                other = await repository.list_messages(
                    actor=actor_b, group_id=group_two.id, cursor=None, page_size=20
                )
                assert other.items[0].sender_name == "张三"

                # 群备注只有本人可见
                room_a = await repository.room(actor=actor_a, group_id=group_one.id)
                assert room_a.my_remark == "我的重点群"
                room_b = await repository.room(actor=actor_b, group_id=group_one.id)
                assert room_b.my_remark is None
                assert room_b.my_nickname is None

                # 只提交备注不清空昵称
                await repository.update_my_membership(
                    actor=actor_a,
                    group_id=group_one.id,
                    payload=UpdateMyMembershipRequest(remark="改备注"),
                )
                refreshed = await repository.room(actor=actor_a, group_id=group_one.id)
                assert refreshed.my_nickname == "群内张三"
                assert refreshed.my_remark == "改备注"

                # 显式传 null 清空昵称，消息回落全局昵称
                await repository.update_my_membership(
                    actor=actor_a,
                    group_id=group_one.id,
                    payload=UpdateMyMembershipRequest.model_validate({"nickname": None}),
                )
                cleared = await repository.list_messages(
                    actor=actor_b, group_id=group_one.id, cursor=None, page_size=20
                )
                assert cleared.items[0].sender_name == "张三"
            finally:
                await session.close()
                await outer.rollback()
    finally:
        await engine.dispose()
