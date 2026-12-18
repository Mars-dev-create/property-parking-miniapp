import importlib.util
from pathlib import Path

from app.main import create_app
from app.models.base import Base
from app.models.statistics_snapshots import StatisticsMonthlySnapshot


def load_migration():
    path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260827_0036_statistics_monthly_snapshots.py"
    )
    spec = importlib.util.spec_from_file_location("statistics_snapshot_migration", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_entitlement_migration():
    path = (
        Path(__file__).parents[1]
        / "alembic"
        / "versions"
        / "20260828_0037_statistics_entitlements.py"
    )
    spec = importlib.util.spec_from_file_location("statistics_entitlement_migration", path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_statistics_snapshot_model_and_migration_are_explicit() -> None:
    migration = load_migration()
    assert migration.revision == "20260827_0036"
    assert migration.down_revision == "20260817_0035"
    assert StatisticsMonthlySnapshot.__tablename__ == "statistics_monthly_snapshots"
    assert {
        "tenant_id",
        "community_id",
        "asset_type",
        "snapshot_month",
        "as_of_date",
        "primary_count",
        "secondary_count",
    } <= set(StatisticsMonthlySnapshot.__table__.columns.keys())
    assert "statistics_monthly_snapshots" in Base.metadata.tables
    assert "statistics_asset_projections" not in Base.metadata.tables


def test_statistics_entitlement_migration_follows_snapshot_head() -> None:
    migration = load_entitlement_migration()
    assert migration.revision == "20260828_0037"
    assert migration.down_revision == "20260827_0036"


def test_statistics_openapi_exposes_archived_route_family() -> None:
    schema = create_app().openapi()
    paths = schema["paths"]
    expected = {
        "/api/v1/statistics/filter-options",
        "/api/v1/statistics/dashboard",
        "/api/v1/statistics/overview",
        "/api/v1/statistics/summary",
        "/api/v1/statistics/arrears",
        "/api/v1/statistics/room-details",
        "/api/v1/statistics/property-fee-details",
        "/api/v1/statistics/utility-details",
        "/api/v1/statistics/trends",
        "/api/v1/statistics/property-fee-trends",
        "/api/v1/statistics/shop-summary",
        "/api/v1/statistics/shop-details",
        "/api/v1/statistics/parking-summary",
        "/api/v1/statistics/parking-details",
        "/api/v1/statistics/shop-arrears",
        "/api/v1/statistics/shop-fee-trends",
        "/api/v1/statistics/shop-fee-details",
        "/api/v1/statistics/room-features/{feature_code}/rooms",
        "/api/v1/statistics/room-groups/{group_code}/rooms",
    }
    assert expected <= set(paths)


def test_month_scoped_statistics_details_require_a_valid_month() -> None:
    schema = create_app().openapi()
    paths = schema["paths"]
    for path in (
        "/api/v1/statistics/property-fee-details",
        "/api/v1/statistics/shop-fee-details",
        "/api/v1/statistics/utility-details",
    ):
        parameters = {item["name"]: item for item in paths[path]["get"]["parameters"]}
        month = parameters["month"]
        assert month["in"] == "query"
        assert month["required"] is True
        assert month["schema"]["minimum"] == 1
        assert month["schema"]["maximum"] == 12


def test_property_fee_arrears_accepts_optional_month_and_unpaid_status() -> None:
    schema = create_app().openapi()
    parameters = {
        item["name"]: item
        for item in schema["paths"]["/api/v1/statistics/arrears"]["get"]["parameters"]
    }
    month = parameters["month"]
    assert month["in"] == "query"
    assert month["required"] is False
    assert month["schema"]["anyOf"][0]["minimum"] == 1
    assert month["schema"]["anyOf"][0]["maximum"] == 12
    status = schema["components"]["schemas"]["PropertyFeeArrearsItem"]["properties"]["status"]
    assert set(status["enum"]) == {"unpaid", "overdue"}


def _unwrap_openapi_schema(schema: dict) -> dict:
    if "anyOf" in schema:
        return next(item for item in schema["anyOf"] if item.get("type") != "null")
    return schema


def test_room_details_accepts_optional_keyword_and_exposes_plaintext_tags() -> None:
    schema = create_app().openapi()
    parameters = {
        item["name"]: item
        for item in schema["paths"]["/api/v1/statistics/room-details"]["get"]["parameters"]
    }
    keyword = parameters["keyword"]
    assert keyword["in"] == "query"
    assert keyword["required"] is False
    keyword_schema = _unwrap_openapi_schema(keyword["schema"])
    assert keyword_schema["minLength"] == 1
    assert keyword_schema["maxLength"] == 80
    properties = schema["components"]["schemas"]["RoomExportRow"]["properties"]
    assert "room_tags" in properties
    assert "note_ciphertext" not in properties
    assert "remark_ciphertext" not in properties
