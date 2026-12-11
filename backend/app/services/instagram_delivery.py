from datetime import datetime, timedelta, timezone
from secrets import token_hex

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import Session
from app.integrations.instagram_delivery import DeliveryError, InstagramDelivery
from app.models.automation import FollowRequest, Scenario, SimulationRun
from app.repositories.events import register_event


DEFAULT_PROMPT = "Подпишись на наш профиль и отправь код ответным сообщением, чтобы получить материал."
FOLLOW_RETRY = "Пока не вижу подписку. Подпишись и отправь этот же код ещё раз."


def plan_actions(session: AsyncSession, run: SimulationRun, scenario: Scenario, live: bool) -> None:
    live = live and scenario.live_enabled
    status = "queued" if live else "preview"
    if scenario.public_reply:
        run.actions.append({"type": "public_reply", "message": scenario.public_reply, "status": status})
    if not scenario.direct_reply:
        return

    material = scenario.direct_reply
    if scenario.direct_url:
        material = f"{material}\n\n{scenario.direct_url}"
    if not scenario.require_follow:
        run.actions.append({"type": "private_reply", "message": material, "status": status})
        return

    code = token_hex(8).upper() if live else "ТЕСТОВЫЙ-КОД"
    if live:
        session.add(FollowRequest(code=code, run_id=run.id))
    prompt = scenario.follow_prompt or DEFAULT_PROMPT
    run.actions.extend([
        {"type": "private_reply", "message": f"{prompt}\n\nКод: {code}", "status": status},
        {
            "type": "follow_material", "message": material, "status": "waiting" if live else "preview",
            "retry_message": scenario.follow_retry or FOLLOW_RETRY,
        },
    ])


def replace_status(run: SimulationRun, kind: str, status: str, error: str | None = None) -> None:
    details = {"status": status}
    if error:
        details["error"] = error
    run.actions = [
        {key: value for key, value in action.items() if key != "error"} | details
        if action["type"] == kind else action
        for action in run.actions
    ]


def action_of(run: SimulationRun, kind: str) -> dict[str, str] | None:
    return next((action for action in run.actions if action["type"] == kind), None)


async def active_for_delivery(session: AsyncSession, run: SimulationRun) -> bool:
    scenario = await session.get(Scenario, run.scenario_id) if run.scenario_id else None
    return bool(scenario and scenario.enabled and scenario.live_enabled and run.media_id in scenario.media_ids)


async def send_comment_replies(run_id: int, graph: InstagramDelivery) -> None:
    for kind in ("public_reply", "private_reply"):
        async with Session.begin() as session:
            run = await session.get(SimulationRun, run_id, with_for_update=True)
            if run is None or run.source != "instagram_webhook":
                return
            action = action_of(run, kind)
            if not action or action.get("status") != "queued":
                continue
            if not await active_for_delivery(session, run):
                replace_status(run, kind, "skipped")
                if kind == "private_reply" and action_of(run, "follow_material"):
                    replace_status(run, "follow_material", "skipped")
                continue
            replace_status(run, kind, "sending")
            comment_id, message = run.event_key, action["message"]

        status, error, recipient_id = "sent", None, None
        try:
            if kind == "public_reply":
                await graph.reply_to_comment(comment_id, message)
            else:
                recipient_id = await graph.send_message({"comment_id": comment_id}, message)
        except DeliveryError as exc:
            status = "unknown" if exc.unknown else "failed"
            error = str(exc)

        async with Session.begin() as session:
            run = await session.get(SimulationRun, run_id, with_for_update=True)
            replace_status(run, kind, status, error)
            if kind == "private_reply" and action_of(run, "follow_material"):
                request = await session.scalar(select(FollowRequest).where(FollowRequest.run_id == run_id))
                if status == "sent":
                    request.recipient_id = recipient_id
                else:
                    replace_status(run, "follow_material", "skipped")


async def verify_follow(
    message_id: str, sender_id: str, code: str, received_at_ms: int, graph: InstagramDelivery
) -> None:
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if not 0 <= now_ms - received_at_ms < 24 * 60 * 60 * 1000:
        return

    async with Session.begin() as session:
        gate = await session.get(FollowRequest, code)
        if gate is None or gate.recipient_id != sender_id:
            return
        run = await session.get(SimulationRun, gate.run_id, with_for_update=True)
        action = action_of(run, "follow_material")
        if not action or action.get("status") != "waiting":
            return
        if run.created_at < datetime.now(timezone.utc) - timedelta(days=7):
            replace_status(run, "follow_material", "skipped", "Срок действия кода истёк.")
            return
        if not await active_for_delivery(session, run):
            replace_status(run, "follow_material", "skipped")
            return
        if not await register_event(session, "instagram_message", message_id):
            return
        run_id = run.id

    try:
        follows = await graph.follows_account(sender_id)
    except DeliveryError as exc:
        async with Session.begin() as session:
            run = await session.get(SimulationRun, run_id, with_for_update=True)
            if action_of(run, "follow_material").get("status") == "waiting":
                replace_status(run, "follow_material", "waiting", str(exc))
        return

    async with Session.begin() as session:
        run = await session.get(SimulationRun, run_id, with_for_update=True)
        action = action_of(run, "follow_material")
        if action.get("status") != "waiting" or not await active_for_delivery(session, run):
            return
        message = action["message"] if follows else action.get("retry_message", FOLLOW_RETRY)
        replace_status(run, "follow_material", "sending" if follows else "waiting")

    try:
        await graph.send_message({"id": sender_id}, message)
    except DeliveryError as exc:
        status = "unknown" if exc.unknown else "failed"
        error = str(exc)
    else:
        status, error = "sent", None

    async with Session.begin() as session:
        run = await session.get(SimulationRun, run_id, with_for_update=True)
        if follows:
            replace_status(run, "follow_material", status, error)
        elif error and action_of(run, "follow_material").get("status") == "waiting":
            replace_status(run, "follow_material", "waiting", error)
