from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.identity.repository import ScopeAccessRepository
from app.domains.profile.schemas import (
    AvatarData,
    ProfileData,
    ProfileScopeData,
    SettingsData,
    UpdateProfileRequest,
    UpdateSettingsRequest,
)
from app.infrastructure.file_storage import FileStorage, normalize_original_name
from app.models.files import FileBinding, StoredFile
from app.models.identity_organization import Community, Tenant, UserProfile
from app.models.profile import UserSettings


class ProfileNotFoundError(RuntimeError):
    pass


class ProfileScopeInvalidError(ValueError):
    pass


class AvatarNotAvailableError(RuntimeError):
    pass


@dataclass(frozen=True)
class ProfileActor:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID


def _fingerprint(action: str, user_id: UUID, payload: dict[str, object]) -> str:
    canonical = json.dumps(
        {
            "action": action,
            "user_id": str(user_id),
            "request": payload,
            "version": 1,
        },
        ensure_ascii=False,
        separators=(",", ":"),
        sort_keys=True,
        default=str,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


class PostgresProfileRepository:
    def __init__(self, session: AsyncSession, storage: FileStorage | None = None) -> None:
        self.session = session
        self.storage = storage

    async def get_profile(self, *, user_id: UUID) -> ProfileData:
        user = await self.session.scalar(
            select(UserProfile).where(
                UserProfile.id == user_id,
                UserProfile.status == "active",
                UserProfile.deleted_at.is_(None),
            )
        )
        if user is None:
            raise ProfileNotFoundError("profile is unavailable")
        return await self._profile_data(user)

    async def update_profile(
        self,
        *,
        actor: ProfileActor,
        payload: UpdateProfileRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ProfileData:
        current_time = now or datetime.now(UTC)
        requested_default = payload.default_scope
        if "default_scope" in payload.model_fields_set and requested_default is not None:
            available = await ScopeAccessRepository(self.session).list_available(
                user_id=actor.user_id
            )
            if not any(
                item.tenant_id == requested_default.tenant_id
                and item.community_id == requested_default.community_id
                for item in available
            ):
                raise ProfileScopeInvalidError("default scope is unavailable to this user")

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            user = await session.scalar(
                select(UserProfile)
                .where(
                    UserProfile.id == actor.user_id,
                    UserProfile.status == "active",
                    UserProfile.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if user is None:
                raise ProfileNotFoundError("profile is unavailable")
            if user.version != payload.version:
                raise GovernedVersionConflictError("profile version no longer matches")
            before = {
                "nickname": user.nickname,
                "city_code": user.city_code,
                "default_tenant_id": str(user.default_tenant_id)
                if user.default_tenant_id
                else None,
                "default_community_id": str(user.default_community_id)
                if user.default_community_id
                else None,
                "version": user.version,
            }
            if "nickname" in payload.model_fields_set:
                user.nickname = payload.nickname
            if "city_code" in payload.model_fields_set:
                user.city_code = payload.city_code
            if "default_scope" in payload.model_fields_set:
                user.default_tenant_id = (
                    requested_default.tenant_id if requested_default is not None else None
                )
                user.default_community_id = (
                    requested_default.community_id if requested_default is not None else None
                )
            user.version += 1
            await session.flush()
            response = await self._profile_data(user)
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type="profile",
                resource_id=user.id,
                before=before,
                after={
                    "nickname": user.nickname,
                    "city_code": user.city_code,
                    "default_tenant_id": str(user.default_tenant_id)
                    if user.default_tenant_id
                    else None,
                    "default_community_id": str(user.default_community_id)
                    if user.default_community_id
                    else None,
                    "version": user.version,
                },
                event_type="profile.updated",
                event_payload={"user_id": str(user.id), "version": user.version},
                reason="用户更新个人资料",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="profile.update",
                idempotency_key=idempotency_key,
                request_fingerprint=_fingerprint(
                    "profile.update",
                    actor.user_id,
                    payload.model_dump(mode="json", exclude_unset=True),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ProfileData.model_validate(result.response_data)

    async def upload_avatar(
        self,
        *,
        actor: ProfileActor,
        original_name: str,
        content_type: str,
        content: bytes,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> AvatarData:
        if self.storage is None:
            raise RuntimeError("profile avatar storage is required")
        current_time = now or datetime.now(UTC)
        normalized_name = normalize_original_name(original_name)
        content_sha256 = hashlib.sha256(content).hexdigest()
        file_id = uuid4()
        binding_id = uuid4()
        stored_object_key: str | None = None

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            nonlocal stored_object_key
            user = await session.scalar(
                select(UserProfile)
                .where(
                    UserProfile.id == actor.user_id,
                    UserProfile.status == "active",
                    UserProfile.deleted_at.is_(None),
                )
                .with_for_update()
            )
            if user is None:
                raise ProfileNotFoundError("profile is unavailable")
            if user.avatar_file_id is not None:
                current_file = await session.get(StoredFile, user.avatar_file_id)
                if (
                    current_file is not None
                    and current_file.status == "active"
                    and current_file.sha256 == content_sha256
                    and current_file.content_type == content_type
                ):
                    existing_avatar = AvatarData(
                        file_id=current_file.id,
                        content_type=current_file.content_type,
                        size_bytes=current_file.size_bytes,
                        profile_version=user.version,
                    )
                    return GovernedActionOutcome(
                        response_status=200,
                        response_data=existing_avatar.model_dump(mode="json"),
                        resource_type="profile",
                        resource_id=user.id,
                        before={"avatar_file_id": str(current_file.id)},
                        after={"avatar_file_id": str(current_file.id)},
                        event_type="profile.avatar.unchanged",
                        event_payload={
                            "user_id": str(user.id),
                            "file_id": str(current_file.id),
                        },
                        reason="相同头像重复上传",
                    )
            stored = await self.storage.save_async(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                purpose="avatar",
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
                purpose="avatar",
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
                        FileBinding.resource_type == "profile",
                        FileBinding.resource_id == actor.user_id,
                        FileBinding.binding_type == "avatar",
                        FileBinding.status == "active",
                    )
                    .with_for_update()
                )
            )
            for old_binding in old_bindings:
                old_binding.status = "inactive"
                old_binding.ended_at = current_time
                old_binding.ended_reason = "用户上传新头像"
                old_binding.version += 1
                old_file = await session.get(StoredFile, old_binding.file_id)
                if old_file is not None:
                    old_file.expires_at = current_time + timedelta(days=1)
                    old_file.version += 1
            session.add(
                FileBinding(
                    id=binding_id,
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    file_id=file_record.id,
                    resource_type="profile",
                    resource_id=actor.user_id,
                    binding_type="avatar",
                    sort_order=0,
                    bound_by_member_id=actor.member_id,
                    status="active",
                )
            )
            user.avatar_file_id = file_record.id
            user.version += 1
            await session.flush()
            response = AvatarData(
                file_id=file_record.id,
                content_type=file_record.content_type,
                size_bytes=file_record.size_bytes,
                profile_version=user.version,
            )
            return GovernedActionOutcome(
                response_status=201,
                response_data=response.model_dump(mode="json"),
                resource_type="profile",
                resource_id=user.id,
                before={"avatar_file_id": str(old_bindings[0].file_id) if old_bindings else None},
                after={"avatar_file_id": str(file_record.id), "version": user.version},
                event_type="profile.avatar_updated",
                event_payload={"user_id": str(user.id), "file_id": str(file_record.id)},
                reason="用户更新头像",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="profile.avatar.update",
                    idempotency_key=idempotency_key,
                    request_fingerprint=_fingerprint(
                        "profile.avatar.update",
                        actor.user_id,
                        {
                            "original_name": normalized_name,
                            "content_type": content_type,
                            "size_bytes": len(content),
                            "sha256": content_sha256,
                        },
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
        return AvatarData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def get_avatar(self, *, user_id: UUID) -> StoredFile:
        file_record = await self.session.scalar(
            select(StoredFile)
            .join(FileBinding, FileBinding.file_id == StoredFile.id)
            .join(UserProfile, UserProfile.avatar_file_id == StoredFile.id)
            .where(
                UserProfile.id == user_id,
                UserProfile.status == "active",
                UserProfile.deleted_at.is_(None),
                StoredFile.purpose == "avatar",
                StoredFile.status == "active",
                StoredFile.scan_status == "clean",
                FileBinding.resource_type == "profile",
                FileBinding.resource_id == user_id,
                FileBinding.binding_type == "avatar",
                FileBinding.status == "active",
            )
        )
        if file_record is None:
            raise AvatarNotAvailableError("avatar is unavailable")
        return file_record

    async def get_settings(self, *, user_id: UUID) -> SettingsData:
        settings = await self.session.get(UserSettings, user_id)
        if settings is None:
            return SettingsData(
                in_app_notifications_enabled=True,
                wechat_notifications_enabled=False,
                version=1,
            )
        return self._settings_data(settings)

    async def update_settings(
        self,
        *,
        actor: ProfileActor,
        payload: UpdateSettingsRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> SettingsData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            settings = await session.scalar(
                select(UserSettings).where(UserSettings.user_id == actor.user_id).with_for_update()
            )
            if settings is None:
                if payload.version != 1:
                    raise GovernedVersionConflictError("settings version no longer matches")
                settings = UserSettings(
                    user_id=actor.user_id,
                    in_app_notifications_enabled=payload.in_app_notifications_enabled,
                    wechat_notifications_enabled=payload.wechat_notifications_enabled,
                    version=2,
                )
                session.add(settings)
                before = {
                    "in_app_notifications_enabled": True,
                    "wechat_notifications_enabled": False,
                    "version": 1,
                }
            else:
                if settings.version != payload.version:
                    raise GovernedVersionConflictError("settings version no longer matches")
                before = self._settings_data(settings).model_dump(mode="json")
                settings.in_app_notifications_enabled = payload.in_app_notifications_enabled
                settings.wechat_notifications_enabled = payload.wechat_notifications_enabled
                settings.version += 1
            await session.flush()
            response = self._settings_data(settings)
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type="user_settings",
                resource_id=actor.user_id,
                before=before,
                after=response.model_dump(mode="json"),
                event_type="profile.settings_updated",
                event_payload={"user_id": str(actor.user_id), "version": settings.version},
                reason="用户更新个人设置",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="profile.settings.update",
                idempotency_key=idempotency_key,
                request_fingerprint=_fingerprint(
                    "profile.settings.update",
                    actor.user_id,
                    payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return SettingsData.model_validate(result.response_data)

    async def _profile_data(self, user: UserProfile) -> ProfileData:
        default_scope = None
        if user.default_tenant_id is not None and user.default_community_id is not None:
            row = (
                await self.session.execute(
                    select(Tenant.name, Community.name)
                    .join(Community, Community.tenant_id == Tenant.id)
                    .where(
                        Tenant.id == user.default_tenant_id,
                        Tenant.status == "active",
                        Tenant.deleted_at.is_(None),
                        Community.id == user.default_community_id,
                        Community.status == "active",
                        Community.deleted_at.is_(None),
                    )
                )
            ).one_or_none()
            if row is not None:
                default_scope = ProfileScopeData(
                    tenant_id=user.default_tenant_id,
                    tenant_name=row[0],
                    community_id=user.default_community_id,
                    community_name=row[1],
                )
        return ProfileData(
            user_id=user.id,
            nickname=user.nickname,
            city_code=user.city_code,
            avatar_file_id=user.avatar_file_id,
            default_scope=default_scope,
            version=user.version,
        )

    @staticmethod
    def _settings_data(settings: UserSettings) -> SettingsData:
        return SettingsData(
            in_app_notifications_enabled=settings.in_app_notifications_enabled,
            wechat_notifications_enabled=settings.wechat_notifications_enabled,
            version=settings.version,
        )
