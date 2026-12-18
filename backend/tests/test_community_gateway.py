from unittest.mock import AsyncMock
from uuid import uuid4

import pytest

from app.domains.organization.postgres_community_gateway import (
    CommunityActorScope,
    PostgresCommunityGateway,
)
from app.models.identity_organization import Community, GroupMember


def _membership(*, scope_type: str, scope_json: dict[str, object]) -> GroupMember:
    return GroupMember(
        id=uuid4(),
        tenant_id=uuid4(),
        group_id=uuid4(),
        user_id=uuid4(),
        role_id=uuid4(),
        data_scope_type=scope_type,
        data_scope_json=scope_json,
        status="active",
        version=1,
    )


@pytest.mark.anyio
async def test_creator_access_converts_full_scoped_member_without_creating_group() -> None:
    current_community_id = uuid4()
    new_community_id = uuid4()
    membership = _membership(scope_type="TEAM_SET", scope_json={})
    community = Community(
        id=new_community_id,
        tenant_id=membership.tenant_id,
        name="北岸新苑",
        status="active",
    )
    actor = CommunityActorScope(
        user_id=membership.user_id,
        member_id=membership.id,
        tenant_id=membership.tenant_id,
        community_id=current_community_id,
    )
    session = AsyncMock()
    session.scalar.return_value = membership

    await PostgresCommunityGateway(session, AsyncMock())._ensure_creator_access(
        actor=actor,
        community=community,
    )

    assert membership.data_scope_type == "COMMUNITY_SET"
    assert membership.data_scope_json == {
        "community_ids": sorted([str(current_community_id), str(new_community_id)])
    }
    assert membership.version == 2
    session.add.assert_not_called()
    session.add_all.assert_not_called()
    session.flush.assert_awaited_once()


@pytest.mark.anyio
async def test_creator_access_preserves_existing_community_set() -> None:
    existing_community_id = uuid4()
    current_community_id = uuid4()
    new_community_id = uuid4()
    membership = _membership(
        scope_type="COMMUNITY_SET",
        scope_json={"community_ids": [str(existing_community_id)]},
    )
    community = Community(
        id=new_community_id,
        tenant_id=membership.tenant_id,
        name="滨江庭院",
        status="active",
    )
    actor = CommunityActorScope(
        user_id=membership.user_id,
        member_id=membership.id,
        tenant_id=membership.tenant_id,
        community_id=current_community_id,
    )
    session = AsyncMock()
    session.scalar.return_value = membership

    await PostgresCommunityGateway(session, AsyncMock())._ensure_creator_access(
        actor=actor,
        community=community,
    )

    assert membership.data_scope_json == {
        "community_ids": sorted(
            [
                str(existing_community_id),
                str(current_community_id),
                str(new_community_id),
            ]
        )
    }


@pytest.mark.anyio
async def test_creator_access_leaves_tenant_wide_member_unchanged() -> None:
    membership = _membership(scope_type="TENANT_ALL", scope_json={})
    community = Community(
        id=uuid4(),
        tenant_id=membership.tenant_id,
        name="长青家园",
        status="active",
    )
    actor = CommunityActorScope(
        user_id=membership.user_id,
        member_id=membership.id,
        tenant_id=membership.tenant_id,
        community_id=uuid4(),
    )
    session = AsyncMock()
    session.scalar.return_value = membership

    await PostgresCommunityGateway(session, AsyncMock())._ensure_creator_access(
        actor=actor,
        community=community,
    )

    assert membership.data_scope_type == "TENANT_ALL"
    assert membership.version == 1
    session.flush.assert_not_awaited()
