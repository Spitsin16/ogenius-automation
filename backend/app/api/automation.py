from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import Session
from app.models.automation import Scenario
from app.repositories.automation import list_runs, list_scenarios
from app.schemas.automation import ScenarioInput, ScenarioOutput, SimulationInput, SimulationOutput
from app.services.automation import simulate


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
