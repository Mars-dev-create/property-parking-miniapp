from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Query, Request

from app.api.dependencies import IdempotencyKey
from app.api.v1.auth import AuthenticatedSessionDependency, SessionDependency
from app.api.v1.parking import _parking_scope
from app.core.request_context import get_request_id
from app.domains.parking_map.schemas import (
    ConfirmCrossFloorCopyRequest,
    CreateParkingMapRequest,
    CrossFloorCopyPreviewData,
    CrossFloorCopyPreviewRequest,
    CrossFloorCopyResultData,
    ParkingMapBindingValidationData,
    ParkingMapSummaryData,
    ParkingMapValidationData,
    ParkingMapVersionData,
    ParkingMapVersionSummaryData,
    SaveParkingMapDocumentRequest,
    ValidateParkingMapBindingsRequest,
    ValidateParkingMapDocumentRequest,
)
from app.domains.parking_map.service import ParkingMapService
from app.schemas.envelope import ResponseMeta, SuccessResponse

router = APIRouter()


def service(session: SessionDependency, actor, request: Request) -> ParkingMapService:
    return ParkingMapService(session, actor, get_request_id(request))


@router.get("", response_model=SuccessResponse[list[ParkingMapSummaryData]])
async def list_maps(
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    ledger_id: UUID,
    floor_no: Annotated[str | None, Query(max_length=32)] = None,
    zone_code: Annotated[str | None, Query(max_length=32)] = None,
) -> SuccessResponse[list[ParkingMapSummaryData]]:
    actor = _parking_scope(context, permission="parking.read")
    data = await service(session, actor, request).list_maps(
        ledger_id=ledger_id,
        floor_no=floor_no,
        zone_code=zone_code,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post("", response_model=SuccessResponse[ParkingMapSummaryData])
async def create_map(
    payload: CreateParkingMapRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    idempotency_key: IdempotencyKey,
) -> SuccessResponse[ParkingMapSummaryData]:
    actor = _parking_scope(context, permission="parking.write", require_all_resources=True)
    data, _ = await service(session, actor, request).create(
        payload,
        idempotency_key=idempotency_key,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get("/{map_id}", response_model=SuccessResponse[ParkingMapSummaryData])
async def get_map(
    map_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingMapSummaryData]:
    actor = _parking_scope(context, permission="parking.read")
    data = await service(session, actor, request).get(map_id)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.put("/{map_id}/document", response_model=SuccessResponse[ParkingMapVersionData])
async def save_map_document(
    map_id: UUID,
    payload: SaveParkingMapDocumentRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    idempotency_key: IdempotencyKey,
) -> SuccessResponse[ParkingMapVersionData]:
    actor = _parking_scope(context, permission="parking.write")
    data, _ = await service(session, actor, request).save_document(
        map_id,
        payload,
        idempotency_key=idempotency_key,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post("/{map_id}/validate", response_model=SuccessResponse[ParkingMapValidationData])
async def validate_parking_map_document(
    map_id: UUID,
    payload: ValidateParkingMapDocumentRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingMapValidationData]:
    actor = _parking_scope(context, permission="parking.read")
    data = await service(session, actor, request).validate_document(map_id, payload)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{map_id}/bindings/validate",
    response_model=SuccessResponse[ParkingMapBindingValidationData],
)
async def validate_bindings(
    map_id: UUID,
    payload: ValidateParkingMapBindingsRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingMapBindingValidationData]:
    actor = _parking_scope(context, permission="parking.read")
    data = await service(session, actor, request).validate_bindings(map_id, payload)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{map_id}/cross-floor-copy/preview",
    response_model=SuccessResponse[CrossFloorCopyPreviewData],
)
async def preview_cross_floor_copy(
    map_id: UUID,
    payload: CrossFloorCopyPreviewRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[CrossFloorCopyPreviewData]:
    actor = _parking_scope(context, permission="parking.read")
    data = await service(session, actor, request).preview_cross_floor_copy(map_id, payload)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.post(
    "/{map_id}/cross-floor-copy/confirm",
    response_model=SuccessResponse[CrossFloorCopyResultData],
)
async def confirm_cross_floor_copy(
    map_id: UUID,
    payload: ConfirmCrossFloorCopyRequest,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
    idempotency_key: IdempotencyKey,
) -> SuccessResponse[CrossFloorCopyResultData]:
    actor = _parking_scope(context, permission="parking.write", require_all_resources=True)
    data, _ = await service(session, actor, request).confirm_cross_floor_copy(
        map_id,
        payload,
        idempotency_key=idempotency_key,
    )
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get(
    "/{map_id}/versions",
    response_model=SuccessResponse[list[ParkingMapVersionSummaryData]],
)
async def list_versions(
    map_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[list[ParkingMapVersionSummaryData]]:
    actor = _parking_scope(context, permission="parking.read")
    data = await service(session, actor, request).list_versions(map_id)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))


@router.get("/{map_id}/published", response_model=SuccessResponse[ParkingMapVersionData])
async def get_published(
    map_id: UUID,
    request: Request,
    context: AuthenticatedSessionDependency,
    session: SessionDependency,
) -> SuccessResponse[ParkingMapVersionData]:
    actor = _parking_scope(context, permission="parking.read")
    data = await service(session, actor, request).get_published(map_id)
    return SuccessResponse(data=data, meta=ResponseMeta(request_id=get_request_id(request)))
