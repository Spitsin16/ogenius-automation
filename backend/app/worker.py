from celery import Celery

from app.core.settings import get_settings


celery = Celery("ogenius_automation", broker=get_settings().redis_url.get_secret_value())
celery.conf.update(
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    broker_connection_retry_on_startup=True,
)


@celery.task(acks_late=True, reject_on_worker_lost=True)
def process_comment_replies(run_id: int):
    run_delivery("comment", run_id)


@celery.task(acks_late=True, reject_on_worker_lost=True)
def process_follow_reply(message_id: str, sender_id: str, code: str, received_at_ms: int):
    run_delivery("follow", message_id, sender_id, code, received_at_ms)


def run_delivery(kind: str, *args):
    import asyncio

    import httpx

    from app.db.session import engine
    from app.integrations.instagram_delivery import DeliveryError, InstagramDelivery
    from app.services.instagram_delivery import send_comment_replies, verify_follow

    settings = get_settings()
    if not settings.instagram_live_send:
        return

    async def execute():
        try:
            async with httpx.AsyncClient(timeout=8, trust_env=False) as client:
                graph = InstagramDelivery(client, settings)
                if kind == "comment":
                    await send_comment_replies(args[0], graph)
                else:
                    await verify_follow(*args, graph)
        except DeliveryError as exc:
            raise RuntimeError(str(exc)) from None
        finally:
            await engine.dispose()

    asyncio.run(execute())
