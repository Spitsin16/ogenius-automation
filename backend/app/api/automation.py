import asyncio
import hmac
import json
from collections.abc import AsyncIterator
from datetime import datetime, timezone
from typing import Annotated

import httpx

from fastapi import APIRouter, Depends, Header, HTTPException, Path as PathParam, Query, Request
from redis.asyncio import Redis
from redis.exceptions import RedisError
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.settings import Settings, get_settings
from app.db.session import Session, engine
from app.integrations.instagram_delivery import DeliveryError, InstagramDelivery
from app.models.automation import Scenario
from app.repositories.automation import list_runs, list_scenarios
from app.schemas.automation import ScenarioInput, ScenarioOutput, SimulationInput, SimulationOutput
from app.services.analytics import REEL_METRICS, delivery_status, insight_values, reel_activity
from app.services.automation import simulate
from app.services.health import dependency_status


router = APIRouter(prefix="/api/automation", tags=["automation"])


async def open_session() -> AsyncIterator[AsyncSession]:
    async with Session() as session:
        yield session


Database = Annotated[AsyncSession, Depends(open_session)]


async def get_scenario(session: AsyncSession, scenario_id: int) -> Scenario:
    scenario = await session.get(Scenario, scenario_id)
    if scenario is None:
        raise HTTPException(404, "Сценарий не найден.")
    return scenario


@router.get("/scenarios", response_model=list[ScenarioOutput])
async def scenarios(session: Database):
    return await list_scenarios(session)


@router.post("/scenarios", response_model=ScenarioOutput, status_code=201)
async def create_scenario(payload: ScenarioInput, session: Database):
    scenario = Scenario(**payload.model_dump(mode="json"))
    session.add(scenario)
    await session.commit()
    return scenario


@router.put("/scenarios/{scenario_id}", response_model=ScenarioOutput)
async def update_scenario(scenario_id: int, payload: ScenarioInput, session: Database):
    scenario = await get_scenario(session, scenario_id)
    for field, value in payload.model_dump(mode="json").items():
        setattr(scenario, field, value)
    await session.commit()
    return scenario


@router.delete("/scenarios/{scenario_id}", status_code=204)
async def delete_scenario(scenario_id: int, session: Database):
    await session.delete(await get_scenario(session, scenario_id))
    await session.commit()


@router.get("/runs", response_model=list[SimulationOutput])
async def runs(session: Database, limit: Annotated[int, Query(ge=1, le=100)] = 50):
    return await list_runs(session, limit)


@router.post("/simulate", response_model=SimulationOutput)
async def simulate_event(payload: SimulationInput, session: Database):
    return await simulate(session, payload)


@router.get("/publications")
async def publications(after: Annotated[str | None, Query(max_length=1500)] = None):
    try:
        async with httpx.AsyncClient(timeout=6, trust_env=False) as client:
            response = await InstagramDelivery(client, get_settings()).publications(after)
    except DeliveryError as exc:
        raise HTTPException(502, str(exc)) from None
    paging = response.get("paging") or {}
    return {
        "items": [
            {
                "id": item["id"],
                "caption": item.get("caption", ""),
                "permalink": item.get("permalink", ""),
                "type": "reel" if item["media_product_type"] == "REELS" else "post",
                "timestamp": item.get("timestamp", ""),
            }
            for item in response.get("data", [])
            if item.get("id") and item.get("media_product_type") in {"FEED", "REELS"}
        ],
        "after": (paging.get("cursors") or {}).get("after") if paging.get("next") else None,
    }


@router.get("/delivery-mode")
async def delivery_mode():
    return {"enabled": get_settings().instagram_live_send}


MediaID = Annotated[str, PathParam(pattern=r"^[0-9]{1,32}$")]


@router.get("/analytics/{media_id}/activity")
async def analytics_activity(
    media_id: MediaID, session: Database, days: Annotated[int, Query(ge=1, le=90)] = 7,
):
    return await reel_activity(session, media_id, days)


@router.get("/analytics/{media_id}/insights")
async def analytics_insights(media_id: MediaID, request: Request):
    settings = get_settings()
    if settings.instagram_insights_access_token.get_secret_value():
        settings = settings.model_copy(update={"instagram_access_token": settings.instagram_insights_access_token})
    redis = request.app.state.redis
    cache_key = f"analytics:reel:v2:{settings.instagram_account_id}:{media_id}"
    try:
        cached = await asyncio.wait_for(redis.get(cache_key), timeout=0.5)
        if cached:
            return json.loads(cached)
    except (RedisError, TimeoutError):
        pass

    try:
        async with httpx.AsyncClient(timeout=5, trust_env=False) as client:
            response = await InstagramDelivery(client, settings).request(
                "GET", f"{media_id}/insights", params={"metric": ",".join(REEL_METRICS)},
            )
    except DeliveryError as exc:
        # Also pause polling briefly when Meta rejects a request.
        result = {"observed_at": None, "metrics": {}, "detail": str(exc)}
    else:
        result = {
            "observed_at": datetime.now(timezone.utc).isoformat(),
            "metrics": insight_values(response),
            "detail": None,
        }
    try:
        await asyncio.wait_for(redis.set(cache_key, json.dumps(result), ex=60), timeout=0.5)
    except (RedisError, TimeoutError):
        pass
    return result


@router.get("/system-status")
async def system_status(session: Database):
    return await delivery_status(session)


@router.get("/monitor-status")
async def monitor_status(request: Request, authorization: Annotated[str, Header()] = ""):
    settings = get_settings()
    secret = settings.monitoring_token.get_secret_value()
    if not secret:
        raise HTTPException(404)
    if not hmac.compare_digest(authorization.encode(), f"Bearer {secret}".encode()):
        raise HTTPException(401)

    return await check_system(request.app.state.redis, settings)


@router.get("/check-status")
async def check_status(request: Request):
    return await check_system(request.app.state.redis, get_settings())


@router.get("/last-automatic-check")
async def last_automatic_check(request: Request):
    return {"check": request.app.state.last_automatic_check}


async def check_system(redis: Redis, settings: Settings):
    dependencies = await dependency_status(engine, redis)
    result = {
        "checked_at": datetime.now(timezone.utc).isoformat(),
        "dependencies": dependencies,
        "meta_account_read": "ok",
        "delivery": None,
    }
    try:
        async with httpx.AsyncClient(timeout=3, trust_env=False) as client:
            graph = InstagramDelivery(client, settings)
            await asyncio.wait_for(graph.request("GET", graph.account_id, params={"fields": "id"}), 3)
    except (DeliveryError, TimeoutError):
        result["meta_account_read"] = "unavailable"
    if dependencies["postgres"] == "ok":
        try:
            async with Session() as session:
                result["delivery"] = await asyncio.wait_for(delivery_status(session), 1.5)
        except (SQLAlchemyError, TimeoutError):
            pass
    return result
