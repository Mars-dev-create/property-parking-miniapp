"""为指定群组补齐创建者成员记录。

仅用于测试/开发环境的一次性数据修复；默认 dry-run，必须显式传
``--apply`` 才会写入。只处理命令里指定的群组，不做全库回填。
"""

from __future__ import annotations

import argparse
import asyncio
import sys
from pathlib import Path
from uuid import UUID

from sqlalchemy import or_, select

BACKEND_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_ROOT))

from app.core.config import get_settings  # noqa: E402
from app.infrastructure.database import DatabaseRuntime  # noqa: E402
from app.models.identity_organization import (  # noqa: E402
    Group,
    GroupMember,
    Role,
    UserProfile,
)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--group-id",
        dest="group_ids",
        action="append",
        default=[],
        help="要修复的群组 ID，可重复传入",
    )
    parser.add_argument(
        "--group-name",
        dest="group_names",
        action="append",
        default=[],
        help="按群组名称精确匹配，可重复传入",
    )
    parser.add_argument(
        "--list",
        action="store_true",
        help="列出所有缺少创建者成员记录的群组，不写数据",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="实际写入；不传时只打印将要执行的变更",
    )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()
    if args.list and args.apply:
        raise SystemExit("--list cannot be combined with --apply")
    settings = get_settings()
    runtime = DatabaseRuntime(settings)
    added = 0
    try:
        async with runtime.session_factory() as session:
            role = await session.scalar(
                select(Role).where(
                    Role.code == "MANAGER",
                    Role.is_system.is_(True),
                    Role.deleted_at.is_(None),
                )
            )
            if role is None:
                raise SystemExit("system MANAGER role is unavailable")

            filters = []
            if args.group_ids:
                filters.append(Group.id.in_([UUID(item) for item in args.group_ids]))
            if args.group_names:
                filters.append(Group.name.in_(args.group_names))
            if args.list:
                conditions = [Group.deleted_at.is_(None)]
                if filters:
                    conditions.append(or_(*filters))
                target_groups = list(
                    await session.scalars(
                        select(Group).where(*conditions).order_by(Group.created_at)
                    )
                )
            elif filters:
                target_groups = list(
                    await session.scalars(
                        select(Group)
                        .where(Group.deleted_at.is_(None), or_(*filters))
                        .order_by(Group.created_at)
                    )
                )
            else:
                target_groups = []

            seen_group_ids: set[UUID] = set()
            for group in target_groups:
                if group.id in seen_group_ids:
                    continue
                seen_group_ids.add(group.id)
                creator_id = group.created_by_user_id
                if creator_id is None:
                    print(
                        f"{'missing-creator' if args.list else 'skip'} "
                        f"{group.id} {group.name}: creator is empty"
                    )
                    continue
                existing = await session.scalar(
                    select(GroupMember.id).where(
                        GroupMember.group_id == group.id,
                        GroupMember.user_id == creator_id,
                        GroupMember.status != "removed",
                        GroupMember.deleted_at.is_(None),
                    )
                )
                if existing is not None:
                    if not args.list:
                        print(f"skip {group.id} {group.name}: creator membership exists")
                    continue
                user = await session.get(UserProfile, creator_id)
                if user is None or user.deleted_at is not None or user.status != "active":
                    print(
                        f"{'missing-creator-user' if args.list else 'skip'} "
                        f"{group.id} {group.name}: creator user is unavailable"
                    )
                    continue
                print(
                    f"{'add' if args.apply else 'would add'} "
                    f"{group.id} {group.name}: creator {creator_id}"
                )
                if not args.apply:
                    continue
                session.add(
                    GroupMember(
                        tenant_id=group.tenant_id,
                        group_id=group.id,
                        user_id=creator_id,
                        role_id=role.id,
                        data_scope_type="TEAM_SET",
                        data_scope_json={},
                        status="active",
                        joined_at=group.created_at,
                    )
                )
                added += 1
            if args.apply:
                await session.commit()
    finally:
        await runtime.dispose()
    print(f"{'added' if args.apply else 'dry-run'} {added} creator memberships")


if __name__ == "__main__":
    asyncio.run(main())
