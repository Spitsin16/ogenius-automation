from fastapi.testclient import TestClient


def test_liveness(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.main import app

    with TestClient(app) as client:
        response = client.get("/health")
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}


def test_readiness_returns_503_if_dependency_is_down(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.api import health
    from app.main import app

    async def unavailable(*args):
        return {"postgres": "ok", "redis": "unavailable"}

    monkeypatch.setattr(health, "dependency_status", unavailable)
    with TestClient(app) as client:
        response = client.get("/ready")
        assert response.status_code == 503
        assert response.json()["dependencies"]["redis"] == "unavailable"
