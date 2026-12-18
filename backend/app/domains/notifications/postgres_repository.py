from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID

from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.notifications.schemas import (
    NotificationListData,
    NotificationListItemData,
    NotificationReadAllData,
    NotificationReadData,
    NotificationTargetData,
    NotificationType,
    NotificationUnreadCountData,
)
from app.models.identity_organization import Community, Tenant
from app.models.notifications import Notification


class NotificationNotFoundError(LookupError):
    pass


TARGETS: dict[str, NotificationTargetData] = {
    "property_fee_bill": NotificationTargetData(
        route="/pages/building/index",
        label="查看房产与费用",
    ),
    "shop_fee_bill": NotificationTargetData(
        route="/pages/shop/index",
        label="查看商铺费用",
    ),
    "parking_fee_bill": NotificationTargetData(
        route="/pages/parking/index",
        label="查看车位费用",
    ),
    "room_utility_record": NotificationTargetData(
        route="/pages/building/index",
        label="查看户号水电",
    ),
    "shop_utility_record": NotificationTargetData(
        route="/pages/shop/index",
        label="查看商铺水电",
    ),
    "parking_utility_record": NotificationTargetData(
        route="/pages/parking/index",
        label="查看车位水电",
    ),
    "group_member": NotificationTargetData(
        route="/pages/profile/members/index",
        label="查看成员与权限",
    ),
    "data_import": NotificationTargetData(
        route="/pages/profile/import/index",
        label="查看批量导入",
    ),
}


class PostgresNotificationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    async def list(
        self,
        *,
        user_id: UUID,
        notification_type: NotificationType | None,
        cursor: str | None,
        page_size: int,
    ) -> NotificationListData:
        conditions = self._visible_conditions(
            user_id=user_id,
            notification_type=notification_type,
        )
        filter_signature = notification_type or ""
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("notification cursor is invalid") from error
            if cursor_created_at.tzinfo is None or cursor_filter != filter_signature:
                raise InvalidCursorError("notification cursor does not match current filters")
            conditions.append(
                or_(
                    Notification.created_at < cursor_created_at,
                    and_(
                        Notification.created_at == cursor_created_at,
                        Notification.id < cursor_id,
                    ),
                )
            )
        page = list(
            (
                await self.session.execute(
                    select(Notification, Tenant.name, Community.name)
                    .join(Tenant, Tenant.id == Notification.tenant_id)
                    .outerjoin(
                        Community,
                        (Community.tenant_id == Notification.tenant_id)
                        & (Community.id == Notification.community_id),
                    )
                    .where(*conditions)
                    .order_by(Notification.created_at.desc(), Notification.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        rows = page[:page_size]
        next_cursor = None
        if has_more and rows:
            last_notification = rows[-1][0]
            next_cursor = encode_cursor(
                {
                    "created_at": last_notification.created_at.isoformat(),
                    "id": str(last_notification.id),
                    "filter": filter_signature,
                }
            )
        return NotificationListData(
            items=[
                self._list_item(
                    notification=notification,
                    tenant_name=tenant_name,
                    community_name=community_name,
                )
                for notification, tenant_name, community_name in rows
            ],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def unread_count(
        self,
        *,
        user_id: UUID,
        notification_type: NotificationType | None,
    ) -> NotificationUnreadCountData:
        count = (
            await self.session.scalar(
                select(func.count())
                .select_from(Notification)
                .where(
                    *self._visible_conditions(
                        user_id=user_id,
                        notification_type=notification_type,
                    ),
                    Notification.read_at.is_(None),
                )
            )
            or 0
        )
        return NotificationUnreadCountData(
            count=count,
            notification_type=notification_type,
        )

    async def mark_read(
        self,
        *,
        user_id: UUID,
        notification_id: UUID,
        now: datetime | None = None,
    ) -> NotificationReadData:
        checked_at = now or datetime.now(UTC)
        notification = await self.session.scalar(
            select(Notification)
            .where(
                Notification.id == notification_id,
                Notification.user_id == user_id,
                Notification.delivery_status == "ready",
            )
            .with_for_update()
        )
        if notification is None:
            await self.session.rollback()
            raise NotificationNotFoundError("notification is unavailable")
        if notification.read_at is not None:
            read_at = notification.read_at
            await self.session.rollback()
            return NotificationReadData(
                notification_id=notification_id,
                read_at=read_at,
                idempotent_replay=True,
            )
        notification.read_at = checked_at
        notification.updated_at = checked_at
        await self.session.commit()
        return NotificationReadData(
            notification_id=notification.id,
            read_at=checked_at,
            idempotent_replay=False,
        )

    async def mark_all_read(
        self,
        *,
        user_id: UUID,
        notification_type: NotificationType | None,
        now: datetime | None = None,
    ) -> NotificationReadAllData:
        checked_at = now or datetime.now(UTC)
        conditions = [
            Notification.user_id == user_id,
            Notification.delivery_status == "ready",
            Notification.read_at.is_(None),
        ]
        if notification_type is not None:
            conditions.append(Notification.notification_type == notification_type)
        result = await self.session.execute(
            update(Notification)
            .where(*conditions)
            .values(read_at=checked_at, updated_at=checked_at)
        )
        await self.session.commit()
        return NotificationReadAllData(
            updated_count=max(0, int(result.rowcount or 0)),
            read_at=checked_at,
            notification_type=notification_type,
        )

    @staticmethod
    def _visible_conditions(
        *,
        user_id: UUID,
        notification_type: NotificationType | None,
    ) -> list[object]:
        conditions: list[object] = [
            Notification.user_id == user_id,
            Notification.delivery_status == "ready",
        ]
        if notification_type is not None:
            conditions.append(Notification.notification_type == notification_type)
        return conditions

    @staticmethod
    def _list_item(
        *,
        notification: Notification,
        tenant_name: str,
        community_name: str | None,
    ) -> NotificationListItemData:
        return NotificationListItemData(
            notification_id=notification.id,
            notification_type=notification.notification_type,
            title=notification.title,
            content_summary=notification.content_summary,
            tenant_id=notification.tenant_id,
            tenant_name=tenant_name,
            community_id=notification.community_id,
            community_name=community_name,
            business_type=notification.business_type,
            business_id=notification.business_id,
            target=TARGETS.get(notification.business_type),
            read_at=notification.read_at,
            is_read=notification.read_at is not None,
            created_at=notification.created_at,
        )
