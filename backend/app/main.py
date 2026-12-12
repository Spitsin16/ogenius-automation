from contextlib import asynccontextmanager

from fastapi import FastAPI
from redis.asyncio import Redis

from app.api.automation import router as automation_router
from app.api.assets import router as assets_router
from app.api.health import router
from app.api.instagram_webhook import router as instagram_webhook_router
from app.core.settings import get_settings
from app.db.session import engine


@asynccontextmanager
async def lifespan(app: FastAPI):
    async with Redis.from_url(get_settings().redis_url.get_secret_value()) as redis:
        app.state.redis = redis
        try:
            yield
        finally:
            await engine.dispose()


app = FastAPI(title="OGEnius Automation", lifespan=lifespan)
app.include_router(router)
app.include_router(automation_router)
app.include_router(assets_router)
app.include_router(instagram_webhook_router)
