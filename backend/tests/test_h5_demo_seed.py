import os

import pytest
from pydantic import SecretStr
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import create_async_engine

from app.core.config import Settings
from app.dev.seed_h5_demo import (
    deterministic_invitation_code,
    require_safe_demo_settings,
    seed_h5_demo,
)
from app.domains.organization.invitation_security import INVITATION_CODE_PATTERN
from app.domains.parking.schemas import PreviewParkingLedgerRequest
from app.models.buildings import Building, Room
from app.models.identity_organization import (
    Community,
    GroupMember,
    Tenant,
    UserProfile,
    UserSubjectBinding,
)
from app.models.invitations import Invitation
from app.models.notifications import Notification
from app.models.parking import (
    ParkingLedger,
    ParkingSpace,
    ParkingSubjectBinding,
    ParkingVehicleBinding,
)
from app.models.shops import Shop, ShopSubjectBinding


def test_h5_demo_seed_rejects_nonlocal_or_nondedicated_databases() -> None:
    common = {
        "identity_hash_key": "identity-hash-key-at-least-32-bytes",
        "identity_encryption_key": "identity-encryption-key-at-least-32-bytes",
        "subject_data_key": "subject-data-key-at-least-32-bytes",
        "vehicle_data_key": "vehicle-data-key-at-least-32-bytes",
    }
    with pytest.raises(RuntimeError, match="dedicated database"):
        require_safe_demo_settings(
            Settings(
                **common,
                app_env="development",
                database_url=SecretStr(
                    "postgresql+asyncpg://app:secret@127.0.0.1:5432/property_parking"
                ),
            )
        )
    with pytest.raises(RuntimeError, match="loopback"):
        require_safe_demo_settings(
            Settings(
                **common,
                app_env="development",
                database_url=SecretStr(
                    "postgresql+asyncpg://app:secret@db.internal:5432/property_parking_h5_demo"
                ),
            )
        )
    with pytest.raises(RuntimeError, match="development or test"):
        require_safe_demo_settings(
            Settings(
                _env_file=None,
                **common,
                app_env="production",
                operator_health_token="operator-health-token-at-least-32-bytes",
                wechat_message_push_token="h5-demo-message-push-token",
                public_api_base_url="https://api.example.test",
                database_url=SecretStr(
                    "postgresql+asyncpg://app:secret@127.0.0.1:5432/property_parking_h5_demo"
                ),
            )
        )


def test_h5_demo_invitation_codes_are_deterministic_and_valid() -> None:
    codes = {
        deterministic_invitation_code(case_key).get_secret_value()
        for case_key in ("expired", "revoked", "consumed")
    }
    assert len(codes) == 3
    assert all(INVITATION_CODE_PATTERN.fullmatch(code) for code in codes)


@pytest.mark.anyio
async def test_h5_demo_seed_is_idempotent_and_keeps_suspended_identity_disabled() -> None:
    database_url = os.getenv("TEST_H5_DEMO_DATABASE_URL")
    if database_url is None:
        pytest.skip("TEST_H5_DEMO_DATABASE_URL is required for H5 demo seed checks")
    settings = Settings(
        app_env="test",
        database_url=SecretStr(database_url),
        identity_hash_key=SecretStr("h5-seed-identity-hash-key-at-least-32-bytes"),
        identity_encryption_key=SecretStr("h5-seed-identity-encryption-key-at-least-32-bytes"),
        subject_data_key=SecretStr("h5-seed-subject-data-key-at-least-32-bytes"),
        vehicle_data_key=SecretStr("h5-seed-vehicle-data-key-at-least-32-bytes"),
        invitation_code_key=SecretStr("h5-seed-invitation-key-at-least-32-bytes"),
    )
    first = await seed_h5_demo(settings)
    second = await seed_h5_demo(settings)
    assert first["counts"] == second["counts"]
    assert first["personas"] == second["personas"]
    assert second["counts"]["users"] == 13
    assert second["counts"]["tenants"] == 2
    assert second["counts"]["communities"] == 3
    assert second["counts"]["memberships"] == 10
    assert second["counts"]["user_subject_bindings"] == 1
    assert second["counts"]["invitations"] == 3
    assert second["counts"]["buildings"] == 4
    assert second["counts"]["shops"] == 4
    assert second["counts"]["shop_subject_bindings"] == 1
    assert second["counts"]["parking_ledgers"] == 1
    assert second["counts"]["parking_spaces"] == 2
    assert second["counts"]["parking_subject_bindings"] == 1
    assert second["counts"]["parking_vehicle_bindings"] == 1
    assert second["counts"]["shop_fee_bills"] == 1
    assert second["counts"]["parking_fee_bills"] == 1
    assert second["counts"]["notifications"] >= 1
    assert second["counts"]["rooms"] > 0
    assert second["personas"]["suspended_member"]["status"] == "disabled"
    assert second["personas"]["new_owner"]["status"] == "active"
    assert second["personas"]["new_member"]["status"] == "active"
    assert second["personas"]["new_team_member"]["status"] == "active"

    engine = create_async_engine(database_url)
    try:
        async with engine.connect() as connection:
            assert await connection.scalar(select(func.count()).select_from(UserProfile)) == 13
            assert await connection.scalar(select(func.count()).select_from(Tenant)) == 2
            assert await connection.scalar(select(func.count()).select_from(Community)) == 3
            assert await connection.scalar(select(func.count()).select_from(GroupMember)) == 10
            assert (
                await connection.scalar(select(func.count()).select_from(UserSubjectBinding)) == 1
            )
            assert await connection.scalar(select(func.count()).select_from(Invitation)) == 3
            assert await connection.scalar(select(func.count()).select_from(Building)) == 4
            assert await connection.scalar(select(func.count()).select_from(Shop)) == 4
            assert (
                await connection.scalar(select(func.count()).select_from(ShopSubjectBinding)) == 1
            )
            assert await connection.scalar(select(func.count()).select_from(ParkingLedger)) == 1
            ledger_config = await connection.scalar(select(ParkingLedger.generation_config_json))
            assert ledger_config is not None
            generation = PreviewParkingLedgerRequest.model_validate(ledger_config)
            assert generation.generation_mode == "explicit"
            assert len(generation.explicit_spaces or []) == 2
            assert await connection.scalar(select(func.count()).select_from(ParkingSpace)) == 2
            assert (
                await connection.scalar(select(func.count()).select_from(ParkingSubjectBinding))
                == 1
            )
            assert (
                await connection.scalar(select(func.count()).select_from(ParkingVehicleBinding))
                == 1
            )
            assert await connection.scalar(select(func.count()).select_from(Notification)) >= 1
            assert await connection.scalar(select(func.count()).select_from(Room)) > 0
    finally:
        await engine.dispose()
