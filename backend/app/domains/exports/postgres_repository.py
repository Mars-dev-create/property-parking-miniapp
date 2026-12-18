from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
from app.domains.exports.catalog import (
    EXPORT_DEFINITION_BY_TYPE,
    EXPORT_DEFINITIONS,
    catalog_item,
)
from app.domains.exports.concurrency import acquire_export_lock
from app.domains.exports.schemas import (
    CreateExportRequest,
    ExportActionRequest,
    ExportCatalogData,
    ExportDownloadGrantData,
    ExportJobData,
    ExportJobListData,
    ExportMutationData,
    MaskingPolicy,
)
from app.domains.exports.security import ExportDownloadTokenManager
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.organization.resource_scope import ResourceScope
from app.models.buildings import Building
from app.models.exports import ExportDownloadGrant, ExportJob
from app.models.parking import ParkingLedger


class ExportJobNotFoundError(LookupError):
    pass


class ExportStateConflictError(RuntimeError):
    pass


class ExportTypeUnavailableError(RuntimeError):
    pass


class ExportDownloadUnavailableError(RuntimeError):
    pass


class ExportQueueLimitExceededError(RuntimeError):
    pass


TERMINAL_EXPORT_FAILURE_CODES = frozenset(
    {
        "EXPORT_ROW_LIMIT_EXCEEDED",
        "EXPORT_FILE_SIZE_LIMIT_EXCEEDED",
    }
)


@dataclass(frozen=True)
class ExportActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope
    masking_policy: MaskingPolicy
    shop_available: bool
    parking_available: bool


def resource_scope_snapshot(scope: ResourceScope) -> dict[str, object]:
    return {
        "all_resources": scope.all_resources,
        "building_ids": sorted(str(item) for item in scope.building_ids),
        "shop_building_ids": sorted(str(item) for item in scope.shop_building_ids),
        "room_ids": sorted(str(item) for item in scope.room_ids),
        "room_building_ids": sorted(str(item) for item in scope.room_building_ids),
    }


def resource_scope_from_snapshot(value: dict[str, object]) -> ResourceScope:
    def ids(key: str) -> frozenset[UUID]:
        raw = value.get(key)
        if not isinstance(raw, list):
            return frozenset()
        return frozenset(UUID(str(item)) for item in raw)

    return ResourceScope(
        all_resources=value.get("all_resources") is True,
        building_ids=ids("building_ids"),
        shop_building_ids=ids("shop_building_ids"),
        room_ids=ids("room_ids"),
        room_building_ids=ids("room_building_ids"),
    )


def scope_contains(current: ResourceScope, original: ResourceScope) -> bool:
    if current.all_resources:
        return True
    if original.all_resources:
        return False
    return (
        original.building_ids <= current.building_ids
        and original.shop_building_ids <= current.shop_building_ids
        and original.room_ids <= current.room_ids
        and original.room_building_ids <= current.visible_building_ids
    )


def export_fingerprint(action: str, payload: dict[str, object]) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(f"{action}:{canonical}".encode()).hexdigest()


class PostgresExportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self.session = session

    def catalog(self, *, actor: ExportActorScope) -> ExportCatalogData:
        types = []
        for definition in EXPORT_DEFINITIONS:
            available = True
            unavailable_reason = None
            if definition.module == "shop" and not actor.shop_available:
                available = False
                unavailable_reason = "当前套餐未开放商铺模块"
            if definition.module == "parking" and not actor.parking_available:
                available = False
                unavailable_reason = "当前套餐未开放车位模块"
            if definition.module == "parking" and not actor.resource_scope.all_resources:
                available = False
                unavailable_reason = "当前数据范围无法安全映射车位导出"
            types.append(
                catalog_item(
                    definition,
                    available=available,
                    unavailable_reason=unavailable_reason,
                )
            )
        return ExportCatalogData(
            types=types,
            masking_policy=actor.masking_policy,
            masking_description=(
                "负责人导出可包含授权范围内完整敏感字段，下载仍会再次鉴权。"
                if actor.masking_policy == "full"
                else "当前角色导出的手机号、车牌和信用代码将由服务端脱敏。"
            ),
        )

    async def create(
        self,
        *,
        actor: ExportActorScope,
        payload: CreateExportRequest,
        idempotency_key: UUID,
        request_id: str,
        retention_hours: int,
        tenant_queue_limit: int,
        now: datetime | None = None,
    ) -> ExportMutationData:
        current_time = now or datetime.now(UTC)
        definition = EXPORT_DEFINITION_BY_TYPE[payload.export_type]
        selected_definitions = (
            [EXPORT_DEFINITION_BY_TYPE[item] for item in payload.export_types]
            if payload.export_type == "statistics_workbook"
            else [definition]
        )
        for selected_definition in selected_definitions:
            self._assert_type_available(actor=actor, module=selected_definition.module)
        await self._validate_building(actor=actor, building_id=payload.building_id)
        await self._validate_parking_ledger(
            actor=actor,
            parking_ledger_id=payload.parking_ledger_id,
        )
        job_id = uuid4()
        filters: dict[str, str | int | list[str]] = {}
        if payload.export_types:
            filters["export_types"] = list(payload.export_types)
        if payload.year is not None:
            filters["year"] = payload.year
        if payload.month is not None:
            filters["month"] = payload.month
        if payload.building_id is not None:
            filters["building_id"] = str(payload.building_id)
        if payload.parking_ledger_id is not None:
            filters["parking_ledger_id"] = str(payload.parking_ledger_id)
        field_codes = (
            [
                f"{selected_definition.export_type}:{code}"
                for selected_definition in selected_definitions
                for code, _, _ in selected_definition.fields
            ]
            if payload.export_type == "statistics_workbook"
            else [code for code, _, _ in definition.fields]
        )

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await acquire_export_lock(session, kind="tenant", identifier=actor.tenant_id)
            queued_count = int(
                await session.scalar(
                    select(func.count(ExportJob.id)).where(
                        ExportJob.tenant_id == actor.tenant_id,
                        or_(
                            ExportJob.status == "queued",
                            and_(
                                ExportJob.status == "failed",
                                ExportJob.completed_at.is_(None),
                            ),
                        ),
                        ExportJob.cancel_requested.is_(False),
                        ExportJob.expires_at > current_time,
                    )
                )
                or 0
            )
            if queued_count >= tenant_queue_limit:
                raise ExportQueueLimitExceededError
            job = ExportJob(
                id=job_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                requested_by_user_id=actor.user_id,
                requested_by_member_id=actor.member_id,
                export_type=payload.export_type,
                output_format=payload.output_format,
                filters_json=filters,
                scope_snapshot_json=resource_scope_snapshot(actor.resource_scope),
                field_codes_json=field_codes,
                masking_policy=actor.masking_policy,
                status="queued",
                progress_percent=0,
                attempt_count=0,
                available_at=current_time,
                cancel_requested=False,
                expires_at=current_time + timedelta(hours=retention_hours),
            )
            session.add(job)
            await session.flush()
            response = self._job_data(job)
            return GovernedActionOutcome(
                response_status=202,
                response_data=response.model_dump(mode="json"),
                resource_type="export_job",
                resource_id=job.id,
                before={},
                after={
                    "export_type": job.export_type,
                    "output_format": job.output_format,
                    "status": job.status,
                    "masking_policy": job.masking_policy,
                    "filter_keys": sorted(job.filters_json),
                },
                event_type="export_job.queued",
                event_payload={
                    "export_id": str(job.id),
                    "export_type": job.export_type,
                    "output_format": job.output_format,
                    "status": job.status,
                },
                reason="创建异步脱敏导出任务",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="export.create",
                idempotency_key=idempotency_key,
                request_fingerprint=export_fingerprint(
                    "export.create", payload.model_dump(mode="json")
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ExportMutationData.model_validate(
            {
                "job": result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def list(
        self,
        *,
        actor: ExportActorScope,
        cursor: str | None,
        page_size: int,
        now: datetime | None = None,
    ) -> ExportJobListData:
        current_time = now or datetime.now(UTC)
        await self._expire_owned_jobs(actor=actor, now=current_time)
        conditions = [
            ExportJob.tenant_id == actor.tenant_id,
            ExportJob.community_id == actor.community_id,
            ExportJob.requested_by_user_id == actor.user_id,
        ]
        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("export cursor is invalid") from error
            if cursor_created_at.tzinfo is None:
                raise InvalidCursorError("export cursor is invalid")
            conditions.append(
                or_(
                    ExportJob.created_at < cursor_created_at,
                    and_(ExportJob.created_at == cursor_created_at, ExportJob.id < cursor_id),
                )
            )
        page = list(
            (
                await self.session.scalars(
                    select(ExportJob)
                    .where(*conditions)
                    .order_by(ExportJob.created_at.desc(), ExportJob.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        jobs = page[:page_size]
        next_cursor = None
        if has_more and jobs:
            last_job = jobs[-1]
            next_cursor = encode_cursor(
                {
                    "created_at": last_job.created_at.isoformat(),
                    "id": str(last_job.id),
                }
            )
        return ExportJobListData(
            items=[self._job_data(job, now=current_time) for job in jobs],
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def get(
        self,
        *,
        actor: ExportActorScope,
        export_id: UUID,
        now: datetime | None = None,
    ) -> ExportJobData:
        job = await self._owned_job(actor=actor, export_id=export_id)
        current_time = now or datetime.now(UTC)
        if job.expires_at <= current_time and job.status not in {"cancelled", "expired"}:
            job.status = "expired"
            job.progress_percent = 100
            job.locked_at = None
            job.locked_by = None
            job.version += 1
            job.updated_at = current_time
            await self.session.commit()
        return self._job_data(job, now=current_time)

    async def cancel(
        self,
        *,
        actor: ExportActorScope,
        export_id: UUID,
        payload: ExportActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ExportMutationData:
        return await self._action(
            actor=actor,
            export_id=export_id,
            action="cancel",
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
        )

    async def retry(
        self,
        *,
        actor: ExportActorScope,
        export_id: UUID,
        payload: ExportActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ExportMutationData:
        return await self._action(
            actor=actor,
            export_id=export_id,
            action="retry",
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
        )

    async def _action(
        self,
        *,
        actor: ExportActorScope,
        export_id: UUID,
        action: str,
        payload: ExportActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None,
    ) -> ExportMutationData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            job = await session.scalar(
                select(ExportJob)
                .where(
                    ExportJob.id == export_id,
                    ExportJob.tenant_id == actor.tenant_id,
                    ExportJob.community_id == actor.community_id,
                    ExportJob.requested_by_user_id == actor.user_id,
                )
                .with_for_update()
            )
            if job is None:
                raise ExportJobNotFoundError
            if job.version != payload.version:
                raise GovernedVersionConflictError
            before_status = job.status
            if action == "cancel":
                if job.status == "queued":
                    job.status = "cancelled"
                    job.progress_percent = 100
                    job.completed_at = current_time
                elif job.status == "running":
                    job.cancel_requested = True
                else:
                    raise ExportStateConflictError("export cannot be cancelled in current state")
                event_type = "export_job.cancel_requested"
            else:
                if job.status != "failed":
                    raise ExportStateConflictError("only failed exports can be retried")
                if job.failure_code in TERMINAL_EXPORT_FAILURE_CODES:
                    raise ExportStateConflictError("resource-limited exports cannot be retried")
                job.status = "queued"
                job.progress_percent = 0
                job.available_at = current_time
                job.cancel_requested = False
                job.attempt_count = 0
                job.failure_code = None
                job.failure_summary = None
                job.completed_at = None
                event_type = "export_job.retried"
            job.version += 1
            job.updated_at = current_time
            await session.flush()
            response = self._job_data(job, now=current_time)
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type="export_job",
                resource_id=job.id,
                before={"status": before_status, "version": payload.version},
                after={
                    "status": job.status,
                    "cancel_requested": job.cancel_requested,
                    "version": job.version,
                },
                event_type=event_type,
                event_payload={
                    "export_id": str(job.id),
                    "export_type": job.export_type,
                    "status": job.status,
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
                action=f"export.{action}",
                idempotency_key=idempotency_key,
                request_fingerprint=export_fingerprint(
                    f"export.{action}",
                    {"export_id": str(export_id), **payload.model_dump(mode="json")},
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ExportMutationData.model_validate(
            {
                "job": result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )

    async def issue_download_grant(
        self,
        *,
        actor: ExportActorScope,
        export_id: UUID,
        token_manager: ExportDownloadTokenManager,
        token_minutes: int,
        now: datetime | None = None,
    ) -> ExportDownloadGrantData:
        current_time = now or datetime.now(UTC)
        job = await self._owned_job(actor=actor, export_id=export_id, lock=True)
        self._assert_downloadable(job=job, actor=actor, now=current_time)
        protected = token_manager.issue()
        expires_at = min(
            job.expires_at,
            current_time + timedelta(minutes=token_minutes),
        )
        self.session.add(
            ExportDownloadGrant(
                id=uuid4(),
                export_job_id=job.id,
                user_id=actor.user_id,
                token_hash=protected.token_hash,
                expires_at=expires_at,
            )
        )
        await self.session.commit()
        return ExportDownloadGrantData(
            export_id=job.id,
            token=protected.token.get_secret_value(),
            expires_at=expires_at,
        )

    async def consume_download_grant(
        self,
        *,
        actor: ExportActorScope,
        export_id: UUID,
        raw_token: SecretStr,
        token_manager: ExportDownloadTokenManager,
        now: datetime | None = None,
    ) -> ExportJob:
        current_time = now or datetime.now(UTC)
        job = await self._owned_job(actor=actor, export_id=export_id, lock=True)
        self._assert_downloadable(job=job, actor=actor, now=current_time)
        token_hash = token_manager.hash(raw_token)
        grant = await self.session.scalar(
            select(ExportDownloadGrant)
            .where(
                ExportDownloadGrant.export_job_id == job.id,
                ExportDownloadGrant.user_id == actor.user_id,
                ExportDownloadGrant.token_hash == token_hash,
                ExportDownloadGrant.used_at.is_(None),
                ExportDownloadGrant.expires_at > current_time,
            )
            .with_for_update()
        )
        if grant is None:
            raise ExportDownloadUnavailableError
        grant.used_at = current_time
        await self.session.commit()
        return job

    async def _owned_job(
        self,
        *,
        actor: ExportActorScope,
        export_id: UUID,
        lock: bool = False,
    ) -> ExportJob:
        statement = select(ExportJob).where(
            ExportJob.id == export_id,
            ExportJob.tenant_id == actor.tenant_id,
            ExportJob.community_id == actor.community_id,
            ExportJob.requested_by_user_id == actor.user_id,
        )
        if lock:
            statement = statement.with_for_update()
        job = await self.session.scalar(statement)
        if job is None:
            raise ExportJobNotFoundError
        return job

    def _assert_type_available(self, *, actor: ExportActorScope, module: str) -> None:
        if module == "shop" and not actor.shop_available:
            raise ExportTypeUnavailableError
        if module == "parking" and (
            not actor.parking_available or not actor.resource_scope.all_resources
        ):
            raise ExportTypeUnavailableError

    async def _validate_building(
        self, *, actor: ExportActorScope, building_id: UUID | None
    ) -> None:
        if building_id is None:
            return
        if not actor.resource_scope.allows_building(building_id):
            raise ExportJobNotFoundError
        visible = await self.session.scalar(
            select(Building.id).where(
                Building.id == building_id,
                Building.tenant_id == actor.tenant_id,
                Building.community_id == actor.community_id,
                Building.deleted_at.is_(None),
            )
        )
        if visible is None:
            raise ExportJobNotFoundError

    async def _validate_parking_ledger(
        self, *, actor: ExportActorScope, parking_ledger_id: UUID | None
    ) -> None:
        if parking_ledger_id is None:
            return
        if not actor.resource_scope.all_resources:
            raise ExportJobNotFoundError
        visible = await self.session.scalar(
            select(ParkingLedger.id).where(
                ParkingLedger.id == parking_ledger_id,
                ParkingLedger.tenant_id == actor.tenant_id,
                ParkingLedger.community_id == actor.community_id,
                ParkingLedger.deleted_at.is_(None),
            )
        )
        if visible is None:
            raise ExportJobNotFoundError

    def _assert_downloadable(
        self, *, job: ExportJob, actor: ExportActorScope, now: datetime
    ) -> None:
        if job.status != "succeeded" or job.expires_at <= now or not job.object_key:
            raise ExportDownloadUnavailableError
        original_scope = resource_scope_from_snapshot(dict(job.scope_snapshot_json))
        if not scope_contains(actor.resource_scope, original_scope):
            raise ExportDownloadUnavailableError
        if job.masking_policy == "full" and actor.masking_policy != "full":
            raise ExportDownloadUnavailableError
        definitions = [EXPORT_DEFINITION_BY_TYPE[job.export_type]]
        if job.export_type == "statistics_workbook":
            raw_export_types = job.filters_json.get("export_types")
            if not isinstance(raw_export_types, list) or not raw_export_types:
                raise ExportDownloadUnavailableError
            try:
                definitions = [EXPORT_DEFINITION_BY_TYPE[str(item)] for item in raw_export_types]
            except KeyError as error:
                raise ExportDownloadUnavailableError from error
        for definition in definitions:
            self._assert_type_available(actor=actor, module=definition.module)

    async def _expire_owned_jobs(self, *, actor: ExportActorScope, now: datetime) -> None:
        jobs = list(
            (
                await self.session.scalars(
                    select(ExportJob)
                    .where(
                        ExportJob.requested_by_user_id == actor.user_id,
                        ExportJob.tenant_id == actor.tenant_id,
                        ExportJob.community_id == actor.community_id,
                        ExportJob.expires_at <= now,
                        ExportJob.status.not_in(("cancelled", "expired")),
                    )
                    .order_by(ExportJob.expires_at, ExportJob.id)
                    .limit(100)
                    .with_for_update(skip_locked=True)
                )
            ).all()
        )
        if not jobs:
            return
        for job in jobs:
            job.status = "expired"
            job.progress_percent = 100
            job.locked_at = None
            job.locked_by = None
            job.version += 1
            job.updated_at = now
        await self.session.commit()

    @staticmethod
    def _job_data(job: ExportJob, *, now: datetime | None = None) -> ExportJobData:
        current_time = now or datetime.now(UTC)
        return ExportJobData(
            export_id=job.id,
            export_type=job.export_type,  # type: ignore[arg-type]
            output_format=job.output_format,  # type: ignore[arg-type]
            label=EXPORT_DEFINITION_BY_TYPE[job.export_type].label,
            status=job.status,  # type: ignore[arg-type]
            progress_percent=job.progress_percent,
            filters={key: value for key, value in job.filters_json.items()},  # type: ignore[misc]
            field_codes=list(job.field_codes_json),
            masking_policy=job.masking_policy,  # type: ignore[arg-type]
            row_count=job.row_count,
            size_bytes=job.size_bytes,
            failure_code=job.failure_code,
            failure_summary=job.failure_summary,
            cancel_requested=job.cancel_requested,
            attempt_count=job.attempt_count,
            version=job.version,
            created_at=job.created_at,
            updated_at=job.updated_at,
            expires_at=job.expires_at,
            downloadable=(
                job.status == "succeeded"
                and job.expires_at > current_time
                and job.object_key is not None
            ),
            cancellable=job.status in {"queued", "running"} and not job.cancel_requested,
            retryable=(
                job.status == "failed" and job.failure_code not in TERMINAL_EXPORT_FAILURE_CODES
            ),
        )


__all__ = [
    "ExportActorScope",
    "ExportDownloadUnavailableError",
    "ExportJobNotFoundError",
    "ExportQueueLimitExceededError",
    "ExportStateConflictError",
    "ExportTypeUnavailableError",
    "IdempotencyConflictError",
    "PostgresExportRepository",
]
