from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import pytest

from app.domains.organization.initialization_service import (
    AtomicWorkspaceSpecification,
    IdempotencyConflictError,
    TrialPlanDefinition,
    TrialPlanUnavailableError,
    WorkspaceBootstrapCommand,
    WorkspaceBootstrapService,
    WorkspaceInitializationCommand,
    WorkspaceInitializationResult,
    WorkspaceInitializationService,
)
from app.domains.organization.schemas import (
    WorkspaceBootstrapRequest,
    WorkspaceInitializationRequest,
)


class FakeInitializationGateway:
    def __init__(self, trial_plan: TrialPlanDefinition | None) -> None:
        self.trial_plan = trial_plan
        self.records: dict[
            tuple[UUID, UUID],
            tuple[str, WorkspaceInitializationResult],
        ] = {}
        self.calls: list[str] = []
        self.last_create: dict[str, object] | None = None
        self.fail_create = False

    async def find_idempotent_result(
        self,
        *,
        user_id: UUID,
        idempotency_key: UUID,
        request_fingerprint: str,
    ) -> WorkspaceInitializationResult | None:
        self.calls.append("find_idempotent_result")
        stored = self.records.get((user_id, idempotency_key))
        if stored is None:
            return None
        stored_fingerprint, result = stored
        if stored_fingerprint != request_fingerprint:
            raise IdempotencyConflictError("idempotency key request body changed")
        return result

    async def get_active_trial_plan(self) -> TrialPlanDefinition | None:
        self.calls.append("get_active_trial_plan")
        return self.trial_plan

    async def create_atomic_workspace(
        self,
        *,
        command: WorkspaceInitializationCommand,
        request_fingerprint: str,
        specification: AtomicWorkspaceSpecification,
    ) -> WorkspaceInitializationResult:
        self.calls.append("create_atomic_workspace")
        self.last_create = {
            "command": command,
            "request_fingerprint": request_fingerprint,
            "specification": specification,
        }
        if self.fail_create:
            raise RuntimeError("simulated atomic persistence failure")
        result = WorkspaceInitializationResult(
            tenant_id=uuid4(),
            community_id=uuid4(),
            group_id=uuid4(),
            membership_id=uuid4(),
            subscription_id=uuid4(),
            trial_plan_code=specification.trial_plan.code,
            trial_starts_at=specification.trial_starts_at,
            trial_ends_at=specification.trial_ends_at,
        )
        self.records[(command.user_id, command.idempotency_key)] = (
            request_fingerprint,
            result,
        )
        return result

    async def create_atomic_workspace_with_building(
        self,
        *,
        command: WorkspaceBootstrapCommand,
        request_fingerprint: str,
        specification: AtomicWorkspaceSpecification,
    ) -> WorkspaceInitializationResult:
        self.calls.append("create_atomic_workspace_with_building")
        self.last_create = {
            "command": command,
            "request_fingerprint": request_fingerprint,
            "specification": specification,
        }
        result = WorkspaceInitializationResult(
            tenant_id=uuid4(),
            community_id=uuid4(),
            group_id=uuid4(),
            membership_id=uuid4(),
            subscription_id=uuid4(),
            trial_plan_code=specification.trial_plan.code,
            trial_starts_at=specification.trial_starts_at,
            trial_ends_at=specification.trial_ends_at,
            building_id=uuid4(),
            building_name=command.request.first_building.name,
            building_unit_count=len(command.request.first_building.units),
            building_floor_count=3,
            building_room_count=12,
            building_special_floor_count=1,
        )
        self.records[(command.user_id, command.idempotency_key)] = (
            request_fingerprint,
            result,
        )
        return result


def build_command(
    *,
    user_id: UUID | None = None,
    idempotency_key: UUID | None = None,
    tenant_name: str = "  安心   物业  ",
    community_name: str = " 安心家园一期 ",
) -> WorkspaceInitializationCommand:
    return WorkspaceInitializationCommand(
        user_id=user_id or uuid4(),
        session_id=uuid4(),
        idempotency_key=idempotency_key or uuid4(),
        request_id="workspace-service-test",
        request=WorkspaceInitializationRequest(
            tenant_name=tenant_name,
            community_name=community_name,
        ),
    )


@pytest.mark.anyio
async def test_initialization_uses_normalized_names_and_server_trial_plan() -> None:
    plan = TrialPlanDefinition(plan_id=uuid4(), code="TRIAL", trial_days=30)
    gateway = FakeInitializationGateway(plan)
    command = build_command()
    now = datetime(2026, 8, 4, 4, 0, tzinfo=UTC)

    result = await WorkspaceInitializationService(gateway).initialize(command, now=now)

    assert command.request.tenant_name == "安心 物业"
    assert command.request.community_name == "安心家园一期"
    assert gateway.calls == [
        "find_idempotent_result",
        "get_active_trial_plan",
        "create_atomic_workspace",
    ]
    assert gateway.last_create is not None
    specification = gateway.last_create["specification"]
    assert isinstance(specification, AtomicWorkspaceSpecification)
    assert specification.trial_starts_at == now
    assert specification.trial_ends_at == now + timedelta(days=30)
    assert specification.owner_group_name == "安心家园一期负责人组"
    assert specification.community_timezone == "Asia/Shanghai"
    assert specification.owner_role_code == "OWNER"
    assert specification.owner_data_scope_type == "TENANT_ALL"
    assert specification.set_user_default_scope is True
    assert specification.bind_current_session_scope is True
    assert result.trial_plan_code == "TRIAL"
    assert result.idempotency_replayed is False


