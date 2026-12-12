import httpx
import pytest

from app.core.settings import Settings
from app.integrations.instagram_graph import GraphCheckError, verify_account


@pytest.fixture
def settings():
    return Settings(
        postgres_password="test",
        instagram_account_id="100",
        instagram_access_token="test-token",
        instagram_graph_version="v27.0",
    )


def test_verify_account_uses_read_only_graph_request(settings):
    def respond(request):
        assert request.method == "GET"
        assert request.url == "https://graph.facebook.com/v27.0/100?fields=id%2Cusername"
        assert request.headers["Authorization"] == "Bearer test-token"
        return httpx.Response(200, json={"id": "100", "username": "ogenius.english"})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        assert verify_account(client, settings, "ogenius.english").id == "100"


def test_verify_account_suppresses_api_error_text(settings):
    response = httpx.Response(400, json={"error": {
        "code": 190, "error_subcode": 463, "message": "test-token"
    }})
    with httpx.Client(transport=httpx.MockTransport(lambda request: response)) as client:
        with pytest.raises(GraphCheckError, match=r"^Graph API вернул HTTP 400, code 190, error_subcode 463\.$"):
            verify_account(client, settings, "ogenius.english")


def test_verify_account_rejects_different_username(settings):
    response = httpx.Response(200, json={"id": "100", "username": "other.account"})
    with httpx.Client(transport=httpx.MockTransport(lambda request: response)) as client:
        with pytest.raises(GraphCheckError, match="другому Instagram-аккаунту"):
            verify_account(client, settings, "ogenius.english")


def test_subscribe_adds_messages_and_keeps_comments(settings):
    from urllib.parse import parse_qs

    from app.integrations.instagram_graph import subscribe_comments_and_messages

    def respond(request):
        assert request.method == "POST"
        assert request.url.path == "/v27.0/100/subscribed_apps"
        assert parse_qs(request.content.decode()) == {
            "subscribed_fields": ["comments,messages,messaging_postbacks"], "access_token": ["test-token"],
        }
        return httpx.Response(200, json={"success": True})

    with httpx.Client(transport=httpx.MockTransport(respond)) as client:
        subscribe_comments_and_messages(client, settings)
