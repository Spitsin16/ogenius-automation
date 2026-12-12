import asyncio

import httpx
from celery import Celery
from celery.signals import worker_process_shutdown
from sqlalchemy.exc import OperationalError as DatabaseUnavailable

from app.core.settings import get_settings
from app.services.instagram_delivery import FollowRecipientPending


celery = Celery("ogenius_automation", broker=get_settings().redis_url.get_secret_value())
celery.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"socket_connect_timeout": 2, "socket_timeout": 3},
    worker_prefetch_multiplier=1,
)


_runner: asyncio.Runner | None = None
_http: httpx.AsyncClient | None = None


@worker_process_shutdown.connect
def close_delivery_resources(**kwargs):
    global _runner, _http
    if _runner is None:
        return
    from app.db.session import engine

    async def close():
        if _http is not None:
            await _http.aclose()
        await engine.dispose()

    _runner.run(close())
    _runner.close()
    _runner = None
    _http = None


@celery.task(
    acks_late=True, reject_on_worker_lost=True, autoretry_for=(DatabaseUnavailable,),
    retry_backoff=True, retry_kwargs={"max_retries": 4},
)
def process_comment_replies(run_id: int):
    run_delivery("comment", run_id)


@celery.task(
    acks_late=True, reject_on_worker_lost=True,
    autoretry_for=(FollowRecipientPending, DatabaseUnavailable),
    retry_backoff=True, retry_kwargs={"max_retries": 4},
)
def process_follow_reply(
    message_id: str, sender_id: str, code: str, received_at_ms: int, step: str = "check"
):
    run_delivery("follow", message_id, sender_id, code, received_at_ms, step)


def run_delivery(kind: str, *args):
    global _runner, _http
    from app.integrations.instagram_delivery import DeliveryError, InstagramDelivery
    from app.services.instagram_delivery import send_comment_replies, verify_follow

    settings = get_settings()
    if not settings.instagram_live_send:
        return

    async def execute():
        global _http
        if _http is None:
            _http = httpx.AsyncClient(timeout=8, trust_env=False)
        graph = InstagramDelivery(_http, settings)
        if kind == "comment":
            await send_comment_replies(args[0], graph)
        else:
            await verify_follow(*args[:4], graph, step=args[4])

    if _runner is None:
        _runner = asyncio.Runner()
    try:
        _runner.run(execute())
    except DeliveryError as exc:
        raise RuntimeError(str(exc)) from None