@pytest.mark.anyio
async def test_same_idempotency_key_replays_without_new_writes() -> None:
    gateway = FakeInitializationGateway(
        TrialPlanDefinition(plan_id=uuid4(), code="TRIAL", trial_days=30)
    )
    command = build_command()
    service = WorkspaceInitializationService(gateway)
    now = datetime(2026, 8, 4, 4, 0, tzinfo=UTC)

    first = await service.initialize(command, now=now)
    second = await service.initialize(command, now=now + timedelta(minutes=1))

    assert second.tenant_id == first.tenant_id
    assert second.idempotency_replayed is True
    assert gateway.calls.count("create_atomic_workspace") == 1


@pytest.mark.anyio
async def test_same_idempotency_key_rejects_a_changed_request() -> None:
    gateway = FakeInitializationGateway(
        TrialPlanDefinition(plan_id=uuid4(), code="TRIAL", trial_days=30)
    )
    user_id = uuid4()
    idempotency_key = uuid4()
    service = WorkspaceInitializationService(gateway)
    now = datetime(2026, 8, 4, 4, 0, tzinfo=UTC)
    await service.initialize(
        build_command(user_id=user_id, idempotency_key=idempotency_key),
        now=now,
    )

    with pytest.raises(IdempotencyConflictError):
        await service.initialize(
            build_command(
                user_id=user_id,
                idempotency_key=idempotency_key,
                community_name="另一个小区",
            ),
            now=now,
        )
    assert gateway.calls.count("create_atomic_workspace") == 1


@pytest.mark.anyio
@pytest.mark.parametrize(
    "trial_plan",
    [None, TrialPlanDefinition(plan_id=uuid4(), code="BROKEN", trial_days=0)],
)
async def test_missing_or_invalid_trial_plan_stops_before_writes(
    trial_plan: TrialPlanDefinition | None,
) -> None:
    gateway = FakeInitializationGateway(trial_plan)

    with pytest.raises(TrialPlanUnavailableError):
        await WorkspaceInitializationService(gateway).initialize(
            build_command(),
            now=datetime(2026, 8, 4, 4, 0, tzinfo=UTC),
        )
    assert "create_atomic_workspace" not in gateway.calls


@pytest.mark.anyio
async def test_naive_time_is_rejected_before_gateway_access() -> None:
    gateway = FakeInitializationGateway(
        TrialPlanDefinition(plan_id=uuid4(), code="TRIAL", trial_days=30)
    )

    with pytest.raises(ValueError, match="timezone-aware"):
        await WorkspaceInitializationService(gateway).initialize(
            build_command(),
            now=datetime(2026, 8, 4, 4, 0),
        )
    assert gateway.calls == []


@pytest.mark.anyio
async def test_atomic_gateway_failure_does_not_create_replay_record() -> None:
    gateway = FakeInitializationGateway(
        TrialPlanDefinition(plan_id=uuid4(), code="TRIAL", trial_days=30)
    )
    gateway.fail_create = True
    command = build_command()

    with pytest.raises(RuntimeError, match="atomic persistence failure"):
        await WorkspaceInitializationService(gateway).initialize(
            command,
            now=datetime(2026, 8, 4, 4, 0, tzinfo=UTC),
        )
    assert gateway.records == {}


@pytest.mark.anyio
async def test_bootstrap_includes_first_building_in_one_gateway_call() -> None:
    plan = TrialPlanDefinition(plan_id=uuid4(), code="TRIAL", trial_days=30)
    gateway = FakeInitializationGateway(plan)
    command = WorkspaceBootstrapCommand(
        user_id=uuid4(),
        session_id=uuid4(),
        idempotency_key=uuid4(),
        request_id="workspace-bootstrap-test",
        request=WorkspaceBootstrapRequest(
            tenant_name="安心物业",
            community_name="安心家园",
            first_building={
                "name": "1号楼",
                "start_floor": 1,
                "highest_floor": 3,
                "default_rooms_per_floor": 4,
                "numbering_style": "floor_dash_sequence",
                "skipped_floors": [],
                "units": [{"unit_no": 1, "name": "1单元"}],
                "floor_overrides": [],
            },
        ),
    )
    result = await WorkspaceBootstrapService(gateway).initialize(
        command,
        now=datetime(2026, 8, 4, 4, 0, tzinfo=UTC),
    )

    assert result.building_id is not None
    assert result.building_name == "1号楼"
    assert gateway.calls == [
        "find_idempotent_result",
        "get_active_trial_plan",
        "create_atomic_workspace_with_building",
    ]
