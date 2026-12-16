from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import (
    JSON,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy import UUID as SQLUUID
from sqlalchemy.orm import Mapped, mapped_column

from backend.ft_transcendence.db import Base


class Organisations(Base):
    __tablename__ = "organisations"
    __table_args__ = (
        UniqueConstraint("user_id", "domain"),
        CheckConstraint("risk BETWEEN 0 AND 100", name="ck_organisations_risk"),
    )
    id: Mapped[UUID] = mapped_column(SQLUUID, primary_key=True, default=uuid4)
    user_id: Mapped[UUID] = mapped_column(
        ForeignKey("demos.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    site: Mapped[str] = mapped_column(String(100), nullable=False)
    domain: Mapped[str] = mapped_column(String(255), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    risk: Mapped[int] = mapped_column(Integer, nullable=False)
    found: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    signals: Mapped[list[str]] = mapped_column(JSON, nullable=False)
    emails: Mapped[int] = mapped_column(Integer, nullable=False)
    marketing: Mapped[bool] = mapped_column(Boolean, nullable=False)
    first_seen: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    last_seen: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    requested_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    erased_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
