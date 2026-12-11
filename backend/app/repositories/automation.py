from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation import Scenario, SimulationRun


async def list_scenarios(session: AsyncSession, *, enabled_only: bool = False) -> list[Scenario]:
    query = select(Scenario).order_by(Scenario.priority, Scenario.id)
    if enabled_only:
        query = query.where(Scenario.enabled.is_(True))
    return list(await session.scalars(query))


async def find_run(session: AsyncSession, source: str, event_key: str) -> SimulationRun:
    query = select(SimulationRun).where(
        SimulationRun.source == source, SimulationRun.event_key == event_key
    )
    result = await session.execute(query)
    return result.scalar_one()


async def list_runs(session: AsyncSession, limit: int) -> list[SimulationRun]:
    query = select(SimulationRun).order_by(SimulationRun.id.desc()).limit(limit)
    return list(await session.scalars(query))
