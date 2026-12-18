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
