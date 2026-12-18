import ipaddress
import logging
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import SecretStr
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.business_clock import BusinessClockSnapshot, get_business_clock
from app.core.config import get_settings
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.identity.repository import (
    IdentityRepository,
    PrivacyConsentRepository,
    ScopeAccessRepository,
    ScopeGrant,
    SessionRepository,
)
from app.domains.identity.schemas import (
    AvailableScopeData,
    BindSessionScopeRequest,
    LogoutData,
    RefreshSessionRequest,
    SessionSummaryData,
    SessionTokensData,
    WechatLoginData,
    WechatLoginRequest,
)
from app.domains.identity.security import (
    IdentityProtector,
    SecurityConfigurationError,
    SessionTokenManager,
    build_identity_protector,
    build_session_token_manager,
)
from app.domains.identity.session_service import (
    IdentityAccountUnavailableError,
    IdentitySessionService,
)
from app.domains.subscriptions.schemas import CurrentEntitlementsData
from app.domains.subscriptions.service import (
    CurrentSubscriptionNotFoundError,
    SubscriptionQueryService,
)
from app.infrastructure.database import get_session
from app.infrastructure.rate_limit import (
    RateLimiterDependency,
    RateLimitPolicy,
    enforce_rate_limit,
    request_network_identifier,
)
from app.infrastructure.wechat import (
    DevelopmentWechatAuthProvider,
    MockWechatAuthProvider,
    WechatAuthProvider,
    WechatCodeRejectedError,
    WechatProviderUnavailableError,
    get_wechat_auth_provider,
)
from app.models.identity_organization import Session
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()
logger = logging.getLogger(__name__)


def get_identity_protector() -> IdentityProtector:
    try:
        return build_identity_protector(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="认证服务安全配置不可用",
        ) from error


def get_session_token_manager() -> SessionTokenManager:
    try:
        return build_session_token_manager(get_settings())
    except SecurityConfigurationError as error:
        raise AppError(
            status_code=500,
            code=ErrorCode.INTERNAL_ERROR,
            message="认证服务安全配置不可用",
        ) from error


SessionDependency = Annotated[AsyncSession, Depends(get_session)]
ProviderDependency = Annotated[WechatAuthProvider, Depends(get_wechat_auth_provider)]
ProtectorDependency = Annotated[IdentityProtector, Depends(get_identity_protector)]
TokenManagerDependency = Annotated[SessionTokenManager, Depends(get_session_token_manager)]


@dataclass(frozen=True)
class AuthenticatedSessionContext:
    session_record: Session
    grant: ScopeGrant | None
    entitlements: CurrentEntitlementsData | None = None
    business_time: BusinessClockSnapshot | None = None


def auth_required() -> AppError:
    return AppError(
        status_code=401,
        code=ErrorCode.AUTH_REQUIRED,
        message="会话无效或已过期",
        headers={"WWW-Authenticate": "Bearer"},
    )


def require_business_time(
    context: AuthenticatedSessionContext,
) -> BusinessClockSnapshot:
    if context.business_time is None:
        raise auth_required()
    return context.business_time


async def get_authenticated_session(
    request: Request,
    session: SessionDependency,
    token_manager: TokenManagerDependency,
) -> AuthenticatedSessionContext:
    authorization = request.headers.get("Authorization", "")
    scheme, _, raw_token = authorization.partition(" ")
    if scheme.lower() != "bearer" or not raw_token:
        raise auth_required()

    checked_at = datetime.now(UTC)
    session_repository = SessionRepository(session, token_manager)
    session_record = await session_repository.find_active_by_access_token(
        SecretStr(raw_token),
        now=checked_at,
    )
    if session_record is None:
        raise auth_required()

    grant = None
    entitlements = None
    business_time = None
    if session_record.tenant_id is not None and session_record.community_id is not None:
        grant = await ScopeAccessRepository(session).resolve(
            user_id=session_record.user_id,
            tenant_id=session_record.tenant_id,
            community_id=session_record.community_id,
        )
        if grant is None:
            raise auth_required()
        business_time = get_business_clock().snapshot(grant.community_timezone)
        try:
            entitlements = await SubscriptionQueryService(session).current_entitlements(
                tenant_id=session_record.tenant_id,
                now=checked_at,
            )
        except CurrentSubscriptionNotFoundError:
            entitlements = None
    return AuthenticatedSessionContext(
        session_record=session_record,
        grant=grant,
        entitlements=entitlements,
        business_time=business_time,
    )


