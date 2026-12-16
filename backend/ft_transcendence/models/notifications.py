from datetime import datetime
from uuid import UUID

from pydantic import JsonValue
from sqlalchemy import JSON, DateTime, ForeignKey, String, func
from sqlalchemy import UUID as SQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.ft_transcendence.db import Base
from backend.ft_transcendence.schemas import EventType, NotificationType


class Notifications(Base):
    __tablename__ = "notifications"
    id: Mapped[UUID] = mapped_column(
        SQLUUID, primary_key=True, index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(50), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    type: Mapped[NotificationType] = mapped_column(String(20), nullable=False)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("demos.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    event_id: Mapped[UUID] = mapped_column(
        SQLUUID,
        index=True,
        nullable=False,
        unique=True,
    )
    event_type: Mapped[EventType] = mapped_column(String(20), nullable=False)
    meta_data: Mapped[dict[str, JsonValue] | None] = mapped_column(JSON, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    read_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
