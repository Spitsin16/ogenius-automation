import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from pydantic import ValidationError

from app.api.automation import Database
from app.core.settings import Settings, get_settings
from app.integrations.instagram_webhook import Webhook, comments_from_webhook, valid_signature
from app.services.automation import simulate


router = APIRouter(prefix="/webhooks/instagram", tags=["instagram"])
Config = Annotated[Settings, Depends(get_settings)]
MAX_BODY_BYTES = 1024 * 1024
logger = logging.getLogger("uvicorn.error.instagram_webhook")


@router.get("", response_class=PlainTextResponse)
async def verify_webhook(
    settings: Config,
    mode: Annotated[str, Query(alias="hub.mode")],
    token: Annotated[str, Query(alias="hub.verify_token")],
    challenge: Annotated[str, Query(alias="hub.challenge", min_length=1, max_length=256)],
):
    expected = settings.instagram_webhook_verify_token.get_secret_value()
    if not expected or not settings.instagram_app_secret.get_secret_value() or not settings.instagram_account_id:
        raise HTTPException(404)
    if mode != "subscribe" or not hmac.compare_digest(token.encode(), expected.encode()):
        raise HTTPException(403)
    return challenge


@router.post("")
async def receive_webhook(
    request: Request,
    settings: Config,
    session: Database,
    signature: Annotated[str, Header(alias="X-Hub-Signature-256")] = "",
):
    secret = settings.instagram_app_secret.get_secret_value()
    if not secret or not settings.instagram_account_id:
        raise HTTPException(404)

    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_BODY_BYTES:
            raise HTTPException(413)
        body.extend(chunk)
    data = bytes(body)
    if not valid_signature(data, signature, secret):
        logger.warning("Instagram webhook: rejected invalid delivery signature")
        raise HTTPException(403)
    try:
        payload = Webhook.model_validate_json(data)
    except ValidationError:
        logger.warning("Instagram webhook: rejected invalid delivery payload")
        raise HTTPException(400, "Invalid webhook payload.") from None

    comments = list(comments_from_webhook(payload, settings.instagram_account_id))
    logger.info(
        "Instagram webhook: delivery accepted (entries=%d, account_entries=%d, eligible_comments=%d)",
        len(payload.entry),
        sum(entry.id == settings.instagram_account_id for entry in payload.entry),
        len(comments),
    )
    for comment in comments:
        await simulate(session, comment, source="instagram_webhook")
    return {"status": "ok"}
