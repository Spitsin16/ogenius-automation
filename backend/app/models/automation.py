from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.ext.mutable import MutableList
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
    live_enabled: Mapped[bool] = mapped_column(Boolean)
    require_follow: Mapped[bool] = mapped_column(Boolean)
    follow_prompt: Mapped[str | None] = mapped_column(Text)
    follow_retry: Mapped[str | None] = mapped_column(Text)
    opening_title: Mapped[str | None] = mapped_column(String(80))
    opening_subtitle: Mapped[str | None] = mapped_column(String(80))
    opening_image_url: Mapped[str | None] = mapped_column(Text)
    direct_card_buttons: Mapped[bool] = mapped_column(Boolean)


class SimulationRun(Base):
    __tablename__ = "simulation_runs"
    __table_args__ = (UniqueConstraint("source", "event_key", name="uq_simulation_runs_source_event"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    source: Mapped[str] = mapped_column(String(24))
    event_key: Mapped[str] = mapped_column(String(255))
    comment: Mapped[str] = mapped_column(Text)
    media_type: Mapped[str] = mapped_column(String(8))
    media_id: Mapped[str | None] = mapped_column(String(255))
    scenario_id: Mapped[int | None] = mapped_column()
    scenario_name: Mapped[str | None] = mapped_column(String(100))
    keyword: Mapped[str | None] = mapped_column(String(100))
    actions: Mapped[list[dict[str, str]]] = mapped_column(MutableList.as_mutable(JSONB))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class FollowRequest(Base):
    __tablename__ = "follow_requests"

    code: Mapped[str] = mapped_column(String(24), primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("simulation_runs.id"), unique=True)
    recipient_id: Mapped[str | None] = mapped_column(String(255), index=True)
