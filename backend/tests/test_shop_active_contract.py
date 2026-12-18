from uuid import uuid4

import pytest
from pydantic import ValidationError

from app.domains.shops.schemas import CreateShopRequest, ShopListItem
from app.main import create_app


def test_shop_contract_exposes_only_active_status_and_vacant_default() -> None:
    item = ShopListItem(
        shop_id=uuid4(),
        shop_no="S-01",
        floor_no=1,
        area_sqm="20.00",
        business_type="retail",
        operation_status="vacant",
        status="active",
        version=1,
        has_remark=False,
    )
    assert item.status == "active"
    request = CreateShopRequest(
        shop_no="S-02",
        floor_no=1,
        area_sqm="12.00",
        business_type="retail",
    )
    assert request.operation_status == "vacant"
    with pytest.raises(ValidationError):
        ShopListItem(
            shop_id=uuid4(),
            shop_no="S-03",
            floor_no=1,
            area_sqm="12.00",
            business_type="retail",
            operation_status="vacant",
            status="draft",
            version=1,
            has_remark=False,
        )


def test_shop_router_has_no_post_creation_lifecycle_actions() -> None:
    paths = create_app().openapi()["paths"]
    for action in ("activate", "deactivate", "archive", "restore"):
        assert f"/api/v1/shops/{{shop_id}}/actions/{action}" not in paths
