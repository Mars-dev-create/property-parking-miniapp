from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domains.buildings.schemas import BuildingListItem
from app.main import create_app


def test_building_contract_exposes_only_active_status() -> None:
    item = BuildingListItem(
        building_id=uuid4(),
        name="1号楼",
        status="active",
        unit_count=1,
        room_count=1,
        version=1,
    )

    assert item.status == "active"

    with pytest.raises(ValidationError):
        BuildingListItem(
            building_id=uuid4(),
            name="草稿楼栋",
            status="draft",
            unit_count=1,
            room_count=1,
            version=1,
        )


def test_building_router_has_no_post_creation_lifecycle_actions() -> None:
    paths = create_app().openapi()["paths"]

    assert "/api/v1/buildings/{building_id}/actions/activate" not in paths
    assert "/api/v1/buildings/{building_id}/actions/regenerate" not in paths
    assert "/api/v1/buildings/{building_id}/actions/deactivate" not in paths
    assert "/api/v1/buildings/{building_id}/actions/archive" not in paths
    assert "/api/v1/buildings/{building_id}/actions/restore" not in paths
