from datetime import datetime, timedelta, timezone
from secrets import token_hex

from sqlalchemy import or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import Session
from app.integrations.instagram_delivery import DeliveryError, InstagramDelivery
from app.models.automation import FollowRequest, Scenario, SimulationRun
from app.repositories.events import register_event


DEFAULT_TITLE = "Хочешь получить материал от OGEnius?"
DEFAULT_PROMPT = "Подпишись на наш профиль и нажми «Готово», чтобы забрать материал."
FOLLOW_RETRY = "Пока не вижу подписку. Подпишись и нажми «Готово» ещё раз."
START_TITLE = "Да"
CHECK_TITLE = "Готово ✅"
MATERIAL_TITLE = "Открыть материал"


class FollowRecipientPending(Exception):
    pass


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

    if live:
        session.add(FollowRequest(code=token_hex(8).upper(), run_id=run.id))
    button_style = "card" if scenario.direct_card_buttons else "quick"
    run.actions.extend([
        {
            "type": "private_reply", "message": scenario.opening_title or DEFAULT_TITLE, "status": status,
            "subtitle": scenario.opening_subtitle or "", "image_url": scenario.opening_image_url or "",
            "button_title": START_TITLE, "button_style": button_style,
        },
        {
            "type": "follow_prompt", "message": scenario.follow_prompt or DEFAULT_PROMPT,
            "status": "waiting" if live else "preview", "button_title": CHECK_TITLE,
            "button_style": button_style,
        },
        {
            "type": "follow_material", "message": material, "status": "waiting" if live else "preview",
            "retry_message": scenario.follow_retry or FOLLOW_RETRY, "button_style": button_style,
            "material_text": scenario.direct_reply, "material_url": scenario.direct_url or "",
            **({"button_title": MATERIAL_TITLE} if scenario.direct_url and len(scenario.direct_reply) <= 640 else {}),
        },
    ])


def follow_payload(step: str, code: str) -> str:
    return f"ogenius:follow:{step}:{code}"


def follow_button(title: str, step: str, code: str) -> dict[str, str]:
    return {"type": "postback", "title": title, "payload": follow_payload(step, code)}


async def send_follow_prompt(
    graph: InstagramDelivery, recipient: dict[str, str], message: str, code: str, *, embedded: bool,
) -> None:
    if embedded:
        await graph.send_button(recipient, message, follow_button(CHECK_TITLE, "check", code))
    else:
        await graph.send_quick_reply(recipient, message, CHECK_TITLE, follow_payload("check", code))


async def follow_request(session: AsyncSession, run_id: int) -> FollowRequest | None:
    return await session.scalar(select(FollowRequest).where(FollowRequest.run_id == run_id))


def skip_follow_actions(run: SimulationRun) -> None:
    for kind in ("follow_prompt", "follow_material"):
        if action_of(run, kind):
            replace_status(run, kind, "skipped")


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
                if kind == "private_reply":
                    skip_follow_actions(run)
                continue
            replace_status(run, kind, "sending")
            comment_id, message = run.event_key, action["message"]
            request = await follow_request(session, run_id) if kind == "private_reply" and action.get("button_title") else None
            code = request.code if request else None

        status, error, recipient_id = "sent", None, None
        try:
            if kind == "public_reply":
                await graph.reply_to_comment(comment_id, message)
            elif action.get("button_title"):
                if not code:
                    raise DeliveryError("Не найден запрос на проверку подписки.")
                recipient = {"comment_id": comment_id}
                if action.get("button_style") == "card":
                    recipient_id = await graph.send_card(
                        recipient, message, action["subtitle"], action["image_url"],
                        follow_button(START_TITLE, "start", code),
                    )
                else:
                    opening = "\n\n".join(filter(None, (message, action.get("subtitle"))))
                    recipient_id = await graph.send_quick_reply(
                        recipient, opening, START_TITLE, follow_payload("start", code),
                    )
            else:
                recipient_id = await graph.send_message({"comment_id": comment_id}, message)
        except DeliveryError as exc:
            status = "unknown" if exc.unknown else "failed"
            error = str(exc)

        async with Session.begin() as session:
            run = await session.get(SimulationRun, run_id, with_for_update=True)
            replace_status(run, kind, status, error)
            if kind == "private_reply" and action_of(run, "follow_material"):
                request = await follow_request(session, run_id)
                if status == "sent":
                    request.recipient_id = recipient_id
                else:
                    skip_follow_actions(run)


