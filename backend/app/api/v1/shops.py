from datetime import UTC, datetime, timedelta
from typing import Annotated, NoReturn
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, Query, Request, Response, UploadFile, status

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.api.v1.billing import FileStorageDependency
from app.api.v1.people import SubjectProtectorDependency
from app.core.config import get_settings
from app.core.cursor_pagination import InvalidCursorError
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.assets.cascade import AssetCascadeBlockedError
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.files.postgres_repository import (
    FileNotAvailableError,
    FileStateConflictError,
    PostgresFileRepository,
)
from app.domains.files.schemas import (
    FileUnboundData,
    ResourceFilesData,
    UnbindFileRequest,
    UploadedFileData,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionInProgressError,
    GovernedActorUnavailableError,
    GovernedVersionConflictError,
)
from app.domains.identity.security import SecurityConfigurationError
from app.domains.organization.initialization_service import IdempotencyConflictError
from app.domains.shops.postgres_repository import (
    PostgresShopRepository,
    ShopActorScope,
    ShopDeletionBlockedError,
)
from app.domains.shops.schemas import (
    BindShopSubjectRequest,
    BusinessType,
    CreateShopRequest,
    DeleteShopRequest,
    OperationStatus,
    ShopAggregateData,
    ShopDeletedData,
    ShopDetailData,
    ShopListData,
    ShopMutationData,
    ShopSubjectBindingData,
    ShopSubjectsListData,
    ShopSubjectUnboundData,
    UnbindShopSubjectRequest,
    UpdateShopRequest,
    UpdateShopSubjectBindingRequest,
)
from app.domains.shops.security import ShopDataProtector, build_shop_data_protector
from app.domains.shops.service import (
    ShopDuplicateError,
    ShopNotFoundError,
    ShopStateConflictError,
    ShopSubjectBindingNotFoundError,
    ShopSubjectDuplicateError,
)
from app.domains.shops.subjects_repository import PostgresShopSubjectsRepository
from app.infrastructure.file_storage import MAX_FILE_BYTES, FileValidationError
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
)
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def get_shop_data_protector() -> ShopDataProtector:
    try:
        return build_shop_data_protector(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="商铺数据安全配置不可用",
        ) from error


ShopProtectorDependency = Annotated[ShopDataProtector, Depends(get_shop_data_protector)]

_SHOP_STATE_CONFLICT_MESSAGES: dict[str, tuple[str, str]] = {
    "self-operated shop requires an owner or operator": (
        "自营商铺需先绑定业主或经营者",
        "self_operated_subject_required",
    ),
    "leased shop requires a tenant": (
        "出租商铺需先绑定承租人",
        "leased_subject_required",
    ),
    "vacant shop cannot have an active tenant or operator": (
        "空置商铺不能存在有效承租人或经营者",
        "vacant_subject_conflict",
    ),
    # 待核验是「还没核过」的中间态，不能直接保存回服务端；给一句能照着做的提示
    "shop operation status must be verified before activation": (
        "待核验状态不能直接保存，请改为空置，或先补齐住户关系再改成自营/出租",
        "unverified_status_blocks_update",
    ),
}


def _shop_state_conflict_response(error: ShopStateConflictError) -> AppError:
    message, reason = _SHOP_STATE_CONFLICT_MESSAGES.get(
        str(error),
        ("当前商铺或所属楼栋状态不允许执行该操作", "state_conflict"),
    )
    return AppError(
        status_code=409,
        code=ErrorCode.STATE_CONFLICT,
        message=message,
        details={"reason": reason},
    )


def _shop_scope(
    context: AuthenticatedSessionDependency,
    *,
    permission: str,
    require_all_resources: bool = False,
) -> ShopActorScope:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission=permission,
            operation_name="商铺台账操作权限",
            entitlement_code="shop.enabled",
            write=permission != "shop.read",
            require_all_resources=require_all_resources,
        ),
    )
    return ShopActorScope(
        user_id=authorization.user_id,
        member_id=authorization.member_id,
        tenant_id=authorization.tenant_id,
        community_id=authorization.community_id,
        resource_scope=authorization.resource_scope,
    )


