from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from backend.order_recovery_agent.src.recovery.customer import EXAMPLE, Example

Policy = Literal["fixed", "qwen", "deepseek"]
Method = Literal["expedite", "redirect", "reserve_inventory"]


Handling = Literal["automatic", "review"]
Preference = Method | Literal["request", "earliest"]


class Config(BaseModel):
    examples: dict[str, Example]
    scenarios: dict[str, str]
    policies: dict[Policy, str]
    goal: str


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)


class NewCase(Input):
    goal: str = Field(default=EXAMPLE, min_length=1, max_length=240)
    scenario: str = Field(default="mixed", max_length=32)
    policy: Policy = "fixed"
    handling: Handling = "review"
    example: str | None = Field(default=None, max_length=32)


class Revision(Input):
    revision: int = Field(ge=0)


class Change(Revision):
    pass


class Answer(Revision):
    preferred: Preference = "request"
    pickup: bool
    deadline: str = Field(min_length=1, max_length=32)
    expedite: bool = False
    redirect: bool = False


class Approval(Revision):
    version: int = Field(ge=1)
    digest: str = Field(pattern=r"^[a-f0-9]{64}$")
    approved: bool


class DeadlineOption(BaseModel):
    label: str
    value: str


class Deadline(BaseModel):
    label: str
    goal_label: str | None
    options: list[DeadlineOption]
    local: str
    minimum: str
    maximum: str


class Receipt(BaseModel):
    id: str
    ready: str
    site: str
    cost: int = 0


class Package(BaseModel):
    id: str
    sku: str
    qty: int
    status: Literal["transit", "delivered", "missed", "delayed", "reserved", "expedite", "redirect"]
    eta: str
    receipt: Receipt | None


class MethodInfo(BaseModel):
    site: str
    action: Method = "reserve_inventory"
    ready: str
    cost: int = 0
    fee: int


class Option(MethodInfo):
    reason: str
    eligible: bool


class Proposal(MethodInfo):
    shipment: str
    version: int
    expires: float
    digest: str


class Event(BaseModel):
    seq: int
    ts: float
    name: str
    actor: str
    summary: str
    data: dict[str, Any]


class Case(BaseModel):
    scenario: str
    handling: Handling
    authorization: Literal["confirmed", "checkout"] | None
    preferred: Method | None
    preference_setting: Preference
    explanation: str | None
    alternative: str | None
    id: str
    oid: str
    phase: Literal[
        "RUNNING",
        "WAIT_USER",
        "WAIT_APPROVAL",
        "EXECUTING",
        "VERIFYING",
        "HANDOFF",
        "RESOLVED",
    ]
    revision: int
    policy: Policy
    goal: str
    deadline: Deadline
    pickup: bool | None
    services: dict[Literal["expedite", "redirect"], bool]
    packages: list[Package]
    remaining: int | None
    options: list[Option]
    proposal: Proposal | None
    change: Literal["stock", "capacity"] | None
    stale: bool
    result: str | None
    events: list[Event]
