from typing import Annotated

import httpx
import pytest
from fastapi import FastAPI, Query

from app.api.v1.health import (
    evaluate_database_pool_health,
    evaluate_export_health,
    evaluate_outbox_health,
    evaluate_statistics_health,
    get_outbox_health_worker,
    require_operator_access,
)
from app.core.config import Settings
from app.core.operational_metrics import record_operational_metric, reset_operational_metrics
from app.domains.governance.outbox_worker import OutboxHealthSnapshot
from app.infrastructure.database import DatabasePoolSnapshot, get_session
from app.main import app, create_app


async def get(
    path: str,
    *,
    application: FastAPI = app,
    headers: dict[str, str] | None = None,
) -> httpx.Response:
    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        return await client.get(path, headers=headers)


@pytest.mark.anyio
async def test_live_probe_uses_success_envelope_and_request_id() -> None:
    response = await get(
        "/api/v1/health/live",
        headers={"X-Request-ID": "client-test-001"},
    )

    assert response.status_code == 200
    assert response.json() == {
        "data": {
            "status": "ok",
            "service": "property-parking-api",
            "version": "0.7.0",
            "checks": {},
        },
        "meta": {"request_id": "client-test-001"},
    }
    assert response.headers["X-Request-ID"] == "client-test-001"
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "no-referrer"
    assert response.headers["Cache-Control"] == "no-store"


@pytest.mark.anyio
async def test_ready_probe() -> None:
    class FakeSession:
        async def execute(self, statement):
            del statement

    application = create_app()
    application.dependency_overrides[get_session] = lambda: FakeSession()
    response = await get("/api/v1/health/ready", application=application)

    assert response.status_code == 200
    assert response.json()["data"]["status"] == "ready"
    assert response.json()["data"]["checks"] == {
        "application": "ok",
        "database": "ok",
        "file_storage": "ok",
        "import_storage": "ok",
        "export_storage": "ok",
    }


@pytest.mark.anyio
async def test_ready_probe_fails_closed_when_database_is_unavailable() -> None:
    class FailingSession:
        async def execute(self, statement):
            del statement
            from sqlalchemy.exc import OperationalError

            raise OperationalError("SELECT 1", {}, RuntimeError("database unavailable"))

    application = create_app()
    application.dependency_overrides[get_session] = lambda: FailingSession()
    response = await get("/api/v1/health/ready", application=application)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"
    assert "database unavailable" not in response.text


@pytest.mark.anyio
async def test_development_h5_origin_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    origin = "http://127.0.0.1:4174"
    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: Settings(app_env="development", cors_allowed_origins=(origin,)),
    )
    response = await get(
        "/api/v1/health/live",
        application=create_app(),
        headers={"Origin": origin},
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin


@pytest.mark.anyio
async def test_development_h5_default_origins_include_4175(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: Settings(app_env="development", cors_allowed_origins=()),
    )
    origin = "http://127.0.0.1:4175"
    response = await get(
        "/api/v1/health/live",
        application=create_app(),
        headers={"Origin": origin},
    )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin


@pytest.mark.anyio
async def test_development_h5_preflight_is_allowed(monkeypatch: pytest.MonkeyPatch) -> None:
    origin = "http://127.0.0.1:4174"
    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: Settings(app_env="development", cors_allowed_origins=(origin,)),
    )
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.options(
            "/api/v1/health/live",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
                "Access-Control-Request-Headers": "Authorization,X-Request-ID",
            },
        )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin
    assert "GET" in response.headers["Access-Control-Allow-Methods"]


@pytest.mark.anyio
async def test_development_h5_put_preflight_is_allowed(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    origin = "http://127.0.0.1:4174"
    monkeypatch.setattr(
        "app.main.get_settings",
        lambda: Settings(app_env="development", cors_allowed_origins=(origin,)),
    )
    transport = httpx.ASGITransport(app=create_app())
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.options(
            "/api/v1/settings",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "PUT",
                "Access-Control-Request-Headers": (
                    "Authorization,Content-Type,Idempotency-Key,X-Request-ID"
                ),
            },
        )

    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Origin"] == origin
    assert "PUT" in response.headers["Access-Control-Allow-Methods"]


@pytest.mark.anyio
async def test_invalid_request_id_is_replaced_consistently() -> None:
    response = await get(
        "/api/v1/health/live",
        headers={"X-Request-ID": "contains spaces and is invalid"},
    )

    request_id = response.json()["meta"]["request_id"]
    assert request_id.startswith("req_")
    assert response.headers["X-Request-ID"] == request_id


