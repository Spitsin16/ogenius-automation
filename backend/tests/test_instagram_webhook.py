import hmac
import json

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def endpoint(monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "test")
    from app.api import instagram_webhook
    from app.core.settings import Settings, get_settings
    from app.main import app

    settings = Settings(
        instagram_webhook_verify_token="verify-value",
        instagram_app_secret="signing-secret",
        instagram_account_id="100",
    )
    recorded = []

    async def record(session, event, *, source):
        recorded.append((source, event.model_dump()))

    monkeypatch.setattr(instagram_webhook, "simulate", record)
    app.dependency_overrides[get_settings] = lambda: settings
    try:
        with TestClient(app) as client:
            yield client, recorded
    finally:
        app.dependency_overrides.pop(get_settings, None)


def test_verification_echoes_challenge_only_for_the_configured_token(endpoint):
    client, _ = endpoint
    params = {"hub.mode": "subscribe", "hub.verify_token": "verify-value", "hub.challenge": "001234"}
    response = client.get("/webhooks/instagram", params=params)
    assert response.status_code == 200
    assert response.text == "001234"
    params["hub.verify_token"] = "wrong-token"
    assert client.get("/webhooks/instagram", params=params).status_code == 403


def test_signed_reel_comment_is_forwarded_to_dry_run(endpoint):
    client, recorded = endpoint
    comment = {
        "field": "comments",
        "value": {
            "id": "42",
            "text": "Можно план?",
            "from": {"id": "200"},
            "media": {"id": "300", "media_product_type": "REELS"},
        },
    }
    reply = {**comment, "value": {**comment["value"], "parent_id": "42"}}
    own = {**comment, "value": {**comment["value"], "from": {"id": "100"}}}
    body = json.dumps({
        "object": "instagram",
        "entry": [
            {"id": "101", "changes": [comment]},
            {"id": "100", "changes": [reply, own, comment]},
        ],
    }).encode()
    signature = "sha256=" + hmac.digest(b"signing-secret", body, "sha256").hex()
    path = "/webhooks/instagram"
    assert client.post(path, content=body).status_code == 403
    assert client.post(path, content=body + b" ", headers={"X-Hub-Signature-256": signature}).status_code == 403
    assert recorded == []
    assert client.post(path, content=body, headers={"X-Hub-Signature-256": signature}).status_code == 200
    assert recorded == [("instagram_webhook", {
        "event_key": "42", "comment": "Можно план?", "media_type": "reel", "media_id": "300"
    })]


def test_unavailable_broker_returns_retryable_status(endpoint, monkeypatch):
    from app.api import instagram_webhook
    from fastapi import HTTPException
    from kombu.exceptions import OperationalError
    import asyncio

    def unavailable(*args, **kwargs):
        raise OperationalError("redis down")

    monkeypatch.setattr(instagram_webhook.process_comment_replies, "apply_async", unavailable)
    with pytest.raises(HTTPException) as error:
        asyncio.run(instagram_webhook.enqueue_delivery(instagram_webhook.process_comment_replies, 1))
    assert error.value.status_code == 503
