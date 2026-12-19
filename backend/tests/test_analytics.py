from types import SimpleNamespace
from unittest.mock import AsyncMock

from fastapi.testclient import TestClient


def test_reel_insights_preserve_zero_and_reuse_cache(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.api import automation
    from app.main import app

    cache = {}

    async def put(key, value, *, ex):
        cache[key] = value

    async def get(key):
        return cache.get(key)

    graph = AsyncMock(return_value={
        "data": [
            {"name": "views", "values": [{"value": 0}]},
            {"name": "reach", "values": []},
        ],
    })
    monkeypatch.setattr(automation.InstagramDelivery, "__init__", lambda *args: None)
    monkeypatch.setattr(automation.InstagramDelivery, "request", graph)

    with TestClient(app) as client:
        monkeypatch.setattr(app.state, "redis", SimpleNamespace(get=get, set=put))
        path = "/api/automation/analytics/123/insights"
        response = client.get(path)
        assert response.status_code == 200
        assert response.json()["metrics"] == {"views": 0}
        assert client.get(path).json() == response.json()
        assert client.get("/api/automation/analytics/no/insights").status_code == 422
    graph.assert_awaited_once()


def test_monitoring_requires_separate_token(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.api import automation
    from app.core.settings import Settings
    from app.main import app

    monkeypatch.setattr(automation, "get_settings", lambda: Settings(monitoring_token="monitor-secret"))
    dependencies = AsyncMock()
    monkeypatch.setattr(automation, "dependency_status", dependencies)
    with TestClient(app) as client:
        path = "/api/automation/monitor-status"
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"Authorization": "Bearer invalid"}).status_code == 401
    dependencies.assert_not_awaited()


def test_insights_token_does_not_replace_main_instagram_token(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.api import automation
    from app.core.settings import Settings
    from app.main import app

    settings = Settings(
        instagram_account_id="100",
        instagram_access_token="main-test-token",
        instagram_insights_access_token="insights-test-token",
    )
    monkeypatch.setattr(automation, "get_settings", lambda: settings)
    graph_tokens = []

    async def record_token(delivery, method, path, **kwargs):
        graph_tokens.append((path, delivery.headers["Authorization"]))
        return {"data": []}

    monkeypatch.setattr(automation.InstagramDelivery, "request", record_token)
    with TestClient(app) as client:
        monkeypatch.setattr(app.state, "redis", SimpleNamespace(get=AsyncMock(), set=AsyncMock()))
        app.state.redis.get.return_value = None
        assert client.get("/api/automation/analytics/123/insights").status_code == 200
        assert client.get("/api/automation/publications").status_code == 200

    assert graph_tokens == [
        ("123/insights", "Bearer insights-test-token"),
        ("100/media", "Bearer main-test-token"),
    ]


def test_manual_status_reports_meta_failure_with_healthy_dependencies(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.api import automation
    from app.core.settings import Settings
    from app.main import app

    settings = Settings(instagram_account_id="100", instagram_access_token="main-test-token")
    monkeypatch.setattr(automation, "get_settings", lambda: settings)
    monkeypatch.setattr(
        automation, "dependency_status", AsyncMock(return_value={"postgres": "ok", "redis": "ok"}),
    )
    monkeypatch.setattr(
        automation.InstagramDelivery, "request", AsyncMock(side_effect=automation.DeliveryError("Denied")),
    )
    monkeypatch.setattr(
        automation, "delivery_status", AsyncMock(return_value={"runs_pending_over_five_minutes": 0}),
    )
    with TestClient(app) as client:
        response = client.get("/api/automation/check-status")
    assert response.status_code == 200
    status = response.json()
    assert status["checked_at"]
    assert status["dependencies"] == {"postgres": "ok", "redis": "ok"}
    assert status["meta_account_read"] == "unavailable"
    assert status["delivery"]["runs_pending_over_five_minutes"] == 0


def test_periodic_check_refreshes_result_and_waits_thirty_minutes(monkeypatch):
    import asyncio

    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app import main

    pauses = []

    async def simulate_time(seconds):
        pauses.append(seconds)
        if len(pauses) == 3:
            raise asyncio.CancelledError

    probe = AsyncMock(side_effect=[{"revision": 1}, {"revision": 2}])
    redis = object()
    app = SimpleNamespace(state=SimpleNamespace(redis=redis, last_automatic_check=None))
    monkeypatch.setattr(main, "asyncio", SimpleNamespace(sleep=simulate_time))
    monkeypatch.setattr(main, "check_system", probe)
    try:
        asyncio.run(main.run_automatic_checks(app))
    except asyncio.CancelledError:
        pass

    assert pauses == [5, 1800, 1800]
    assert probe.await_count == 2
    assert app.state.last_automatic_check == {"revision": 2}
