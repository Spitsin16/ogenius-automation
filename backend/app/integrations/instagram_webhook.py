import hashlib
import hmac
import re
from collections.abc import Iterator
from typing import Annotated, Literal

from pydantic import BaseModel, Field, ValidationError

from app.schemas.automation import SimulationInput


class Change(BaseModel):
    field: str
    value: dict


class Entry(BaseModel):
    id: str
    changes: list[Change] = Field(default_factory=list)
    messaging: list[dict] = Field(default_factory=list)


class Webhook(BaseModel):
    object: str
    entry: list[Entry] = Field(default_factory=list)


class CommentMedia(BaseModel):
    id: str
    media_product_type: Literal["FEED", "REELS"]


class CommentAuthor(BaseModel):
    id: str
    self_ig_scoped_id: str | None = None


class InstagramComment(BaseModel):
    id: str
    text: str
    parent_id: str | None = None
    media: CommentMedia
    author: Annotated[CommentAuthor, Field(alias="from")]


def valid_signature(body: bytes, received: str, app_secret: str) -> bool:
    expected = b"sha256=" + hmac.digest(app_secret.encode(), body, "sha256").hex().encode()
    return hmac.compare_digest(expected, received.encode())


def comments_from_webhook(payload: Webhook, account_id: str) -> Iterator[SimulationInput]:
    if payload.object != "instagram":
        return

    for entry in payload.entry:
        if entry.id != account_id:
            continue
        for change in entry.changes:
            if change.field != "comments":
                continue
            try:
                comment = InstagramComment.model_validate(change.value)
                own_author_ids = {account_id, comment.author.self_ig_scoped_id}
                if comment.parent_id or comment.author.id in own_author_ids:
                    continue
                yield SimulationInput(
                    event_key=comment.id,
                    comment=comment.text,
                    media_type="reel" if comment.media.media_product_type == "REELS" else "post",
                    media_id=comment.media.id,
                )
            except ValidationError:
                continue


class MessagingParty(BaseModel):
    id: str


class ButtonPayload(BaseModel):
    payload: str


class DirectMessage(BaseModel):
    mid: str
    text: str = ""
    is_echo: bool = False
    is_self: bool = False
    quick_reply: ButtonPayload | None = None


class Postback(ButtonPayload):
    mid: str = ""


class MessagingEvent(BaseModel):
    sender: MessagingParty
    recipient: MessagingParty
    timestamp: int
    message: DirectMessage | None = None
    postback: Postback | None = None


def follow_press(event: MessagingEvent) -> tuple[str, str, str] | None:
    if event.postback:
        payload = event.postback.payload
        match = re.fullmatch(r"ogenius:follow:(start|check):([0-9A-F]{16})", payload)
        if match:
            # Meta may reuse the original message ID for several clicks.
            fingerprint = f"{event.sender.id}:{event.timestamp}:{event.postback.mid}:{payload}"
            return hashlib.sha256(fingerprint.encode()).hexdigest(), match[2], match[1]
        return None

    message = event.message
    if not message or message.is_echo or message.is_self or not 0 < len(message.mid) <= 255:
        return None
    if message.quick_reply:
        match = re.fullmatch(r"ogenius:follow:(start|check):([0-9A-F]{16})", message.quick_reply.payload)
        return (message.mid, match[2], match[1]) if match else None

    code = message.text.strip().upper()
    if re.fullmatch(r"[0-9A-F]{16}", code):
        return message.mid, code, "check"
    if code == "ДА":
        return message.mid, "", "start"
    if code in {"ГОТОВО", "ГОТОВО ✅", "ГОТОВО✅"}:
        return message.mid, "", "check"
    return None


def follow_messages(payload: Webhook, account_id: str) -> Iterator[tuple[str, str, str, int, str]]:
    if payload.object != "instagram":
        return
    for entry in payload.entry:
        if entry.id != account_id:
            continue
        for item in entry.messaging:
            try:
                event = MessagingEvent.model_validate(item)
            except ValidationError:
                continue
            if (event.recipient.id != account_id or event.sender.id == account_id
                or not re.fullmatch(r"[0-9]{1,32}", event.sender.id)):
                continue
            press = follow_press(event)
            if press:
                message_id, code, step = press
                yield message_id, event.sender.id, code, event.timestamp, step
