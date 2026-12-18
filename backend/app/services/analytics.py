from datetime import datetime, timedelta, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.automation import SimulationRun


REEL_METRICS = (
    "views", "reach", "likes", "comments", "saved", "shares", "ig_reels_avg_watch_time",
)


def action(kind: str, **fields: str):
    return SimulationRun.actions.contains([{"type": kind, **fields}])


def failed_delivery():
    return or_(*(
        action(kind, status=status)
        for kind in ("private_reply", "public_reply", "follow_prompt", "follow_material")
        for status in ("failed", "unknown")
    ))


async def reel_activity(session: AsyncSession, media_id: str, days: int) -> dict:
    run = SimulationRun
    first_sent = action("private_reply", status="sent")
    has_gate = action("follow_material")
    started_gate = or_(*(
        action("follow_prompt", status=status)
        for status in ("sending", "sent", "failed", "unknown")
    ))
    statement = select(
        func.count().filter(run.scenario_id.is_not(None)).label("matched"),
        func.count().filter(first_sent).label("direct_accepted"),
        func.count().filter(started_gate).label("follow_started"),
        func.count().filter(
            or_(action("follow_material", status="sent"), first_sent & ~has_gate)
        ).label("material_accepted"),
        func.count().filter(failed_delivery()).label("delivery_issues"),
    ).where(
        run.source == "instagram_webhook",
        run.media_id == media_id,
        run.created_at >= datetime.now(timezone.utc) - timedelta(days=days),
    )
    return dict((await session.execute(statement)).mappings().one())


async def delivery_status(session: AsyncSession) -> dict:
    run = SimulationRun
    last_comment = await session.scalar(
        select(func.max(run.created_at)).where(run.source == "instagram_webhook")
    )
    now = datetime.now(timezone.utc)
    statement = select(
        func.count().filter(failed_delivery()).label("runs_with_delivery_issues"),
        func.count().filter(
            run.created_at < now - timedelta(minutes=5),
            or_(*(action(kind, status=status)
                  for kind in ("private_reply", "public_reply")
                  for status in ("queued", "sending"))),
        ).label("runs_pending_over_five_minutes"),
    ).where(
        run.source == "instagram_webhook",
        run.created_at >= now - timedelta(hours=1),
    )
    stats = dict((await session.execute(statement)).mappings().one())
    return {"last_comment_at": last_comment, "observed_at": now, **stats}


def insight_values(payload: dict) -> dict[str, int | float]:
    metrics = {}
    for entry in payload.get("data") or []:
        if not isinstance(entry, dict) or entry.get("name") not in REEL_METRICS:
            continue
        values = entry.get("values")
        value = values[-1].get("value") if values and isinstance(values[-1], dict) else None
        if type(value) in (int, float):
            metrics[entry["name"]] = value
    return metrics
