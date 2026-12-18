from datetime import UTC, datetime

from fastapi import APIRouter, Request, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.organization.initialization_service import (
    IdempotencyConflictError,
    TrialPlanUnavailableError,
    WorkspaceBootstrapCommand,
    WorkspaceBootstrapService,
    WorkspaceInitializationCommand,
    WorkspaceInitializationService,
)
from app.domains.organization.postgres_gateway import (
    PostgresWorkspaceInitializationGateway,
    WorkspaceActorUnavailableError,
    WorkspaceAlreadyInitializedError,
    WorkspaceInitializationInProgressError,
    WorkspacePersistenceConfigurationError,
)
from app.domains.organization.schemas import (
    WorkspaceBootstrapData,
    WorkspaceBootstrapRequest,
    WorkspaceInitializationData,
    WorkspaceInitializationRequest,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[WorkspaceInitializationData],
    summary="创建物业租户、小区、负责人和试用订阅",
)
async def create_tenant(
    payload: WorkspaceInitializationRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[WorkspaceInitializationData]:
    command = WorkspaceInitializationCommand(
        user_id=context.session_record.user_id,
        session_id=context.session_record.id,
        idempotency_key=idempotency_key,
        request_id=get_request_id(request),
        request=payload,
    )
    try:
        result = await WorkspaceInitializationService(
            PostgresWorkspaceInitializationGateway(session)
        ).initialize(command, now=datetime.now(UTC))
    except IdempotencyConflictError as error:
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的创建请求",
        ) from error
    except WorkspaceInitializationInProgressError as error:
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同创建请求正在处理中",
        ) from error
    except WorkspaceAlreadyInitializedError as error:
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前用户已经完成物业初始化",
        ) from error
    except WorkspaceActorUnavailableError as error:
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    except (TrialPlanUnavailableError, WorkspacePersistenceConfigurationError) as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="物业初始化配置暂时不可用",
        ) from error

    return SuccessResponse(
        data=WorkspaceInitializationData(
            tenant_id=result.tenant_id,
            community_id=result.community_id,
            group_id=result.group_id,
            membership_id=result.membership_id,
            subscription_id=result.subscription_id,
            trial_plan_code=result.trial_plan_code,
            trial_starts_at=result.trial_starts_at,
            trial_ends_at=result.trial_ends_at,
            idempotency_replayed=result.idempotency_replayed,
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.post(
    "/bootstrap",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[WorkspaceBootstrapData],
    summary="一次创建物业、小区和首栋楼",
)
async def bootstrap_tenant(
    payload: WorkspaceBootstrapRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[WorkspaceBootstrapData]:
    command = WorkspaceBootstrapCommand(
        user_id=context.session_record.user_id,
        session_id=context.session_record.id,
        idempotency_key=idempotency_key,
        request_id=get_request_id(request),
        request=payload,
    )
    try:
        result = await WorkspaceBootstrapService(
            PostgresWorkspaceInitializationGateway(session)
        ).initialize(command, now=datetime.now(UTC))
    except IdempotencyConflictError as error:
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的创建请求",
        ) from error
    except WorkspaceInitializationInProgressError as error:
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同创建请求正在处理中",
        ) from error
    except WorkspaceAlreadyInitializedError as error:
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前用户已经完成物业初始化",
        ) from error
    except WorkspaceActorUnavailableError as error:
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话无效或已过期",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    except (TrialPlanUnavailableError, WorkspacePersistenceConfigurationError) as error:
        raise AppError(
            status_code=503,
            code=ErrorCode.INTERNAL_ERROR,
            message="物业初始化配置暂时不可用",
        ) from error

    if result.building_id is None:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="首栋楼初始化结果缺少楼栋信息",
        )
    return SuccessResponse(
        data=WorkspaceBootstrapData(
            tenant_id=result.tenant_id,
            community_id=result.community_id,
            group_id=result.group_id,
            membership_id=result.membership_id,
            subscription_id=result.subscription_id,
            trial_plan_code=result.trial_plan_code,
            trial_starts_at=result.trial_starts_at,
            trial_ends_at=result.trial_ends_at,
            idempotency_replayed=result.idempotency_replayed,
            building_id=result.building_id,
            building_name=result.building_name or payload.first_building.name,
            building_unit_count=result.building_unit_count or len(payload.first_building.units),
            building_floor_count=result.building_floor_count or 0,
            building_room_count=result.building_room_count or 0,
            building_special_floor_count=result.building_special_floor_count or 0,
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )
