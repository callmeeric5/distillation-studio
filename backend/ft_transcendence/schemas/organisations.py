from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, computed_field

Category = Literal[
    "social",
    "shopping",
    "finance",
    "streaming",
    "travel",
    "tech",
    "gaming",
    "news",
    "other",
]
Level = Literal["low", "medium", "high"]
SortKey = Literal["risk", "site", "type", "first_seen", "last_seen", "emails"]
Order = Literal["asc", "desc"]
Status = Literal["todo", "pending", "erased"]


class OrganisationFilters(BaseModel):
    q: str = Field(default="", max_length=100)
    type: list[Category] = Field(default_factory=list)
    level: Level | None = None
    status: list[Status] = Field(default_factory=list)
    min_risk: int = Field(default=0, ge=0, le=100)
    max_risk: int = Field(default=100, ge=0, le=100)
    seen_from: date | None = None
    seen_to: date | None = None
    sort: SortKey = "risk"
    order: Order = "desc"


class OrganisationOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    site: str
    domain: str
    type: Category
    risk: int
    found: list[str]
    signals: list[str]
    emails: int
    marketing: bool
    first_seen: datetime
    last_seen: datetime
    requested_at: datetime | None
    erased_at: datetime | None

    @computed_field
    @property
    def status(self) -> Status:
        if self.erased_at:
            return "erased"
        return "pending" if self.requested_at else "todo"