@pytest.mark.anyio
async def test_openapi_exposes_health_contract() -> None:
    response = await get("/openapi.json")

    assert response.status_code == 200
    paths = response.json()["paths"]
    assert "/api/v1/health/live" in paths
    assert "/api/v1/health/ready" in paths
    assert "/api/v1/health/outbox" in paths
    assert "/api/v1/health/runtime" in paths
    assert "ErrorResponse" in response.json()["components"]["schemas"]
    assert "500" in paths["/api/v1/health/live"]["get"]["responses"]


@pytest.mark.anyio
async def test_outbox_health_reports_degraded_backlog_without_payloads() -> None:
    class FakeOutboxHealthWorker:
        async def health(self, *, now):
            assert now.tzinfo is not None
            return OutboxHealthSnapshot(
                pending_count=3,
                processing_count=1,
                failed_count=1,
                published_count=7,
                dead_letter_count=0,
                dispatchable_count=2,
                stale_lock_count=0,
                oldest_unpublished_age_seconds=45,
                recent_worker_count=1,
                last_worker_seen_at=now,
            )

    application = create_app()
    application.dependency_overrides[get_outbox_health_worker] = FakeOutboxHealthWorker
    application.dependency_overrides[require_operator_access] = lambda: None
    response = await get("/api/v1/health/outbox", application=application)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "degraded"
    assert data["dispatchable_count"] == 2
    assert data["oldest_unpublished_age_seconds"] == 45
    assert "payload" not in data


def test_old_outbox_backlog_is_degraded_even_without_failed_rows() -> None:
    snapshot = OutboxHealthSnapshot(
        pending_count=3,
        processing_count=0,
        failed_count=0,
        published_count=7,
        dead_letter_count=0,
        dispatchable_count=3,
        stale_lock_count=0,
        oldest_unpublished_age_seconds=31,
        recent_worker_count=1,
        last_worker_seen_at=None,
    )

    assert evaluate_outbox_health(snapshot, backlog_age_threshold_seconds=30) == "degraded"


def test_missing_outbox_worker_is_unavailable() -> None:
    snapshot = OutboxHealthSnapshot(
        pending_count=0,
        processing_count=0,
        failed_count=0,
        published_count=7,
        dead_letter_count=0,
        dispatchable_count=0,
        stale_lock_count=0,
        oldest_unpublished_age_seconds=None,
        recent_worker_count=0,
        last_worker_seen_at=None,
    )

    assert evaluate_outbox_health(snapshot, backlog_age_threshold_seconds=30) == "unavailable"


@pytest.mark.parametrize(
    ("failed_count", "stale_lock_count", "oldest_age"),
    [(1, 0, None), (0, 1, None), (0, 0, 301)],
)
def test_export_failures_stale_locks_and_old_queue_are_degraded(
    failed_count: int,
    stale_lock_count: int,
    oldest_age: int | None,
) -> None:
    assert (
        evaluate_export_health(
            failed_count=failed_count,
            stale_lock_count=stale_lock_count,
            oldest_queued_age_seconds=oldest_age,
            queue_age_threshold_seconds=300,
        )
        == "degraded"
    )


@pytest.mark.parametrize(
    ("failed_count", "dead_letter_count", "oldest_age"),
    [(1, 0, None), (0, 1, None), (0, 0, 6)],
)
def test_statistics_failures_dead_letters_and_delay_are_degraded(
    failed_count: int,
    dead_letter_count: int,
    oldest_age: int | None,
) -> None:
    assert (
        evaluate_statistics_health(
            failed_count=failed_count,
            dead_letter_count=dead_letter_count,
            stale_lock_count=0,
            oldest_unprocessed_age_seconds=oldest_age,
            freshness_threshold_seconds=5,
        )
        == "degraded"
    )


def test_saturated_api_database_pool_is_degraded() -> None:
    snapshot = DatabasePoolSnapshot(
        role="api",
        pool_size=5,
        max_overflow=5,
        checked_out=10,
        overflow=5,
    )

    assert evaluate_database_pool_health(snapshot) == "degraded"


