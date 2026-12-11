from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class Scenario(Base):
    __tablename__ = "scenarios"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    enabled: Mapped[bool] = mapped_column(Boolean)
    priority: Mapped[int] = mapped_column(Integer)
    media_type: Mapped[str] = mapped_column(String(8))
    media_ids: Mapped[list[str]] = mapped_column(JSONB)
    match_mode: Mapped[str] = mapped_column(String(10))
    keywords: Mapped[list[str]] = mapped_column(JSONB)
    public_reply: Mapped[str | None] = mapped_column(Text)
    direct_reply: Mapped[str | None] = mapped_column(Text)
    direct_url: Mapped[str | None] = mapped_column(Text)


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    event_key: Mapped[str] = mapped_column(String(255), unique=True)
    comment: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(String(8))
    media_id: Mapped[str | None] = mapped_column(String(255))
    scenario_id: Mapped[int | None] = mapped_column()
    scenario_name: Mapped[str | None] = mapped_column(String(100))
    keyword: Mapped[str | None] = mapped_column(String(100))
    actions: Mapped[list[dict[str, str]]] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
