from uuid import uuid4

import pytest

from app.domains.shops.service import (
    ShopStateConflictError,
    assert_shop_operation_relationships,
    build_shop_action_fingerprint,
)


@pytest.mark.parametrize(
    ("operation_status", "relation_types"),
    [
        ("self_operated", {"owner"}),
        ("self_operated", {"operator"}),
        ("leased", {"tenant"}),
        ("vacant", {"owner"}),
        ("renovating", set()),
    ],
)
def test_shop_operation_accepts_only_consistent_relationships(
    operation_status: str,
    relation_types: set[str],
) -> None:
    assert_shop_operation_relationships(operation_status, relation_types)


@pytest.mark.parametrize(
    ("operation_status", "relation_types"),
    [
        ("unverified", set()),
        ("self_operated", set()),
        ("leased", {"owner"}),
        ("vacant", {"tenant"}),
        ("vacant", {"operator"}),
    ],
)
def test_shop_operation_rejects_unverified_or_conflicting_relationships(
    operation_status: str,
    relation_types: set[str],
) -> None:
    with pytest.raises(ShopStateConflictError):
        assert_shop_operation_relationships(operation_status, relation_types)


def test_shop_action_fingerprint_is_canonical_and_resource_scoped() -> None:
    shop_id = uuid4()
    first = build_shop_action_fingerprint(
        resource_id=shop_id,
        action="shop.update",
        payload={"version": 1, "shop_no": "A101"},
    )
    second = build_shop_action_fingerprint(
        resource_id=shop_id,
        action="shop.update",
        payload={"shop_no": "A101", "version": 1},
    )
    other_resource = build_shop_action_fingerprint(
        resource_id=uuid4(),
        action="shop.update",
        payload={"version": 1, "shop_no": "A101"},
    )

    assert first == second
    assert first != other_resource
