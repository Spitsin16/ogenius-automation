import hmac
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
