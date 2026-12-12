import re
from urllib.parse import quote

import httpx

from app.core.settings import Settings
from app.integrations.instagram_graph import GRAPH_ORIGIN, graph_error_codes


class DeliveryError(Exception):
    def __init__(self, summary: str, *, unknown: bool = False):
        super().__init__(summary)
        self.unknown = unknown


def graph_error_detail(response: httpx.Response, token: str) -> str:
    try:
        error = response.json().get("error")
    except (ValueError, AttributeError):
        return ""
    if not isinstance(error, dict):
        return ""
    message = error.get("message")
    if not isinstance(message, str):
        return ""
    for secret in {token, quote(token, safe="")}:
        if secret:
            message = message.replace(secret, "[скрыто]")
    message = re.sub(r"https?://[^\s]+", "[ссылка скрыта]", message, flags=re.IGNORECASE)
    message = re.sub(r"\bBearer\s+\S+|\bEAA[A-Za-z0-9_-]{20,}", "[скрыто]", message, flags=re.IGNORECASE)
    message = " ".join(message.split())[:300]
    return f" {message}" if message else ""


class InstagramDelivery:
    def __init__(self, client: httpx.AsyncClient, settings: Settings):
        self.client = client
        self.account_id = settings.instagram_account_id
        version = settings.instagram_graph_version
        token = settings.instagram_access_token.get_secret_value()
        if not token or not re.fullmatch(r"[0-9]{1,32}", self.account_id) or not re.fullmatch(r"v[0-9]{1,3}\.[0-9]{1,3}", version):
            raise DeliveryError("Проверьте настройки Instagram.")
        self.base = f"{GRAPH_ORIGIN}/{version}"
        self._token = token
        self.headers = {"Authorization": f"Bearer {token}"}

    async def request(self, method: str, path: str, **kwargs) -> dict:
        try:
            response = await self.client.request(
                method, f"{self.base}/{path}", headers=self.headers,
                follow_redirects=False, **kwargs
            )
        except httpx.RequestError:
            raise DeliveryError("Meta не подтвердила запрос.", unknown=True) from None
        if not response.is_success:
            raise DeliveryError(
                f"Meta HTTP {response.status_code}{graph_error_codes(response)}."
                f"{graph_error_detail(response, self._token)}",
                unknown=response.status_code >= 500,
            )
        try:
            payload = response.json()
        except ValueError:
            raise DeliveryError("Неожиданный ответ Meta.", unknown=True) from None
        if not isinstance(payload, dict):
            raise DeliveryError("Неожиданный ответ Meta.", unknown=True)
        return payload

    async def publications(self, after: str | None) -> dict:
        params = {
            "fields": "id,caption,permalink,media_product_type,timestamp",
            "limit": 25,
        }
        if after:
            params["after"] = after
        return await self.request("GET", f"{self.account_id}/media", params=params)

    async def reply_to_comment(self, comment_id: str, message: str) -> None:
        if not re.fullmatch(r"[0-9]{1,32}", comment_id):
            raise DeliveryError("Некорректный ID комментария.")
        payload = await self.request(
            "POST", f"{quote(comment_id, safe='')}/replies", data={"message": message}
        )
        if not payload.get("id"):
            raise DeliveryError("Meta не вернула ID публичного ответа.", unknown=True)

    async def send_message(self, recipient: dict[str, str], message: str) -> str:
        return await self.send_direct(recipient, {"text": message})

    async def send_quick_reply(
        self, recipient: dict[str, str], text: str, title: str, payload: str,
    ) -> str:
        return await self.send_direct(recipient, {
            "text": text,
            "quick_replies": [{"content_type": "text", "title": title, "payload": payload}],
        })

    async def send_card(
        self,
        recipient: dict[str, str],
        title: str,
        subtitle: str,
        image_url: str,
        button: dict[str, str],
    ) -> str:
        element = {"title": title, "buttons": [button]}
        if subtitle:
            element["subtitle"] = subtitle
        if image_url:
            element["image_url"] = image_url
        return await self.send_direct(recipient, {
            "attachment": {"type": "template", "payload": {
                "template_type": "generic", "elements": [element],
            }},
        })

    async def send_image(self, recipient: dict[str, str], url: str) -> str:
        return await self.send_direct(recipient, {
            "attachment": {"type": "image", "payload": {"url": url}},
        }, timeout=3.0)

    async def send_button(
        self, recipient: dict[str, str], text: str, button: dict[str, str],
    ) -> str:
        return await self.send_direct(recipient, {
            "attachment": {"type": "template", "payload": {
                "template_type": "button", "text": text, "buttons": [button],
            }},
        })

    async def send_direct(self, recipient: dict[str, str], message: dict, **kwargs) -> str:
        payload = await self.request(
            "POST", f"{self.account_id}/messages",
            json={"recipient": recipient, "message": message}, **kwargs,
        )
        recipient_id = payload.get("recipient_id")
        if not payload.get("message_id") or not isinstance(recipient_id, str) or not recipient_id:
            raise DeliveryError("Meta не вернула ID сообщения или адресата.", unknown=True)
        return recipient_id

    async def follows_account(self, recipient_id: str) -> bool:
        profile = await self.request(
            "GET", quote(recipient_id, safe=""), params={"fields": "is_user_follow_business"}
        )
        following = profile.get("is_user_follow_business")
        if type(following) is not bool:
            raise DeliveryError("Meta не разрешила подтвердить подписку.")
        return following
