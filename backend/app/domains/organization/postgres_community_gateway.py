from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.organization.community_schemas import (
    CommunityDeletedData,
    CommunityDetailData,
    CommunityListData,
    CommunityListItem,
    CommunityLogoData,
    CommunityMutationData,
    CommunityProtectionData,
    CommunityRiskActionRequest,
    CreateCommunityRequest,
    UpdateCommunityRequest,
)
from app.domains.organization.community_security import CommunityDataProtector
from app.domains.organization.community_service import build_community_action_fingerprint
from app.infrastructure.file_storage import FileStorage, normalize_original_name
from app.models.buildings import Building, Room
from app.models.files import FileBinding, StoredFile
from app.models.identity_organization import (
    Community,
    Group,
    GroupMember,
    Session,
    UserProfile,
)
from app.models.parking import ParkingLedger
from app.models.shops import Shop


class CommunityNotFoundError(LookupError):
    pass


class CommunityDuplicateError(RuntimeError):
    pass


class CommunityStateConflictError(RuntimeError):
    pass


class CommunityProtectedError(RuntimeError):
    def __init__(self, reasons: list[str]) -> None:
        super().__init__("community is protected")
        self.reasons = reasons


class CommunityLogoNotAvailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class CommunityActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID


@dataclass(frozen=True)
class _CommunityCounts:
    buildings: int = 0
    rooms: int = 0
    shops: int = 0
    parking_ledgers: int = 0
    historical_business_rows: int = 0
    groups: int = 0
    default_profiles: int = 0
    active_sessions: int = 0

    @property
    def has_business_data(self) -> bool:
        return self.historical_business_rows > 0


