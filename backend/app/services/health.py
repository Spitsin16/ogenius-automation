import asyncio
import logging
from collections.abc import Awaitable, Callable

from redis.asyncio import Redis
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine


logger = logging.getLogger(__name__)


async def dependency_status(engine: AsyncEngine, redis: Redis) -> dict[str, str]:
    async def check_database() -> None:
        async with engine.connect() as connection:
            await connection.execute(text("SELECT 1"))

    async def check(name: str, probe: Callable[[], Awaitable[object]]) -> str:
        try:
            await asyncio.wait_for(probe(), timeout=2)
        except Exception as error:
            logger.warning("Readiness failed dependency=%s error=%s", name, type(error).__name__)
            return "unavailable"
        return "ok"

    postgres, cache = await asyncio.gather(
        check("postgres", check_database),
        check("redis", redis.ping),
    )
    return {"postgres": postgres, "redis": cache}
