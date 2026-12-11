import logging
import re
import unicodedata

from sqlalchemy.ext.asyncio import AsyncSession

from app.integrations.instagram import get_instagram_client
from app.models.automation import Scenario, SimulationRun
from app.repositories.automation import find_run, list_scenarios
from app.repositories.events import register_event
from app.schemas.automation import SimulationInput, SimulationOutput, SimulationSource


logger = logging.getLogger(__name__)


def normalize(text: str) -> str:
    return " ".join(unicodedata.normalize("NFKC", text).casefold().split())


def keyword_matches(comment: str, keyword: str, mode: str) -> bool:
    if mode == "exact":
        return comment == keyword
    if mode == "contains":
        return keyword in comment
    return re.search(rf"(?<!\w){re.escape(keyword)}(?!\w)", comment) is not None


def matched_keyword(event: SimulationInput, scenario: Scenario) -> str | None:
    if scenario.media_type not in ("any", event.media_type):
        return None
    if scenario.media_ids and event.media_id not in scenario.media_ids:
        return None
    comment = normalize(event.comment)
    return next(
        (keyword for keyword in scenario.keywords
         if keyword_matches(comment, normalize(keyword), scenario.match_mode)),
        None,
    )


async def simulate(
    session: AsyncSession,
    event: SimulationInput,
    *,
    source: SimulationSource = "instagram_mock",
) -> SimulationOutput:
    async with session.begin():
        if not await register_event(session, source, event.event_key):
            existing = await find_run(session, source, event.event_key)
            return SimulationOutput.model_validate(existing).model_copy(update={"duplicate": True})

        run = SimulationRun(**event.model_dump(), source=source, actions=[])
        for scenario in await list_scenarios(session, enabled_only=True):
            keyword = matched_keyword(event, scenario)
            if keyword is not None:
                run.scenario_id = scenario.id
                run.scenario_name = scenario.name
                run.keyword = keyword
                run.actions = await mock_actions(scenario, event.event_key)
                break

        session.add(run)
        await session.flush()
        result = SimulationOutput.model_validate(run)

    logger.info("Simulation recorded run_id=%s actions=%s", result.id, len(result.actions))
    return result


async def mock_actions(scenario: Scenario, event_key: str) -> list[dict[str, str]]:
    client = get_instagram_client()
    actions = []
    if scenario.public_reply:
        await client.reply_to_comment(event_key, scenario.public_reply)
        actions.append({"type": "public_reply", "message": scenario.public_reply})
    if scenario.direct_reply:
        message = scenario.direct_reply
        if scenario.direct_url:
            message = f"{message}\n\n{scenario.direct_url}"
        await client.send_private_reply(event_key, message)
        actions.append({"type": "private_reply", "message": message})
    return actions