class PostgresCommunityGateway:
    def __init__(
        self,
        session: AsyncSession,
        protector: CommunityDataProtector,
        storage: FileStorage | None = None,
    ) -> None:
        self.session = session
        self.protector = protector
        self.storage = storage

    async def list(self, *, actor: CommunityActorScope) -> CommunityListData:
        communities = list(
            (
                await self.session.scalars(
                    select(Community)
                    .where(
                        Community.tenant_id == actor.tenant_id,
                        Community.deleted_at.is_(None),
                    )
                    .order_by(Community.status, Community.name, Community.id)
                )
            ).all()
        )
        if not communities:
            return CommunityListData(items=[])
        counts = await self._counts_by_community(
            tenant_id=actor.tenant_id,
            community_ids=[item.id for item in communities],
        )
        logo_file_ids = await self._active_logo_file_ids(
            tenant_id=actor.tenant_id,
            community_ids=[item.id for item in communities],
        )
        active_count = sum(item.status == "active" for item in communities)
        return CommunityListData(
            items=[
                self._list_item(
                    item,
                    counts=counts.get(item.id, _CommunityCounts()),
                    active_count=active_count,
                    current_community_id=actor.community_id,
                    logo_file_id=logo_file_ids.get(item.id),
                )
                for item in communities
            ]
        )

    async def get(
        self,
        *,
        actor: CommunityActorScope,
        community_id: UUID,
    ) -> CommunityDetailData:
        community = await self._find(tenant_id=actor.tenant_id, community_id=community_id)
        counts = await self._counts_by_community(
            tenant_id=actor.tenant_id,
            community_ids=[community.id],
        )
        active_count = await self._active_count(tenant_id=actor.tenant_id)
        return self._detail(
            community,
            counts=counts.get(community.id, _CommunityCounts()),
            active_count=active_count,
            current_community_id=actor.community_id,
            logo_file_id=await self._active_logo_file_id(
                tenant_id=actor.tenant_id,
                community_id=community.id,
            ),
        )

    async def create(
        self,
        *,
        actor: CommunityActorScope,
        payload: CreateCommunityRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CommunityMutationData:
        checked_at = now or datetime.now(UTC)
        community_id = uuid4()

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            await self._require_unique_name(
                tenant_id=actor.tenant_id,
                name=payload.name,
            )
            community = Community(
                id=community_id,
                tenant_id=actor.tenant_id,
                name=payload.name,
                city_code=payload.city_code,
                address_ciphertext=(
                    self.protector.encrypt_address(SecretStr(payload.address))
                    if payload.address
                    else None
                ),
                timezone=payload.timezone,
                status="active",
            )
            session.add(community)
            await session.flush()
            await self._ensure_creator_access(
                actor=actor,
                community=community,
            )
            data = self._detail(
                community,
                counts=_CommunityCounts(),
                active_count=(await self._active_count(tenant_id=actor.tenant_id)),
                current_community_id=actor.community_id,
                logo_file_id=None,
            )
            snapshot = self._snapshot(community)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json"),
                resource_type="community",
                resource_id=community.id,
                before={},
                after=snapshot,
                event_type="community.created",
                event_payload={
                    "community_id": str(community.id),
                    "name": community.name,
                    "has_address": community.address_ciphertext is not None,
                    "version": community.version,
                },
                reason="新增物业服务小区",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="community.create",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_community_action_fingerprint(
                        action="community.create",
                        community_id=None,
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=checked_at + timedelta(days=1),
                ),
                mutation,
                now=checked_at,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return CommunityMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def update(
        self,
        *,
        actor: CommunityActorScope,
        community_id: UUID,
        payload: UpdateCommunityRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CommunityMutationData:
        checked_at = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            community = await self._find(
                tenant_id=actor.tenant_id,
                community_id=community_id,
                lock=True,
            )
            if community.version != payload.expected_version:
                raise GovernedVersionConflictError("community version changed")
            await self._require_unique_name(
                tenant_id=actor.tenant_id,
                name=payload.name,
                exclude_id=community.id,
            )
            before = self._snapshot(community)
            community.name = payload.name
            community.city_code = payload.city_code
            community.address_ciphertext = (
                self.protector.encrypt_address(SecretStr(payload.address))
                if payload.address
                else None
            )
            community.timezone = payload.timezone
            community.version += 1
            await session.flush()
            await session.refresh(community)
            counts = await self._counts_by_community(
                tenant_id=actor.tenant_id,
                community_ids=[community.id],
            )
            data = self._detail(
                community,
                counts=counts.get(community.id, _CommunityCounts()),
                active_count=await self._active_count(tenant_id=actor.tenant_id),
                current_community_id=actor.community_id,
                logo_file_id=await self._active_logo_file_id(
                    tenant_id=actor.tenant_id,
                    community_id=community.id,
                ),
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="community",
                resource_id=community.id,
                before=before,
                after=self._snapshot(community),
                event_type="community.updated",
                event_payload={
                    "community_id": str(community.id),
                    "name": community.name,
                    "has_address": community.address_ciphertext is not None,
                    "version": community.version,
                },
                reason=payload.reason,
            )

        try:
            result = await self._execute(
                actor=actor,
                community_id=community_id,
                action="community.update",
                payload=payload.model_dump(mode="json"),
                idempotency_key=idempotency_key,
                request_id=request_id,
                checked_at=checked_at,
                mutation=mutation,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return CommunityMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def transition(
        self,
        *,
        actor: CommunityActorScope,
        community_id: UUID,
        action: str,
        payload: CommunityRiskActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CommunityMutationData:
        if action not in {"activate", "deactivate"}:
            raise ValueError("unsupported community transition")
        checked_at = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            community = await self._find(
                tenant_id=actor.tenant_id,
                community_id=community_id,
                lock=True,
            )
            if community.version != payload.expected_version:
                raise GovernedVersionConflictError("community version changed")
            expected_status = "inactive" if action == "activate" else "active"
            next_status = "active" if action == "activate" else "inactive"
            if community.status != expected_status:
                raise CommunityStateConflictError("community transition is not allowed")
            active_count = await self._active_count(tenant_id=actor.tenant_id)
            if action == "deactivate":
                reasons: list[str] = []
                if community.id == actor.community_id:
                    reasons.append("当前正在使用的小区需先切换后再停用")
                if active_count <= 1:
                    reasons.append("物业必须至少保留一个启用小区")
                if reasons:
                    raise CommunityProtectedError(reasons)
            before = self._snapshot(community)
            community.status = next_status
            community.version += 1
            await session.flush()
            await session.refresh(community)
            counts = await self._counts_by_community(
                tenant_id=actor.tenant_id,
                community_ids=[community.id],
            )
            data = self._detail(
                community,
                counts=counts.get(community.id, _CommunityCounts()),
                active_count=(active_count + 1 if action == "activate" else active_count - 1),
                current_community_id=actor.community_id,
                logo_file_id=await self._active_logo_file_id(
                    tenant_id=actor.tenant_id,
                    community_id=community.id,
                ),
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json"),
                resource_type="community",
                resource_id=community.id,
                before=before,
                after=self._snapshot(community),
                event_type=f"community.{action}d",
                event_payload={
                    "community_id": str(community.id),
                    "status": community.status,
                    "version": community.version,
                },
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            community_id=community_id,
            action=f"community.{action}",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            checked_at=checked_at,
            mutation=mutation,
        )
        return CommunityMutationData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def delete(
        self,
        *,
        actor: CommunityActorScope,
        community_id: UUID,
        payload: CommunityRiskActionRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CommunityDeletedData:
        checked_at = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            community = await self._find(
                tenant_id=actor.tenant_id,
                community_id=community_id,
                lock=True,
            )
            if community.version != payload.expected_version:
                raise GovernedVersionConflictError("community version changed")
            if community.status != "inactive":
                raise CommunityStateConflictError("only inactive communities can be deleted")
            counts = (
                await self._counts_by_community(
                    tenant_id=actor.tenant_id,
                    community_ids=[community.id],
                )
            ).get(community.id, _CommunityCounts())
            reasons = self._delete_reasons(
                community=community,
                counts=counts,
                current_community_id=actor.community_id,
            )
            if reasons:
                raise CommunityProtectedError(reasons)
            before = self._snapshot(community)
            community.deleted_at = checked_at
            community.version += 1
            await session.flush()
            data = CommunityDeletedData(
                community_id=community.id,
                deleted=True,
                idempotency_replayed=False,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json", exclude={"idempotency_replayed"}),
                resource_type="community",
                resource_id=community.id,
                before=before,
                after={"community_id": str(community.id), "deleted": True},
                event_type="community.deleted",
                event_payload={"community_id": str(community.id), "deleted": True},
                reason=payload.reason,
            )

        result = await self._execute(
            actor=actor,
            community_id=community_id,
            action="community.delete",
            payload=payload.model_dump(mode="json"),
            idempotency_key=idempotency_key,
            request_id=request_id,
            checked_at=checked_at,
            mutation=mutation,
        )
        return CommunityDeletedData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def upload_logo(
        self,
        *,
        actor: CommunityActorScope,
        community_id: UUID,
        original_name: str,
        content_type: str,
        content: bytes,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> CommunityLogoData:
        if self.storage is None:
            raise RuntimeError("community logo storage is required")
        checked_at = now or datetime.now(UTC)
        normalized_name = normalize_original_name(original_name)
        content_sha256 = hashlib.sha256(content).hexdigest()
        file_id = uuid4()
        binding_id = uuid4()
        stored_object_key: str | None = None

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            nonlocal stored_object_key
            community = await self._find(
                tenant_id=actor.tenant_id,
                community_id=community_id,
                lock=True,
            )
            stored = await self.storage.save_async(
                tenant_id=actor.tenant_id,
                community_id=community.id,
                purpose="community_logo",
                content_type=content_type,
                content=content,
            )
            stored_object_key = stored.object_key
            file_record = StoredFile(
                id=file_id,
                tenant_id=actor.tenant_id,
                community_id=community.id,
                object_key=stored.object_key,
                original_name=normalized_name,
                purpose="community_logo",
                content_type=stored.content_type,
                size_bytes=stored.size_bytes,
                sha256=stored.sha256,
                scan_status="clean",
                uploaded_by_member_id=actor.member_id,
                status="active",
            )
            session.add(file_record)
            await session.flush()
            old_bindings = list(
                await session.scalars(
                    select(FileBinding)
                    .where(
                        FileBinding.tenant_id == actor.tenant_id,
                        FileBinding.community_id == community.id,
                        FileBinding.resource_type == "community",
                        FileBinding.resource_id == community.id,
                        FileBinding.binding_type == "community_logo",
                        FileBinding.status == "active",
                    )
                    .with_for_update()
                )
            )
            for old_binding in old_bindings:
                old_binding.status = "inactive"
                old_binding.ended_at = checked_at
                old_binding.ended_reason = "小区上传新商标"
                old_binding.version += 1
                old_file = await session.get(StoredFile, old_binding.file_id)
                if old_file is not None:
                    old_file.expires_at = checked_at + timedelta(days=1)
                    old_file.version += 1
            session.add(
                FileBinding(
                    id=binding_id,
                    tenant_id=actor.tenant_id,
                    community_id=community.id,
                    file_id=file_record.id,
                    resource_type="community",
                    resource_id=community.id,
                    binding_type="community_logo",
                    sort_order=0,
                    bound_by_member_id=actor.member_id,
                    status="active",
                )
            )
            await session.flush()
            response = CommunityLogoData(
                community_id=community.id,
                file_id=file_record.id,
                content_type=file_record.content_type,
                size_bytes=file_record.size_bytes,
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=response.model_dump(mode="json"),
                resource_type="community",
                resource_id=community.id,
                before={
                    "logo_file_id": str(old_bindings[0].file_id) if old_bindings else None,
                },
                after={"logo_file_id": str(file_record.id)},
                event_type="community.logo_updated",
                event_payload={
                    "community_id": str(community.id),
                    "file_id": str(file_record.id),
                },
                reason="更新小区商标",
            )

        try:
            result = await self._execute(
                actor=actor,
                community_id=community_id,
                action="community.logo.update",
                payload={
                    "original_name": normalized_name,
                    "content_type": content_type,
                    "size_bytes": len(content),
                    "sha256": content_sha256,
                },
                idempotency_key=idempotency_key,
                request_id=request_id,
                checked_at=checked_at,
                mutation=mutation,
            )
        except Exception:
            if stored_object_key is not None:
                self.storage.delete(stored_object_key)
            raise
        return CommunityLogoData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def get_logo(
        self,
        *,
        actor: CommunityActorScope,
        community_id: UUID,
    ) -> StoredFile:
        await self._find(tenant_id=actor.tenant_id, community_id=community_id)
        file_record = await self.session.scalar(
            select(StoredFile)
            .join(FileBinding, FileBinding.file_id == StoredFile.id)
            .where(
                StoredFile.tenant_id == actor.tenant_id,
                StoredFile.community_id == community_id,
                StoredFile.purpose == "community_logo",
                StoredFile.status == "active",
                StoredFile.scan_status == "clean",
                FileBinding.resource_type == "community",
                FileBinding.resource_id == community_id,
                FileBinding.binding_type == "community_logo",
                FileBinding.status == "active",
            )
        )
        if file_record is None:
            raise CommunityLogoNotAvailableError("community logo is unavailable")
        return file_record

    async def _execute(
        self,
        *,
        actor: CommunityActorScope,
        community_id: UUID,
        action: str,
        payload: dict[str, object],
        idempotency_key: UUID,
        request_id: str,
        checked_at: datetime,
        mutation,
    ):
        return await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action=action,
                idempotency_key=idempotency_key,
                request_fingerprint=build_community_action_fingerprint(
                    action=action,
                    community_id=community_id,
                    payload=payload,
                ),
                expires_at=checked_at + timedelta(days=1),
            ),
            mutation,
            now=checked_at,
        )

    async def _find(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        lock: bool = False,
    ) -> Community:
        statement = select(Community).where(
            Community.id == community_id,
            Community.tenant_id == tenant_id,
            Community.deleted_at.is_(None),
        )
        if lock:
            statement = statement.with_for_update()
        community = await self.session.scalar(statement)
        if community is None:
            raise CommunityNotFoundError("community is unavailable")
        return community

    async def _require_unique_name(
        self,
        *,
        tenant_id: UUID,
        name: str,
        exclude_id: UUID | None = None,
    ) -> None:
        statement = select(Community.id).where(
            Community.tenant_id == tenant_id,
            func.lower(Community.name) == name.lower(),
            Community.deleted_at.is_(None),
        )
        if exclude_id is not None:
            statement = statement.where(Community.id != exclude_id)
        if await self.session.scalar(statement) is not None:
            raise CommunityDuplicateError("community name already exists")

    async def _active_count(self, *, tenant_id: UUID) -> int:
        return int(
            await self.session.scalar(
                select(func.count(Community.id)).where(
                    Community.tenant_id == tenant_id,
                    Community.status == "active",
                    Community.deleted_at.is_(None),
                )
            )
            or 0
        )

    async def _ensure_creator_access(
        self,
        *,
        actor: CommunityActorScope,
        community: Community,
    ) -> None:
        membership = await self.session.scalar(
            select(GroupMember)
            .where(
                GroupMember.id == actor.member_id,
                GroupMember.tenant_id == actor.tenant_id,
                GroupMember.user_id == actor.user_id,
                GroupMember.status == "active",
                GroupMember.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if membership is None:
            raise CommunityStateConflictError("creator membership is unavailable")
        if membership.data_scope_type == "TENANT_ALL":
            return
        community_ids = {str(actor.community_id), str(community.id)}
        if membership.data_scope_type == "COMMUNITY_SET":
            community_ids.update(
                str(item) for item in membership.data_scope_json.get("community_ids", [])
            )
        membership.data_scope_type = "COMMUNITY_SET"
        membership.data_scope_json = {"community_ids": sorted(community_ids)}
        membership.version += 1
        await self.session.flush()

    async def _counts_by_community(
        self,
        *,
        tenant_id: UUID,
        community_ids: list[UUID],
    ) -> dict[UUID, _CommunityCounts]:
        if not community_ids:
            return {}

        async def grouped(model):
            result = await self.session.execute(
                select(
                    model.community_id,
                    func.count(model.id).filter(model.deleted_at.is_(None)),
                    func.count(model.id),
                )
                .where(
                    model.tenant_id == tenant_id,
                    model.community_id.in_(community_ids),
                )
                .group_by(model.community_id)
            )
            return {
                community_id: (int(visible_count), int(historical_count))
                for community_id, visible_count, historical_count in result
            }

        buildings = await grouped(Building)
        rooms = await grouped(Room)
        shops = await grouped(Shop)
        parking_ledgers = await grouped(ParkingLedger)
        group_rows = await self.session.execute(
            select(Group.primary_community_id, func.count(Group.id))
            .where(
                Group.tenant_id == tenant_id,
                Group.primary_community_id.in_(community_ids),
                Group.deleted_at.is_(None),
            )
            .group_by(Group.primary_community_id)
        )
        groups = {community_id: int(count) for community_id, count in group_rows}
        profile_rows = await self.session.execute(
            select(UserProfile.default_community_id, func.count(UserProfile.id))
            .where(
                UserProfile.default_tenant_id == tenant_id,
                UserProfile.default_community_id.in_(community_ids),
                UserProfile.deleted_at.is_(None),
            )
            .group_by(UserProfile.default_community_id)
        )
        profiles = {community_id: int(count) for community_id, count in profile_rows}
        session_rows = await self.session.execute(
            select(Session.community_id, func.count(Session.id))
            .where(
                Session.tenant_id == tenant_id,
                Session.community_id.in_(community_ids),
                Session.status == "active",
            )
            .group_by(Session.community_id)
        )
        sessions = {community_id: int(count) for community_id, count in session_rows}
        return {
            community_id: _CommunityCounts(
                buildings=buildings.get(community_id, (0, 0))[0],
                rooms=rooms.get(community_id, (0, 0))[0],
                shops=shops.get(community_id, (0, 0))[0],
                parking_ledgers=parking_ledgers.get(community_id, (0, 0))[0],
                historical_business_rows=sum(
                    counts.get(community_id, (0, 0))[1]
                    for counts in (buildings, rooms, shops, parking_ledgers)
                ),
                groups=groups.get(community_id, 0),
                default_profiles=profiles.get(community_id, 0),
                active_sessions=sessions.get(community_id, 0),
            )
            for community_id in community_ids
        }

    async def _active_logo_file_ids(
        self,
        *,
        tenant_id: UUID,
        community_ids: list[UUID],
    ) -> dict[UUID, UUID]:
        if not community_ids:
            return {}
        rows = await self.session.execute(
            select(FileBinding.resource_id, FileBinding.file_id)
            .join(StoredFile, StoredFile.id == FileBinding.file_id)
            .where(
                FileBinding.tenant_id == tenant_id,
                FileBinding.community_id.in_(community_ids),
                FileBinding.resource_type == "community",
                FileBinding.resource_id.in_(community_ids),
                FileBinding.binding_type == "community_logo",
                FileBinding.status == "active",
                StoredFile.status == "active",
                StoredFile.scan_status == "clean",
            )
        )
        return {community_id: file_id for community_id, file_id in rows}

    async def _active_logo_file_id(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
    ) -> UUID | None:
        return (
            await self._active_logo_file_ids(
                tenant_id=tenant_id,
                community_ids=[community_id],
            )
        ).get(community_id)

    def _list_item(
        self,
        community: Community,
        *,
        counts: _CommunityCounts,
        active_count: int,
        current_community_id: UUID,
        logo_file_id: UUID | None,
    ) -> CommunityListItem:
        reasons = self._delete_reasons(
            community=community,
            counts=counts,
            current_community_id=current_community_id,
        )
        can_deactivate = (
            community.status == "active"
            and community.id != current_community_id
            and active_count > 1
        )
        return CommunityListItem(
            community_id=community.id,
            tenant_id=community.tenant_id,
            name=community.name,
            city_code=community.city_code,
            has_address=community.address_ciphertext is not None,
            logo_file_id=logo_file_id,
            timezone=community.timezone,
            status=community.status,
            version=community.version,
            building_count=counts.buildings,
            room_count=counts.rooms,
            shop_count=counts.shops,
            parking_ledger_count=counts.parking_ledgers,
            created_at=community.created_at,
            updated_at=community.updated_at,
            protection=CommunityProtectionData(
                has_business_data=counts.has_business_data,
                can_deactivate=can_deactivate,
                can_delete=community.status == "inactive" and not reasons,
                reasons=reasons,
            ),
        )

    def _detail(
        self,
        community: Community,
        *,
        counts: _CommunityCounts,
        active_count: int,
        current_community_id: UUID,
        logo_file_id: UUID | None,
    ) -> CommunityDetailData:
        item = self._list_item(
            community,
            counts=counts,
            active_count=active_count,
            current_community_id=current_community_id,
            logo_file_id=logo_file_id,
        )
        address = (
            self.protector.decrypt_address(community.address_ciphertext).get_secret_value()
            if community.address_ciphertext
            else None
        )
        return CommunityDetailData(**item.model_dump(), address=address)

    @staticmethod
    def _delete_reasons(
        *,
        community: Community,
        counts: _CommunityCounts,
        current_community_id: UUID,
    ) -> list[str]:
        reasons: list[str] = []
        if community.status != "inactive":
            reasons.append("请先停用小区")
        if community.id == current_community_id:
            reasons.append("当前正在使用的小区需先切换")
        if counts.has_business_data:
            reasons.append("已有楼栋、户号、商铺或车位业务数据")
        if counts.groups:
            reasons.append("仍有群组以该小区作为主要范围")
        if counts.default_profiles:
            reasons.append("仍有用户将该小区设为默认范围")
        if counts.active_sessions:
            reasons.append("仍有活动会话绑定该小区")
        return reasons

    @staticmethod
    def _snapshot(community: Community) -> dict[str, object]:
        return {
            "community_id": str(community.id),
            "name": community.name,
            "city_code": community.city_code,
            "has_address": community.address_ciphertext is not None,
            "timezone": community.timezone,
            "status": community.status,
            "version": community.version,
        }

    @staticmethod
    def _raise_integrity_error(error: IntegrityError) -> None:
        if "uq_communities_tenant_name_active" in str(error.orig):
            raise CommunityDuplicateError("community name already exists") from error
        raise error
