from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.business_clock import BusinessClock
from app.core.operational_metrics import record_operational_metric
from app.domains.exports.concurrency import try_export_lock
from app.domains.exports.generator import (
    ExportGenerationPolicy,
    ExportLimitExceededError,
    PostgresExportGenerator,
)
from app.domains.exports.postgres_repository import resource_scope_from_snapshot
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.security import VehicleDataProtector
from app.infrastructure.export_storage import ExportStorage
from app.models.exports import ExportJob
from app.models.identity_organization import Community


@dataclass(frozen=True)
class ExportWorkerPolicy:
    batch_size: int = 1
    max_attempts: int = 3
    retry_base_seconds: int = 5
    retry_max_seconds: int = 300
    lock_timeout_seconds: int = 300
    fetch_batch_size: int = 1_000
    max_rows: int = 1_000_000
    max_size_bytes: int = 512 * 1024 * 1024

    def retry_delay(self, attempt_count: int) -> timedelta:
        exponent = max(0, attempt_count - 1)
        seconds = min(self.retry_base_seconds * (2**exponent), self.retry_max_seconds)
        return timedelta(seconds=seconds)


@dataclass(frozen=True)
class ClaimedExportJob:
    export_id: UUID
    attempt_count: int


@dataclass(frozen=True)
class ExportProcessResult:
    export_id: UUID
    status: str
    attempt_count: int


class ExportJobUnavailableError(RuntimeError):
    pass


