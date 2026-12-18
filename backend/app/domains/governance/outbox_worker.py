from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.models.audit_outbox import OutboxEvent
from app.models.notifications import Notification, OutboxWorkerHeartbeat
from app.models.profile import UserSettings


class OutboxEventUnavailableError(RuntimeError):
    pass


class InvalidOutboxPayloadError(ValueError):
    pass


@dataclass(frozen=True)
class OutboxWorkerPolicy:
    batch_size: int = 20
    max_attempts: int = 5
    retry_base_seconds: int = 5
    retry_max_seconds: int = 300
    lock_timeout_seconds: int = 60
    heartbeat_stale_seconds: int = 30

    def __post_init__(self) -> None:
        if not 1 <= self.batch_size <= 100:
            raise ValueError("batch_size must be between 1 and 100")
        if not 1 <= self.max_attempts <= 20:
            raise ValueError("max_attempts must be between 1 and 20")
        if self.retry_base_seconds < 1:
            raise ValueError("retry_base_seconds must be positive")
        if self.retry_max_seconds < self.retry_base_seconds:
            raise ValueError("retry_max_seconds must not be below the base delay")
        if self.lock_timeout_seconds < 10:
            raise ValueError("lock_timeout_seconds must be at least 10")
        if self.heartbeat_stale_seconds < 10:
            raise ValueError("heartbeat_stale_seconds must be at least 10")

    def retry_delay(self, attempt_count: int) -> timedelta:
        exponent = max(0, attempt_count - 1)
        seconds = min(self.retry_base_seconds * (2**exponent), self.retry_max_seconds)
        return timedelta(seconds=seconds)


@dataclass(frozen=True)
class ClaimedOutboxEvent:
    event_id: UUID
    event_type: str
    attempt_count: int


@dataclass(frozen=True)
class OutboxProcessResult:
    event_id: UUID
    status: str
    attempt_count: int
    next_available_at: datetime | None = None


@dataclass(frozen=True)
class OutboxHealthSnapshot:
    pending_count: int
    processing_count: int
    failed_count: int
    published_count: int
    dead_letter_count: int
    dispatchable_count: int
    stale_lock_count: int
    oldest_unpublished_age_seconds: int | None
    recent_worker_count: int
    last_worker_seen_at: datetime | None


def _payload_uuid(value: object, *, field: str) -> UUID:
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as error:
        raise InvalidOutboxPayloadError(f"invalid UUID in {field}") from error


@dataclass(frozen=True)
class NotificationProjection:
    user_id: UUID
    notification_type: str
    title: str
    summary: str
    business_type: str
    business_id: UUID | None


def _notification_content(event: OutboxEvent) -> NotificationProjection | None:
    if event.event_type == "group_member.updated":
        return NotificationProjection(
            user_id=_payload_uuid(event.payload_json.get("user_id"), field="payload.user_id"),
            notification_type="team",
            title="团队权限已更新",
            summary="您的角色、数据范围或成员状态已更新，请重新进入工作空间查看。",
            business_type="group_member",
            business_id=event.aggregate_id,
        )

    actor_user_id = event.headers_json.get("actor_user_id")
    if actor_user_id is None:
        return None
    actor_id = _payload_uuid(actor_user_id, field="headers.actor_user_id")
    content_by_event: dict[str, tuple[str, str, str, str, str | None]] = {
        "property_bill.issued": (
            "payment",
            "物业费账单已发布",
            "物业费账单已成功发布，可继续登记缴费或查看欠费状态。",
            "property_fee_bill",
            "bill_id",
        ),
        "property_bill.payment_recorded": (
            "payment",
            "物业费缴费已登记",
            "本次人工缴费已经记录，账单余额与状态已同步更新。",
            "property_fee_bill",
            "bill_id",
        ),
        "property_bill.payment_reversed": (
            "payment",
            "物业费缴费已冲正",
            "缴费冲正已完成，账单余额与状态已重新计算。",
            "property_fee_bill",
            "bill_id",
        ),
        "shop_bill.issued": (
            "payment",
            "商铺费账单已发布",
            "商铺费账单已成功发布，可继续登记缴费或查看欠费状态。",
            "shop_fee_bill",
            "bill_id",
        ),
        "shop_bill.payment_recorded": (
            "payment",
            "商铺费缴费已登记",
            "本次商铺费缴费已经记录，账单余额与状态已同步更新。",
            "shop_fee_bill",
            "bill_id",
        ),
        "shop_bill.payment_reversed": (
            "payment",
            "商铺费缴费已冲正",
            "商铺费缴费冲正已完成，账单余额与状态已重新计算。",
            "shop_fee_bill",
            "bill_id",
        ),
        "parking_bill.issued": (
            "payment",
            "车位费账单已发布",
            "车位费账单已成功发布，可继续登记缴费或查看欠费状态。",
            "parking_fee_bill",
            "bill_id",
        ),
        "parking_bill.payment_recorded": (
            "payment",
            "车位费缴费已登记",
            "本次车位费缴费已经记录，账单余额与状态已同步更新。",
            "parking_fee_bill",
            "bill_id",
        ),
        "parking_bill.payment_reversed": (
            "payment",
            "车位费缴费已冲正",
            "车位费缴费冲正已完成，账单余额与状态已重新计算。",
            "parking_fee_bill",
            "bill_id",
        ),
        "utility_record.issued": (
            "payment",
            "水电账单已发布",
            "月度水电账单已成功发布，可查看用量、金额与缴费状态。",
            "utility_record",
            "record_id",
        ),
        "utility_record.payment_recorded": (
            "payment",
            "水电缴费已登记",
            "本次水电缴费已经记录，未缴金额与状态已同步更新。",
            "utility_record",
            "record_id",
        ),
        "utility_record.payment_reversed": (
            "payment",
            "水电缴费已冲正",
            "水电缴费冲正已完成，未缴金额与状态已重新计算。",
            "utility_record",
            "record_id",
        ),
        "data_import.completed": (
            "system",
            "批量导入已完成",
            "物业基础数据已经完成原子导入，可进入房产与成员页面核对结果。",
            "data_import",
            "import_id",
        ),
    }
    content = content_by_event.get(event.event_type)
    if content is None:
        return None
    notification_type, title, summary, business_type, business_id_field = content
    if business_type == "utility_record":
        if event.payload_json.get("room_id") is not None:
            business_type = "room_utility_record"
        elif event.payload_json.get("shop_id") is not None:
            business_type = "shop_utility_record"
        elif event.payload_json.get("parking_space_id") is not None:
            business_type = "parking_utility_record"
    business_id = (
        _payload_uuid(
            event.payload_json.get(business_id_field),
            field=f"payload.{business_id_field}",
        )
        if business_id_field is not None
        else event.aggregate_id
    )
    return NotificationProjection(
        user_id=actor_id,
        notification_type=notification_type,
        title=title,
        summary=summary,
        business_type=business_type,
        business_id=business_id,
    )


