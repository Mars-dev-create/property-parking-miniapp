import importlib.util
from pathlib import Path

import pytest
from pydantic import ValidationError

from app.domains.vehicles.schemas import BindRoomVehicleRequest, NewVehicleInput
from app.models.vehicles import RoomVehicleBinding, Vehicle


def load_revision():
    revision_path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260811_0008_vehicles_room_bindings.py"
    )
    spec = importlib.util.spec_from_file_location("vehicles_room_revision", revision_path)
    assert spec is not None and spec.loader is not None
    revision = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(revision)
    return revision


def test_vehicle_revision_is_linear_and_models_keep_uniqueness_constraints() -> None:
    revision = load_revision()

    assert revision.revision == "20260811_0008"
    assert revision.down_revision == "20260811_0007"
    vehicle_constraints = {constraint.name for constraint in Vehicle.__table__.constraints}
    vehicle_indexes = {index.name for index in Vehicle.__table__.indexes}
    binding_indexes = {index.name for index in RoomVehicleBinding.__table__.indexes}

    assert "uq_vehicles_tenant_id_id" in vehicle_constraints
    assert "uq_vehicles_tenant_plate_hash_active" in vehicle_indexes
    assert "uq_room_vehicle_bindings_active_vehicle" in binding_indexes


def test_bind_request_requires_new_or_existing_vehicle_exclusively() -> None:
    vehicle = NewVehicleInput(
        plate_number="粤b·12345",
        plate_color="blue",
        brand="  虚构 品牌  ",
    )

    assert vehicle.plate_number.get_secret_value() == "粤B12345"
    assert vehicle.brand == "虚构 品牌"
    assert BindRoomVehicleRequest(vehicle=vehicle).vehicle == vehicle
    with pytest.raises(ValidationError, match="exactly one"):
        BindRoomVehicleRequest()
    with pytest.raises(ValidationError, match="exactly one"):
        BindRoomVehicleRequest(
            vehicle_id="00000000-0000-4000-8000-000000000001",
            vehicle=vehicle,
        )


def test_vehicle_contract_rejects_invalid_plate_and_enum_values() -> None:
    with pytest.raises(ValidationError, match="5 to 16"):
        NewVehicleInput(plate_number="A1", plate_color="blue")
    with pytest.raises(ValidationError):
        NewVehicleInput(plate_number="粤B12345", plate_color="purple")
    with pytest.raises(ValidationError):
        BindRoomVehicleRequest(
            vehicle_id="00000000-0000-4000-8000-000000000001",
            relation_type="owner",
        )
