import asyncio
import json

import httpx
import pytest

from app.core.settings import Settings
from app.integrations.instagram_delivery import DeliveryError, InstagramDelivery
from app.integrations.instagram_webhook import Webhook, follow_messages
from app.schemas.automation import ScenarioInput


def test_private_reply_and_follow_check_use_different_recipients():
    requests = []

    def respond(request):
        requests.append(request)
        if request.method == "GET":
            assert request.url.params["fields"] == "is_user_follow_business"
            return httpx.Response(200, json={"is_user_follow_business": True})
        return httpx.Response(200, json={"recipient_id": "200", "message_id": "mid.1"})

    async def run():
        settings = Settings(postgres_password="test", instagram_account_id="100", instagram_access_token="test")
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            graph = InstagramDelivery(http, settings)
            assert await graph.send_message({"comment_id": "42"}, "Код") == "200"
            assert await graph.follows_account("200") is True
            await graph.send_message({"id": "200"}, "Материал")

    asyncio.run(run())
    assert json.loads(requests[0].content)["recipient"] == {"comment_id": "42"}
    assert requests[1].url.path == "/v27.0/200"
    assert json.loads(requests[2].content)["recipient"] == {"id": "200"}


def test_follow_messages_exclude_echoes_and_other_accounts():
    event = {"sender": {"id": "200"}, "recipient": {"id": "100"}, "timestamp": 1,
             "message": {"mid": "mid.1", "text": "ABCDEF1234567890"}}
    payload = Webhook.model_validate({"object": "instagram", "entry": [
        {"id": "101", "messaging": [event]},
        {"id": "100", "messaging": [event, {**event, "message": {**event["message"], "is_echo": True}}]},
    ]})
    assert list(follow_messages(payload, "100")) == [("mid.1", "200", "ABCDEF1234567890", 1, "check")]


def test_live_scenario_requires_selected_media():
    with pytest.raises(ValueError, match="выберите хотя бы одну публикацию"):
        ScenarioInput(name="Тест", keywords=["план"], public_reply="Привет", live_enabled=True)


def test_unknown_follow_value_fails_closed():
    async def run():
        settings = Settings(postgres_password="test", instagram_account_id="100", instagram_access_token="test")
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json={"id": "200"}))
        async with httpx.AsyncClient(transport=transport) as http:
            with pytest.raises(DeliveryError, match="не разрешила подтвердить"):
                await InstagramDelivery(http, settings).follows_account("200")

    asyncio.run(run())


def test_meta_error_preserves_reason_without_token_or_url():
    async def run():
        token = "local-test-token"
        settings = Settings(postgres_password="test", instagram_account_id="100", instagram_access_token=token)
        response = httpx.Response(403, json={"error": {
            "code": 200,
            "message": f"Messaging access denied. Token {token}. See https://example.com/?secret=hidden",
        }})
        transport = httpx.MockTransport(lambda request: response)
        async with httpx.AsyncClient(transport=transport) as http:
            with pytest.raises(DeliveryError) as error:
                await InstagramDelivery(http, settings).send_message({"comment_id": "42"}, "Привет")
            message = str(error.value)
            assert "code 200" in message and "Messaging access denied" in message
            assert token not in message and "https://" not in message and "secret=hidden" not in message

    asyncio.run(run())


def test_meta_quick_replies_keep_the_code_out_of_visible_text():
    requests = []

    async def run():
        settings = Settings(postgres_password="test", instagram_account_id="100", instagram_access_token="test")

        def respond(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={"recipient_id": "200", "message_id": "mid.1"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            graph = InstagramDelivery(http, settings)
            await graph.send_quick_reply(
                {"comment_id": "42"}, "100 слов к ОГЭ", "Да", "ogenius:follow:start:ABCDEF1234567890",
            )
            await graph.send_image({"id": "200"}, "https://example.com/cover.jpg")
            await graph.send_quick_reply(
                {"id": "200"}, "Подпишись", "Готово ✅", "ogenius:follow:check:ABCDEF1234567890",
            )

    asyncio.run(run())
    assert requests[0]["recipient"] == {"comment_id": "42"}
    assert requests[0]["message"]["text"] == "100 слов к ОГЭ"
    assert requests[0]["message"]["quick_replies"][0]["title"] == "Да"
    assert requests[1]["recipient"] == {"id": "200"}
    assert requests[1]["message"]["attachment"]["payload"]["url"] == "https://example.com/cover.jpg"
    assert requests[2]["message"]["quick_replies"][0]["title"] == "Готово ✅"


def test_repeated_postback_delivery_has_stable_id_and_a_new_click_has_new_id():
    event = {"sender": {"id": "200"}, "recipient": {"id": "100"}, "timestamp": 1,
             "postback": {"mid": "same-origin", "payload": "ogenius:follow:check:ABCDEF1234567890"}}
    payload = Webhook.model_validate({"object": "instagram", "entry": [
        {"id": "100", "messaging": [event, event, {**event, "timestamp": 2}]},
    ]})
    first, duplicate, next_click = list(follow_messages(payload, "100"))
    assert first == duplicate
    assert first[0] != next_click[0]
    assert next_click[1:] == ("200", "ABCDEF1234567890", 2, "check")


def test_messages_accept_payload_and_exact_typed_fallback():
    source = {"sender": {"id": "200"}, "recipient": {"id": "100"}, "timestamp": 1}
    buttons = [
        {"mid": "button", "text": "Да", "quick_reply": {"payload": "ogenius:follow:start:ABCDEF1234567890"}},
        {"mid": "text", "text": "да"},
        {"mid": "ready", "text": "Готово ✅"},
        {"mid": "irrelevant", "text": "да, спасибо"},
    ]
    payload = Webhook.model_validate({"object": "instagram", "entry": [
        {"id": "100", "messaging": [{**source, "message": button} for button in buttons]},
    ]})
    assert list(follow_messages(payload, "100")) == [
        ("button", "200", "ABCDEF1234567890", 1, "start"),
        ("text", "200", "", 1, "start"),
        ("ready", "200", "", 1, "check"),
    ]


def test_embedded_direct_sends_cover_and_postback_inside_template():
    requests = []

    async def run():
        settings = Settings(postgres_password="test", instagram_account_id="100", instagram_access_token="test")

        def respond(request):
            requests.append(json.loads(request.content))
            return httpx.Response(200, json={"recipient_id": "200", "message_id": "mid.1"})

        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as http:
            graph = InstagramDelivery(http, settings)
            await graph.send_card(
                {"comment_id": "42"}, "100 слов к ОГЭ", "PDF от OGEnius",
                "https://example.com/cover.jpg",
                {"type": "postback", "title": "Да", "payload": "ogenius:follow:start:ABCDEF1234567890"},
            )
            await graph.send_button({"id": "200"}, "Подпишись", {
                "type": "postback", "title": "Готово ✅", "payload": "ogenius:follow:check:ABCDEF1234567890",
            })

    asyncio.run(run())
    card = requests[0]["message"]["attachment"]["payload"]["elements"][0]
    assert card["image_url"] == "https://example.com/cover.jpg"
    assert card["buttons"][0]["title"] == "Да"
    assert requests[1]["message"]["attachment"]["payload"]["buttons"][0]["title"] == "Готово ✅"


def test_embedded_mode_requires_a_pdf_url():
    with pytest.raises(ValueError, match="Добавьте ссылку"):
        ScenarioInput(name="Тест", keywords=["план"], direct_reply="PDF",
                      require_follow=True, direct_card_buttons=True)
