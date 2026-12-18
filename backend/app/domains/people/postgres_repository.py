from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from pydantic import SecretStr
from sqlalchemy import and_, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.cursor_pagination import InvalidCursorError, decode_cursor, encode_cursor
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
from app.domains.people.schemas import (
    BindRoomSubjectRequest,
    NewSubjectInput,
    RoomSubjectBindingData,
    RoomSubjectsListData,
    RoomSubjectUnboundData,
    SubjectAssetData,
    SubjectContactData,
    SubjectContactInput,
    SubjectData,
    SubjectSearchData,
    SubjectSearchItemData,
    UnbindRoomSubjectRequest,
    UpdateRoomSubjectBindingRequest,
    UpdateSubjectRequest,
)
from app.domains.people.security import SubjectDataProtector
from app.domains.people.service import (
    RoomSubjectBindingNotFoundError,
    RoomSubjectDuplicateError,
    SubjectContactDuplicateError,
    SubjectCreditCodeDuplicateError,
    SubjectNotFoundError,
    SubjectStateConflictError,
    build_subject_action_fingerprint,
)
from app.models.buildings import Building, BuildingUnit, Room
from app.models.parking import ParkingSpace, ParkingSubjectBinding
from app.models.people import RoomSubjectBinding, Subject, SubjectContact
from app.models.shops import Shop, ShopSubjectBinding


@dataclass(frozen=True)
class SubjectsActorScope:
    user_id: UUID
    member_id: UUID
    tenant_id: UUID
    community_id: UUID
    resource_scope: ResourceScope


