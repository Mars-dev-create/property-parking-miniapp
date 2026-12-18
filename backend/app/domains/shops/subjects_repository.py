from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.domains.governance.postgres_gateway import (
    GovernedActionCommand,
    GovernedActionOutcome,
    GovernedVersionConflictError,
    PostgresGovernedActionGateway,
)
from app.domains.people.postgres_repository import (
    PostgresSubjectsRepository,
    SubjectsActorScope,
)
from app.domains.people.security import SubjectDataProtector
from app.domains.shops.postgres_repository import ShopActorScope, _shop_scope_condition
from app.domains.shops.schemas import (
    BindShopSubjectRequest,
    ShopSubjectBindingData,
    ShopSubjectsListData,
    ShopSubjectUnboundData,
    UnbindShopSubjectRequest,
    UpdateShopSubjectBindingRequest,
)
from app.domains.shops.service import (
    ShopNotFoundError,
    ShopStateConflictError,
    ShopSubjectBindingNotFoundError,
    ShopSubjectDuplicateError,
    assert_shop_operation_relationships,
    build_shop_action_fingerprint,
)
from app.models.people import Subject
from app.models.shops import Shop, ShopSubjectBinding


class PostgresShopSubjectsRepository:
    def __init__(
        self,
        session: AsyncSession,
        subject_protector: SubjectDataProtector,
    ) -> None:
        self.session = session
        self.subjects = PostgresSubjectsRepository(session, subject_protector)

    async def list(
        self,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        include_history: bool = False,
    ) -> ShopSubjectsListData:
        await self._shop(self.session, actor=actor, shop_id=shop_id, lock=False)
        conditions = [
            ShopSubjectBinding.tenant_id == actor.tenant_id,
            ShopSubjectBinding.community_id == actor.community_id,
            ShopSubjectBinding.shop_id == shop_id,
            ShopSubjectBinding.deleted_at.is_(None),
        ]
        if not include_history:
            conditions.append(ShopSubjectBinding.status == "active")
        bindings = list(
            (
                await self.session.scalars(
                    select(ShopSubjectBinding)
                    .where(*conditions)
                    .order_by(
                        ShopSubjectBinding.status,
                        ShopSubjectBinding.relation_type,
                        ShopSubjectBinding.is_primary.desc(),
                        ShopSubjectBinding.created_at,
                    )
                )
            ).all()
        )
        items = [await self._binding_data(binding) for binding in bindings]
        return ShopSubjectsListData(shop_id=shop_id, items=items, total=len(items))

    async def bind(
        self,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        payload: BindShopSubjectRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopSubjectBindingData:
        current_time = now or datetime.now(UTC)
        fingerprint = self.subjects._bind_fingerprint_payload(payload)  # noqa: SLF001
        fingerprint.update({"is_primary": payload.is_primary})

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._shop(session, actor=actor, shop_id=shop_id, lock=True)
            self._assert_shop_writable(shop)
            await self._assert_operation_after_change(
                session,
                shop=shop,
                replacement_relation=payload.relation_type,
            )
            created_subject = payload.subject is not None
            if payload.subject is not None:
                subject = await self.subjects._create_subject(  # noqa: SLF001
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
                select(ShopSubjectBinding.id).where(
                    ShopSubjectBinding.shop_id == shop_id,
                    ShopSubjectBinding.subject_id == subject.id,
                    ShopSubjectBinding.status == "active",
                    ShopSubjectBinding.deleted_at.is_(None),
                )
            )
            if duplicate is not None:
                raise ShopSubjectDuplicateError("subject already has an active shop binding")
            replaced_primary_id = None
            if payload.is_primary:
                replaced_primary_id = await self._demote_primary(
                    session,
                    shop_id=shop_id,
                    relation_type=payload.relation_type,
                    exclude_binding_id=None,
                )
            binding = ShopSubjectBinding(
                id=uuid4(),
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                shop_id=shop_id,
                subject_id=subject.id,
                relation_type=payload.relation_type,
                is_primary=payload.is_primary,
                source=payload.source,
                reviewed_by_member_id=actor.member_id,
                started_at=payload.started_at or current_time,
                status="active",
            )
            session.add(binding)
            await session.flush()
            data = await self._binding_data(binding)
            return GovernedActionOutcome(
                response_status=201,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="shop_subject_binding",
                resource_id=binding.id,
                before={
                    "shop_id": str(shop_id),
                    "replaced_primary_binding_id": (
                        str(replaced_primary_id) if replaced_primary_id else None
                    ),
                },
                after={
                    "shop_id": str(shop_id),
                    "subject_id": str(subject.id),
                    "subject_type": subject.subject_type,
                    "relation_type": binding.relation_type,
                    "is_primary": binding.is_primary,
                    "status": binding.status,
                    "version": binding.version,
                },
                event_type=(
                    "subject.created_and_bound_to_shop" if created_subject else "shop_subject.bound"
                ),
                event_payload={
                    "binding_id": str(binding.id),
                    "shop_id": str(shop_id),
                    "subject_id": str(subject.id),
                    "subject_type": subject.subject_type,
                    "relation_type": binding.relation_type,
                    "is_primary": binding.is_primary,
                    "version": binding.version,
                },
                reason="创建或绑定商铺主体关系",
            )

        try:
            result = await PostgresGovernedActionGateway(self.session).execute(
                GovernedActionCommand(
                    tenant_id=actor.tenant_id,
                    community_id=actor.community_id,
                    actor_user_id=actor.user_id,
                    actor_member_id=actor.member_id,
                    request_id=request_id,
                    action="shop_subject.bind",
                    idempotency_key=idempotency_key,
                    request_fingerprint=build_shop_action_fingerprint(
                        resource_id=shop_id,
                        action="shop_subject.bind",
                        payload=fingerprint,
                    ),
                    expires_at=current_time + timedelta(days=1),
                ),
                mutation,
                now=current_time,
            )
        except IntegrityError as error:
            raise ShopSubjectDuplicateError("shop subject binding conflicts") from error
        return ShopSubjectBindingData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def update(
        self,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        binding_id: UUID,
        payload: UpdateShopSubjectBindingRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopSubjectBindingData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._shop(session, actor=actor, shop_id=shop_id, lock=True)
            self._assert_shop_writable(shop)
            binding = await self._binding(
                session,
                actor=actor,
                shop_id=shop_id,
                binding_id=binding_id,
                lock=True,
            )
            self._assert_version(binding.version, payload.version)
            if binding.status != "active":
                raise ShopStateConflictError("inactive shop subject binding cannot be edited")
            await self._assert_operation_after_change(
                session,
                shop=shop,
                exclude_binding_id=binding.id,
                replacement_relation=payload.relation_type,
            )
            before = {
                "relation_type": binding.relation_type,
                "is_primary": binding.is_primary,
                "version": binding.version,
            }
            replaced_primary_id = None
            if payload.is_primary:
                replaced_primary_id = await self._demote_primary(
                    session,
                    shop_id=shop_id,
                    relation_type=payload.relation_type,
                    exclude_binding_id=binding.id,
                )
            binding.relation_type = payload.relation_type
            binding.is_primary = payload.is_primary
            binding.reviewed_by_member_id = actor.member_id
            binding.version += 1
            await session.flush()
            data = await self._binding_data(binding)
            return GovernedActionOutcome(
                response_status=200,
                response_data=data.model_dump(mode="json", exclude_none=True),
                resource_type="shop_subject_binding",
                resource_id=binding.id,
                before={
                    **before,
                    "replaced_primary_binding_id": (
                        str(replaced_primary_id) if replaced_primary_id else None
                    ),
                },
                after={
                    "relation_type": binding.relation_type,
                    "is_primary": binding.is_primary,
                    "version": binding.version,
                    "status": binding.status,
                },
                event_type="shop_subject.binding_updated",
                event_payload={
                    "binding_id": str(binding.id),
                    "shop_id": str(shop_id),
                    "subject_id": str(binding.subject_id),
                    "relation_type": binding.relation_type,
                    "is_primary": binding.is_primary,
                    "version": binding.version,
                },
                reason="修改商铺主体关系",
            )

        result = await PostgresGovernedActionGateway(self.session).execute(
            GovernedActionCommand(
                tenant_id=actor.tenant_id,
                community_id=actor.community_id,
                actor_user_id=actor.user_id,
                actor_member_id=actor.member_id,
                request_id=request_id,
                action="shop_subject.update",
                idempotency_key=idempotency_key,
                request_fingerprint=build_shop_action_fingerprint(
                    resource_id=binding_id,
                    action="shop_subject.update",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ShopSubjectBindingData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def unbind(
        self,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        binding_id: UUID,
        payload: UnbindShopSubjectRequest,
        idempotency_key: UUID,
        request_id: str,
        now: datetime | None = None,
    ) -> ShopSubjectUnboundData:
        current_time = now or datetime.now(UTC)

        async def mutation(session: AsyncSession) -> GovernedActionOutcome:
            shop = await self._shop(session, actor=actor, shop_id=shop_id, lock=True)
            self._assert_shop_writable(shop)
            binding = await self._binding(
                session,
                actor=actor,
                shop_id=shop_id,
                binding_id=binding_id,
                lock=True,
            )
            self._assert_version(binding.version, payload.version)
            if binding.status != "active":
                raise ShopStateConflictError("shop subject binding is already inactive")
            await self._assert_operation_after_change(
                session,
                shop=shop,
                exclude_binding_id=binding.id,
            )
            binding.status = "inactive"
            binding.is_primary = False
            binding.ended_at = current_time
            binding.ended_reason = payload.reason
            binding.reviewed_by_member_id = actor.member_id
            binding.version += 1
            await session.flush()
            response = ShopSubjectUnboundData(
                binding_id=binding.id,
                shop_id=shop_id,
                subject_id=binding.subject_id,
                status="inactive",
                ended_at=current_time,
                version=binding.version,
            )
            return GovernedActionOutcome(
                response_status=200,
                response_data=response.model_dump(mode="json"),
                resource_type="shop_subject_binding",
                resource_id=binding.id,
                before={"status": "active", "version": payload.version},
                after={"status": "inactive", "version": binding.version},
                event_type="shop_subject.unbound",
                event_payload={
                    "binding_id": str(binding.id),
                    "shop_id": str(shop_id),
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
                action="shop_subject.unbind",
                idempotency_key=idempotency_key,
                request_fingerprint=build_shop_action_fingerprint(
                    resource_id=binding_id,
                    action="shop_subject.unbind",
                    payload=payload.model_dump(mode="json"),
                ),
                expires_at=current_time + timedelta(days=1),
            ),
            mutation,
            now=current_time,
        )
        return ShopSubjectUnboundData.model_validate(
            {**result.response_data, "idempotency_replayed": result.idempotency_replayed}
        )

    async def _shop(
        self,
        session: AsyncSession,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        lock: bool,
    ) -> Shop:
        statement = select(Shop).where(
            Shop.id == shop_id,
            Shop.tenant_id == actor.tenant_id,
            Shop.community_id == actor.community_id,
            Shop.deleted_at.is_(None),
            _shop_scope_condition(actor.resource_scope),
        )
        if lock:
            statement = statement.with_for_update()
        shop = await session.scalar(statement)
        if shop is None:
            raise ShopNotFoundError("shop is unavailable in current scope")
        return shop

    async def _visible_subject(
        self,
        session: AsyncSession,
        *,
        actor: ShopActorScope,
        subject_id: UUID,
        lock: bool,
    ) -> Subject:
        subject_actor = SubjectsActorScope(
            user_id=actor.user_id,
            member_id=actor.member_id,
            tenant_id=actor.tenant_id,
            community_id=actor.community_id,
            resource_scope=actor.resource_scope,
        )
        return await self.subjects._visible_subject(  # noqa: SLF001
            session,
            actor=subject_actor,
            subject_id=subject_id,
            lock=lock,
        )

    async def _binding(
        self,
        session: AsyncSession,
        *,
        actor: ShopActorScope,
        shop_id: UUID,
        binding_id: UUID,
        lock: bool,
    ) -> ShopSubjectBinding:
        statement = select(ShopSubjectBinding).where(
            ShopSubjectBinding.id == binding_id,
            ShopSubjectBinding.tenant_id == actor.tenant_id,
            ShopSubjectBinding.community_id == actor.community_id,
            ShopSubjectBinding.shop_id == shop_id,
            ShopSubjectBinding.deleted_at.is_(None),
        )
        if lock:
            statement = statement.with_for_update()
        binding = await session.scalar(statement)
        if binding is None:
            raise ShopSubjectBindingNotFoundError("shop subject binding is unavailable")
        return binding

    async def _demote_primary(
        self,
        session: AsyncSession,
        *,
        shop_id: UUID,
        relation_type: str,
        exclude_binding_id: UUID | None,
    ) -> UUID | None:
        statement = (
            select(ShopSubjectBinding)
            .where(
                ShopSubjectBinding.shop_id == shop_id,
                ShopSubjectBinding.relation_type == relation_type,
                ShopSubjectBinding.is_primary.is_(True),
                ShopSubjectBinding.status == "active",
                ShopSubjectBinding.deleted_at.is_(None),
            )
            .with_for_update()
        )
        if exclude_binding_id is not None:
            statement = statement.where(ShopSubjectBinding.id != exclude_binding_id)
        current = await session.scalar(statement)
        if current is None:
            return None
        current.is_primary = False
        current.version += 1
        await session.flush()
        return current.id

    @staticmethod
    async def _assert_operation_after_change(
        session: AsyncSession,
        *,
        shop: Shop,
        exclude_binding_id: UUID | None = None,
        replacement_relation: str | None = None,
    ) -> None:
        if shop.status != "active":
            return
        if shop.operation_status == "unverified":
            return
        statement = select(ShopSubjectBinding.relation_type).where(
            ShopSubjectBinding.shop_id == shop.id,
            ShopSubjectBinding.status == "active",
            ShopSubjectBinding.deleted_at.is_(None),
        )
        if exclude_binding_id is not None:
            statement = statement.where(ShopSubjectBinding.id != exclude_binding_id)
        relation_types = set((await session.scalars(statement)).all())
        if replacement_relation is not None:
            relation_types.add(replacement_relation)
        assert_shop_operation_relationships(shop.operation_status, relation_types)

    async def _binding_data(self, binding: ShopSubjectBinding) -> ShopSubjectBindingData:
        subject = await self.session.scalar(
            select(Subject).where(
                Subject.id == binding.subject_id,
                Subject.tenant_id == binding.tenant_id,
                Subject.deleted_at.is_(None),
            )
        )
        if subject is None:
            raise ShopSubjectBindingNotFoundError("binding subject is unavailable")
        return ShopSubjectBindingData(
            binding_id=binding.id,
            shop_id=binding.shop_id,
            subject=await self.subjects._subject_data(  # noqa: SLF001
                self.session,
                subject=subject,
                include_sensitive=False,
            ),
            relation_type=binding.relation_type,
            is_primary=binding.is_primary,
            source=binding.source,
            status=binding.status,
            started_at=binding.started_at,
            ended_at=binding.ended_at,
            version=binding.version,
        )

    @staticmethod
    def _assert_shop_writable(shop: Shop) -> None:
        if shop.status == "archived":
            raise ShopStateConflictError("archived shop relationships are read-only")

    @staticmethod
    def _assert_version(current: int, expected: int) -> None:
        if current != expected:
            raise GovernedVersionConflictError(
                expected_version=expected,
                current_version=current,
            )