class PostgresExportWorker:
    def __init__(
        self,
        session_factory: async_sessionmaker[AsyncSession],
        *,
        worker_id: str,
        policy: ExportWorkerPolicy,
        storage: ExportStorage,
        subject_protector: SubjectDataProtector,
        vehicle_protector: VehicleDataProtector,
    ) -> None:
        self.session_factory = session_factory
        self.worker_id = worker_id
        self.policy = policy
        self.storage = storage
        self.subject_protector = subject_protector
        self.vehicle_protector = vehicle_protector

    async def claim(self, *, now: datetime | None = None) -> list[ClaimedExportJob]:
        checked_at = now or datetime.now(UTC)
        stale_before = checked_at - timedelta(seconds=self.policy.lock_timeout_seconds)
        async with self.session_factory() as session, session.begin():
            dispatchable = (
                ExportJob.expires_at > checked_at,
                ExportJob.cancel_requested.is_(False),
                ExportJob.attempt_count < self.policy.max_attempts,
                or_(
                    and_(
                        or_(
                            ExportJob.status == "queued",
                            and_(
                                ExportJob.status == "failed",
                                ExportJob.completed_at.is_(None),
                            ),
                        ),
                        ExportJob.available_at <= checked_at,
                    ),
                    and_(
                        ExportJob.status == "running",
                        ExportJob.locked_at < stale_before,
                    ),
                ),
            )
            ranked = (
                select(
                    ExportJob.id.label("export_id"),
                    ExportJob.tenant_id,
                    ExportJob.requested_by_user_id,
                    ExportJob.available_at,
                    ExportJob.created_at,
                    func.row_number()
                    .over(
                        partition_by=ExportJob.tenant_id,
                        order_by=(
                            ExportJob.available_at,
                            ExportJob.created_at,
                            ExportJob.id,
                        ),
                    )
                    .label("tenant_rank"),
                )
                .where(*dispatchable)
                .subquery()
            )
            candidate_limit = max(self.policy.batch_size * 10, 20)
            candidates = (
                await session.execute(
                    select(ranked)
                    .where(ranked.c.tenant_rank <= 10)
                    .order_by(ranked.c.available_at, ranked.c.created_at, ranked.c.export_id)
                    .limit(candidate_limit)
                )
            ).all()
            claimed = []
            selected_tenants: set[UUID] = set()
            for candidate in candidates:
                if len(claimed) >= self.policy.batch_size:
                    break
                if candidate.tenant_id in selected_tenants:
                    continue
                tenant_locked = await try_export_lock(
                    session,
                    kind="tenant",
                    identifier=candidate.tenant_id,
                )
                if not tenant_locked:
                    continue
                user_locked = await try_export_lock(
                    session,
                    kind="user",
                    identifier=candidate.requested_by_user_id,
                )
                if not user_locked:
                    continue
                job = await session.scalar(
                    select(ExportJob)
                    .where(ExportJob.id == candidate.export_id, *dispatchable)
                    .with_for_update(skip_locked=True)
                )
                if job is None:
                    continue
                active_tenant_job = await session.scalar(
                    select(ExportJob.id).where(
                        ExportJob.id != job.id,
                        ExportJob.tenant_id == job.tenant_id,
                        ExportJob.status == "running",
                        ExportJob.locked_at >= stale_before,
                    )
                )
                active_user_job = await session.scalar(
                    select(ExportJob.id).where(
                        ExportJob.id != job.id,
                        ExportJob.requested_by_user_id == job.requested_by_user_id,
                        ExportJob.status == "running",
                        ExportJob.locked_at >= stale_before,
                    )
                )
                if active_tenant_job is not None:
                    selected_tenants.add(candidate.tenant_id)
                    continue
                if active_user_job is not None:
                    continue
                selected_tenants.add(candidate.tenant_id)
                job.status = "running"
                job.progress_percent = 10
                job.attempt_count += 1
                job.locked_at = checked_at
                job.locked_by = self.worker_id
                job.started_at = job.started_at or checked_at
                job.failure_code = None
                job.failure_summary = None
                job.version += 1
                job.updated_at = checked_at
                claimed.append(ClaimedExportJob(export_id=job.id, attempt_count=job.attempt_count))
            return claimed

    async def process(self, export_id: UUID, *, now: datetime | None = None) -> ExportProcessResult:
        checked_at = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            job = await session.scalar(
                select(ExportJob)
                .where(
                    ExportJob.id == export_id,
                    ExportJob.status == "running",
                    ExportJob.locked_by == self.worker_id,
                )
                .with_for_update()
            )
            if job is None:
                raise ExportJobUnavailableError
            if job.cancel_requested or job.expires_at <= checked_at:
                job.status = "cancelled" if job.cancel_requested else "expired"
                job.progress_percent = 100
                job.locked_at = None
                job.locked_by = None
                job.completed_at = checked_at
                job.version += 1
                job.updated_at = checked_at
                return ExportProcessResult(job.id, job.status, job.attempt_count)
            tenant_id = job.tenant_id
            community_id = job.community_id
            export_type = job.export_type
            scope_snapshot = dict(job.scope_snapshot_json)
            filters = dict(job.filters_json)
            masking_policy = job.masking_policy
            output_format = job.output_format
            attempt_count = job.attempt_count

        try:
            with self.storage.pending(
                tenant_id=tenant_id,
                community_id=community_id,
                export_id=export_id,
                attempt_count=attempt_count,
                output_format=output_format,
            ) as pending:
                async with self.session_factory() as read_session:
                    timezone_name = await read_session.scalar(
                        select(Community.timezone).where(
                            Community.tenant_id == tenant_id,
                            Community.id == community_id,
                            Community.deleted_at.is_(None),
                        )
                    )
                    if timezone_name is None:
                        raise ExportJobUnavailableError
                    business_date = (
                        BusinessClock(lambda: checked_at).snapshot(timezone_name).business_date
                    )
                    generated = await PostgresExportGenerator(
                        read_session,
                        subject_protector=self.subject_protector,
                        vehicle_protector=self.vehicle_protector,
                        policy=ExportGenerationPolicy(
                            fetch_batch_size=self.policy.fetch_batch_size,
                            max_rows=self.policy.max_rows,
                            max_size_bytes=self.policy.max_size_bytes,
                        ),
                    ).generate(
                        export_type=export_type,  # type: ignore[arg-type]
                        tenant_id=tenant_id,
                        community_id=community_id,
                        scope=resource_scope_from_snapshot(scope_snapshot),
                        filters=filters,
                        masking_policy=masking_policy,  # type: ignore[arg-type]
                        target=pending.handle,
                        output_format=output_format,  # type: ignore[arg-type]
                        business_date=business_date,
                    )
                stored = self.storage.commit(
                    pending,
                    size_bytes=generated.size_bytes,
                    sha256=generated.sha256,
                )
        except Exception as error:
            return await self._mark_failed(
                export_id=export_id,
                attempt_count=attempt_count,
                checked_at=checked_at,
                cause=error,
            )

        finalized_at = checked_at if now is not None else datetime.now(UTC)
        try:
            async with self.session_factory() as session, session.begin():
                job = await session.scalar(
                    select(ExportJob).where(ExportJob.id == export_id).with_for_update()
                )
                if (
                    job is None
                    or job.status != "running"
                    or job.locked_by != self.worker_id
                    or job.attempt_count != attempt_count
                ):
                    raise ExportJobUnavailableError
                if job.cancel_requested or job.expires_at <= finalized_at:
                    self.storage.delete(stored.object_key)
                    job.status = "cancelled" if job.cancel_requested else "expired"
                    job.progress_percent = 100
                    job.locked_at = None
                    job.locked_by = None
                    job.completed_at = finalized_at
                    job.version += 1
                    job.updated_at = finalized_at
                    return ExportProcessResult(job.id, job.status, job.attempt_count)
                job.status = "succeeded"
                job.progress_percent = 100
                job.row_count = generated.row_count
                job.object_key = stored.object_key
                job.file_name = (
                    f"property-export-{job.export_type}-{finalized_at:%Y%m%d-%H%M%S}."
                    f"{job.output_format}"
                )
                job.content_sha256 = stored.sha256
                job.size_bytes = stored.size_bytes
                job.locked_at = None
                job.locked_by = None
                job.completed_at = finalized_at
                job.failure_code = None
                job.failure_summary = None
                job.version += 1
                job.updated_at = finalized_at
                return ExportProcessResult(job.id, job.status, job.attempt_count)
        except Exception:
            self.storage.delete(stored.object_key)
            raise

    async def _mark_failed(
        self,
        *,
        export_id: UUID,
        attempt_count: int,
        checked_at: datetime,
        cause: Exception,
    ) -> ExportProcessResult:
        async with self.session_factory() as session, session.begin():
            job = await session.scalar(
                select(ExportJob).where(ExportJob.id == export_id).with_for_update()
            )
            if (
                job is None
                or job.status != "running"
                or job.locked_by != self.worker_id
                or job.attempt_count != attempt_count
            ):
                raise ExportJobUnavailableError from cause
            if job.cancel_requested or job.expires_at <= checked_at:
                job.status = "cancelled" if job.cancel_requested else "expired"
                job.progress_percent = 100
                job.completed_at = checked_at
            else:
                limit_exceeded = isinstance(cause, ExportLimitExceededError)
                dead = limit_exceeded or job.attempt_count >= self.policy.max_attempts
                job.status = "failed"
                job.progress_percent = 100 if dead else 0
                job.available_at = (
                    checked_at if dead else checked_at + self.policy.retry_delay(job.attempt_count)
                )
                if limit_exceeded:
                    job.failure_code = cause.code
                    job.failure_summary = (
                        "导出数据超过 100 万行上限，请缩小筛选范围。"
                        if cause.code == "EXPORT_ROW_LIMIT_EXCEEDED"
                        else "导出文件超过 512MiB 上限，请缩小筛选范围。"
                    )
                else:
                    job.failure_code = (
                        "EXPORT_RETRY_EXHAUSTED" if dead else "EXPORT_GENERATION_FAILED"
                    )
                    job.failure_summary = (
                        "导出生成多次失败，请人工重试或联系管理员。"
                        if dead
                        else "导出生成失败，系统将按计划重试。"
                    )
                job.completed_at = checked_at if dead else None
                record_operational_metric(
                    name="export_generation",
                    outcome="failed",
                    reason=(
                        "resource_limit"
                        if limit_exceeded
                        else "retry_exhausted"
                        if dead
                        else "retry_scheduled"
                    ),
                )
            job.locked_at = None
            job.locked_by = None
            job.version += 1
            job.updated_at = checked_at
            return ExportProcessResult(job.id, job.status, job.attempt_count)

    async def run_once(self, *, now: datetime | None = None) -> list[ExportProcessResult]:
        checked_at = now or datetime.now(UTC)
        await self.expire(now=checked_at)
        claimed = await self.claim(now=checked_at)
        return [await self.process(item.export_id, now=checked_at) for item in claimed]

    async def expire(self, *, now: datetime | None = None) -> int:
        checked_at = now or datetime.now(UTC)
        async with self.session_factory() as session, session.begin():
            jobs = list(
                (
                    await session.scalars(
                        select(ExportJob)
                        .where(
                            ExportJob.expires_at <= checked_at,
                            ExportJob.status.not_in(("cancelled", "expired")),
                        )
                        .order_by(ExportJob.expires_at, ExportJob.id)
                        .limit(100)
                        .with_for_update(skip_locked=True)
                    )
                ).all()
            )
            for job in jobs:
                self.storage.delete(job.object_key)
                job.status = "expired"
                job.progress_percent = 100
                job.locked_at = None
                job.locked_by = None
                job.completed_at = checked_at
                job.version += 1
                job.updated_at = checked_at
            return len(jobs)


__all__ = [
    "ExportProcessResult",
    "ExportWorkerPolicy",
    "PostgresExportWorker",
]