class LocalOutboxProjector:
    async def project(self, session: AsyncSession, event: OutboxEvent, *, now: datetime) -> None:
        notification = _notification_content(event)
        if notification is None:
            return
        in_app_enabled = await session.scalar(
            select(UserSettings.in_app_notifications_enabled).where(
                UserSettings.user_id == notification.user_id
            )
        )
        await session.execute(
            pg_insert(Notification)
            .values(
                tenant_id=event.tenant_id,
                community_id=event.community_id,
                user_id=notification.user_id,
                notification_type=notification.notification_type,
                title=notification.title,
                content_summary=notification.summary,
                business_type=notification.business_type,
                business_id=notification.business_id,
                delivery_status="suppressed" if in_app_enabled is False else "ready",
                dedup_key=f"{event.dedup_key}:notification",
                source_event_id=event.id,
            )
            .on_conflict_do_nothing(constraint="uq_notifications_source_event_user")
        )


class PostgresOutboxWorker:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        worker_id: str,
        policy: OutboxWorkerPolicy,
        projector: LocalOutboxProjector | None = None,
    ) -> None:
        self.session_factory = session_factory
        self.worker_id = worker_id
        self.policy = policy
        self.projector = projector or LocalOutboxProjector()

    async def claim(self, *, now: datetime | None = None) -> list[ClaimedOutboxEvent]:
        checked_at = now or datetime.now(UTC)
        stale_before = checked_at - timedelta(seconds=self.policy.lock_timeout_seconds)
        async with self.session_factory() as session, session.begin():
            events = list(
                (
                    await session.scalars(
                        select(OutboxEvent)
                        .where(
                            or_(
                                and_(
                                    OutboxEvent.status.in_(("pending", "failed")),
                                    OutboxEvent.available_at <= checked_at,
                                ),
                                and_(
                                    OutboxEvent.status == "processing",
                                    OutboxEvent.locked_at < stale_before,
                                ),
                            )
                        )
                        .order_by(OutboxEvent.available_at, OutboxEvent.created_at, OutboxEvent.id)
                        .limit(self.policy.batch_size)
                        .with_for_update(skip_locked=True)
                    )
                ).all()
            )
            claimed: list[ClaimedOutboxEvent] = []
            for event in events:
                event.status = "processing"
                event.attempt_count += 1
                event.locked_at = checked_at
                event.locked_by = self.worker_id
                event.published_at = None
                event.last_error_code = None
                event.last_error_summary = None
                event.version += 1
                claimed.append(
                    ClaimedOutboxEvent(
                        event_id=event.id,
                        event_type=event.event_type,
                        attempt_count=event.attempt_count,
                    )
                )
            return claimed

    async def process(
        self,
        event_id: UUID,
        *,
        now: datetime | None = None,
    ) -> OutboxProcessResult:
        checked_at = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            event = await session.scalar(
                select(OutboxEvent)
                .where(
                    OutboxEvent.id == event_id,
                    OutboxEvent.status == "processing",
                    OutboxEvent.locked_by == self.worker_id,
                )
                .with_for_update()
            )
            if event is None:
                raise OutboxEventUnavailableError("event is not claimed by this worker")

            try:
                async with session.begin_nested():
                    await self.projector.project(session, event, now=checked_at)
            except Exception as error:
                return self._mark_failure(event=event, now=checked_at, error=error)

            event.status = "published"
            event.published_at = checked_at
            event.locked_at = None
            event.locked_by = None
            event.last_error_code = None
            event.last_error_summary = None
            event.version += 1
            return OutboxProcessResult(
                event_id=event.id,
                status=event.status,
                attempt_count=event.attempt_count,
            )

    async def run_once(self, *, now: datetime | None = None) -> list[OutboxProcessResult]:
        checked_at = now or datetime.now(UTC)
        claimed = await self.claim(now=checked_at)
        return [await self.process(item.event_id, now=checked_at) for item in claimed]

    def _mark_failure(
        self,
        *,
        event: OutboxEvent,
        now: datetime,
        error: Exception,
    ) -> OutboxProcessResult:
        if isinstance(error, InvalidOutboxPayloadError):
            error_code = "INVALID_EVENT_PAYLOAD"
            summary = "事件字段不完整或格式无效，已停止向业务投影写入。"
        else:
            error_code = "OUTBOX_PROCESSING_FAILED"
            summary = "事件处理失败，将按计划重试。"
        is_dead_letter = event.attempt_count >= self.policy.max_attempts
        event.status = "dead_letter" if is_dead_letter else "failed"
        event.locked_at = None
        event.locked_by = None
        event.published_at = None
        event.last_error_code = error_code
        event.last_error_summary = summary
        event.available_at = (
            now if is_dead_letter else now + self.policy.retry_delay(event.attempt_count)
        )
        event.version += 1
        return OutboxProcessResult(
            event_id=event.id,
            status=event.status,
            attempt_count=event.attempt_count,
            next_available_at=None if is_dead_letter else event.available_at,
        )

    async def heartbeat(
        self,
        *,
        status: str,
        started_at: datetime,
        now: datetime | None = None,
        last_success_at: datetime | None = None,
        last_error_code: str | None = None,
    ) -> None:
        checked_at = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            await session.execute(
                pg_insert(OutboxWorkerHeartbeat)
                .values(
                    worker_id=self.worker_id,
                    status=status,
                    started_at=started_at,
                    last_seen_at=checked_at,
                    last_success_at=last_success_at,
                    last_error_code=last_error_code,
                )
                .on_conflict_do_update(
                    index_elements=[OutboxWorkerHeartbeat.worker_id],
                    set_={
                        "status": status,
                        "last_seen_at": checked_at,
                        "last_success_at": last_success_at,
                        "last_error_code": last_error_code,
                    },
                )
            )

    async def health(self, *, now: datetime | None = None) -> OutboxHealthSnapshot:
        checked_at = now or datetime.now(UTC)
        stale_before = checked_at - timedelta(seconds=self.policy.lock_timeout_seconds)
        worker_recent_after = checked_at - timedelta(seconds=self.policy.heartbeat_stale_seconds)
        async with self.session_factory() as session:
            status_rows = (
                await session.execute(
                    select(OutboxEvent.status, func.count()).group_by(OutboxEvent.status)
                )
            ).all()
            counts = {status: int(count) for status, count in status_rows}
            dispatchable_count = int(
                await session.scalar(
                    select(func.count())
                    .select_from(OutboxEvent)
                    .where(
                        OutboxEvent.status.in_(("pending", "failed")),
                        OutboxEvent.available_at <= checked_at,
                    )
                )
                or 0
            )
            stale_lock_count = int(
                await session.scalar(
                    select(func.count())
                    .select_from(OutboxEvent)
                    .where(
                        OutboxEvent.status == "processing",
                        OutboxEvent.locked_at < stale_before,
                    )
                )
                or 0
            )
            oldest_created_at = await session.scalar(
                select(func.min(OutboxEvent.created_at)).where(OutboxEvent.status != "published")
            )
            recent_worker_count = int(
                await session.scalar(
                    select(func.count())
                    .select_from(OutboxWorkerHeartbeat)
                    .where(OutboxWorkerHeartbeat.last_seen_at >= worker_recent_after)
                )
                or 0
            )
            last_worker_seen_at = await session.scalar(
                select(func.max(OutboxWorkerHeartbeat.last_seen_at))
            )
        oldest_age = (
            max(0, int((checked_at - oldest_created_at).total_seconds()))
            if oldest_created_at is not None
            else None
        )
        return OutboxHealthSnapshot(
            pending_count=counts.get("pending", 0),
            processing_count=counts.get("processing", 0),
            failed_count=counts.get("failed", 0),
            published_count=counts.get("published", 0),
            dead_letter_count=counts.get("dead_letter", 0),
            dispatchable_count=dispatchable_count,
            stale_lock_count=stale_lock_count,
            oldest_unpublished_age_seconds=oldest_age,
            recent_worker_count=recent_worker_count,
            last_worker_seen_at=last_worker_seen_at,
        )
