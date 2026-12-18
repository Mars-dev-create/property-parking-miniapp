from fastapi import APIRouter, Request

from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.api.v1.vehicles import VehicleProtectorDependency
from app.core.errors import AppError, ErrorCode
from app.core.request_context import get_request_id
from app.domains.authorization import AuthorizationRequirement, authorize_context
from app.domains.resident.postgres_repository import (
    PostgresResidentRepository,
    ResidentActorScope,
    ResidentIdentityNotFoundError,
)
from app.domains.resident.schemas import ResidentDashboardData
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def _entitlement_available(context: AuthenticatedSessionDependency, code: str) -> bool:
    if context.entitlements is None:
        return False
    return any(item.code == code and item.available for item in context.entitlements.entitlements)


@router.get(
    "/dashboard",
    response_model=SuccessResponse[ResidentDashboardData],
    summary="查询当前业主本人多资产只读工作台",
)
async def resident_dashboard(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    vehicle_protector: VehicleProtectorDependency,
) -> SuccessResponse[ResidentDashboardData]:
    authorization = authorize_context(
        context,
        AuthorizationRequirement(
            permission="building.read",
            operation_name="业主本人资产工作台",
            entitlement_code="building.enabled",
        ),
    )
    if context.grant is None or "RESIDENT" not in context.grant.role_codes:
        raise AppError(
            status_code=403,
            code=ErrorCode.PERMISSION_DENIED,
            message="只有已核验的业主账号可以访问本人资产工作台",
        )
    try:
        data = await PostgresResidentRepository(session, vehicle_protector).dashboard(
            actor=ResidentActorScope(
                user_id=authorization.user_id,
                tenant_id=authorization.tenant_id,
                community_id=authorization.community_id,
                shop_available=_entitlement_available(context, "shop.enabled"),
                parking_available=_entitlement_available(context, "parking.enabled"),
            )
        )
    except ResidentIdentityNotFoundError as error:
        raise AppError(
            status_code=404,
            code=ErrorCode.RESOURCE_NOT_FOUND,
            message="当前账号尚未核验业主身份",
        ) from error
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
