import hmac
import logging
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import PlainTextResponse
from kombu.exceptions import OperationalError
from pydantic import ValidationError
from starlette.concurrency import run_in_threadpool

from app.api.automation import Database
from app.core.settings import Settings, get_settings
from app.integrations.instagram_webhook import Webhook, comments_from_webhook, follow_messages, valid_signature
from app.services.automation import simulate
from app.worker import process_comment_replies, process_follow_reply


router = APIRouter(prefix="/webhooks/instagram", tags=["instagram"])
Config = Annotated[Settings, Depends(get_settings)]
MAX_BODY_BYTES = 1024 * 1024
logger = logging.getLogger("uvicorn.error.instagram_webhook")


async def enqueue_delivery(task, *args) -> None:
    try:
        await run_in_threadpool(task.apply_async, args=args, retry=False)
    except OperationalError:
        logger.warning("Instagram webhook: queue unavailable, delivery not acknowledged")
        raise HTTPException(503, "Delivery queue unavailable.") from None


@router.get("", response_class=PlainTextResponse)
async def verify_webhook(
    settings: Config,
    mode: Annotated[str, Query(alias="hub.mode")],
    token: Annotated[str, Query(alias="hub.verify_token")],
    challenge: Annotated[str, Query(alias="hub.challenge", min_length=1, max_length=256)],
):
    expected = settings.instagram_webhook_verify_token.get_secret_value()
    if not expected or not settings.instagram_app_secret.get_secret_value() or not settings.instagram_account_id:
        logger.warning("Instagram webhook verification unavailable: configuration incomplete")
        raise HTTPException(404)
    verified = mode == "subscribe" and hmac.compare_digest(token.encode(), expected.encode())
    logger.info("Instagram webhook verification request: accepted=%s", verified)
    if not verified:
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
    follow_events = list(follow_messages(payload, settings.instagram_account_id))
    logger.info(
        "Instagram webhook: delivery accepted (entries=%d, account_entries=%d, eligible_comments=%d, direct_events=%d, follow_events=%d)",
        len(payload.entry),
        sum(entry.id == settings.instagram_account_id for entry in payload.entry),
        len(comments),
        sum(len(entry.messaging) for entry in payload.entry),
        len(follow_events),
    )
    for comment in comments:
        if settings.instagram_live_send:
            run = await simulate(session, comment, source="instagram_webhook", live_send=True)
            if any(action.status == "queued" for action in run.actions):
                await enqueue_delivery(process_comment_replies, run.id)
        else:
            await simulate(session, comment, source="instagram_webhook")
    if settings.instagram_live_send:
        for delivery in follow_events:
            await enqueue_delivery(process_follow_reply, *delivery)
    return {"status": "ok"}