class PostgresSubjectsRepository:
    def __init__(self, session: AsyncSession, protector: SubjectDataProtector) -> None:
        self.session = session
        self.protector = protector

    async def list_room_subjects(
        self,
        *,
        actor: SubjectsActorScope,
        room_id: UUID,
        include_sensitive: bool = False,
    ) -> RoomSubjectsListData:
        await self._room(self.session, actor=actor, room_id=room_id, lock=False)
        bindings = list(
            (
                await self.session.scalars(
                    select(RoomSubjectBinding)
                    .where(
                        RoomSubjectBinding.tenant_id == actor.tenant_id,
                        RoomSubjectBinding.community_id == actor.community_id,
                        RoomSubjectBinding.room_id == room_id,
                        RoomSubjectBinding.status == "active",
                        RoomSubjectBinding.deleted_at.is_(None),
                    )
                    .order_by(
                        RoomSubjectBinding.relation_type,
                        RoomSubjectBinding.created_at,
                        RoomSubjectBinding.id,
                    )
                )
            ).all()
        )
        items = [
            await self._binding_data(
                self.session,
                binding=binding,
                include_sensitive=include_sensitive,
            )
            for binding in bindings
        ]
        return RoomSubjectsListData(room_id=room_id, items=items, total=len(items))

    async def get_subject(
        self,
        *,
        actor: SubjectsActorScope,
        subject_id: UUID,
        include_sensitive: bool,
    ) -> SubjectData:
        subject = await self._visible_subject(
            self.session,
            actor=actor,
            subject_id=subject_id,
            lock=False,
        )
        return await self._subject_data(
            self.session,
            subject=subject,
            include_sensitive=include_sensitive,
            actor=actor,
        )

    async def search_subjects(
        self,
        *,
        actor: SubjectsActorScope,
        name: str | None,
        phone: SecretStr | None,
        credit_code: SecretStr | None,
        subject_type: str | None,
        cursor: str | None,
        page_size: int,
    ) -> SubjectSearchData:
        normalized_name = (name or "").strip()
        phone_hash = self.protector.protect_phone(phone).phone_hash if phone is not None else None
        credit_code_hash = (
            self.protector.protect_credit_code(credit_code).credit_code_hash
            if credit_code is not None
            else None
        )
        name_fingerprint = (
            self.protector.fingerprint_text(SecretStr(normalized_name)) if normalized_name else ""
        )
        filter_signature = (
            f"{name_fingerprint}|{phone_hash or ''}|{credit_code_hash or ''}|{subject_type or ''}"
        )
        visible_room_binding = (
            select(RoomSubjectBinding.id)
            .where(
                RoomSubjectBinding.tenant_id == actor.tenant_id,
                RoomSubjectBinding.community_id == actor.community_id,
                RoomSubjectBinding.subject_id == Subject.id,
                RoomSubjectBinding.status == "active",
                RoomSubjectBinding.deleted_at.is_(None),
                RoomSubjectBinding.room_id.in_(
                    select(Room.id).where(
                        Room.tenant_id == actor.tenant_id,
                        Room.community_id == actor.community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                ),
            )
            .exists()
        )
        conditions = [
            Subject.tenant_id == actor.tenant_id,
            Subject.status == "active",
            Subject.deleted_at.is_(None),
            or_(
                visible_room_binding,
                select(ShopSubjectBinding.id)
                .where(
                    ShopSubjectBinding.tenant_id == actor.tenant_id,
                    ShopSubjectBinding.community_id == actor.community_id,
                    ShopSubjectBinding.subject_id == Subject.id,
                    ShopSubjectBinding.status == "active",
                    ShopSubjectBinding.deleted_at.is_(None),
                    ShopSubjectBinding.shop_id.in_(
                        select(Shop.id).where(
                            Shop.tenant_id == actor.tenant_id,
                            Shop.community_id == actor.community_id,
                            Shop.deleted_at.is_(None),
                            self._shop_scope_condition(actor.resource_scope),
                        )
                    ),
                )
                .exists(),
                select(ParkingSubjectBinding.id)
                .join(ParkingSpace, ParkingSpace.id == ParkingSubjectBinding.space_id)
                .where(
                    ParkingSubjectBinding.tenant_id == actor.tenant_id,
                    ParkingSubjectBinding.community_id == actor.community_id,
                    ParkingSubjectBinding.subject_id == Subject.id,
                    ParkingSubjectBinding.status == "active",
                    ParkingSubjectBinding.deleted_at.is_(None),
                    ParkingSpace.deleted_at.is_(None),
                    parking_ledger_scope_condition(
                        actor.resource_scope,
                        ParkingSpace.ledger_id,
                    ),
                )
                .exists(),
            ),
        ]
        if normalized_name:
            escaped_name = (
                normalized_name.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            )
            conditions.append(
                or_(
                    Subject.individual_name.ilike(f"%{escaped_name}%", escape="\\"),
                    Subject.organization_name.ilike(f"%{escaped_name}%", escape="\\"),
                )
            )
        if phone is not None:
            conditions.append(
                select(SubjectContact.id)
                .where(
                    SubjectContact.tenant_id == actor.tenant_id,
                    SubjectContact.subject_id == Subject.id,
                    SubjectContact.value_hash == phone_hash,
                    SubjectContact.status == "active",
                    SubjectContact.deleted_at.is_(None),
                )
                .exists()
            )
        if credit_code is not None:
            conditions.append(Subject.credit_code_hash == credit_code_hash)
        if subject_type is not None:
            conditions.append(Subject.subject_type == subject_type)

        if cursor is not None:
            payload = decode_cursor(cursor)
            try:
                cursor_created_at = datetime.fromisoformat(str(payload["created_at"]))
                cursor_id = UUID(str(payload["id"]))
                cursor_filter = str(payload["filter"])
            except (KeyError, TypeError, ValueError) as error:
                raise InvalidCursorError("subject search cursor is invalid") from error
            if cursor_created_at.tzinfo is None or cursor_filter != filter_signature:
                raise InvalidCursorError("subject search cursor does not match current filters")
            conditions.append(
                or_(
                    Subject.created_at < cursor_created_at,
                    and_(Subject.created_at == cursor_created_at, Subject.id < cursor_id),
                )
            )
        page = list(
            (
                await self.session.scalars(
                    select(Subject)
                    .where(*conditions)
                    .order_by(Subject.created_at.desc(), Subject.id.desc())
                    .limit(page_size + 1)
                )
            ).all()
        )
        has_more = len(page) > page_size
        subjects = page[:page_size]
        items = [
            SubjectSearchItemData(
                subject=await self._subject_data(
                    self.session,
                    subject=subject,
                    include_sensitive=False,
                ),
                asset_labels=await self._subject_asset_labels(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    resource_scope=actor.resource_scope,
                    subject_id=subject.id,
                ),
            )
            for subject in subjects
        ]
        next_cursor = None
        if has_more and subjects:
            last_subject = subjects[-1]
            next_cursor = encode_cursor(
                {
                    "created_at": last_subject.created_at.isoformat(),
                    "id": str(last_subject.id),
                    "filter": filter_signature,
                }
            )
        return SubjectSearchData(
            items=items,
            next_cursor=next_cursor,
            has_more=has_more,
        )

    async def bind_room_subject(
        self,
        *,
        actor: SubjectsActorScope,
        room_id: UUID,
        payload: BindRoomSubjectRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomSubjectBindingData:
        current_time = now or datetime.now(UTC)
        fingerprint_payload = self._bind_fingerprint_payload(payload)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._room(session, actor=actor, room_id=room_id, lock=True)
            self._assert_room_writable(room)
            created_subject = payload.subject is not None
            if payload.subject is not None:
                subject = await self._create_subject(
                    session,
                    tenant_id=actor.tenant_id,
                    payload=payload.subject,
                )
            else:
                assert payload.subject_id is not None
                subject = await self._visible_subject(
                    session,
                    actor=actor,
                    subject_id=payload.subject_id,
                    lock=True,
                )
            duplicate = await session.scalar(
                select(RoomSubjectBinding.id).where(
                    RoomSubjectBinding.room_id == room_id,
                    RoomSubjectBinding.subject_id == subject.id,
                    RoomSubjectBinding.status == "active",
                    RoomSubjectBinding.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise RoomSubjectDuplicateError("subject already has an active room binding")

            replaced_primary_id = None
            if payload.relation_type == "primary_owner":
                replaced_primary_id = await self._demote_current_primary(
                    session,
                    room_id=room_id,
                    exclude_binding_id=None,
                )

            binding = RoomSubjectBinding(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room_id,
                subject_id=subject.id,
                relation_type=payload.relation_type,
                source=payload.source,
                reviewed_by_member_id=actor.member_id,
                started_at=payload.started_at or current_time,
                status="active",
            )
            session.add(binding)
            await session.flush()
            data = await self._binding_data(session, binding=binding, include_sensitive=False)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="room_subject_binding",
                resource_id=binding.id,
                before={
                    "room_id": str(room_id),
                    "replaced_primary_binding_id": (
                        str(replaced_primary_id) if replaced_primary_id else None
                    ),
                },
                after={
                    "room_id": str(room_id),
                    "subject_id": str(subject.id),
                    "subject_type": subject.subject_type,
                    "relation_type": binding.relation_type,
                    "status": binding.status,
                    "version": binding.version,
                },
                event_type=(
                    "subject.created_and_bound" if created_subject else "room_subject.bound"
                ),
                event_payload={
                    "binding_id": str(binding.id),
                    "room_id": str(room_id),
                    "subject_id": str(subject.id),
                    "subject_type": subject.subject_type,
                    "relation_type": binding.relation_type,
                    "version": binding.version,
                },
                reason="创建或绑定户号主体关系",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="room_subject.bind",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_subject_action_fingerprint(
                        resource_id=room_id,
                        action="room_subject.bind",
                        payload=fingerprint_payload,
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return RoomSubjectBindingData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def update_subject(
        self,
        *,
        actor: SubjectsActorScope,
        subject_id: UUID,
        payload: UpdateSubjectRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> SubjectData:
        current_time = now or datetime.now(UTC)
        fingerprint_payload = self._subject_update_fingerprint_payload(payload)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            subject = await self._visible_subject(
                session,
                actor=actor,
                subject_id=subject_id,
                lock=True,
            )
            self._assert_version(subject.version, payload.version)
            changed = payload.model_fields_set - {"version"}
            self._assert_update_matches_subject_type(subject, payload, changed)
            before = {
                "subject_type": subject.subject_type,
                "display_name": self._display_name(subject),
                "status": subject.status,
                "version": subject.version,
                "contact_count": await self._active_contact_count(session, subject.id),
                "has_credit_code": subject.credit_code_hash is not None,
                "has_note": subject.note_ciphertext is not None,
            }
            if "individual_name" in changed:
                subject.individual_name = payload.individual_name
            if "organization_name" in changed:
                subject.organization_name = payload.organization_name
            if "credit_code" in changed and payload.credit_code is not None:
                protected_code = self.protector.protect_credit_code(payload.credit_code)
                subject.credit_code_hash = protected_code.credit_code_hash
                subject.credit_code_ciphertext = protected_code.credit_code_ciphertext
            # 身份证：传 null 清除，传值覆盖保存
            if "id_card" in changed:
                if payload.id_card is None:
                    subject.id_card_hash = None
                    subject.id_card_ciphertext = None
                    subject.id_card_masked = None
                else:
                    protected_id = self.protector.protect_id_card(payload.id_card)
                    subject.id_card_hash = protected_id.id_card_hash
                    subject.id_card_ciphertext = protected_id.id_card_ciphertext
                    subject.id_card_masked = protected_id.id_card_masked
            if "note" in changed:
                subject.note_ciphertext = (
                    self.protector.encrypt_note(payload.note) if payload.note is not None else None
                )
            if "contacts" in changed and payload.contacts is not None:
                await self._replace_contacts(
                    session,
                    tenant_id=actor.tenant_id,
                    subject_id=subject.id,
                    contacts=payload.contacts,
                )
            subject.version += 1
            await session.flush()
            data = await self._subject_data(session, subject=subject, include_sensitive=False)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="subject",
                resource_id=subject.id,
                before=before,
                after={
                    "subject_type": subject.subject_type,
                    "display_name": self._display_name(subject),
                    "status": subject.status,
                    "version": subject.version,
                    "contact_count": len(data.contacts),
                    "has_credit_code": subject.credit_code_hash is not None,
                    "has_note": data.has_note,
                },
                event_type="subject.updated",
                event_payload={
                    "subject_id": str(subject.id),
                    "subject_type": subject.subject_type,
                    "version": subject.version,
                    "changed_fields": sorted(changed),
                },
                reason="编辑主体主数据",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="subject.update",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_subject_action_fingerprint(
                        resource_id=subject_id,
                        action="subject.update",
                        payload=fingerprint_payload,
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return SubjectData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def update_binding(
        self,
        *,
        actor: SubjectsActorScope,
        room_id: UUID,
        binding_id: UUID,
        payload: UpdateRoomSubjectBindingRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomSubjectBindingData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._room(session, actor=actor, room_id=room_id, lock=True)
            self._assert_room_writable(room)
            binding = await self._binding(
                session,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room_id,
                binding_id=binding_id,
                lock=True,
            )
            self._assert_version(binding.version, payload.version)
            if binding.status != "active":
                raise SubjectStateConflictError("inactive binding cannot be edited")
            previous_relation = binding.relation_type
            replaced_primary_id = None
            if payload.relation_type == "primary_owner" and previous_relation != "primary_owner":
                replaced_primary_id = await self._demote_current_primary(
                    session,
                    room_id=room_id,
                    exclude_binding_id=binding.id,
                )
            binding.relation_type = payload.relation_type
            binding.reviewed_by_member_id = actor.member_id
            binding.version += 1
            await session.flush()
            data = await self._binding_data(session, binding=binding, include_sensitive=False)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="room_subject_binding",
                resource_id=binding.id,
                before={
                    "relation_type": previous_relation,
                    "version": payload.version,
                    "replaced_primary_binding_id": (
                        str(replaced_primary_id) if replaced_primary_id else None
                    ),
                },
                after={
                    "relation_type": binding.relation_type,
                    "version": binding.version,
                    "status": binding.status,
                },
                event_type="room_subject.binding_updated",
                event_payload={
                    "binding_id": str(binding.id),
                    "room_id": str(room_id),
                    "subject_id": str(binding.subject_id),
                    "relation_type": binding.relation_type,
                    "version": binding.version,
                },
                reason="修改户号主体关系",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="room_subject.binding_update",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_subject_action_fingerprint(
                        resource_id=binding_id,
                        action="room_subject.binding_update",
                        payload=payload.model_dump(mode="json"),
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            self._raise_integrity_error(error)
        return RoomSubjectBindingData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def unbind_room_subject(
        self,
        *,
        actor: SubjectsActorScope,
        room_id: UUID,
        binding_id: UUID,
        payload: UnbindRoomSubjectRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> RoomSubjectUnboundData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            room = await self._room(session, actor=actor, room_id=room_id, lock=True)
            self._assert_room_writable(room)
            binding = await self._binding(
                session,
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                room_id=room_id,
                binding_id=binding_id,
                lock=True,
            )
            self._assert_version(binding.version, payload.version)
            if binding.status != "active":
                raise SubjectStateConflictError("binding is already inactive")
            previous_relation = binding.relation_type
            binding.status = "inactive"
            binding.ended_at = current_time
            binding.reviewed_by_member_id = actor.member_id
            binding.version += 1
            await session.flush()
            response_data = {
                "binding_id": str(binding.id),
                "room_id": str(binding.room_id),
                "subject_id": str(binding.subject_id),
                "status": "inactive",
                "ended_at": current_time.isoformat(),
                "version": binding.version,
            }
            return GovernedActionOutcome(
                response_status=200,
                response_data=response_data,
                resource_type="room_subject_binding",
                resource_id=binding.id,
                before={
                    "relation_type": previous_relation,
                    "status": "active",
                    "version": payload.version,
                },
                after={
                    "relation_type": previous_relation,
                    "status": "inactive",
                    "version": binding.version,
                },
                event_type="room_subject.unbound",
                event_payload={
                    "binding_id": str(binding.id),
                    "room_id": str(binding.room_id),
                    "subject_id": str(binding.subject_id),
                    "version": binding.version,
                },
                reason=payload.reason,
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="room_subject.unbind",
                idempotency_key=idempotency_key,
                request_fingerprint=build_subject_action_fingerprint(
                    resource_id=binding_id,
                    action="room_subject.unbind",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return RoomSubjectUnboundData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def _create_subject(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        payload: NewSubjectInput,
    ) -> Subject:
        protected_code = (
            self.protector.protect_credit_code(payload.credit_code)
            if payload.credit_code is not None
            else None
        )
        protected_id = (
            self.protector.protect_id_card(payload.id_card)
            if payload.id_card is not None
            else None
        )
        subject = Subject(
            id=uuid4(),
            tenant_id=tenant_id,
            subject_type=payload.subject_type,
            individual_name=payload.individual_name,
            organization_name=payload.organization_name,
            credit_code_hash=(protected_code.credit_code_hash if protected_code else None),
            credit_code_ciphertext=(
                protected_code.credit_code_ciphertext if protected_code else None
            ),
            id_card_hash=(protected_id.id_card_hash if protected_id else None),
            id_card_ciphertext=(protected_id.id_card_ciphertext if protected_id else None),
            id_card_masked=(protected_id.id_card_masked if protected_id else None),
            note_ciphertext=(
                self.protector.encrypt_note(payload.note) if payload.note is not None else None
            ),
            status="active",
        )
        session.add(subject)
        await session.flush()
        await self._replace_contacts(
            session,
            tenant_id=tenant_id,
            subject_id=subject.id,
            contacts=payload.contacts,
        )
        return subject

    async def _replace_contacts(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        subject_id: UUID,
        contacts: list[SubjectContactInput],
    ) -> None:
        protected = [self.protector.protect_phone(contact.value) for contact in contacts]
        hashes = [item.phone_hash for item in protected]
        if len(hashes) != len(set(hashes)):
            raise SubjectContactDuplicateError("subject contact list contains duplicate values")
        await session.execute(
            update(SubjectContact)
            .where(
                SubjectContact.tenant_id == tenant_id,
                SubjectContact.subject_id == subject_id,
                SubjectContact.status == "active",
                SubjectContact.deleted_at.is_(None),
            )
            .values(status="inactive", version=SubjectContact.version + 1)
        )
        session.add_all(
            [
                SubjectContact(
                    id=uuid4(),
                    tenant_id=tenant_id,
                    subject_id=subject_id,
                    contact_type=contact.contact_type,
                    value_hash=protected_value.phone_hash,
                    value_ciphertext=protected_value.phone_ciphertext,
                    contact_label=contact.label,
                    is_primary=contact.is_primary,
                    status="active",
                )
                for contact, protected_value in zip(contacts, protected, strict=True)
            ]
        )
        await session.flush()

    async def _room(
        self,
        session: AsyncSession,
        *,
        actor: SubjectsActorScope,
        room_id: UUID,
        lock: bool,
    ) -> Room:
        statement = select(Room).where(
            Room.id == room_id,
            Room.tenant_id == actor.tenant_id,
            Room.community_id == actor.community_id,
            Room.deleted_at.is_(None),
            room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
        )
        if lock:
            statement = statement.with_for_update()
        room = await session.scalar(statement)
        if room is None:
            raise RoomSubjectBindingNotFoundError("room is unavailable in current scope")
        return room

    async def _visible_subject(
        self,
        session: AsyncSession,
        *,
        actor: SubjectsActorScope,
        subject_id: UUID,
        lock: bool,
    ) -> Subject:
        visible_room_binding = (
            select(RoomSubjectBinding.id)
            .where(
                RoomSubjectBinding.tenant_id == actor.tenant_id,
                RoomSubjectBinding.community_id == actor.community_id,
                RoomSubjectBinding.subject_id == subject_id,
                RoomSubjectBinding.deleted_at.is_(None),
                RoomSubjectBinding.room_id.in_(
                    select(Room.id).where(
                        Room.tenant_id == actor.tenant_id,
                        Room.community_id == actor.community_id,
                        Room.deleted_at.is_(None),
                        room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                    )
                ),
            )
            .exists()
        )
        statement = select(Subject).where(
            Subject.id == subject_id,
            Subject.tenant_id == actor.tenant_id,
            Subject.deleted_at.is_(None),
            or_(
                visible_room_binding,
                select(ShopSubjectBinding.id)
                .where(
                    ShopSubjectBinding.tenant_id == actor.tenant_id,
                    ShopSubjectBinding.community_id == actor.community_id,
                    ShopSubjectBinding.subject_id == subject_id,
                    ShopSubjectBinding.deleted_at.is_(None),
                    ShopSubjectBinding.shop_id.in_(
                        select(Shop.id).where(
                            Shop.tenant_id == actor.tenant_id,
                            Shop.community_id == actor.community_id,
                            Shop.deleted_at.is_(None),
                            self._shop_scope_condition(actor.resource_scope),
                        )
                    ),
                )
                .exists(),
                select(ParkingSubjectBinding.id)
                .join(ParkingSpace, ParkingSpace.id == ParkingSubjectBinding.space_id)
                .where(
                    ParkingSubjectBinding.tenant_id == actor.tenant_id,
                    ParkingSubjectBinding.community_id == actor.community_id,
                    ParkingSubjectBinding.subject_id == subject_id,
                    ParkingSubjectBinding.deleted_at.is_(None),
                    ParkingSpace.deleted_at.is_(None),
                    parking_ledger_scope_condition(
                        actor.resource_scope,
                        ParkingSpace.ledger_id,
                    ),
                )
                .exists(),
            ),
        )
        if lock:
            statement = statement.with_for_update()
        subject = await session.scalar(statement)
        if subject is None:
            raise SubjectNotFoundError("subject is unavailable in current scope")
        return subject

    async def _subject_asset_labels(
        self,
        *,
        tenant_id: UUID,
        community_id: UUID,
        subject_id: UUID,
        resource_scope: ResourceScope,
    ) -> list[str]:
        rows = (
            await self.session.execute(
                select(Building.name, BuildingUnit.name, Room.display_name)
                .select_from(RoomSubjectBinding)
                .join(Room, Room.id == RoomSubjectBinding.room_id)
                .join(BuildingUnit, BuildingUnit.id == Room.unit_id)
                .join(Building, Building.id == Room.building_id)
                .where(
                    RoomSubjectBinding.tenant_id == tenant_id,
                    RoomSubjectBinding.community_id == community_id,
                    RoomSubjectBinding.subject_id == subject_id,
                    RoomSubjectBinding.status == "active",
                    RoomSubjectBinding.deleted_at.is_(None),
                    Room.deleted_at.is_(None),
                    BuildingUnit.deleted_at.is_(None),
                    Building.deleted_at.is_(None),
                    room_scope_condition(resource_scope, Room.building_id, Room.id),
                )
                .order_by(Building.name, BuildingUnit.sort_order, Room.position_order)
                .limit(3)
            )
        ).all()
        labels = [f"{building} · {unit} · {room}" for building, unit, room in rows]
        remaining = max(0, 3 - len(labels))
        if remaining:
            shop_rows = (
                await self.session.execute(
                    select(Shop.shop_no, Building.name)
                    .select_from(ShopSubjectBinding)
                    .join(Shop, Shop.id == ShopSubjectBinding.shop_id)
                    .outerjoin(Building, Building.id == Shop.building_id)
                    .where(
                        ShopSubjectBinding.tenant_id == tenant_id,
                        ShopSubjectBinding.community_id == community_id,
                        ShopSubjectBinding.subject_id == subject_id,
                        ShopSubjectBinding.status == "active",
                        ShopSubjectBinding.deleted_at.is_(None),
                        Shop.deleted_at.is_(None),
                        self._shop_scope_condition(resource_scope),
                    )
                    .order_by(Building.name, Shop.floor_no, Shop.shop_no)
                    .limit(remaining)
                )
            ).all()
            labels.extend(
                f"{building or '独立商铺'} · {shop_no}" for shop_no, building in shop_rows
            )
        remaining = max(0, 3 - len(labels))
        if remaining:
            parking_rows = (
                await self.session.execute(
                    select(ParkingSpace.space_no, ParkingSpace.floor_label)
                    .select_from(ParkingSubjectBinding)
                    .join(ParkingSpace, ParkingSpace.id == ParkingSubjectBinding.space_id)
                    .where(
                        ParkingSubjectBinding.tenant_id == tenant_id,
                        ParkingSubjectBinding.community_id == community_id,
                        ParkingSubjectBinding.subject_id == subject_id,
                        ParkingSubjectBinding.status == "active",
                        ParkingSubjectBinding.deleted_at.is_(None),
                        ParkingSpace.deleted_at.is_(None),
                        parking_ledger_scope_condition(
                            resource_scope,
                            ParkingSpace.ledger_id,
                        ),
                    )
                    .order_by(ParkingSpace.floor_label, ParkingSpace.position_order)
                    .limit(remaining)
                )
            ).all()
            labels.extend(
                f"车位 {floor_label} · {space_no}" for space_no, floor_label in parking_rows
            )
        return labels

    async def _subject_assets(
        self,
        *,
        actor: SubjectsActorScope,
        subject_id: UUID,
    ) -> list[SubjectAssetData]:
        rows = (
            await self.session.execute(
                select(RoomSubjectBinding, Building.name, BuildingUnit.name, Room.display_name)
                .select_from(RoomSubjectBinding)
                .join(Room, Room.id == RoomSubjectBinding.room_id)
                .join(BuildingUnit, BuildingUnit.id == Room.unit_id)
                .join(Building, Building.id == Room.building_id)
                .where(
                    RoomSubjectBinding.tenant_id == actor.tenant_id,
                    RoomSubjectBinding.community_id == actor.community_id,
                    RoomSubjectBinding.subject_id == subject_id,
                    RoomSubjectBinding.deleted_at.is_(None),
                    Room.deleted_at.is_(None),
                    BuildingUnit.deleted_at.is_(None),
                    Building.deleted_at.is_(None),
                    room_scope_condition(actor.resource_scope, Room.building_id, Room.id),
                )
                .order_by(
                    RoomSubjectBinding.status,
                    Building.name,
                    BuildingUnit.sort_order,
                    Room.position_order,
                )
            )
        ).all()
        room_assets = [
            SubjectAssetData(
                asset_type="room",
                asset_id=binding.room_id,
                asset_label=f"{building} · {unit} · {room}",
                binding_id=binding.id,
                relation_type=binding.relation_type,
                status=binding.status,
                started_at=binding.started_at,
                ended_at=binding.ended_at,
            )
            for binding, building, unit, room in rows
        ]
        shop_rows = (
            await self.session.execute(
                select(ShopSubjectBinding, Shop.shop_no, Building.name)
                .select_from(ShopSubjectBinding)
                .join(Shop, Shop.id == ShopSubjectBinding.shop_id)
                .outerjoin(Building, Building.id == Shop.building_id)
                .where(
                    ShopSubjectBinding.tenant_id == actor.tenant_id,
                    ShopSubjectBinding.community_id == actor.community_id,
                    ShopSubjectBinding.subject_id == subject_id,
                    ShopSubjectBinding.deleted_at.is_(None),
                    Shop.deleted_at.is_(None),
                    self._shop_scope_condition(actor.resource_scope),
                )
                .order_by(
                    ShopSubjectBinding.status,
                    Building.name,
                    Shop.floor_no,
                    Shop.shop_no,
                )
            )
        ).all()
        shop_assets = [
            SubjectAssetData(
                asset_type="shop",
                asset_id=binding.shop_id,
                asset_label=f"{building or '独立商铺'} · {shop_no}",
                binding_id=binding.id,
                relation_type=binding.relation_type,
                status=binding.status,
                started_at=binding.started_at,
                ended_at=binding.ended_at,
            )
            for binding, shop_no, building in shop_rows
        ]
        parking_rows = (
            await self.session.execute(
                select(ParkingSubjectBinding, ParkingSpace.space_no, ParkingSpace.floor_label)
                .select_from(ParkingSubjectBinding)
                .join(ParkingSpace, ParkingSpace.id == ParkingSubjectBinding.space_id)
                .where(
                    ParkingSubjectBinding.tenant_id == actor.tenant_id,
                    ParkingSubjectBinding.community_id == actor.community_id,
                    ParkingSubjectBinding.subject_id == subject_id,
                    ParkingSubjectBinding.deleted_at.is_(None),
                    ParkingSpace.deleted_at.is_(None),
                    parking_ledger_scope_condition(
                        actor.resource_scope,
                        ParkingSpace.ledger_id,
                    ),
                )
                .order_by(
                    ParkingSubjectBinding.status,
                    ParkingSpace.floor_label,
                    ParkingSpace.position_order,
                )
            )
        ).all()
        parking_assets = [
            SubjectAssetData(
                asset_type="parking",
                asset_id=binding.space_id,
                asset_label=f"车位 {floor_label} · {space_no}",
                binding_id=binding.id,
                relation_type=binding.relation_type,
                status=binding.status,
                started_at=binding.started_at,
                ended_at=binding.ended_at,
            )
            for binding, space_no, floor_label in parking_rows
        ]
        return [*room_assets, *shop_assets, *parking_assets]

    @staticmethod
    def _shop_scope_condition(resource_scope: ResourceScope):
        return shop_scope_condition(
            resource_scope,
            shop_column=Shop.id,
            building_column=Shop.building_id,
        )

    async def _binding(
        self,
        session: AsyncSession,
        *,
        tenant_id: UUID,
        community_id: UUID,
        room_id: UUID,
        binding_id: UUID,
        lock: bool,
    ) -> RoomSubjectBinding:
        statement = select(RoomSubjectBinding).where(
            RoomSubjectBinding.id == binding_id,
            RoomSubjectBinding.tenant_id == tenant_id,
            RoomSubjectBinding.community_id == community_id,
            RoomSubjectBinding.room_id == room_id,
            RoomSubjectBinding.deleted_at.is_(None),
        )
        if lock:
            statement = statement.with_for_update()
        binding = await session.scalar(statement)
        if binding is None:
            raise RoomSubjectBindingNotFoundError("room subject binding is unavailable")
        return binding

    async def _demote_current_primary(
        self,
        session: AsyncSession,
        *,
        room_id: UUID,
        exclude_binding_id: UUID | None,
    ) -> UUID | None:
        statement = (
            select(RoomSubjectBinding)
            .where(
                RoomSubjectBinding.room_id == room_id,
                RoomSubjectBinding.relation_type == "primary_owner",
                RoomSubjectBinding.status == "active",
                RoomSubjectBinding.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if exclude_binding_id is not None:
            statement = statement.where(RoomSubjectBinding.id != exclude_binding_id)
        current_primary = await session.scalar(statement)
        if current_primary is None:
            return None
        current_primary.relation_type = "co_owner"
        current_primary.version += 1
        await session.flush()
        return current_primary.id

    async def _binding_data(
        self,
        session: AsyncSession,
        *,
        binding: RoomSubjectBinding,
        include_sensitive: bool,
    ) -> RoomSubjectBindingData:
        subject = await session.scalar(
            select(Subject).where(
                Subject.id == binding.subject_id,
                Subject.tenant_id == binding.tenant_id,
                Subject.deleted_at.is_(None),
            )
        )
        if subject is None:
            raise SubjectNotFoundError("binding subject is unavailable")
        return RoomSubjectBindingData(
            binding_id=binding.id,
            room_id=binding.room_id,
            subject=await self._subject_data(
                session,
                subject=subject,
                include_sensitive=include_sensitive,
            ),
            relation_type=binding.relation_type,
            source=binding.source,
            status=binding.status,
            started_at=binding.started_at,
            ended_at=binding.ended_at,
            version=binding.version,
        )

    async def _subject_data(
        self,
        session: AsyncSession,
        *,
        subject: Subject,
        include_sensitive: bool,
        actor: SubjectsActorScope | None = None,
    ) -> SubjectData:
        contacts = list(
            (
                await session.scalars(
                    select(SubjectContact)
                    .where(
                        SubjectContact.tenant_id == subject.tenant_id,
                        SubjectContact.subject_id == subject.id,
                        SubjectContact.status == "active",
                        SubjectContact.deleted_at.is_(None),
                    )
                    .order_by(
                        SubjectContact.is_primary.desc(),
                        SubjectContact.created_at,
                        SubjectContact.id,
                    )
                )
            ).all()
        )
        contact_data = []
        for contact in contacts:
            normalized = self.protector.decrypt_phone(contact.value_ciphertext)
            contact_data.append(
                SubjectContactData(
                    contact_id=contact.id,
                    contact_type=contact.contact_type,
                    label=contact.contact_label,
                    is_primary=contact.is_primary,
                    display_value=self.protector.mask_phone(normalized),
                    full_value=(normalized.get_secret_value() if include_sensitive else None),
                )
            )
        note = None
        if include_sensitive and subject.note_ciphertext is not None:
            note = self.protector.decrypt_note(subject.note_ciphertext).get_secret_value()
        display_credit_code = None
        full_credit_code = None
        if subject.credit_code_ciphertext is not None:
            normalized_code = self.protector.decrypt_credit_code(subject.credit_code_ciphertext)
            display_credit_code = self.protector.mask_credit_code(normalized_code)
            if include_sensitive:
                full_credit_code = normalized_code.get_secret_value()
        # 身份证脱敏值直接读列（保存时算好），明文只在 include_sensitive 时解密。
        display_id_card = subject.id_card_masked
        full_id_card = None
        if include_sensitive and subject.id_card_ciphertext is not None:
            full_id_card = self.protector.decrypt_id_card(
                subject.id_card_ciphertext
            ).get_secret_value()
        assets = await self._subject_assets(actor=actor, subject_id=subject.id) if actor else []
        return SubjectData(
            subject_id=subject.id,
            tenant_id=subject.tenant_id,
            subject_type=subject.subject_type,
            display_name=self._display_name(subject),
            individual_name=subject.individual_name,
            organization_name=subject.organization_name,
            display_credit_code=display_credit_code,
            full_credit_code=full_credit_code,
            display_id_card=display_id_card,
            full_id_card=full_id_card,
            status=subject.status,
            version=subject.version,
            contacts=contact_data,
            assets=assets,
            has_note=subject.note_ciphertext is not None,
            note=note,
        )

    async def _active_contact_count(self, session: AsyncSession, subject_id: UUID) -> int:
        return len(
            (
                await session.scalars(
                    select(SubjectContact.id).where(
                        SubjectContact.subject_id == subject_id,
                        SubjectContact.status == "active",
                        SubjectContact.deleted_at.is_(None),
                    )
                )
            ).all()
        )

    def _bind_fingerprint_payload(self, payload: BindRoomSubjectRequest) -> dict[str, object]:
        data: dict[str, object] = {
            "subject_id": str(payload.subject_id) if payload.subject_id else None,
            "relation_type": payload.relation_type,
            "source": payload.source,
            "started_at": payload.started_at.isoformat() if payload.started_at else None,
        }
        if payload.subject is not None:
            data["subject"] = self._new_subject_fingerprint_payload(payload.subject)
        return data

    def _new_subject_fingerprint_payload(self, payload: NewSubjectInput) -> dict[str, object]:
        return {
            "subject_type": payload.subject_type,
            "individual_name": payload.individual_name,
            "organization_name": payload.organization_name,
            "credit_code_hash": (
                self.protector.protect_credit_code(payload.credit_code).credit_code_hash
                if payload.credit_code is not None
                else None
            ),
            "contacts": [
                {
                    "value_hash": self.protector.protect_phone(contact.value).phone_hash,
                    "contact_type": contact.contact_type,
                    "label": contact.label,
                    "is_primary": contact.is_primary,
                }
                for contact in payload.contacts
            ],
            "note_fingerprint": (
                self.protector.fingerprint_text(payload.note) if payload.note is not None else None
            ),
        }

    def _subject_update_fingerprint_payload(
        self,
        payload: UpdateSubjectRequest,
    ) -> dict[str, object]:
        data: dict[str, object] = {"version": payload.version}
        if "individual_name" in payload.model_fields_set:
            data["individual_name"] = payload.individual_name
        if "organization_name" in payload.model_fields_set:
            data["organization_name"] = payload.organization_name
        if "credit_code" in payload.model_fields_set:
            data["credit_code_hash"] = (
                self.protector.protect_credit_code(payload.credit_code).credit_code_hash
                if payload.credit_code is not None
                else None
            )
        if "note" in payload.model_fields_set:
            data["note_fingerprint"] = (
                self.protector.fingerprint_text(payload.note) if payload.note is not None else None
            )
        if "contacts" in payload.model_fields_set:
            data["contacts"] = [
                {
                    "value_hash": self.protector.protect_phone(contact.value).phone_hash,
                    "contact_type": contact.contact_type,
                    "label": contact.label,
                    "is_primary": contact.is_primary,
                }
                for contact in (payload.contacts or [])
            ]
        return data

    @staticmethod
    def _display_name(subject: Subject) -> str:
        return subject.individual_name or subject.organization_name or "未命名主体"

    @staticmethod
    def _assert_update_matches_subject_type(
        subject: Subject,
        payload: UpdateSubjectRequest,
        changed: set[str],
    ) -> None:
        if subject.subject_type == "individual":
            if changed & {"organization_name", "credit_code"}:
                raise SubjectStateConflictError("individual subject cannot use organization fields")
            if "individual_name" in changed and payload.individual_name is None:
                raise SubjectStateConflictError("individual name cannot be cleared")
        else:
            if "individual_name" in changed:
                raise SubjectStateConflictError("organization subject cannot use individual fields")
            if "organization_name" in changed and payload.organization_name is None:
                raise SubjectStateConflictError("organization name cannot be cleared")
            if "credit_code" in changed and payload.credit_code is None:
                raise SubjectStateConflictError("organization credit code cannot be cleared")

    @staticmethod
    def _assert_room_writable(room: Room) -> None:
        if room.status != "active":
            raise SubjectStateConflictError(
                f"room subjects cannot be edited while room is {room.status}"
            )

    @staticmethod
    def _assert_version(actual: int, expected: int) -> None:
        if actual != expected:
            raise GovernedVersionConflictError("resource version changed")

    @staticmethod
    def _raise_integrity_error(error: IntegrityError) -> None:
        constraint_name = getattr(error.orig, "constraint_name", None)
        if constraint_name in {
            "uq_room_subject_bindings_active_subject",
            "uq_room_subject_bindings_one_primary_owner",
        }:
            raise RoomSubjectDuplicateError("room subject relation conflicts") from error
        if constraint_name == "uq_subject_contacts_one_primary_active":
            raise SubjectContactDuplicateError("subject has multiple primary contacts") from error
        if constraint_name == "uq_subjects_tenant_credit_code_hash_active":
            raise SubjectCreditCodeDuplicateError(
                "organization credit code already exists"
            ) from error
        raise error
