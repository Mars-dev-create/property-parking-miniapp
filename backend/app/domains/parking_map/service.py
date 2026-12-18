import hashlib
import json
from copy import deepcopy
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.errors import AppError, ErrorCode
from app.domains.organization.resource_scope import parking_ledger_scope_condition
from app.domains.parking.postgres_repository import ParkingActorScope
from app.domains.parking_map.schemas import (
    ConfirmCrossFloorCopyRequest,
    CreateParkingMapRequest,
    CrossFloorCopyPreviewData,
    CrossFloorCopyPreviewRequest,
    CrossFloorCopyResultData,
    ParkingMapBindingValidationData,
    ParkingMapBindingValidationItemData,
    ParkingMapSummaryData,
    ParkingMapValidationData,
    ParkingMapValidationIssueData,
    ParkingMapVersionData,
    ParkingMapVersionSummaryData,
    SaveParkingMapDocumentRequest,
    ValidateParkingMapBindingsRequest,
    ValidateParkingMapDocumentRequest,
)
from app.domains.parking_map.validation import validate_professional_document
from app.models.audit_outbox import AuditLog
from app.models.parking import ParkingLedger, ParkingSpace
from app.models.parking_map import ParkingMap, ParkingMapVersion
from app.models.workspace_persistence import IdempotencyRecord

MAX_DOCUMENT_BYTES = 2 * 1024 * 1024
MAX_ELEMENTS = 500
SUPPORTED_ELEMENT_TYPES = {
    "parking-space",
    "road",
    "column",
    "wall",
    "door",
    "fence",
    "building-boundary",
    "lane-arrow",
    "ramp",
    "entrance",
    "exit",
    "elevator",
    "fire-facility",
    "equipment-room",
    "guard-booth",
    "toll-gate",
    "fire-lane",
    "no-parking-zone",
    "pedestrian-zone",
    "text",
    "legend",
    "custom-marker",
}


def canonical_request_hash(value: object) -> str:
    canonical = json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class ParkingMapService:
    def __init__(self, session: AsyncSession, actor: ParkingActorScope, request_id: str) -> None:
        self.session = session
        self.actor = actor
        self.request_id = request_id

    async def create(
        self,
        payload: CreateParkingMapRequest,
        *,
        idempotency_key: str,
    ) -> tuple[ParkingMapSummaryData, bool]:
        request_hash = canonical_request_hash(payload.model_dump(mode="json"))
        replay = await self._get_idempotent("parking-map.create", idempotency_key, request_hash)
        if replay is not None:
            return await self.get(UUID(str(replay["resource_id"]))), True
        ledger = await self._require_ledger(payload.ledger_id)
        floor_no = payload.floor_no.strip().upper()
        zone_code = payload.zone_code.strip().upper() if payload.zone_code else None
        self._validate_floor_zone(ledger, floor_no, zone_code)
        parking_map = ParkingMap(
            tenant_id=self.actor.tenant_id,
            community_id=self.actor.community_id,
            ledger_id=ledger.id,
            floor_no=floor_no,
            zone_code=zone_code,
            zone_key=zone_code or "",
            accuracy=payload.accuracy,
        )
        self.session.add(parking_map)
        try:
            await self.session.flush()
        except IntegrityError as error:
            raise AppError(
                status_code=409,
                code=ErrorCode.DUPLICATE_RESOURCE,
                message="该台账楼层和分区已经创建地图",
            ) from error
        document: dict[str, object] = {
            "schemaVersion": 1,
            "mapId": str(parking_map.id),
            "ledgerId": str(ledger.id),
            "floorNo": floor_no,
            "coordinateUnit": "meter",
            "accuracy": payload.accuracy,
            "bounds": {
                "minX": payload.bounds.min_x,
                "minY": payload.bounds.min_y,
                "maxX": payload.bounds.max_x,
                "maxY": payload.bounds.max_y,
            },
            "elements": [],
            "editorV2": {
                "schemaVersion": 2,
                "grid": {"spacing": 1, "visible": True, "snapping": True},
                "layers": [
                    {
                        "id": layer_id,
                        "name": name,
                        "visible": True,
                        "locked": False,
                        "order": order,
                    }
                    for order, (layer_id, name) in enumerate(
                        (
                            ("building", "建筑结构"),
                            ("traffic", "道路交通"),
                            ("parking", "车位"),
                            ("facility", "公共设施"),
                            ("annotation", "标注"),
                        )
                    )
                ],
                "editor": {
                    "name": f"{floor_no}{f'-{zone_code}' if zone_code else ''} 车库地图",
                    "sceneType": "ground"
                    if floor_no.upper() in {"G", "GROUND", "1F"}
                    else "underground",
                    "calibrated": payload.accuracy != "visual",
                },
                "elementMetadata": {},
            },
            "updatedAt": datetime.now(UTC).isoformat(),
        }
        if zone_code:
            document["zoneCode"] = zone_code
        version = ParkingMapVersion(
            tenant_id=self.actor.tenant_id,
            community_id=self.actor.community_id,
            map_id=parking_map.id,
            version_no=1,
            document=document,
            document_hash=canonical_request_hash(document),
            published_at=datetime.now(UTC),
            published_by=self.actor.user_id,
        )
        self.session.add(version)
        await self.session.flush()
        parking_map.current_published_version_id = version.id
        self._save_idempotent(
            "parking-map.create",
            idempotency_key,
            request_hash,
            {"resource_id": str(parking_map.id)},
        )
        self._audit(
            "parking-map.create",
            parking_map.id,
            None,
            {"ledger_id": str(ledger.id), "floor_no": floor_no, "zone_code": zone_code},
        )
        await self.session.commit()
        return await self._summary(parking_map), False

    async def get(self, map_id: UUID) -> ParkingMapSummaryData:
        parking_map = await self._require_map(map_id)
        return await self._summary(parking_map)

    async def list_maps(
        self,
        *,
        ledger_id: UUID,
        floor_no: str | None,
        zone_code: str | None,
    ) -> list[ParkingMapSummaryData]:
        filters = [
            ParkingMap.tenant_id == self.actor.tenant_id,
            ParkingMap.community_id == self.actor.community_id,
            ParkingMap.ledger_id == ledger_id,
            parking_ledger_scope_condition(self.actor.resource_scope, ParkingMap.ledger_id),
        ]
        if floor_no:
            filters.append(ParkingMap.floor_no == floor_no.strip().upper())
        if zone_code:
            filters.append(ParkingMap.zone_code == zone_code.strip().upper())
        maps = list(
            await self.session.scalars(
                select(ParkingMap)
                .where(*filters)
                .order_by(ParkingMap.floor_no, ParkingMap.zone_key, ParkingMap.id)
            )
        )
        return [await self._summary(parking_map) for parking_map in maps]

    async def validate_document(
        self,
        map_id: UUID,
        payload: ValidateParkingMapDocumentRequest,
    ) -> ParkingMapValidationData:
        parking_map = await self._require_map(map_id)
        self._validate_document(parking_map, payload.document)
        return await self._validation_data(parking_map, payload.document)

    async def validate_bindings(
        self,
        map_id: UUID,
        payload: ValidateParkingMapBindingsRequest,
    ) -> ParkingMapBindingValidationData:
        parking_map = await self._require_map(map_id)
        self._validate_document(parking_map, payload.document)
        return await self._binding_validation(parking_map, payload.document)

    async def save_document(
        self,
        map_id: UUID,
        payload: SaveParkingMapDocumentRequest,
        *,
        idempotency_key: str | UUID,
    ) -> tuple[ParkingMapVersionData, bool]:
        request_hash = canonical_request_hash(
            {"map_id": str(map_id), **payload.model_dump(mode="json")}
        )
        action = f"parking-map.document.save:{map_id}"
        replay = await self._get_idempotent(action, idempotency_key, request_hash)
        if replay is not None:
            return ParkingMapVersionData.model_validate(replay), True
        parking_map = await self._require_map(map_id, for_update=True)
        latest_version_no = await self._latest_version_no(map_id)
        self._check_version(latest_version_no, payload.expected_version)
        self._validate_document(parking_map, payload.document)
        validation = await self._validation_data(parking_map, payload.document)
        if validation.errors:
            raise self._document_error(validation.errors)
        document_hash = canonical_request_hash(payload.document)
        version = ParkingMapVersion(
            tenant_id=self.actor.tenant_id,
            community_id=self.actor.community_id,
            map_id=map_id,
            version_no=latest_version_no + 1,
            document=payload.document,
            document_hash=document_hash,
            published_at=datetime.now(UTC),
            published_by=self.actor.user_id,
        )
        self.session.add(version)
        await self.session.flush()
        parking_map.current_published_version_id = version.id
        self._audit(
            "parking-map.document.save",
            parking_map.id,
            None,
            {
                "version_id": str(version.id),
                "version_no": version.version_no,
                "document_hash": document_hash,
            },
        )
        data = self._version_data(version)
        self._save_idempotent(action, idempotency_key, request_hash, data.model_dump(mode="json"))
        await self.session.commit()
        return data, False

    async def list_versions(self, map_id: UUID) -> list[ParkingMapVersionSummaryData]:
        await self._require_map(map_id)
        versions = await self.session.scalars(
            select(ParkingMapVersion)
            .where(ParkingMapVersion.map_id == map_id)
            .order_by(ParkingMapVersion.version_no.desc())
        )
        return [self._version_summary(version) for version in versions]

    async def get_version(self, version_id: UUID) -> ParkingMapVersionData:
        version = await self.session.scalar(
            select(ParkingMapVersion).where(
                ParkingMapVersion.id == version_id,
                ParkingMapVersion.tenant_id == self.actor.tenant_id,
                ParkingMapVersion.community_id == self.actor.community_id,
            )
        )
        if version is None:
            raise self._not_found("地图版本不存在或不属于当前小区")
        return self._version_data(version)

    async def get_published(self, map_id: UUID) -> ParkingMapVersionData:
        parking_map = await self._require_map(map_id)
        version = await self._require_current_version(parking_map)
        return self._version_data(version)

    async def preview_cross_floor_copy(
        self,
        map_id: UUID,
        payload: CrossFloorCopyPreviewRequest,
    ) -> CrossFloorCopyPreviewData:
        source_map = await self._require_map(map_id)
        source_version = await self._require_current_version(source_map)
        self._check_version(source_version.version_no, payload.expected_source_version)
        ledger = await self._require_ledger(source_map.ledger_id)
        target_floor_no = payload.target_floor_no.strip().upper()
        target_zone_code = (
            payload.target_zone_code.strip().upper() if payload.target_zone_code else None
        )
        self._validate_floor_zone(ledger, target_floor_no, target_zone_code)
        target_map = await self._find_target_map(
            source_map.ledger_id,
            target_floor_no,
            target_zone_code,
        )
        target_version_no = await self._latest_version_no(target_map.id) if target_map else None
        return await self._cross_floor_preview_data(
            source_map,
            source_version,
            target_floor_no,
            target_zone_code,
            target_map,
            target_version_no,
        )

    async def confirm_cross_floor_copy(
        self,
        map_id: UUID,
        payload: ConfirmCrossFloorCopyRequest,
        *,
        idempotency_key: str,
    ) -> tuple[CrossFloorCopyResultData, bool]:
        request_hash = canonical_request_hash(
            {"source_map_id": str(map_id), **payload.model_dump(mode="json")}
        )
        action = f"parking-map.copy:{map_id}"
        replay = await self._get_idempotent(action, idempotency_key, request_hash)
        if replay is not None:
            target_map_id = UUID(str(replay["target_map_id"]))
            version_id = UUID(str(replay["version_id"]))
            return CrossFloorCopyResultData(
                map=await self.get(target_map_id),
                version=await self.get_version(version_id),
            ), True

        source_map = await self._require_map(map_id, for_update=True)
        source_version = await self._require_current_version(source_map, for_update=True)
        self._check_version(source_version.version_no, payload.expected_source_version)
        ledger = await self._require_ledger(source_map.ledger_id)
        target_floor_no = payload.target_floor_no.strip().upper()
        target_zone_code = (
            payload.target_zone_code.strip().upper() if payload.target_zone_code else None
        )
        self._validate_floor_zone(ledger, target_floor_no, target_zone_code)
        target_map = await self._find_target_map(
            source_map.ledger_id,
            target_floor_no,
            target_zone_code,
            for_update=True,
        )
        target_version_no = (
            await self._latest_version_no(target_map.id, for_update=True) if target_map else None
        )
        preview = await self._cross_floor_preview_data(
            source_map,
            source_version,
            target_floor_no,
            target_zone_code,
            target_map,
            target_version_no,
        )
        if preview.preview_hash != payload.preview_hash:
            raise AppError(
                status_code=409,
                code=ErrorCode.VERSION_CONFLICT,
                message="跨楼层复制预览已失效，请重新生成预览",
                details={
                    "expected_preview_hash": payload.preview_hash,
                    "current_preview_hash": preview.preview_hash,
                },
            )
        if not preview.can_confirm:
            raise self._document_error(preview.errors)
        if target_map is None and payload.expected_target_version is not None:
            raise AppError(
                status_code=409,
                code=ErrorCode.VERSION_CONFLICT,
                message="目标楼层地图状态已变化，请重新生成预览",
            )
        if target_map is not None:
            if payload.expected_target_version is None:
                raise AppError(
                    status_code=409,
                    code=ErrorCode.VERSION_CONFLICT,
                    message="目标楼层已有地图版本，请重新生成预览",
                    details={"current_version": target_version_no},
                )
            self._check_version(target_version_no or 0, payload.expected_target_version)

        if target_map is None:
            target_map = ParkingMap(
                tenant_id=self.actor.tenant_id,
                community_id=self.actor.community_id,
                ledger_id=source_map.ledger_id,
                floor_no=target_floor_no,
                zone_code=target_zone_code,
                zone_key=target_zone_code or "",
                accuracy=source_map.accuracy,
            )
            self.session.add(target_map)
            try:
                await self.session.flush()
            except IntegrityError as error:
                raise AppError(
                    status_code=409,
                    code=ErrorCode.VERSION_CONFLICT,
                    message="目标楼层地图已被其他成员创建，请重新生成预览",
                ) from error

        document = deepcopy(preview.document)
        document["mapId"] = str(target_map.id)
        document_hash = canonical_request_hash(document)
        version = ParkingMapVersion(
            tenant_id=self.actor.tenant_id,
            community_id=self.actor.community_id,
            map_id=target_map.id,
            version_no=(target_version_no or 0) + 1,
            document=document,
            document_hash=document_hash,
            published_at=datetime.now(UTC),
            published_by=self.actor.user_id,
        )
        self.session.add(version)
        await self.session.flush()
        target_map.current_published_version_id = version.id
        self._save_idempotent(
            action,
            idempotency_key,
            request_hash,
            {"target_map_id": str(target_map.id), "version_id": str(version.id)},
        )
        self._audit(
            "parking-map.cross-floor-copy",
            target_map.id,
            None,
            {
                "source_map_id": str(source_map.id),
                "target_floor_no": target_floor_no,
                "target_zone_code": target_zone_code,
                "version_no": version.version_no,
                "document_hash": document_hash,
            },
        )
        await self.session.commit()
        return CrossFloorCopyResultData(
            map=await self._summary(target_map),
            version=self._version_data(version),
        ), False

    async def _validation_data(
        self,
        parking_map: ParkingMap,
        document: dict[str, object],
    ) -> ParkingMapValidationData:
        issues = validate_professional_document(document, phase="edit")
        binding = await self._binding_validation(parking_map, document)
        errors = [item for item in issues if item.severity == "error"]
        warnings = [item for item in issues if item.severity == "warning"]
        return ParkingMapValidationData(
            errors=errors,
            warnings=warnings,
            binding=binding,
            can_save=not errors,
        )

    async def _binding_validation(
        self,
        parking_map: ParkingMap,
        document: dict[str, object],
    ) -> ParkingMapBindingValidationData:
        elements = document.get("elements")
        parking_elements = (
            [
                item
                for item in elements
                if isinstance(item, dict) and item.get("type") == "parking-space"
            ]
            if isinstance(elements, list)
            else []
        )
        parsed_ids: dict[str, UUID] = {}
        id_counts: dict[str, int] = {}
        for element in parking_elements:
            value = element.get("parkingSpaceId")
            if not isinstance(value, str) or not value:
                continue
            id_counts[value] = id_counts.get(value, 0) + 1
            try:
                parsed_ids[value] = UUID(value)
            except ValueError:
                continue
        spaces: dict[UUID, ParkingSpace] = {}
        if parsed_ids:
            rows = await self.session.scalars(
                select(ParkingSpace).where(
                    ParkingSpace.id.in_(list(parsed_ids.values())),
                    ParkingSpace.tenant_id == self.actor.tenant_id,
                    ParkingSpace.community_id == self.actor.community_id,
                    ParkingSpace.ledger_id == parking_map.ledger_id,
                    parking_ledger_scope_condition(
                        self.actor.resource_scope,
                        ParkingSpace.ledger_id,
                    ),
                    ParkingSpace.floor_label == parking_map.floor_no,
                    ParkingSpace.deleted_at.is_(None),
                    ParkingSpace.status == "active",
                )
            )
            spaces = {space.id: space for space in rows}
        items: list[ParkingMapBindingValidationItemData] = []
        for element in parking_elements:
            element_id = str(element.get("id", ""))
            value = element.get("parkingSpaceId")
            if not isinstance(value, str) or not value:
                items.append(
                    ParkingMapBindingValidationItemData(
                        element_id=element_id,
                        status="unmatched",
                        message="地图车位尚未绑定业务车位",
                    )
                )
                continue
            parsed_id = parsed_ids.get(value)
            if parsed_id is None:
                items.append(
                    ParkingMapBindingValidationItemData(
                        element_id=element_id,
                        status="invalid",
                        message="业务车位 ID 格式不正确",
                    )
                )
                continue
            if id_counts[value] > 1:
                items.append(
                    ParkingMapBindingValidationItemData(
                        element_id=element_id,
                        parking_space_id=parsed_id,
                        status="conflict",
                        message="同一个业务车位被多个地图图元重复绑定",
                    )
                )
                continue
            space = spaces.get(parsed_id)
            if space is None or (
                parking_map.zone_code is not None and space.zone_name != parking_map.zone_code
            ):
                items.append(
                    ParkingMapBindingValidationItemData(
                        element_id=element_id,
                        parking_space_id=parsed_id,
                        status="invalid",
                        message="业务车位不存在或不属于当前地图楼层分区",
                    )
                )
                continue
            items.append(
                ParkingMapBindingValidationItemData(
                    element_id=element_id,
                    parking_space_id=space.id,
                    space_no=space.space_no,
                    position_order=space.position_order,
                    status="bound",
                    message="业务绑定有效",
                )
            )
        counts = {
            status: sum(item.status == status for item in items)
            for status in ("bound", "unmatched", "conflict", "invalid")
        }
        return ParkingMapBindingValidationData(
            items=items,
            bound_count=counts["bound"],
            unmatched_count=counts["unmatched"],
            conflict_count=counts["conflict"],
            invalid_count=counts["invalid"],
            valid=all(item.status == "bound" for item in items),
        )

    async def _find_target_map(
        self,
        ledger_id: UUID,
        floor_no: str,
        zone_code: str | None,
        *,
        for_update: bool = False,
    ) -> ParkingMap | None:
        query = select(ParkingMap).where(
            ParkingMap.tenant_id == self.actor.tenant_id,
            ParkingMap.community_id == self.actor.community_id,
            ParkingMap.ledger_id == ledger_id,
            parking_ledger_scope_condition(self.actor.resource_scope, ParkingMap.ledger_id),
            ParkingMap.floor_no == floor_no,
            ParkingMap.zone_key == (zone_code or ""),
        )
        if for_update:
            query = query.with_for_update()
        return await self.session.scalar(query)

    async def _target_spaces(
        self,
        ledger_id: UUID,
        floor_no: str,
        zone_code: str | None,
    ) -> list[ParkingSpace]:
        filters = [
            ParkingSpace.tenant_id == self.actor.tenant_id,
            ParkingSpace.community_id == self.actor.community_id,
            ParkingSpace.ledger_id == ledger_id,
            parking_ledger_scope_condition(self.actor.resource_scope, ParkingSpace.ledger_id),
            ParkingSpace.floor_label == floor_no,
            ParkingSpace.deleted_at.is_(None),
            ParkingSpace.status == "active",
        ]
        if zone_code is not None:
            filters.append(ParkingSpace.zone_name == zone_code)
        rows = await self.session.scalars(
            select(ParkingSpace)
            .where(*filters)
            .order_by(ParkingSpace.position_order, ParkingSpace.id)
        )
        return list(rows)

    async def _cross_floor_preview_data(
        self,
        source_map: ParkingMap,
        source_version: ParkingMapVersion,
        target_floor_no: str,
        target_zone_code: str | None,
        target_map: ParkingMap | None,
        target_version_no: int | None,
    ) -> CrossFloorCopyPreviewData:
        if target_map is not None and target_map.id == source_map.id:
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="目标楼层分区不能与源地图相同",
            )
        source_issues = validate_professional_document(source_version.document, phase="edit")
        source_errors = [item for item in source_issues if item.severity == "error"]
        spaces = await self._target_spaces(
            source_map.ledger_id,
            target_floor_no,
            target_zone_code,
        )
        document, binding = self._copy_document_to_floor(
            source_version.document,
            target_map_id=str(target_map.id) if target_map else "pending-target-map",
            target_floor_no=target_floor_no,
            target_zone_code=target_zone_code,
            spaces=spaces,
        )
        binding_errors: list[ParkingMapValidationIssueData] = []
        if not binding.valid:
            invalid_items = [item for item in binding.items if item.status != "bound"]
            binding_errors.append(
                ParkingMapValidationIssueData(
                    code="TARGET_BINDING_INCOMPLETE",
                    path="elements",
                    message=f"目标楼层有 {len(invalid_items)} 个地图车位无法匹配业务车位",
                    severity="error",
                    element_ids=[item.element_id for item in invalid_items[:20]],
                )
            )
        preview_hash = canonical_request_hash(
            {
                "source_map_id": str(source_map.id),
                "source_version": source_version.version_no,
                "source_document_hash": source_version.document_hash,
                "target_map_id": str(target_map.id) if target_map else None,
                "target_version": target_version_no,
                "target_floor_no": target_floor_no,
                "target_zone_code": target_zone_code,
                "target_spaces": [
                    {"id": str(space.id), "version": space.version, "order": space.position_order}
                    for space in spaces
                ],
            }
        )
        elements = document.get("elements")
        copied_elements = elements if isinstance(elements, list) else []
        return CrossFloorCopyPreviewData(
            source_map_id=source_map.id,
            source_version=source_version.version_no,
            target_map_id=target_map.id if target_map else None,
            target_version=target_version_no,
            target_floor_no=target_floor_no,
            target_zone_code=target_zone_code,
            document=document,
            preview_hash=preview_hash,
            copied_element_count=len(copied_elements),
            copied_parking_count=sum(
                isinstance(item, dict) and item.get("type") == "parking-space"
                for item in copied_elements
            ),
            binding=binding,
            errors=[*source_errors, *binding_errors],
            warnings=[item for item in source_issues if item.severity == "warning"],
            can_confirm=not source_errors and binding.valid,
        )

    @staticmethod
    def _copy_document_to_floor(
        source: dict[str, object],
        *,
        target_map_id: str,
        target_floor_no: str,
        target_zone_code: str | None,
        spaces: list[ParkingSpace],
    ) -> tuple[dict[str, object], ParkingMapBindingValidationData]:
        document = deepcopy(source)
        document["mapId"] = target_map_id
        document["floorNo"] = target_floor_no
        if target_zone_code is None:
            document.pop("zoneCode", None)
        else:
            document["zoneCode"] = target_zone_code
        document["updatedAt"] = datetime.now(UTC).isoformat()
        extension = document.get("editorV2")
        metadata = extension.get("elementMetadata") if isinstance(extension, dict) else None
        if not isinstance(metadata, dict):
            metadata = {}
            if isinstance(extension, dict):
                extension["elementMetadata"] = metadata
        editor = extension.get("editor") if isinstance(extension, dict) else None
        if isinstance(editor, dict):
            editor["name"] = (
                f"{target_floor_no}-{target_zone_code} 车库地图"
                if target_zone_code
                else f"{target_floor_no} 车库地图"
            )
        elements = document.get("elements")
        parking_elements = (
            [
                (index, item)
                for index, item in enumerate(elements)
                if isinstance(item, dict) and item.get("type") == "parking-space"
            ]
            if isinstance(elements, list)
            else []
        )
        parking_elements.sort(
            key=lambda pair: (
                metadata.get(str(pair[1].get("id")), {}).get("positionOrder", 2**31)
                if isinstance(metadata.get(str(pair[1].get("id"))), dict)
                else 2**31,
                pair[0],
            )
        )
        items: list[ParkingMapBindingValidationItemData] = []
        for candidate_index, (_, element) in enumerate(parking_elements):
            element_id = str(element.get("id", ""))
            element.pop("parkingSpaceId", None)
            element.pop("spaceNo", None)
            element_metadata = metadata.get(element_id)
            if not isinstance(element_metadata, dict):
                element_metadata = {}
                metadata[element_id] = element_metadata
            candidate = spaces[candidate_index] if candidate_index < len(spaces) else None
            if candidate is None:
                element_metadata.pop("positionOrder", None)
                element_metadata["bindingStatus"] = "unmatched"
                items.append(
                    ParkingMapBindingValidationItemData(
                        element_id=element_id,
                        status="unmatched",
                        message="目标楼层业务车位数量不足",
                    )
                )
                continue
            element["parkingSpaceId"] = str(candidate.id)
            element["spaceNo"] = candidate.space_no
            element_metadata["positionOrder"] = candidate.position_order
            element_metadata["bindingStatus"] = "bound"
            items.append(
                ParkingMapBindingValidationItemData(
                    element_id=element_id,
                    parking_space_id=candidate.id,
                    space_no=candidate.space_no,
                    position_order=candidate.position_order,
                    status="bound",
                    message="目标业务车位匹配成功",
                )
            )
        counts = {
            status: sum(item.status == status for item in items)
            for status in ("bound", "unmatched", "conflict", "invalid")
        }
        return document, ParkingMapBindingValidationData(
            items=items,
            bound_count=counts["bound"],
            unmatched_count=counts["unmatched"],
            conflict_count=counts["conflict"],
            invalid_count=counts["invalid"],
            valid=all(item.status == "bound" for item in items),
        )

    @staticmethod
    def _document_error(issues: list[ParkingMapValidationIssueData]) -> AppError:
        return AppError(
            status_code=422,
            code=ErrorCode.BUSINESS_RULE_VIOLATION,
            message="地图文档未通过服务端校验",
            details={"issues": [item.model_dump(mode="json") for item in issues]},
        )

    async def _require_ledger(self, ledger_id: UUID) -> ParkingLedger:
        ledger = await self.session.scalar(
            select(ParkingLedger).where(
                ParkingLedger.id == ledger_id,
                ParkingLedger.tenant_id == self.actor.tenant_id,
                ParkingLedger.community_id == self.actor.community_id,
                ParkingLedger.deleted_at.is_(None),
                parking_ledger_scope_condition(self.actor.resource_scope, ParkingLedger.id),
            )
        )
        if ledger is None:
            raise self._not_found("车位台账不存在或不属于当前小区")
        return ledger

    async def _require_map(
        self,
        map_id: UUID,
        *,
        for_update: bool = False,
    ) -> ParkingMap:
        query = select(ParkingMap).where(
            ParkingMap.id == map_id,
            ParkingMap.tenant_id == self.actor.tenant_id,
            ParkingMap.community_id == self.actor.community_id,
            parking_ledger_scope_condition(self.actor.resource_scope, ParkingMap.ledger_id),
        )
        if for_update:
            query = query.with_for_update()
        parking_map = await self.session.scalar(query)
        if parking_map is None:
            raise self._not_found("车库地图不存在或不属于当前小区")
        return parking_map

    async def _require_current_version(
        self,
        parking_map: ParkingMap,
        *,
        for_update: bool = False,
    ) -> ParkingMapVersion:
        if parking_map.current_published_version_id is not None:
            query = select(ParkingMapVersion).where(
                ParkingMapVersion.id == parking_map.current_published_version_id
            )
            if for_update:
                query = query.with_for_update()
            version = await self.session.scalar(query)
            if version is None:
                raise self._not_found("地图当前版本不存在")
            return version
        query = (
            select(ParkingMapVersion)
            .where(ParkingMapVersion.map_id == parking_map.id)
            .order_by(ParkingMapVersion.version_no.desc())
            .limit(1)
        )
        if for_update:
            query = query.with_for_update()
        version = await self.session.scalar(query)
        if version is None:
            raise self._not_found("地图尚未保存任何版本")
        return version

    async def _latest_version_no(self, map_id: UUID, *, for_update: bool = False) -> int:
        query = select(func.max(ParkingMapVersion.version_no)).where(
            ParkingMapVersion.map_id == map_id
        )
        if for_update:
            query = query.with_for_update()
        return int(await self.session.scalar(query) or 0)

    @staticmethod
    def _validate_floor_zone(
        ledger: ParkingLedger,
        floor_no: str,
        zone_code: str | None,
    ) -> None:
        generation = ledger.generation_config_json
        rules = generation.get("rules") if isinstance(generation, dict) else None
        segments = rules.get("segments", []) if isinstance(rules, dict) else []
        explicit_spaces = (
            generation.get("explicit_spaces", []) if isinstance(generation, dict) else []
        )
        floors = {
            str(item.get("floor_label"))
            for item in segments
            if isinstance(item, dict) and item.get("floor_label") is not None
        }
        floors.update(
            str(item.get("floor_label"))
            for item in explicit_spaces
            if isinstance(item, dict) and item.get("floor_label") is not None
        )
        zones = {
            str(item.get("zone_name"))
            for item in segments
            if isinstance(item, dict) and item.get("zone_name") is not None
        }
        zones.update(
            str(item.get("zone_name"))
            for item in explicit_spaces
            if isinstance(item, dict) and item.get("zone_name") is not None
        )
        if floor_no not in floors:
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图楼层不在车位台账配置中",
            )
        if zone_code is not None and zone_code not in zones:
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图分区不在车位台账配置中",
            )

    @staticmethod
    def _validate_document(parking_map: ParkingMap, document: dict[str, object]) -> None:
        serialized = json.dumps(document, ensure_ascii=False, separators=(",", ":"))
        if len(serialized.encode("utf-8")) > MAX_DOCUMENT_BYTES:
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图文档超过 2MB 限制",
            )
        required = {
            "schemaVersion": 1,
            "mapId": str(parking_map.id),
            "ledgerId": str(parking_map.ledger_id),
            "coordinateUnit": "meter",
        }
        if any(document.get(key) != value for key, value in required.items()):
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图文档版本、地图、台账或坐标单位不匹配",
            )
        bounds = document.get("bounds")
        if not isinstance(bounds, dict):
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图文档缺少有效边界",
            )
        try:
            min_x = float(bounds["minX"])
            min_y = float(bounds["minY"])
            max_x = float(bounds["maxX"])
            max_y = float(bounds["maxY"])
        except (KeyError, TypeError, ValueError) as error:
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图边界格式不正确",
            ) from error
        if max_x <= min_x or max_y <= min_y:
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图边界必须具有正宽度和高度",
            )
        elements = document.get("elements")
        if not isinstance(elements, list) or len(elements) > MAX_ELEMENTS:
            raise AppError(
                status_code=422,
                code=ErrorCode.BUSINESS_RULE_VIOLATION,
                message="地图图元必须是数组且不能超过 500 个",
            )
        element_ids: set[str] = set()
        for element in elements:
            if not isinstance(element, dict):
                raise AppError(
                    status_code=422,
                    code=ErrorCode.BUSINESS_RULE_VIOLATION,
                    message="地图图元格式不正确",
                )
            element_id = str(element.get("id", ""))
            if not element_id or element_id in element_ids:
                raise AppError(
                    status_code=422,
                    code=ErrorCode.BUSINESS_RULE_VIOLATION,
                    message="地图图元 ID 不能为空或重复",
                )
            if element.get("type") not in SUPPORTED_ELEMENT_TYPES:
                raise AppError(
                    status_code=422,
                    code=ErrorCode.BUSINESS_RULE_VIOLATION,
                    message="地图包含不支持的图元类型",
                )
            element_ids.add(element_id)

    @staticmethod
    def _check_version(current: int, expected: int) -> None:
        if current != expected:
            raise AppError(
                status_code=409,
                code=ErrorCode.VERSION_CONFLICT,
                message="地图已被其他成员保存新版本，请重新载入",
                details={"expected_version": expected, "current_version": current},
            )

    async def _get_idempotent(
        self,
        action: str,
        key: str | UUID,
        request_hash: str,
    ) -> dict[str, object] | None:
        record = await self.session.scalar(
            select(IdempotencyRecord).where(
                IdempotencyRecord.tenant_id == self.actor.tenant_id,
                IdempotencyRecord.user_id == self.actor.user_id,
                IdempotencyRecord.action == action,
                IdempotencyRecord.idempotency_key == UUID(str(key)),
            )
        )
        if record is None:
            return None
        if record.request_fingerprint != request_hash:
            raise AppError(
                status_code=409,
                code=ErrorCode.STATE_CONFLICT,
                message="同一幂等键不能用于不同的地图请求",
            )
        if record.status != "succeeded":
            raise AppError(
                status_code=409,
                code=ErrorCode.STATE_CONFLICT,
                message="相同地图请求正在处理中，请稍后重试",
            )
        return record.response_json

    def _save_idempotent(
        self,
        action: str,
        key: str | UUID,
        request_hash: str,
        response: dict[str, object],
    ) -> None:
        self.session.add(
            IdempotencyRecord(
                id=uuid4(),
                tenant_id=self.actor.tenant_id,
                user_id=self.actor.user_id,
                action=action,
                idempotency_key=UUID(str(key)),
                request_fingerprint=request_hash,
                status="succeeded",
                response_json=response,
                expires_at=datetime.now(UTC) + timedelta(days=1),
                completed_at=datetime.now(UTC),
            )
        )

    def _audit(
        self,
        action: str,
        resource_id: UUID,
        before: dict[str, object] | None,
        after: dict[str, object] | None,
    ) -> None:
        self.session.add(
            AuditLog(
                tenant_id=self.actor.tenant_id,
                community_id=self.actor.community_id,
                actor_user_id=self.actor.user_id,
                actor_member_id=self.actor.member_id,
                action=action,
                resource_type="parking_map",
                resource_id=resource_id,
                request_id=self.request_id,
                # audit_logs requires both snapshots to be JSON objects.  A
                # create/save action has no previous snapshot, so persist
                # an empty object instead of SQL NULL (which violates the
                # database check constraint and turns the request into 500).
                before_json=before or {},
                after_json=after or {},
            )
        )

    async def _summary(self, parking_map: ParkingMap) -> ParkingMapSummaryData:
        return ParkingMapSummaryData(
            id=parking_map.id,
            tenant_id=parking_map.tenant_id,
            community_id=parking_map.community_id,
            ledger_id=parking_map.ledger_id,
            floor_no=parking_map.floor_no,
            zone_code=parking_map.zone_code,
            accuracy=parking_map.accuracy,
            version=await self._latest_version_no(parking_map.id),
            current_published_version_id=parking_map.current_published_version_id,
            created_at=parking_map.created_at,
            updated_at=parking_map.updated_at,
        )

    @staticmethod
    def _version_summary(version: ParkingMapVersion) -> ParkingMapVersionSummaryData:
        return ParkingMapVersionSummaryData(
            id=version.id,
            map_id=version.map_id,
            version_no=version.version_no,
            document_hash=version.document_hash,
            published_at=version.published_at,
        )

    @classmethod
    def _version_data(cls, version: ParkingMapVersion) -> ParkingMapVersionData:
        return ParkingMapVersionData(
            **cls._version_summary(version).model_dump(),
            document=version.document,
        )

    @staticmethod
    def _not_found(message: str) -> AppError:
        return AppError(status_code=404, code=ErrorCode.RESOURCE_NOT_FOUND, message=message)
