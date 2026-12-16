from datetime import datetime
from uuid import UUID, uuid4

from sqlalchemy import DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from ..db import Base
from .notifications import Notifications
from .organisations import Organisations

__all__ = ["Demo", "Notifications", "Organisations"]


class Demo(Base):
    __tablename__ = "demos"

    id: Mapped[UUID] = mapped_column(primary_key=True, default=uuid4)
    scenario: Mapped[str] = mapped_column(String(20))
    messages: Mapped[int]
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
