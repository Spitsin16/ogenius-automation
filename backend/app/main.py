import asyncio
import logging
from contextlib import asynccontextmanager, suppress

from fastapi import FastAPI
from redis.asyncio import Redis

from app.api.automation import check_system, router as automation_router
from app.api.assets import router as assets_router
from app.api.health import router
from app.api.instagram_webhook import router as instagram_webhook_router
from app.core.settings import get_settings
from app.db.session import engine


logger = logging.getLogger(__name__)
AUTOMATIC_CHECK_INTERVAL = 30 * 60


async def run_automatic_checks(app: FastAPI):
    # Let the API start serving requests before its first external probe.
    await asyncio.sleep(5)
    while True:
        try:
            app.state.last_automatic_check = await check_system(app.state.redis, get_settings())
        except Exception as exc:
            logger.warning("Automatic health check failed: %s", type(exc).__name__)
        await asyncio.sleep(AUTOMATIC_CHECK_INTERVAL)


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with Redis.from_url(get_settings().redis_url.get_secret_value()) as redis:
        app.state.redis = redis
        app.state.last_automatic_check = None
        check_task = asyncio.create_task(run_automatic_checks(app))
        try:
            yield
        finally:
            check_task.cancel()
            with suppress(asyncio.CancelledError):
                await check_task
            await engine.dispose()


app = FastAPI(title="OGEnius Automation", lifespan=lifespan)
app.include_router(router)
app.include_router(automation_router)
app.include_router(assets_router)
app.include_router(instagram_webhook_router)
