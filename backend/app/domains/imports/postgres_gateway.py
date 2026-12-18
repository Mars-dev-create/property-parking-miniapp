from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.buildings.service import floor_label, generate_units_and_rooms
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    PostgresGovernedActionGateway,
)
from app.domains.imports.schemas import (
    ImportConfirmData,
    ImportErrorData,
    ImportPreflightData,
    ImportSummaryData,
)
from app.domains.imports.workbook import (
    ROOM_DETAIL_SHEET,
    ParsedExplicitRoom,
    ParsedImportWorkbook,
    build_error_report,
    parse_import_workbook,
)
from app.domains.people.security import SubjectDataProtector
from app.domains.vehicles.security import VehicleDataProtector
from app.infrastructure.import_workbooks import (
    ImportWorkbookStorage,
    normalize_import_workbook_name,
)
from app.models.buildings import Building, BuildingFloor, BuildingUnit, Room
from app.models.imports import DataImportJob
from app.models.people import RoomSubjectBinding, Subject, SubjectContact
from app.models.vehicles import RoomVehicleBinding, Vehicle


class DataImportNotFoundError(RuntimeError):
    pass


class DataImportStateError(RuntimeError):
    pass


class DataImportConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class ImportActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID


class PostgresDataImportGateway:
    def __init__(
        self,
        session: AsyncSession,
        storage: ImportWorkbookStorage,
        subject_protector: SubjectDataProtector,
        vehicle_protector: VehicleDataProtector,
    ) -> None:
        self.session = session
        self.storage = storage
        self.subject_protector = subject_protector
        self.vehicle_protector = vehicle_protector

    async def preflight(
        self,
        *,
        actor: ImportActorScope,
        original_name: str,
        content_type: str,
        content: bytes,
        now: datetime | None = None,
    ) -> ImportPreflightData:
        current_time = now or datetime.now(UTC)
        safe_name = normalize_import_workbook_name(original_name)
        stored = self.storage.save(
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            original_name=safe_name,
            content_type=content_type,
            content=content,
        )
        try:
            parsed = parse_import_workbook(content)
            errors = list(parsed.errors)
            building_names = [item.payload.name for item in parsed.buildings] + sorted(
                {item.building_name for item in parsed.explicit_rooms}
            )
            if building_names:
                existing_names = set(
                    (
                        await self.session.scalars(
                            select(Building.name).where(
                                Building.tenant_id == actor.tenant_id,
                                Building.community_id == actor.community_id,
                                Building.name.in_(building_names),
                                Building.deleted_at.is_(None),
                            )
                        )
                    ).all()
                )
                for building in parsed.buildings:
                    if building.payload.name in existing_names:
                        errors.append(
                            ImportErrorData(
                                sheet="楼栋户号",
                                row=building.row,
                                column="楼栋名称",
                                message="当前小区已存在同名楼栋",
                            )
                        )
                reported_explicit_names: set[str] = set()
                for room in parsed.explicit_rooms:
                    if (
                        room.building_name in existing_names
                        and room.building_name not in reported_explicit_names
                    ):
                        reported_explicit_names.add(room.building_name)
                        errors.append(
                            ImportErrorData(
                                sheet=ROOM_DETAIL_SHEET,
                                row=room.row,
                                column="楼栋名称",
                                message="当前小区已存在同名楼栋",
                            )
                        )

            plate_rows: dict[str, list[int]] = {}
            for item in parsed.vehicles:
                plate_hash = self.vehicle_protector.protect_plate_number(
                    item.vehicle.plate_number
                ).plate_number_hash
                plate_rows.setdefault(plate_hash, []).append(item.row)
            if plate_rows:
                existing_plate_hashes = set(
                    (
                        await self.session.scalars(
                            select(Vehicle.plate_number_hash).where(
                                Vehicle.tenant_id == actor.tenant_id,
                                Vehicle.plate_number_hash.in_(plate_rows),
                                Vehicle.status == "active",
                                Vehicle.deleted_at.is_(None),
                            )
                        )
                    ).all()
                )
                for plate_hash in existing_plate_hashes:
                    for row in plate_rows[plate_hash]:
                        errors.append(
                            ImportErrorData(
                                sheet="车辆",
                                row=row,
                                column="车牌号",
                                message="当前物业已存在相同车辆，请在导入后使用车辆搜索绑定",
                            )
                        )

            summary = parsed.summary.model_copy(update={"error_count": len(errors)})
            job = DataImportJob(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                created_by_member_id=actor.member_id,
                object_key=stored.object_key,
                original_name=safe_name,
                sha256=stored.sha256,
                size_bytes=stored.size_bytes,
                status="preflight_ready" if not errors else "invalid",
                summary_json=summary.model_dump(mode="json"),
                errors_json=[error.model_dump(mode="json") for error in errors],
                expires_at=current_time + timedelta(hours=24),
            )
            self.session.add(job)
            await self.session.commit()
            return self._preflight_data(job)
        except Exception:
            await self.session.rollback()
            self.storage.delete(stored.object_key)
            raise

    async def confirm(
        self,
        *,
        actor: ImportActorScope,
        import_id: UUID,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ImportConfirmData:
        current_time = now or datetime.now(UTC)
        job = await self.session.scalar(
            select(DataImportJob).where(
                DataImportJob.id == import_id,
                DataImportJob.tenant_id == actor.tenant_id,
                DataImportJob.community_id == actor.community_id,
            )
        )
        if job is None:
            raise DataImportNotFoundError("import job is unavailable in current scope")
        request_fingerprint = hashlib.sha256(
            json.dumps(
                {
                    "import_id": str(import_id),
                    "sha256": job.sha256,
                    "version": 1,
                },
                separators=(",", ":"),
                sort_keys=True,
            ).encode("utf-8")
        ).hexdigest()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            locked_job = await session.scalar(
                select(DataImportJob)
                .where(
                    DataImportJob.id == import_id,
                    DataImportJob.tenant_id == actor.tenant_id,
                    DataImportJob.community_id == actor.community_id,
                )
                .with_for_update()
            )
            if locked_job is None:
                raise DataImportNotFoundError("import job is unavailable in current scope")
            if locked_job.expires_at <= current_time:
                locked_job.status = "expired"
                raise DataImportStateError("import preflight has expired")
            if locked_job.status != "preflight_ready":
                raise DataImportStateError("import preflight is not confirmable")

            content = self.storage.load(locked_job.object_key)
            if hashlib.sha256(content).hexdigest() != locked_job.sha256:
                raise DataImportStateError("import workbook integrity check failed")
            parsed = parse_import_workbook(content)
            if parsed.errors:
                raise DataImportStateError("import workbook no longer passes preflight")

            building_names = [item.payload.name for item in parsed.buildings] + sorted(
                {item.building_name for item in parsed.explicit_rooms}
            )
            duplicate = await session.scalar(
                select(Building.id).where(
                    Building.tenant_id == actor.tenant_id,
                    Building.community_id == actor.community_id,
                    Building.name.in_(building_names),
                    Building.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise DataImportConflictError("building data changed after preflight")

            plate_hashes = {
                self.vehicle_protector.protect_plate_number(
                    item.vehicle.plate_number
                ).plate_number_hash
                for item in parsed.vehicles
            }
            if plate_hashes:
                duplicate_vehicle = await session.scalar(
                    select(Vehicle.id).where(
                        Vehicle.tenant_id == actor.tenant_id,
                        Vehicle.plate_number_hash.in_(plate_hashes),
                        Vehicle.status == "active",
                        Vehicle.deleted_at.is_(None),
                    )
                )
                if duplicate_vehicle is not None:
                    raise DataImportConflictError("vehicle data changed after preflight")

            await self._insert_import(
                session,
                actor=actor,
                parsed=parsed,
                now=current_time,
            )
            summary = parsed.summary.model_copy(update={"error_count": 0})
            locked_job.status = "completed"
            locked_job.summary_json = summary.model_dump(mode="json")
            locked_job.imported_at = current_time
            locked_job.version += 1
            await session.flush()
            response_data = {
                "import_id": str(locked_job.id),
                "status": "completed",
                "summary": summary.model_dump(mode="json"),
                "imported_at": current_time.isoformat(),
            }
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="data_import",
                resource_id=locked_job.id,
                before={"status": "preflight_ready"},
                after={
                    "status": "completed",
                    **summary.model_dump(mode="json"),
                },
                event_type="data_import.completed",
                event_payload={
                    "import_id": str(locked_job.id),
                    **summary.model_dump(mode="json"),
                },
                reason="确认导入物业基础数据",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="data_import.confirm",
                    idempotency_key=idempotency_key,
                    request_fingerprint=request_fingerprint,
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            raise DataImportConflictError(
                "import data conflicts with existing building or room constraints"
            ) from error
        data = ImportConfirmData.model_validate(
            {
                **result.response_data,
                "idempotency_replayed": result.idempotency_replayed,
            }
        )
        if not result.idempotency_replayed:
            self.storage.delete(job.object_key)
        return data

    async def get_error_report(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        import_id: UUID,
    ) -> tuple[str, bytes]:
        job = await self.session.scalar(
            select(DataImportJob).where(
                DataImportJob.id == import_id,
                DataImportJob.tenant_id == tenant_id,
                DataImportJob.community_id == community_id,
            )
        )
        if job is None:
            raise DataImportNotFoundError("import job is unavailable in current scope")
        errors = [ImportErrorData.model_validate(item) for item in job.errors_json]
        return f"{Path(job.original_name).stem}-错误报告.xlsx", build_error_report(errors)

    async def _insert_import(
        self,
        session: AsyncSession,
        *,
        actor: ImportActorScope,
        parsed: ParsedImportWorkbook,
        now: datetime,
    ) -> None:
        room_ids: dict[tuple[str, int, int, str], UUID] = {}
        for item in parsed.buildings:
            payload = item.payload
            building_id = uuid4()
            generated_units = generate_units_and_rooms(payload)
            session.add(
                Building(
                    id=building_id,
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    name=payload.name,
                    unit_count=len(payload.units),
                    start_floor=payload.start_floor,
                    highest_floor=payload.highest_floor,
                    rooms_per_floor=payload.default_rooms_per_floor,
                    generation_config={
                        "version": 2,
                        "mode": "rules",
                        "start_floor": payload.start_floor,
                        "highest_floor": payload.highest_floor,
                        "default_rooms_per_floor": payload.default_rooms_per_floor,
                        "numbering_style": payload.numbering_style,
                        "skipped_floors": payload.skipped_floors,
                        "excluded_room_numbers": payload.excluded_room_numbers,
                        "units": [unit.model_dump(mode="json") for unit in payload.units],
                        "floor_overrides": [
                            override.model_dump(mode="json") for override in payload.floor_overrides
                        ],
                    },
                    status="active",
                )
            )
            await session.flush()
            generated_unit_rows: list[tuple[object, UUID]] = []
            for generated_unit in generated_units:
                unit_id = uuid4()
                session.add(
                    BuildingUnit(
                        id=unit_id,
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        building_id=building_id,
                        unit_no=generated_unit.unit_no,
                        name=generated_unit.name,
                        sort_order=generated_unit.unit_no,
                        status="active",
                    )
                )
                generated_unit_rows.append((generated_unit, unit_id))
            await session.flush()
            for generated_unit, unit_id in generated_unit_rows:
                session.add_all(
                    [
                        BuildingFloor(
                            id=uuid4(),
                            tenant_id=actor.tenant_id,
                            community_id=actor.community_id,
                            building_id=building_id,
                            unit_id=unit_id,
                            floor_no=floor.floor_no,
                            floor_label=floor.floor_label,
                            usage=floor.usage,
                            sort_order=index,
                            status="active",
                        )
                        for index, floor in enumerate(generated_unit.floors, start=1)
                    ]
                )
                for generated_room in generated_unit.rooms:
                    room_id = uuid4()
                    room_ids[
                        (
                            payload.name,
                            generated_unit.unit_no,
                            generated_room.floor_no,
                            generated_room.room_no,
                        )
                    ] = room_id
                    session.add(
                        Room(
                            id=room_id,
                            tenant_id=actor.tenant_id,
                            community_id=actor.community_id,
                            building_id=building_id,
                            unit_id=unit_id,
                            floor_no=generated_room.floor_no,
                            room_no=generated_room.room_no,
                            display_name=generated_room.display_name,
                            position_order=generated_room.position_order,
                            status="active",
                        )
                    )

        explicit_by_building: dict[str, list[ParsedExplicitRoom]] = {}
        for item in parsed.explicit_rooms:
            explicit_by_building.setdefault(item.building_name, []).append(item)
        for building_name, explicit_rooms in explicit_by_building.items():
            building_id = uuid4()
            unit_groups: dict[int, list[ParsedExplicitRoom]] = {}
            for item in explicit_rooms:
                unit_groups.setdefault(item.unit_no, []).append(item)
            floors = [item.floor_no for item in explicit_rooms]
            session.add(
                Building(
                    id=building_id,
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    name=building_name,
                    unit_count=len(unit_groups),
                    start_floor=min(floors),
                    highest_floor=max(floors),
                    rooms_per_floor=max(
                        len([room for room in rooms if room.floor_no == floor_no])
                        for rooms in unit_groups.values()
                        for floor_no in {room.floor_no for room in rooms}
                    ),
                    generation_config={
                        "version": 2,
                        "mode": "explicit",
                        "start_floor": min(floors),
                        "highest_floor": max(floors),
                        "default_rooms_per_floor": 1,
                        "numbering_style": "floor_dash_sequence",
                        "skipped_floors": [],
                        "units": [
                            {
                                "unit_no": unit_no,
                                "name": rooms[0].unit_name,
                                "default_rooms_per_floor": None,
                            }
                            for unit_no, rooms in sorted(unit_groups.items())
                        ],
                        "floor_overrides": [],
                    },
                    status="active",
                )
            )
            await session.flush()
            unit_rows: list[tuple[int, list[ParsedExplicitRoom], UUID]] = []
            for unit_no, unit_rooms in sorted(unit_groups.items()):
                unit_id = uuid4()
                session.add(
                    BuildingUnit(
                        id=unit_id,
                        tenant_id=actor.tenant_id,
                        community_id=actor.community_id,
                        building_id=building_id,
                        unit_no=unit_no,
                        name=unit_rooms[0].unit_name,
                        sort_order=unit_no,
                        status="active",
                    )
                )
                unit_rows.append((unit_no, unit_rooms, unit_id))
            await session.flush()
            for unit_no, unit_rooms, unit_id in unit_rows:
                floor_groups: dict[int, list[ParsedExplicitRoom]] = {}
                for item in unit_rooms:
                    floor_groups.setdefault(item.floor_no, []).append(item)
                for sort_order, (floor_no, floor_rooms) in enumerate(
                    sorted(floor_groups.items()),
                    start=1,
                ):
                    usages = {item.usage for item in floor_rooms}
                    if len(usages) != 1:
                        raise DataImportStateError(
                            "explicit room floor usage changed after preflight"
                        )
                    session.add(
                        BuildingFloor(
                            id=uuid4(),
                            tenant_id=actor.tenant_id,
                            community_id=actor.community_id,
                            building_id=building_id,
                            unit_id=unit_id,
                            floor_no=floor_no,
                            floor_label=floor_label(floor_no),
                            usage=next(iter(usages)),
                            sort_order=sort_order,
                            status="active",
                        )
                    )
                    for position, item in enumerate(floor_rooms, start=1):
                        room_id = uuid4()
                        room_ids[(building_name, unit_no, floor_no, item.room_no)] = room_id
                        session.add(
                            Room(
                                id=room_id,
                                tenant_id=actor.tenant_id,
                                community_id=actor.community_id,
                                building_id=building_id,
                                unit_id=unit_id,
                                floor_no=floor_no,
                                room_no=item.room_no,
                                display_name=item.display_name,
                                position_order=position,
                                status="active",
                            )
                        )

        subjects: dict[str, UUID] = {}
        subject_bindings: list[tuple[UUID, UUID, str]] = []
        for item in parsed.people:
            subject_id = subjects.get(item.person_key)
            if subject_id is None:
                subject_id = uuid4()
                subjects[item.person_key] = subject_id
                session.add(
                    Subject(
                        id=subject_id,
                        tenant_id=actor.tenant_id,
                        subject_type="individual",
                        individual_name=item.person.individual_name,
                        note_ciphertext=(
                            self.subject_protector.encrypt_note(item.person.note)
                            if item.person.note is not None
                            else None
                        ),
                        status="active",
                    )
                )
                for contact in item.person.contacts:
                    protected = self.subject_protector.protect_phone(contact.value)
                    session.add(
                        SubjectContact(
                            id=uuid4(),
                            tenant_id=actor.tenant_id,
                            subject_id=subject_id,
                            contact_type="phone",
                            value_hash=protected.phone_hash,
                            value_ciphertext=protected.phone_ciphertext,
                            contact_label=contact.label,
                            is_primary=contact.is_primary,
                            status="active",
                        )
                    )
            room_id = room_ids[(item.building_name, item.unit_no, item.floor_no, item.room_no)]
            subject_bindings.append((room_id, subject_id, item.relation_type))

        vehicles: dict[str, UUID] = {}
        vehicle_bindings: list[tuple[UUID, UUID, str]] = []
        for item in parsed.vehicles:
            plate = item.vehicle.plate_number.get_secret_value()
            vehicle_id = vehicles.get(plate)
            if vehicle_id is None:
                vehicle_id = uuid4()
                vehicles[plate] = vehicle_id
                protected = self.vehicle_protector.protect_plate_number(item.vehicle.plate_number)
                session.add(
                    Vehicle(
                        id=vehicle_id,
                        tenant_id=actor.tenant_id,
                        plate_number_hash=protected.plate_number_hash,
                        plate_number_ciphertext=protected.plate_number_ciphertext,
                        plate_color=item.vehicle.plate_color,
                        vehicle_type=item.vehicle.vehicle_type,
                        brand=item.vehicle.brand,
                        status="active",
                    )
                )
            room_id = room_ids[(item.building_name, item.unit_no, item.floor_no, item.room_no)]
            vehicle_bindings.append((room_id, vehicle_id, item.relation_type))

        await session.flush()

        for room_id, subject_id, relation_type in subject_bindings:
            session.add(
                RoomSubjectBinding(
                    id=uuid4(),
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    room_id=room_id,
                    subject_id=subject_id,
                    relation_type=relation_type,
                    source="import",
                    reviewed_by_member_id=actor.member_id,
                    started_at=now,
                    status="active",
                )
            )

        for room_id, vehicle_id, relation_type in vehicle_bindings:
            session.add(
                RoomVehicleBinding(
                    id=uuid4(),
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    room_id=room_id,
                    vehicle_id=vehicle_id,
                    relation_type=relation_type,
                    source="import",
                    reviewed_by_member_id=actor.member_id,
                    started_at=now,
                    status="active",
                )
            )
        await session.flush()

    @staticmethod
    def _preflight_data(job: DataImportJob) -> ImportPreflightData:
        errors = [ImportErrorData.model_validate(item) for item in job.errors_json]
        summary = ImportSummaryData.model_validate(job.summary_json)
        return ImportPreflightData(
            import_id=job.id,
            status=job.status,
            original_name=job.original_name,
            size_bytes=job.size_bytes,
            expires_at=job.expires_at,
            summary=summary,
            errors=errors[:100],
            can_confirm=job.status == "preflight_ready",
        )
