import hmac
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.operational_metrics import operational_metrics_snapshot
from app.core.request_context import get_request_id
from app.domains.authorization import authorization_denial_metrics_snapshot
from app.domains.governance.outbox_worker import (
    OutboxHealthSnapshot,
    OutboxWorkerPolicy,
    PostgresOutboxWorker,
)
from app.infrastructure.database import DatabasePoolSnapshot, get_database_runtime, get_session
from app.models.exports import ExportJob
from app.schemas.envelope import ResponseMeta, SuccessResponse


class HealthData(BaseModel):
    status: Literal["ok", "ready"]
    service: str
    version: str
    checks: dict[str, Literal["ok"]] = Field(default_factory=dict)


class OutboxHealthData(BaseModel):
    status: Literal["healthy", "degraded", "unavailable"]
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


class ExportHealthData(BaseModel):
    status: Literal["healthy", "degraded"]
    queued_count: int
    running_count: int
    failed_count: int
    stale_lock_count: int
    oldest_queued_age_seconds: int | None


class StatisticsHealthData(BaseModel):
    status: Literal["healthy", "degraded"]
    pending_count: int
    processing_count: int
    failed_count: int
    dead_letter_count: int
    stale_lock_count: int
    oldest_unprocessed_age_seconds: int | None


class DatabasePoolHealthData(BaseModel):
    status: Literal["healthy", "degraded"]
    role: Literal["api", "outbox", "export", "statistics"]
    pool_size: int
    max_overflow: int
    checked_out: int
    overflow: int


class RuntimeMetricData(BaseModel):
    name: str
    outcome: str
    reason: str
    count: int


class RuntimeHealthData(BaseModel):
    status: Literal["healthy", "degraded", "unavailable"]
    outbox: OutboxHealthData
    exports: ExportHealthData
    statistics: StatisticsHealthData
    database_pool: DatabasePoolHealthData
    authorization_denials: list[RuntimeMetricData]
    operations: list[RuntimeMetricData]


def evaluate_outbox_health(
    snapshot: OutboxHealthSnapshot,
    *,
    backlog_age_threshold_seconds: int,
) -> Literal["healthy", "degraded", "unavailable"]:
    if snapshot.recent_worker_count == 0:
        return "unavailable"
    if (
        snapshot.dead_letter_count
        or snapshot.stale_lock_count
        or snapshot.failed_count
        or (
            snapshot.oldest_unpublished_age_seconds is not None
            and snapshot.oldest_unpublished_age_seconds > backlog_age_threshold_seconds
        )
    ):
        return "degraded"
    return "healthy"


def evaluate_export_health(
    *,
    failed_count: int,
    stale_lock_count: int,
    oldest_queued_age_seconds: int | None,
    queue_age_threshold_seconds: int,
) -> Literal["healthy", "degraded"]:
    if (
        failed_count
        or stale_lock_count
        or (
            oldest_queued_age_seconds is not None
            and oldest_queued_age_seconds > queue_age_threshold_seconds
        )
    ):
        return "degraded"
    return "healthy"


def evaluate_statistics_health(
    *,
    failed_count: int,
    dead_letter_count: int,
    stale_lock_count: int,
    oldest_unprocessed_age_seconds: int | None,
    freshness_threshold_seconds: int,
) -> Literal["healthy", "degraded"]:
    if (
        failed_count
        or dead_letter_count
        or stale_lock_count
        or (
            oldest_unprocessed_age_seconds is not None
            and oldest_unprocessed_age_seconds > freshness_threshold_seconds
        )
    ):
        return "degraded"
    return "healthy"


def evaluate_database_pool_health(
    snapshot: DatabasePoolSnapshot,
) -> Literal["healthy", "degraded"]:
    capacity = snapshot.pool_size + snapshot.max_overflow
    return "degraded" if snapshot.checked_out >= capacity else "healthy"


def get_outbox_health_worker() -> PostgresOutboxWorker:
    settings = get_settings()
    policy = OutboxWorkerPolicy(
        batch_size=settings.outbox_batch_size,
        max_attempts=settings.outbox_max_attempts,
        retry_base_seconds=settings.outbox_retry_base_seconds,
        retry_max_seconds=settings.outbox_retry_max_seconds,
        lock_timeout_seconds=settings.outbox_lock_timeout_seconds,
        heartbeat_stale_seconds=settings.outbox_heartbeat_stale_seconds,
    )
    return PostgresOutboxWorker(
        get_database_runtime().session_factory,
        worker_id="health-probe",
        policy=policy,
    )