async def find_open_request(session: AsyncSession, sender_id: str, step: str) -> FollowRequest | None:
    waiting_material = SimulationRun.actions.contains([{"type": "follow_material", "status": "waiting"}])
    if step == "start":
        eligible_prompt = or_(*[
            SimulationRun.actions.contains([{"type": "follow_prompt", "status": status}])
            for status in ("waiting", "failed")
        ])
    else:
        eligible_prompt = SimulationRun.actions.contains([{"type": "follow_prompt", "status": "sent"}])
    query = (
        select(FollowRequest)
        .join(SimulationRun, SimulationRun.id == FollowRequest.run_id)
        .join(Scenario, Scenario.id == SimulationRun.scenario_id)
        .where(
            FollowRequest.recipient_id == sender_id, waiting_material, eligible_prompt,
            Scenario.enabled.is_(True), Scenario.live_enabled.is_(True),
            SimulationRun.created_at >= datetime.now(timezone.utc) - timedelta(days=7),
        )
        .limit(2)
    )
    candidates = list(await session.scalars(query))
    return candidates[0] if len(candidates) == 1 else None


async def verify_follow(
    message_id: str, sender_id: str, code: str, received_at_ms: int, graph: InstagramDelivery,
    step: str = "check",
) -> None:
    now_ms = int(datetime.now(timezone.utc).timestamp() * 1000)
    if not 0 <= now_ms - received_at_ms < 24 * 60 * 60 * 1000:
        return

    async with Session.begin() as session:
        gate = await session.get(FollowRequest, code) if code else await find_open_request(session, sender_id, step)
        if gate is None:
            return
        run = await session.get(SimulationRun, gate.run_id, with_for_update=True)
        await session.refresh(gate)
        if gate.recipient_id is None:
            initial = action_of(run, "private_reply")
            if initial and initial.get("status") == "sending":
                raise FollowRecipientPending
            return
        if gate.recipient_id != sender_id:
            return
        code = gate.code
        prompt = action_of(run, "follow_prompt")
        action = action_of(run, "follow_material")
        if not action or action.get("status") != "waiting":
            return
        if step == "start" and (not prompt or prompt.get("status") not in {"waiting", "failed"}):
            return
        if step == "check" and prompt and prompt.get("status") != "sent":
            return
        if run.created_at < datetime.now(timezone.utc) - timedelta(days=7):
            skip_follow_actions(run)
            return
        if not await active_for_delivery(session, run):
            skip_follow_actions(run)
            return
        if not await register_event(session, "instagram_message", message_id):
            return
        run_id = run.id
        if step == "start":
            replace_status(run, "follow_prompt", "sending")
            prompt_text = prompt["message"]
            embedded = prompt.get("button_style") == "card"
            cover_url = None if embedded else (action_of(run, "private_reply") or {}).get("image_url")

    if step == "start":
        recipient = {"id": sender_id}
        image_error = None
        if cover_url:
            try:
                await graph.send_image(recipient, cover_url)
            except DeliveryError as exc:
                image_error = f"Обложка: {exc}"
        try:
            await send_follow_prompt(graph, recipient, prompt_text, code, embedded=embedded)
        except DeliveryError as exc:
            status, error = ("unknown" if exc.unknown else "failed"), str(exc)
        else:
            status, error = "sent", None
        async with Session.begin() as session:
            run = await session.get(SimulationRun, run_id, with_for_update=True)
            replace_status(run, "follow_prompt", status, " · ".join(filter(None, (error, image_error))) or None)
        return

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
        embedded = action.get("button_style") == "card"
        if follows and action.get("button_title") and action.get("material_url"):
            button = {"type": "web_url", "title": MATERIAL_TITLE, "url": action["material_url"]}
            message = action["material_text"]
        else:
            button = None
        replace_status(run, "follow_material", "sending" if follows else "waiting")

    try:
        if button:
            await graph.send_button({"id": sender_id}, message, button)
        elif not follows:
            await send_follow_prompt(graph, {"id": sender_id}, message, code, embedded=embedded)
        else:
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
