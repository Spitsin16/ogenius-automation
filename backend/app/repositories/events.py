from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.event import ReceivedEvent


async def register_event(session: AsyncSession, source: str, event_key: str) -> bool:
    """Claim an event within the caller's transaction."""
    statement = (
        insert(ReceivedEvent)
        .values(source=source, event_key=event_key)
        .on_conflict_do_nothing(index_elements=["source", "event_key"])
        .returning(ReceivedEvent.event_key)
    )
    return (await session.scalar(statement)) is not None