OutboxHealthWorkerDependency = Annotated[
    PostgresOutboxWorker,
    Depends(get_outbox_health_worker),
]
SessionDependency = Annotated[AsyncSession, Depends(get_session)]


def require_operator_access(
    token: Annotated[str | None, Header(alias="X-Operator-Token")] = None,
) -> None:
    configured = get_settings().operator_health_token
    if configured is None:
        raise AppError(
            status_code=503,
            code=ErrorCode.UPSTREAM_UNAVAILABLE,
            message="运维健康接口尚未配置",
        )
    if token is None or not hmac.compare_digest(token, configured.get_secret_value()):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="需要有效的运维访问凭据",
            headers={"WWW-Authenticate": "Operator"},
        )


OperatorAccessDependency = Annotated[None, Depends(require_operator_access)]


router = APIRouter()


@router.get("/live", response_model=SuccessResponse[HealthData], summary="进程存活探针")
async def live(request: Request) -> SuccessResponse[HealthData]:
    settings = get_settings()
    return SuccessResponse(
        data=HealthData(
            status="ok",
            service="property-parking-api",
            version=settings.app_version,
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get("/ready", response_model=SuccessResponse[HealthData], summary="服务就绪探针")
async def ready(
    request: Request,
    session: SessionDependency,
) -> SuccessResponse[HealthData]:
    settings = get_settings()
    try:
        await session.execute(text("SELECT 1"))
        for directory in (
            settings.file_storage_dir,
            settings.data_import_storage_dir,
            settings.export_storage_dir,
        ):
            _assert_storage_available(directory)
    except (OSError, SQLAlchemyError) as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.UPSTREAM_UNAVAILABLE,
            message="服务依赖尚未就绪",
        ) from error
    return SuccessResponse(
        data=HealthData(
            status="ready",
            service="property-parking-api",
            version=settings.app_version,
            checks={
                "application": "ok",
                "database": "ok",
                "file_storage": "ok",
                "import_storage": "ok",
                "export_storage": "ok",
            },
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/outbox",
    response_model=SuccessResponse[OutboxHealthData],
    summary="Outbox worker 与积压健康",
)
async def outbox_health(
    request: Request,
    worker: OutboxHealthWorkerDependency,
    operator_access: OperatorAccessDependency,
) -> SuccessResponse[OutboxHealthData]:
    del operator_access
    snapshot = await worker.health(now=datetime.now(UTC))
    status = evaluate_outbox_health(
        snapshot,
        backlog_age_threshold_seconds=get_settings().outbox_heartbeat_stale_seconds,
    )
    return SuccessResponse(
        data=OutboxHealthData(status=status, **snapshot.__dict__),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/runtime",
    response_model=SuccessResponse[RuntimeHealthData],
    summary="worker、导出积压与低基数运行指标",
)
async def runtime_health(
    request: Request,
    session: SessionDependency,
    worker: OutboxHealthWorkerDependency,
    operator_access: OperatorAccessDependency,
) -> SuccessResponse[RuntimeHealthData]:
    del operator_access
    now = datetime.now(UTC)
    try:
        outbox_snapshot = await worker.health(now=now)
        export_rows = (
            await session.execute(select(ExportJob.status, func.count()).group_by(ExportJob.status))
        ).all()
        export_counts = {str(status): int(count) for status, count in export_rows}
        stale_lock_count = int(
            await session.scalar(
                select(func.count())
                .select_from(ExportJob)
                .where(
                    ExportJob.status == "running",
                    ExportJob.locked_at
                    < now - timedelta(seconds=get_settings().export_lock_timeout_seconds),
                )
            )
            or 0
        )
        oldest_export_created_at = await session.scalar(
            select(func.min(ExportJob.created_at)).where(
                ExportJob.status.in_(("queued", "failed")),
                ExportJob.completed_at.is_(None),
            )
        )
        # Statistics are read from live domain tables and month-end snapshots;
        # there is no projection queue or worker to report here. Keep the
        # response shape for existing operators while exposing a stable healthy
        # zero-backlog status.
        statistics_counts = {
            "pending": 0,
            "processing": 0,
            "failed": 0,
            "dead_letter": 0,
        }
        statistics_stale_lock_count = 0
        oldest_statistics_invalidated_at = None
    except SQLAlchemyError as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.UPSTREAM_UNAVAILABLE,
            message="运行状态暂时不可用",
        ) from error

    settings = get_settings()
    outbox_status = evaluate_outbox_health(
        outbox_snapshot,
        backlog_age_threshold_seconds=settings.outbox_heartbeat_stale_seconds,
    )
    oldest_export_age = _age_seconds(now, oldest_export_created_at)
    oldest_statistics_age = _age_seconds(now, oldest_statistics_invalidated_at)
    export_status = evaluate_export_health(
        failed_count=export_counts.get("failed", 0),
        stale_lock_count=stale_lock_count,
        oldest_queued_age_seconds=oldest_export_age,
        queue_age_threshold_seconds=settings.export_lock_timeout_seconds,
    )
    statistics_status = evaluate_statistics_health(
        failed_count=statistics_counts.get("failed", 0),
        dead_letter_count=statistics_counts.get("dead_letter", 0),
        stale_lock_count=statistics_stale_lock_count,
        oldest_unprocessed_age_seconds=oldest_statistics_age,
        freshness_threshold_seconds=settings.statistics_freshness_seconds,
    )
    pool_snapshot = get_database_runtime().pool_snapshot()
    database_pool_status = evaluate_database_pool_health(pool_snapshot)
    overall: Literal["healthy", "degraded", "unavailable"] = (
        "unavailable"
        if outbox_status == "unavailable"
        else "degraded"
        if (
            outbox_status == "degraded"
            or export_status == "degraded"
            or statistics_status == "degraded"
            or database_pool_status == "degraded"
        )
        else "healthy"
    )
    authorization_metrics = [
        RuntimeMetricData(
            name="authorization_denial",
            outcome=item.authorization_stage,
            reason=f"{item.permission_code}:{item.reason_code}",
            count=item.count,
        )
        for item in authorization_denial_metrics_snapshot()
    ]
    operation_metrics = [
        RuntimeMetricData(
            name=item.name,
            outcome=item.outcome,
            reason=item.reason,
            count=item.count,
        )
        for item in operational_metrics_snapshot()
    ]
    return SuccessResponse(
        data=RuntimeHealthData(
            status=overall,
            outbox=OutboxHealthData(status=outbox_status, **outbox_snapshot.__dict__),
            exports=ExportHealthData(
                status=export_status,
                queued_count=export_counts.get("queued", 0),
                running_count=export_counts.get("running", 0),
                failed_count=export_counts.get("failed", 0),
                stale_lock_count=stale_lock_count,
                oldest_queued_age_seconds=oldest_export_age,
            ),
            statistics=StatisticsHealthData(
                status=statistics_status,
                pending_count=statistics_counts.get("pending", 0),
                processing_count=statistics_counts.get("processing", 0),
                failed_count=statistics_counts.get("failed", 0),
                dead_letter_count=statistics_counts.get("dead_letter", 0),
                stale_lock_count=statistics_stale_lock_count,
                oldest_unprocessed_age_seconds=oldest_statistics_age,
            ),
            database_pool=DatabasePoolHealthData(
                status=database_pool_status,
                role=pool_snapshot.role,
                pool_size=pool_snapshot.pool_size,
                max_overflow=pool_snapshot.max_overflow,
                checked_out=pool_snapshot.checked_out,
                overflow=pool_snapshot.overflow,
            ),
            authorization_denials=authorization_metrics,
            operations=operation_metrics,
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


def _assert_storage_available(raw_path: str) -> None:
    target = Path(raw_path).expanduser().resolve()
    existing = target
    while not existing.exists() and existing != existing.parent:
        existing = existing.parent
    if not existing.is_dir() or not os.access(existing, os.W_OK | os.X_OK):
        raise OSError("configured storage path is not writable")


def _age_seconds(now: datetime, value: datetime | None) -> int | None:
    if value is None:
        return None
    return max(0, int((now - value).total_seconds()))