AuthenticatedSessionDependency = Annotated[
    AuthenticatedSessionContext,
    Depends(get_authenticated_session),
]


@router.post(
    "/wechat/login",
    response_model=SuccessResponse[WechatLoginData],
    summary="微信临时 code 登录并签发初始会话",
)
async def wechat_login(
    payload: WechatLoginRequest,
    request: Request,
    session: SessionDependency,
    provider: ProviderDependency,
    protector: ProtectorDependency,
    token_manager: TokenManagerDependency,
    limiter: RateLimiterDependency,
) -> SuccessResponse[WechatLoginData]:
    settings = get_settings()
    if isinstance(provider, DevelopmentWechatAuthProvider):
        client_identifier = request_network_identifier(request)
        try:
            is_loopback = ipaddress.ip_address(client_identifier).is_loopback
        except ValueError:
            is_loopback = client_identifier == "localhost"
        if not is_loopback:
            raise AppError(
                status_code=403,
                code=ErrorCode.PERMISSION_DENIED,
                message="开发身份登录仅允许本机访问",
            )
    await enforce_rate_limit(
        limiter,
        action="auth.wechat_login.ip",
        identifier=request_network_identifier(request),
        policy=RateLimitPolicy(
            maximum=settings.rate_limit_login_max,
            window=timedelta(minutes=1),
        ),
    )
    try:
        identity = await provider.exchange_code(payload.code)
    except WechatCodeRejectedError as error:
        raise AppError(
            status_code=400,
            code=ErrorCode.VALIDATION_ERROR,
            message="微信登录凭证无效或已使用",
        ) from error
    except WechatProviderUnavailableError as error:
        raise AppError(
            status_code=502,
            code=ErrorCode.UPSTREAM_UNAVAILABLE,
            message="微信登录服务暂时不可用",
        ) from error

    identity_repository = IdentityRepository(session, protector)
    session_repository = SessionRepository(session, token_manager)
    consent_repository = PrivacyConsentRepository(session)
    service = IdentitySessionService(identity_repository, session_repository, token_manager)

    try:
        async with session.begin():
            user = await service.resolve_active_user(identity)
            await consent_repository.get_or_create(
                user_id=user.id,
                consent=payload.privacy_consent,
                request_id=get_request_id(request),
                source=(
                    "h5_development"
                    if isinstance(provider, DevelopmentWechatAuthProvider)
                    else "wechat_test_mock"
                    if isinstance(provider, MockWechatAuthProvider)
                    else "wechat_miniapp"
                ),
            )
            issued = await service.issue_unscoped_session(user)
    except IdentityAccountUnavailableError as error:
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="账号当前不可登录",
        ) from error

    if isinstance(provider, DevelopmentWechatAuthProvider):
        logger.info(
            "Security event action=auth.dev_login request_id=%s user_id=%s",
            get_request_id(request),
            user.id,
        )

    return SuccessResponse(
        data=WechatLoginData(
            access_token=issued.tokens.access_token.get_secret_value(),
            refresh_token=issued.tokens.refresh_token.get_secret_value(),
            expires_at=issued.tokens.expires_at,
            refresh_expires_at=issued.tokens.refresh_expires_at,
            user={
                "id": user.id,
                "status": user.status,
                "requires_onboarding": user.default_tenant_id is None,
            },
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


def build_session_summary(
    session_record: Session,
    grant: ScopeGrant | None,
    business_time: BusinessClockSnapshot | None = None,
) -> SessionSummaryData:
    if grant is not None and business_time is None:
        business_time = get_business_clock().snapshot(grant.community_timezone)
    return SessionSummaryData(
        session_id=session_record.id,
        user_id=session_record.user_id,
        tenant_id=session_record.tenant_id,
        community_id=session_record.community_id,
        community_timezone=(business_time.timezone_name if business_time else None),
        business_date=(business_time.business_date if business_time else None),
        business_year=(business_time.business_year if business_time else None),
        role_codes=list(grant.role_codes) if grant else [],
        permissions=sorted(grant.permissions) if grant else [],
        expires_at=session_record.expires_at,
    )


@router.get("/session", response_model=SuccessResponse[SessionSummaryData])
async def current_session(
    request: Request,
    context: AuthenticatedSessionDependency,
) -> SuccessResponse[SessionSummaryData]:
    return SuccessResponse(
        data=build_session_summary(
            context.session_record,
            context.grant,
            context.business_time,
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.get(
    "/session/scopes",
    response_model=SuccessResponse[list[AvailableScopeData]],
    summary="查询当前用户可绑定的租户和小区作用域",
)
async def available_session_scopes(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[list[AvailableScopeData]]:
    available = await ScopeAccessRepository(session).list_available(
        user_id=context.session_record.user_id
    )
    return SuccessResponse(
        data=[
            AvailableScopeData(
                tenant_id=item.tenant_id,
                tenant_name=item.tenant_name,
                community_id=item.community_id,
                community_name=item.community_name,
                community_timezone=item.community_timezone,
                role_codes=list(item.role_codes),
                permissions=sorted(item.permissions),
            )
            for item in available
        ],
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.post("/session/scope", response_model=SuccessResponse[SessionSummaryData])
async def bind_session_scope(
    payload: BindSessionScopeRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    token_manager: TokenManagerDependency,
) -> SuccessResponse[SessionSummaryData]:
    grant = await ScopeAccessRepository(session).resolve(
        user_id=context.session_record.user_id,
        tenant_id=payload.tenant_id,
        community_id=payload.community_id,
    )
    if grant is None:
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="没有该租户或小区的有效成员权限",
        )
    repository = SessionRepository(session, token_manager)
    await repository.bind_scope(
        context.session_record,
        tenant_id=payload.tenant_id,
        community_id=payload.community_id,
    )
    await session.commit()
    business_time = get_business_clock().snapshot(grant.community_timezone)
    return SuccessResponse(
        data=build_session_summary(context.session_record, grant, business_time),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.post("/refresh", response_model=SuccessResponse[SessionTokensData])
async def refresh_session(
    payload: RefreshSessionRequest,
    request: Request,
    session: SessionDependency,
    token_manager: TokenManagerDependency,
    protector: ProtectorDependency,
    limiter: RateLimiterDependency,
) -> SuccessResponse[SessionTokensData]:
    settings = get_settings()
    network_identifier = request_network_identifier(request)
    await enforce_rate_limit(
        limiter,
        action="auth.refresh.ip",
        identifier=network_identifier,
        policy=RateLimitPolicy(
            maximum=settings.rate_limit_refresh_max,
            window=timedelta(minutes=1),
        ),
    )
    await enforce_rate_limit(
        limiter,
        action="auth.refresh.token",
        identifier=payload.refresh_token,
        policy=RateLimitPolicy(
            maximum=settings.rate_limit_refresh_token_max,
            window=timedelta(minutes=1),
        ),
    )
    repository = SessionRepository(session, token_manager)
    now = datetime.now(UTC)
    current = await repository.find_active_by_refresh_token(
        SecretStr(payload.refresh_token),
        now=now,
    )
    if current is None:
        raise auth_required()

    grant = None
    business_time = None
    if current.tenant_id is not None and current.community_id is not None:
        grant = await ScopeAccessRepository(session).resolve(
            user_id=current.user_id,
            tenant_id=current.tenant_id,
            community_id=current.community_id,
        )
        if grant is None:
            await repository.revoke(current, now=now)
            await session.commit()
            raise auth_required()
        business_time = get_business_clock().snapshot(grant.community_timezone)

    service = IdentitySessionService(
        IdentityRepository(session, protector),
        repository,
        token_manager,
    )
    issued = await service.rotate(current, now=now)
    replacement = await session.get(Session, issued.session_id)
    if replacement is None:
        raise RuntimeError("replacement session was not persisted")
    await session.commit()
    return SuccessResponse(
        data=SessionTokensData(
            access_token=issued.tokens.access_token.get_secret_value(),
            refresh_token=issued.tokens.refresh_token.get_secret_value(),
            expires_at=issued.tokens.expires_at,
            refresh_expires_at=issued.tokens.refresh_expires_at,
            session=build_session_summary(replacement, grant, business_time),
        ),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )


@router.post("/logout", response_model=SuccessResponse[LogoutData])
async def logout(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    token_manager: TokenManagerDependency,
) -> SuccessResponse[LogoutData]:
    await SessionRepository(session, token_manager).revoke(
        context.session_record,
        now=datetime.now(UTC),
    )
    await session.commit()
    return SuccessResponse(
        data=LogoutData(status="logged_out"),
        meta=ResponseMeta(request_id=get_request_id(request)),
    )