def _raise_shop_error(error: Exception) -> NoReturn:
    if isinstance(error, InvalidCursorError):
        raise AppError(
            status_code=422,
            code=ErrorCode.VALIDATION_ERROR,
            message="分页游标无效，请重新加载商铺台账",
        ) from error
    if isinstance(error, IdempotencyConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="幂等键已用于不同的业务请求",
        ) from error
    if isinstance(error, GovernedActionInProgressError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="相同业务请求正在处理中",
        ) from error
    if isinstance(error, (ShopDuplicateError, ShopSubjectDuplicateError)):
        raise AppError(
            status_code=409,
            code=ErrorCode.DUPLICATE_RESOURCE,
            message=(
                "当前商铺已存在冲突的主体关系"
                if isinstance(error, ShopSubjectDuplicateError)
                else "当前小区已存在相同商铺号"
            ),
            details={
                "conflicts": (
                    ["subject_id", "relation_type"]
                    if isinstance(error, ShopSubjectDuplicateError)
                    else ["shop_no"]
                )
            },
        ) from error
    if isinstance(
        error,
        (ShopNotFoundError, ShopSubjectBindingNotFoundError, FileNotAvailableError),
    ):
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前小区中不存在该商铺或所属楼栋",
        ) from error
    if isinstance(error, ShopDeletionBlockedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message=str(error),
        ) from error
    if isinstance(error, GovernedVersionConflictError):
        raise AppError(
            status_code=409,
            code=ErrorCode.VERSION_CONFLICT,
            message="资源已被其他操作更新，请刷新后重试",
        ) from error
    if isinstance(error, (ShopStateConflictError, FileStateConflictError)):
        if isinstance(error, ShopStateConflictError):
            raise _shop_state_conflict_response(error) from error
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="当前商铺或所属楼栋状态不允许执行该操作",
        ) from error
    if isinstance(error, FileValidationError):
        raise AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message=str(error),
        ) from error
    if isinstance(error, GovernedActorUnavailableError):
        raise AppError(
            status_code=401,
            code=ErrorCode.AUTH_REQUIRED,
            message="会话、租户或成员资格已失效",
            headers={"WWW-Authenticate": "Bearer"},
        ) from error
    raise error
    if isinstance(error, AssetCascadeBlockedError):
        raise AppError(
            status_code=409,
            code=ErrorCode.STATE_CONFLICT,
            message="目标资产的主体或车辆仍被其他资产引用，请先处理这些引用",
        ) from error


