from datetime import datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field

from backend.ft_transcendence.demo import Scenario
from backend.ft_transcendence.schemas.analytics import Summary
from backend.ft_transcendence.schemas.organisations import Level, OrganisationOut


class Scan(BaseModel):
    scenario: Scenario


class ReadBatch(BaseModel):
    ids: list[UUID] = Field(min_length=1, max_length=100)


class Notice(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    title: str
    message: str
    created_at: datetime
    read_at: datetime | None


class Site(OrganisationOut):
    level: Level
    deletion_url: str | None
    days_left: int | None


class Snapshot(Scan):
    messages: int
    expires_at: datetime
    organisations: list[Site]
    notifications: list[Notice]
    summary: Summary