@pytest.mark.anyio
async def test_runtime_health_exposes_only_aggregates_and_low_cardinality_metrics() -> None:
    class FakeRuntimeSession:
        execute_calls = 0
        scalar_calls = 0

        async def execute(self, statement):
            del statement
            self.execute_calls += 1

            class Result:
                def __init__(self, rows):
                    self.rows = rows

                def all(self):
                    return self.rows

            return Result([("queued", 3), ("failed", 1)] if self.execute_calls == 1 else [])

        async def scalar(self, statement):
            del statement
            self.scalar_calls += 1
            return 0 if self.scalar_calls in {1, 3} else None

    class FakeOutboxHealthWorker:
        async def health(self, *, now):
            return OutboxHealthSnapshot(
                pending_count=0,
                processing_count=0,
                failed_count=0,
                published_count=7,
                dead_letter_count=0,
                dispatchable_count=0,
                stale_lock_count=0,
                oldest_unpublished_age_seconds=None,
                recent_worker_count=1,
                last_worker_seen_at=now,
            )

    reset_operational_metrics()
    record_operational_metric(
        name="file_upload",
        outcome="rejected",
        reason="avatar:invalid_png",
    )
    application = create_app()
    application.dependency_overrides[get_session] = lambda: FakeRuntimeSession()
    application.dependency_overrides[get_outbox_health_worker] = FakeOutboxHealthWorker
    application.dependency_overrides[require_operator_access] = lambda: None
    response = await get("/api/v1/health/runtime", application=application)

    assert response.status_code == 200
    data = response.json()["data"]
    assert data["status"] == "degraded"
    assert data["exports"] == {
        "status": "degraded",
        "queued_count": 3,
        "running_count": 0,
        "failed_count": 1,
        "stale_lock_count": 0,
        "oldest_queued_age_seconds": None,
    }
    assert data["statistics"] == {
        "status": "healthy",
        "pending_count": 0,
        "processing_count": 0,
        "failed_count": 0,
        "dead_letter_count": 0,
        "stale_lock_count": 0,
        "oldest_unprocessed_age_seconds": None,
    }
    assert data["database_pool"] == {
        "status": "healthy",
        "role": "api",
        "pool_size": 6,
        "max_overflow": 6,
        "checked_out": 0,
        "overflow": 0,
    }
    assert data["operations"] == [
        {
            "name": "file_upload",
            "outcome": "rejected",
            "reason": "avatar:invalid_png",
            "count": 1,
        }
    ]
    assert "payload" not in response.text


@pytest.mark.anyio
async def test_detailed_health_fails_closed_without_operator_configuration(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # 不受本机 .env 是否配置运营令牌影响，显式构造“未配置”场景。
    monkeypatch.setattr(
        "app.api.v1.health.get_settings",
        lambda: Settings(_env_file=None),
    )
    application = create_app()
    application.dependency_overrides[get_session] = lambda: object()
    application.dependency_overrides[get_outbox_health_worker] = lambda: object()
    response = await get("/api/v1/health/runtime", application=application)

    assert response.status_code == 503
    assert response.json()["error"]["code"] == "UPSTREAM_UNAVAILABLE"


@pytest.mark.anyio
async def test_detailed_health_requires_constant_time_operator_token(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    token = "test-operator-health-token-at-least-32-bytes"
    monkeypatch.setattr(
        "app.api.v1.health.get_settings",
        lambda: Settings(operator_health_token=token),
    )
    application = create_app()
    application.dependency_overrides[get_outbox_health_worker] = lambda: object()

    missing = await get("/api/v1/health/outbox", application=application)
    wrong = await get(
        "/api/v1/health/outbox",
        application=application,
        headers={"X-Operator-Token": "wrong-token"},
    )

    assert missing.status_code == 401
    assert wrong.status_code == 401
    assert missing.headers["WWW-Authenticate"] == "Operator"


@pytest.mark.anyio
async def test_validation_error_uses_safe_error_envelope() -> None:
    application = create_app()

    @application.get("/_test/validation")
    async def validation(limit: Annotated[int, Query(ge=1)]) -> dict[str, int]:
        return {"limit": limit}

    response = await get("/_test/validation?limit=0", application=application)

    assert response.status_code == 400
    payload = response.json()["error"]
    assert payload["code"] == "VALIDATION_ERROR"
    assert payload["message"] == "请求参数校验失败"
    assert payload["request_id"] == response.headers["X-Request-ID"]
    assert payload["details"][0]["field"] == "query.limit"
    assert "input" not in payload["details"][0]


@pytest.mark.anyio
async def test_not_found_uses_error_envelope() -> None:
    response = await get("/api/v1/not-found")

    assert response.status_code == 404
    payload = response.json()["error"]
    assert payload["code"] == "RESOURCE_NOT_FOUND"
    assert payload["message"] == "请求的资源不存在"
    assert payload["request_id"] == response.headers["X-Request-ID"]


@pytest.mark.anyio
async def test_post_can_transport_a_logical_patch_for_wechat() -> None:
    application = create_app()

    @application.patch("/_test/resource")
    async def update_resource() -> dict[str, str]:
        return {"method": "PATCH"}

    transport = httpx.ASGITransport(app=application)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as client:
        response = await client.post(
            "/_test/resource",
            headers={"X-HTTP-Method-Override": "PATCH"},
        )

    assert response.status_code == 200
    assert response.json() == {"method": "PATCH"}