@router.get("", response_model=SuccessResponse[ShopListData], summary="查询当前小区商铺台账")
async def list_shops(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: ShopProtectorDependency,
    building_id: Annotated[UUID | None, Query()] = None,
    operation_status: Annotated[OperationStatus | None, Query()] = None,
    business_type: Annotated[BusinessType | None, Query()] = None,
    keyword: Annotated[str | None, Query(min_length=1, max_length=80)] = None,
    overdue_only: Annotated[bool, Query()] = False,
    cursor: Annotated[str | None, Query(max_length=1024)] = None,
    page_size: Annotated[int, Query(ge=1, le=50)] = 20,
) -> SuccessResponse[ShopListData]:
    actor = _shop_scope(context, permission="shop.read")
    try:
        data = await PostgresShopRepository(session, protector).list(
            actor=actor,
            building_id=building_id,
            operation_status=operation_status,
            business_type=business_type,
            keyword=keyword.strip() if keyword else None,
            overdue_only=overdue_only,
            cursor=cursor,
            page_size=page_size,
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ShopMutationData],
    summary="创建商铺台账并立即可用",
)
async def create_shop(
    payload: CreateShopRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: ShopProtectorDependency,
) -> SuccessResponse[ShopMutationData]:
    actor = _shop_scope(context, permission="shop.write", require_all_resources=True)
    try:
        data = await PostgresShopRepository(session, protector).create(
            actor=actor,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{shop_id}",
    response_model=SuccessResponse[ShopDetailData],
    summary="查询当前小区可见商铺详情",
)
async def get_shop(
    shop_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: ShopProtectorDependency,
) -> SuccessResponse[ShopDetailData]:
    actor = _shop_scope(context, permission="shop.read")
    try:
        data = await PostgresShopRepository(session, protector).get(
            actor=actor,
            shop_id=shop_id,
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{shop_id}/aggregate",
    response_model=SuccessResponse[ShopAggregateData],
    summary="查询商铺基本资料、主体关系和图片档案聚合详情",
)
async def get_shop_aggregate(
    shop_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    shop_protector: ShopProtectorDependency,
    subject_protector: SubjectProtectorDependency,
    storage: FileStorageDependency,
) -> SuccessResponse[ShopAggregateData]:
    actor = _shop_scope(context, permission="shop.read")
    try:
        shop = await PostgresShopRepository(session, shop_protector).get(
            actor=actor,
            shop_id=shop_id,
        )
        subjects = await PostgresShopSubjectsRepository(session, subject_protector).list(
            actor=actor,
            shop_id=shop_id,
        )
        files = await PostgresFileRepository(session, storage).list_shop_files(
            actor=actor,
            shop_id=shop_id,
        )
        data = ShopAggregateData(shop=shop, subjects=subjects, files=files.items)
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{shop_id}/subjects",
    response_model=SuccessResponse[ShopSubjectsListData],
    summary="查询商铺主体关系",
)
async def list_shop_subjects(
    shop_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
    include_history: bool = Query(default=False),
) -> SuccessResponse[ShopSubjectsListData]:
    actor = _shop_scope(context, permission="shop.read")
    try:
        data = await PostgresShopSubjectsRepository(session, subject_protector).list(
            actor=actor,
            shop_id=shop_id,
            include_history=include_history,
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{shop_id}/subjects",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[ShopSubjectBindingData],
    summary="创建或绑定商铺主体关系",
)
async def bind_shop_subject(
    shop_id: UUID,
    payload: BindShopSubjectRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
) -> SuccessResponse[ShopSubjectBindingData]:
    actor = _shop_scope(context, permission="shop.write")
    try:
        data = await PostgresShopSubjectsRepository(session, subject_protector).bind(
            actor=actor,
            shop_id=shop_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch(
    "/{shop_id}/subjects/{binding_id}",
    response_model=SuccessResponse[ShopSubjectBindingData],
    summary="调整商铺主体关系",
)
async def update_shop_subject(
    shop_id: UUID,
    binding_id: UUID,
    payload: UpdateShopSubjectBindingRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
) -> SuccessResponse[ShopSubjectBindingData]:
    actor = _shop_scope(context, permission="shop.write")
    try:
        data = await PostgresShopSubjectsRepository(session, subject_protector).update(
            actor=actor,
            shop_id=shop_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.delete(
    "/{shop_id}/subjects/{binding_id}",
    response_model=SuccessResponse[ShopSubjectUnboundData],
    summary="解除商铺主体关系并保留历史",
)
async def unbind_shop_subject(
    shop_id: UUID,
    binding_id: UUID,
    payload: UnbindShopSubjectRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    subject_protector: SubjectProtectorDependency,
) -> SuccessResponse[ShopSubjectUnboundData]:
    actor = _shop_scope(context, permission="shop.write")
    try:
        data = await PostgresShopSubjectsRepository(session, subject_protector).unbind(
            actor=actor,
            shop_id=shop_id,
            binding_id=binding_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{shop_id}/files",
    response_model=SuccessResponse[ResourceFilesData],
    summary="查询商铺图片档案",
)
async def list_shop_files(
    shop_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> SuccessResponse[ResourceFilesData]:
    actor = _shop_scope(context, permission="shop.read")
    try:
        data = await PostgresFileRepository(session, storage).list_shop_files(
            actor=actor,
            shop_id=shop_id,
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{shop_id}/files",
    status_code=status.HTTP_201_CREATED,
    response_model=SuccessResponse[UploadedFileData],
    summary="上传并绑定商铺图片",
)
async def upload_shop_file(
    shop_id: UUID,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
    limiter: RateLimiterDependency,
    file: Annotated[UploadFile, File()],
    sort_order: Annotated[int, Form(ge=0, le=999)] = 0,
) -> SuccessResponse[UploadedFileData]:
    actor = _shop_scope(context, permission="shop.write")
    await enforce_rate_limit(
        limiter,
        action="shop.file_upload.user",
        identifier=str(context.session_record.user_id),
        policy=RateLimitPolicy(
            maximum=get_settings().rate_limit_upload_max,
            window=timedelta(minutes=10),
        ),
    )
    content = await file.read(MAX_FILE_BYTES + 1)
    await file.close()
    try:
        data = await PostgresFileRepository(session, storage).upload_shop_image(
            actor=actor,
            shop_id=shop_id,
            original_name=file.filename or "shop-image",
            content_type=file.content_type or "application/octet-stream",
            content=content,
            sort_order=sort_order,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{shop_id}/files/{file_id}/content",
    response_class=Response,
    summary="授权读取商铺图片内容",
)
async def get_shop_file_content(
    shop_id: UUID,
    file_id: UUID,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> Response:
    actor = _shop_scope(context, permission="shop.read")
    try:
        file_record = await PostgresFileRepository(session, storage).get_shop_file(
            actor=actor,
            shop_id=shop_id,
            file_id=file_id,
        )
        content = storage.load(file_record.object_key)
    except Exception as error:
        _raise_shop_error(error)
    return Response(content=content, media_type=file_record.content_type)


@router.delete(
    "/{shop_id}/files/{binding_id}",
    response_model=SuccessResponse[FileUnboundData],
    summary="解绑商铺图片并保留文件历史",
)
async def unbind_shop_file(
    shop_id: UUID,
    binding_id: UUID,
    payload: UnbindFileRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    storage: FileStorageDependency,
) -> SuccessResponse[FileUnboundData]:
    actor = _shop_scope(context, permission="shop.write")
    try:
        data = await PostgresFileRepository(session, storage).unbind_shop_file(
            actor=actor,
            shop_id=shop_id,
            binding_id=binding_id,
            version=payload.version,
            reason=payload.reason,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.patch(
    "/{shop_id}",
    response_model=SuccessResponse[ShopMutationData],
    summary="编辑当前小区可见商铺资料",
)
async def update_shop(
    shop_id: UUID,
    payload: UpdateShopRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: ShopProtectorDependency,
) -> SuccessResponse[ShopMutationData]:
    actor = _shop_scope(context, permission="shop.write")
    try:
        data = await PostgresShopRepository(session, protector).update(
            actor=actor,
            shop_id=shop_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.delete(
    "/{shop_id}",
    response_model=SuccessResponse[ShopDeletedData],
    summary="物理删除商铺台账",
)
async def delete_shop(
    shop_id: UUID,
    payload: DeleteShopRequest,
    request: Request,
    idempotency_key: IdempotencyKey,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    protector: ShopProtectorDependency,
) -> SuccessResponse[ShopDeletedData]:
    actor = _shop_scope(context, permission="shop.delete")
    try:
        data = await PostgresShopRepository(session, protector).delete(
            actor=actor,
            shop_id=shop_id,
            payload=payload,
            idempotency_key=idempotency_key,
            request_id=get_request_id(request),
            now=datetime.now(UTC),
        )
    except Exception as error:
        _raise_shop_error(error)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
