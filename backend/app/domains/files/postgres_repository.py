from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.files.schemas import (
    FileBindingData,
    FileData,
    FileUnboundData,
    ResourceFilesData,
    UploadedFileData,
)
from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.resource_scope import (
    ResourceScope,
    parking_ledger_scope_condition,
    room_scope_condition,
    shop_scope_condition,
)
from app.domains.parking.service import build_parking_action_fingerprint
from app.domains.shops.service import build_shop_action_fingerprint
from app.infrastructure.file_storage import FileStorage, normalize_original_name
from app.models.billing import ParkingFeeBill, Payment, PropertyFeeBill, ShopFeeBill
from app.models.buildings import Room
from app.models.files import FileBinding, StoredFile
from app.models.parking import ParkingSpace
from app.models.shops import Shop
from app.models.utilities import UtilityRecord


class FileNotAvailableError(RuntimeError):
    pass


class FileStateConflictError(RuntimeError):
    pass


@dataclass(frozen=True)
class FileActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope


class PostgresFileRepository:
    def __init__(self, session: AsyncSession, storage: FileStorage) -> None:
        self.session = session
        self.storage = storage

    async def upload_unbound_payment_proof(
        self,
        *,
        actor: FileActorScope,
        original_name: str,
        content_type: str,
        content: bytes,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UploadedFileData:
        return await self._upload(
            actor=actor,
            purpose="payment_proof",
            original_name=original_name,
            content_type=content_type,
            content=content,
            resource_type=None,
            resource_id=None,
            binding_type=None,
            sort_order=0,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
        )

    async def upload_utility_payment_proof(
        self,
        *,
        actor: FileActorScope,
        record_id: UUID,
        original_name: str,
        content_type: str,
        content: bytes,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UploadedFileData:
        return await self._upload(
            actor=actor,
            purpose="payment_proof",
            original_name=original_name,
            content_type=content_type,
            content=content,
            resource_type="utility_record",
            resource_id=record_id,
            binding_type="payment_proof",
            sort_order=0,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
        )

    async def upload_shop_image(
        self,
        *,
        actor: FileActorScope,
        shop_id: UUID,
        original_name: str,
        content_type: str,
        content: bytes,
        sort_order: int,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UploadedFileData:
        return await self._upload(
            actor=actor,
            purpose="shop_image",
            original_name=original_name,
            content_type=content_type,
            content=content,
            resource_type="shop",
            resource_id=shop_id,
            binding_type="shop_image",
            sort_order=sort_order,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
        )

    async def upload_parking_document(
        self,
        *,
        actor: FileActorScope,
        space_id: UUID,
        original_name: str,
        content_type: str,
        content: bytes,
        sort_order: int,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> UploadedFileData:
        return await self._upload(
            actor=actor,
            purpose="asset_document",
            original_name=original_name,
            content_type=content_type,
            content=content,
            resource_type="parking",
            resource_id=space_id,
            binding_type="asset_document",
            sort_order=sort_order,
            idempotency_key=idempotency_key,
            request_id=request_id,
            now=now,
        )

    async def _upload(
        self,
        *,
        actor: FileActorScope,
        purpose: str,
        original_name: str,
        content_type: str,
        content: bytes,
        resource_type: str | None,
        resource_id: UUID | None,
        binding_type: str | None,
        sort_order: int,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None,
    ) -> UploadedFileData:
        current_time = now or datetime.now(UTC)
        normalized_name = normalize_original_name(original_name)
        content_sha256 = hashlib.sha256(content).hexdigest()
        file_id = uuid4()
        binding_id = uuid4() if resource_id is not None else None
        stored_object_key: str | None = None

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            nonlocal stored_object_key
            if resource_type == "utility_record" and resource_id is not None:
                await self._utility_record(
                    session,
                    actor=actor,
                    record_id=resource_id,
                    lock=True,
                )
            if resource_type == "shop" and resource_id is not None:
                shop = await self._shop(session, actor=actor, shop_id=resource_id, lock=True)
                self._assert_shop_writable(shop)
                active_count = len(
                    (
                        await session.scalars(
                            select(FileBinding.id).where(
                                FileBinding.tenant_id == actor.tenant_id,
                                FileBinding.community_id == actor.community_id,
                                FileBinding.resource_type == "shop",
                                FileBinding.resource_id == resource_id,
                                FileBinding.binding_type == "shop_image",
                                FileBinding.status == "active",
                            )
                        )
                    ).all()
                )
                if active_count >= 12:
                    raise FileStateConflictError("每个商铺最多保留 12 张有效图片")
            if resource_type == "parking" and resource_id is not None:
                space = await self._parking_space(
                    session,
                    actor=actor,
                    space_id=resource_id,
                    lock=True,
                )
                self._assert_parking_writable(space)
                active_count = len(
                    (
                        await session.scalars(
                            select(FileBinding.id).where(
                                FileBinding.tenant_id == actor.tenant_id,
                                FileBinding.community_id == actor.community_id,
                                FileBinding.resource_type == "parking",
                                FileBinding.resource_id == resource_id,
                                FileBinding.binding_type == "asset_document",
                                FileBinding.status == "active",
                            )
                        )
                    ).all()
                )
                if active_count >= 12:
                    raise FileStateConflictError("每个车位最多保留 12 份有效附件")
            stored = await self.storage.save_async(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                purpose=purpose,
                content_type=content_type,
                content=content,
            )
            stored_object_key = stored.object_key
            file_record = StoredFile(
                id=file_id,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                object_key=stored.object_key,
                original_name=normalized_name,
                purpose=purpose,
                content_type=stored.content_type,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                scan_status="clean",
                uploaded_by_member_id=actor.member_id,
                expires_at=(
                    current_time + timedelta(days=1)
                    if purpose == "payment_proof" and resource_type != "payment"
                    else None
                ),
                status="active",
            )
            session.add(file_record)
            await session.flush()
            binding = None
            if (
                binding_id is not None
                and resource_type is not None
                and resource_id is not None
                and binding_type is not None
            ):
                binding = FileBinding(
                    id=binding_id,
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    file_id=file_record.id,
                    resource_type=resource_type,
                    resource_id=resource_id,
                    binding_type=binding_type,
                    sort_order=sort_order,
                    bound_by_member_id=actor.member_id,
                    status="active",
                )
                session.add(binding)
            if binding is not None:
                await session.flush()
            file_data = self._file_data(file_record)
            binding_data = self._binding_data(binding, file_record) if binding else None
            response = UploadedFileData(file=file_data, binding=binding_data)
            return GovernedActionOutcome(
                response_status=201,
                response_data=response.model_dump(mode="json", exclude_none=True),
                resource_type="file",
                resource_id=file_record.id,
                before={},
                after={
                    "purpose": file_record.purpose,
                    "content_type": file_record.content_type,
                    "size_bytes": file_record.size_bytes,
                    "sha256": file_record.sha256,
                    "scan_status": file_record.scan_status,
                    "binding_type": binding_type,
                    "resource_type": resource_type,
                    "resource_id": str(resource_id) if resource_id else None,
                },
                event_type="file.uploaded",
                event_payload={
                    "file_id": str(file_record.id),
                    "purpose": file_record.purpose,
                    "content_type": file_record.content_type,
                    "size_bytes": file_record.size_bytes,
                    "sha256_prefix": file_record.sha256[:12],
                    "resource_type": resource_type,
                    "resource_id": str(resource_id) if resource_id else None,
                },
                reason="上传受控业务文件",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action=f"file.upload.{purpose}",
                    idempotency_key=idempotency_key,
                    request_fingerprint=(
                        build_parking_action_fingerprint(
                            resource_id=resource_id,
                            action=f"file.upload.{purpose}",
                            payload={
                                "original_name": normalized_name,
                                "content_type": content_type,
                                "size_bytes": len(content),
                                "sha256": content_sha256,
                                "sort_order": sort_order,
                            },
                        )
                        if resource_type == "parking"
                        else build_shop_action_fingerprint(
                            resource_id=resource_id,
                            action=f"file.upload.{purpose}",
                            payload={
                                "original_name": normalized_name,
                                "content_type": content_type,
                                "size_bytes": len(content),
                                "sha256": content_sha256,
                                "sort_order": sort_order,
                            },
                        )
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except Exception:
            if stored_object_key is not None:
                self.storage.delete(stored_object_key)
            raise
        return UploadedFileData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def list_shop_files(
        self,
        *,
        actor: FileActorScope,
        shop_id: UUID,
    ) -> ResourceFilesData:
        await self._shop(self.session, actor=actor, shop_id=shop_id, lock=False)
        rows = (
            await self.session.execute(
                select(FileBinding, StoredFile)
                .join(StoredFile, StoredFile.id == FileBinding.file_id)
                .where(
                    FileBinding.tenant_id == actor.tenant_id,
                    FileBinding.community_id == actor.community_id,
                    FileBinding.resource_type == "shop",
                    FileBinding.resource_id == shop_id,
                    FileBinding.binding_type == "shop_image",
                    FileBinding.status == "active",
                    StoredFile.status == "active",
                    StoredFile.scan_status == "clean",
                )
                .order_by(FileBinding.sort_order, FileBinding.created_at, FileBinding.id)
            )
        ).all()
        items = [self._binding_data(binding, file_record) for binding, file_record in rows]
        return ResourceFilesData(
            resource_type="shop",
            resource_id=shop_id,
            items=items,
            total=len(items),
        )

    async def list_parking_files(
        self,
        *,
        actor: FileActorScope,
        space_id: UUID,
    ) -> ResourceFilesData:
        await self._parking_space(
            self.session,
            actor=actor,
            space_id=space_id,
            lock=False,
        )
        rows = (
            await self.session.execute(
                select(FileBinding, StoredFile)
                .join(StoredFile, StoredFile.id == FileBinding.file_id)
                .where(
                    FileBinding.tenant_id == actor.tenant_id,
                    FileBinding.community_id == actor.community_id,
                    FileBinding.resource_type == "parking",
                    FileBinding.resource_id == space_id,
                    FileBinding.binding_type == "asset_document",
                    FileBinding.status == "active",
                    StoredFile.status == "active",
                    StoredFile.scan_status == "clean",
                )
                .order_by(FileBinding.sort_order, FileBinding.created_at, FileBinding.id)
            )
        ).all()
        items = [self._binding_data(binding, file_record) for binding, file_record in rows]
        return ResourceFilesData(
            resource_type="parking",
            resource_id=space_id,
            items=items,
            total=len(items),
        )

    async def get_parking_file(
        self,
        *,
        actor: FileActorScope,
        space_id: UUID,
        file_id: UUID,
    ) -> StoredFile:
        await self._parking_space(
            self.session,
            actor=actor,
            space_id=space_id,
            lock=False,
        )
        file_record = await self.session.scalar(
            select(StoredFile)
            .join(FileBinding, FileBinding.file_id == StoredFile.id)
            .where(
                StoredFile.id == file_id,
                StoredFile.tenant_id == actor.tenant_id,
                StoredFile.community_id == actor.community_id,
                StoredFile.status == "active",
                StoredFile.scan_status == "clean",
                FileBinding.resource_type == "parking",
                FileBinding.resource_id == space_id,
                FileBinding.binding_type == "asset_document",
                FileBinding.status == "active",
            )
        )
        if file_record is None:
            raise FileNotAvailableError("parking file is unavailable in current scope")
        return file_record

    async def get_shop_file(
        self,
        *,
        actor: FileActorScope,
        shop_id: UUID,
        file_id: UUID,
    ) -> StoredFile:
        await self._shop(self.session, actor=actor, shop_id=shop_id, lock=False)
        file_record = await self.session.scalar(
            select(StoredFile)
            .join(FileBinding, FileBinding.file_id == StoredFile.id)
            .where(
                StoredFile.id == file_id,
                StoredFile.tenant_id == actor.tenant_id,
                StoredFile.community_id == actor.community_id,
                StoredFile.status == "active",
                StoredFile.scan_status == "clean",
                FileBinding.resource_type == "shop",
                FileBinding.resource_id == shop_id,
                FileBinding.binding_type == "shop_image",
                FileBinding.status == "active",
            )
        )
        if file_record is None:
            raise FileNotAvailableError("shop file is unavailable in current scope")
        return file_record

    async def get_payment_proof(
        self,
        *,
        actor: FileActorScope,
        file_id: UUID,
    ) -> StoredFile:
        accessible_payment_file = (
            select(FileBinding.file_id)
            .join(Payment, Payment.id == FileBinding.resource_id)
            .join(PropertyFeeBill, PropertyFeeBill.id == Payment.property_fee_bill_id)
            .join(Room, Room.id == PropertyFeeBill.room_id)
            .where(
                FileBinding.resource_type == "payment",
                FileBinding.binding_type == "payment_proof",
                FileBinding.status == "active",
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
        )
        accessible_shop_payment_file = (
            select(FileBinding.file_id)
            .join(Payment, Payment.id == FileBinding.resource_id)
            .join(ShopFeeBill, ShopFeeBill.id == Payment.shop_fee_bill_id)
            .join(Shop, Shop.id == ShopFeeBill.shop_id)
            .where(
                FileBinding.resource_type == "payment",
                FileBinding.binding_type == "payment_proof",
                FileBinding.status == "active",
                Shop.tenant_id == actor.tenant_id,
                Shop.community_id == actor.community_id,
                Shop.deleted_at.is_(None),
                shop_scope_condition(
                    actor.resource_scope,
                    shop_column=Shop.id,
                    building_column=Shop.building_id,
                ),
            )
        )
        accessible_parking_payment_file = (
            select(FileBinding.file_id)
            .join(Payment, Payment.id == FileBinding.resource_id)
            .join(ParkingFeeBill, ParkingFeeBill.id == Payment.parking_fee_bill_id)
            .join(ParkingSpace, ParkingSpace.id == ParkingFeeBill.space_id)
            .where(
                FileBinding.resource_type == "payment",
                FileBinding.binding_type == "payment_proof",
                FileBinding.status == "active",
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(
                    actor.resource_scope,
                    ParkingSpace.ledger_id,
                ),
            )
        )
        accessible_room_utility_payment_file = (
            select(FileBinding.file_id)
            .join(Payment, Payment.id == FileBinding.resource_id)
            .join(UtilityRecord, UtilityRecord.id == Payment.utility_record_id)
            .join(Room, Room.id == UtilityRecord.room_id)
            .where(
                FileBinding.resource_type == "payment",
                FileBinding.binding_type == "payment_proof",
                FileBinding.status == "active",
                Room.tenant_id == actor.tenant_id,
                Room.community_id == actor.community_id,
                Room.deleted_at.is_(None),
                room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
            )
        )
        accessible_shop_utility_payment_file = (
            select(FileBinding.file_id)
            .join(Payment, Payment.id == FileBinding.resource_id)
            .join(UtilityRecord, UtilityRecord.id == Payment.utility_record_id)
            .join(Shop, Shop.id == UtilityRecord.shop_id)
            .where(
                FileBinding.resource_type == "payment",
                FileBinding.binding_type == "payment_proof",
                FileBinding.status == "active",
                Shop.tenant_id == actor.tenant_id,
                Shop.community_id == actor.community_id,
                Shop.deleted_at.is_(None),
                shop_scope_condition(
                    actor.resource_scope,
                    shop_column=Shop.id,
                    building_column=Shop.building_id,
                ),
            )
        )
        accessible_parking_utility_payment_file = (
            select(FileBinding.file_id)
            .join(Payment, Payment.id == FileBinding.resource_id)
            .join(UtilityRecord, UtilityRecord.id == Payment.utility_record_id)
            .join(ParkingSpace, ParkingSpace.id == UtilityRecord.parking_space_id)
            .where(
                FileBinding.resource_type == "payment",
                FileBinding.binding_type == "payment_proof",
                FileBinding.status == "active",
                ParkingSpace.tenant_id == actor.tenant_id,
                ParkingSpace.community_id == actor.community_id,
                ParkingSpace.deleted_at.is_(None),
                parking_ledger_scope_condition(
                    actor.resource_scope,
                    ParkingSpace.ledger_id,
                ),
            )
        )
        file_record = await self.session.scalar(
            select(StoredFile).where(
                StoredFile.id == file_id,
                StoredFile.tenant_id == actor.tenant_id,
                StoredFile.community_id == actor.community_id,
                StoredFile.purpose == "payment_proof",
                StoredFile.status == "active",
                StoredFile.scan_status == "clean",
                (
                    (StoredFile.uploaded_by_member_id == actor.member_id)
                    | StoredFile.id.in_(accessible_payment_file)
                    | StoredFile.id.in_(accessible_shop_payment_file)
                    | StoredFile.id.in_(accessible_parking_payment_file)
                    | StoredFile.id.in_(accessible_room_utility_payment_file)
                    | StoredFile.id.in_(accessible_shop_utility_payment_file)
                    | StoredFile.id.in_(accessible_parking_utility_payment_file)
                ),
            )
        )
        if file_record is None:
            raise FileNotAvailableError("payment proof is unavailable in current scope")
        return file_record

    async def unbind_shop_file(
        self,
        *,
        actor: FileActorScope,
        shop_id: UUID,
        binding_id: UUID,
        version: int,
        reason: str,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> FileUnboundData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._shop(session, actor=actor, shop_id=shop_id, lock=True)
            self._assert_shop_writable(shop)
            binding = await session.scalar(
                select(FileBinding)
                .where(
                    FileBinding.id == binding_id,
                    FileBinding.tenant_id == actor.tenant_id,
                    FileBinding.community_id == actor.community_id,
                    FileBinding.resource_type == "shop",
                    FileBinding.resource_id == shop_id,
                    FileBinding.binding_type == "shop_image",
                )
                .with_for_update()
            )
            if binding is None:
                raise FileNotAvailableError("shop file binding is unavailable")
            if binding.version != version:
                raise GovernedVersionConflictError(
                    expected_version=version,
                    current_version=binding.version,
                )
            if binding.status != "active":
                raise FileStateConflictError("file binding is already inactive")
            binding.status = "inactive"
            binding.ended_at = current_time
            binding.ended_reason = reason
            binding.version += 1
            file_record = await session.get(StoredFile, binding.file_id)
            if file_record is not None:
                file_record.expires_at = current_time + timedelta(days=1)
                file_record.version += 1
            await session.flush()
            response = FileUnboundData(
                binding_id=binding.id,
                file_id=binding.file_id,
                status="inactive",
                version=binding.version,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type="file_binding",
                resource_id=binding.id,
                before={"status": "active", "version": version},
                after={"status": "inactive", "version": binding.version},
                event_type="file.unbound",
                event_payload={
                    "binding_id": str(binding.id),
                    "file_id": str(binding.file_id),
                    "resource_type": "shop",
                    "resource_id": str(shop_id),
                },
                reason=reason,
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="file.unbind.shop_image",
                idempotency_key=idempotency_key,
                request_fingerprint=build_shop_action_fingerprint(
                    resource_id=binding_id,
                    action="file.unbind.shop_image",
                    payload={"shop_id": str(shop_id), "version": version, "reason": reason},
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return FileUnboundData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def unbind_parking_file(
        self,
        *,
        actor: FileActorScope,
        space_id: UUID,
        binding_id: UUID,
        version: int,
        reason: str,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> FileUnboundData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            space = await self._parking_space(
                session,
                actor=actor,
                space_id=space_id,
                lock=True,
            )
            self._assert_parking_writable(space)
            binding = await session.scalar(
                select(FileBinding)
                .where(
                    FileBinding.id == binding_id,
                    FileBinding.tenant_id == actor.tenant_id,
                    FileBinding.community_id == actor.community_id,
                    FileBinding.resource_type == "parking",
                    FileBinding.resource_id == space_id,
                    FileBinding.binding_type == "asset_document",
                )
                .with_for_update()
            )
            if binding is None:
                raise FileNotAvailableError("parking file binding is unavailable")
            if binding.version != version:
                raise GovernedVersionConflictError(
                    expected_version=version,
                    current_version=binding.version,
                )
            if binding.status != "active":
                raise FileStateConflictError("file binding is already inactive")
            binding.status = "inactive"
            binding.ended_at = current_time
            binding.ended_reason = reason
            binding.version += 1
            file_record = await session.get(StoredFile, binding.file_id)
            if file_record is not None:
                file_record.expires_at = current_time + timedelta(days=1)
                file_record.version += 1
            await session.flush()
            response = FileUnboundData(
                binding_id=binding.id,
                file_id=binding.file_id,
                status="inactive",
                version=binding.version,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type="file_binding",
                resource_id=binding.id,
                before={"status": "active", "version": version},
                after={"status": "inactive", "version": binding.version},
                event_type="file.unbound",
                event_payload={
                    "binding_id": str(binding.id),
                    "file_id": str(binding.file_id),
                    "resource_type": "parking",
                    "resource_id": str(space_id),
                },
                reason=reason,
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="file.unbind.parking_asset_document",
                idempotency_key=idempotency_key,
                request_fingerprint=build_parking_action_fingerprint(
                    resource_id=binding_id,
                    action="file.unbind.parking_asset_document",
                    payload={"space_id": str(space_id), "version": version, "reason": reason},
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return FileUnboundData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def cleanup_expired(self, *, now: datetime | None = None) -> int:
        current_time = now or datetime.now(UTC)
        files = list(
            (
                await self.session.scalars(
                    select(StoredFile)
                    .where(
                        StoredFile.status == "active",
                        StoredFile.expires_at.is_not(None),
                        StoredFile.expires_at <= current_time,
                        ~select(FileBinding.id)
                        .where(
                            FileBinding.file_id == StoredFile.id,
                            FileBinding.status == "active",
                            ~(
                                (FileBinding.resource_type == "utility_record")
                                & (
                                    ~select(Payment.id)
                                    .where(Payment.proof_file_id == StoredFile.id)
                                    .exists()
                                )
                            ),
                        )
                        .exists(),
                    )
                    .with_for_update(skip_locked=True)
                )
            ).all()
        )
        for file_record in files:
            staged_binding = await self.session.scalar(
                select(FileBinding).where(
                    FileBinding.file_id == file_record.id,
                    FileBinding.resource_type == "utility_record",
                    FileBinding.binding_type == "payment_proof",
                    FileBinding.status == "active",
                )
            )
            if staged_binding is not None:
                staged_binding.status = "inactive"
                staged_binding.ended_at = current_time
                staged_binding.ended_reason = "临时缴费凭证已过期清理"
                staged_binding.version += 1
            self.storage.delete(file_record.object_key)
            file_record.status = "deleted"
            file_record.version += 1
        await self.session.commit()
        return len(files)

    async def _shop(
        self,
        session: AsyncSession,
        *,
        actor: FileActorScope,
        shop_id: UUID,
        lock: bool,
    ) -> Shop:
        conditions = [
            Shop.id == shop_id,
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.deleted_at.is_(None),
        ]
        conditions.append(
            shop_scope_condition(
                actor.resource_scope,
                shop_column=Shop.id,
                building_column=Shop.building_id,
            )
        )
        statement = select(Shop).where(*conditions)
        if lock:
            statement = statement.with_for_update()
        shop = await session.scalar(statement)
        if shop is None:
            raise FileNotAvailableError("shop is unavailable in current scope")
        return shop

    async def _parking_space(
        self,
        session: AsyncSession,
        *,
        actor: FileActorScope,
        space_id: UUID,
        lock: bool,
    ) -> ParkingSpace:
        statement = select(ParkingSpace).where(
            ParkingSpace.id == space_id,
            ParkingSpace.tenant_id == actor.tenant_id,
            ParkingSpace.community_id == actor.community_id,
            ParkingSpace.deleted_at.is_(None),
            parking_ledger_scope_condition(
                actor.resource_scope,
                ParkingSpace.ledger_id,
            ),
        )
        if lock:
            statement = statement.with_for_update()
        space = await session.scalar(statement)
        if space is None:
            raise FileNotAvailableError("parking space is unavailable in current scope")
        return space

    async def _utility_record(
        self,
        session: AsyncSession,
        *,
        actor: FileActorScope,
        record_id: UUID,
        lock: bool,
    ) -> UtilityRecord:
        statement = select(UtilityRecord).where(
            UtilityRecord.id == record_id,
            UtilityRecord.tenant_id == actor.tenant_id,
            UtilityRecord.community_id == actor.community_id,
        )
        if lock:
            statement = statement.with_for_update()
        record = await session.scalar(statement)
        if record is None or record.reading_status != "issued":
            raise FileNotAvailableError("utility record is unavailable for payment proof upload")
        if record.room_id is not None:
            room = await session.scalar(
                select(Room).where(
                    Room.id == record.room_id,
                    Room.tenant_id == actor.tenant_id,
                    Room.community_id == actor.community_id,
                    Room.status == "active",
                    Room.deleted_at.is_(None),
                    room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                )
            )
            if room is not None:
                return record
        elif record.shop_id is not None:
            shop = await self._shop(
                session,
                actor=actor,
                shop_id=record.shop_id,
                lock=False,
            )
            if shop.status == "active":
                return record
        elif record.parking_space_id is not None:
            space = await self._parking_space(
                session,
                actor=actor,
                space_id=record.parking_space_id,
                lock=False,
            )
            if space.status == "active":
                return record
        raise FileNotAvailableError("utility record asset is unavailable for payment proof upload")

    @staticmethod
    def _assert_shop_writable(shop: Shop) -> None:
        if shop.status == "archived":
            raise FileStateConflictError("archived shop files are read-only")

    @staticmethod
    def _assert_parking_writable(space: ParkingSpace) -> None:
        if space.status == "archived":
            raise FileStateConflictError("archived parking files are read-only")

    @staticmethod
    def _file_data(file_record: StoredFile) -> FileData:
        return FileData(
            file_id=file_record.id,
            original_name=file_record.original_name,
            purpose=file_record.purpose,
            content_type=file_record.content_type,
            size_bytes=file_record.size_bytes,
            sha256=file_record.sha256,
            scan_status=file_record.scan_status,
            status=file_record.status,
            expires_at=file_record.expires_at,
            created_at=file_record.created_at,
            version=file_record.version,
        )

    @classmethod
    def _binding_data(
        cls,
        binding: FileBinding,
        file_record: StoredFile,
    ) -> FileBindingData:
        return FileBindingData(
            binding_id=binding.id,
            file=cls._file_data(file_record),
            resource_type=binding.resource_type,
            resource_id=binding.resource_id,
            binding_type=binding.binding_type,
            sort_order=binding.sort_order,
            status=binding.status,
            version=binding.version,
        )
