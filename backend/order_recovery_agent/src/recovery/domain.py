from dataclasses import dataclass
from datetime import UTC, datetime
from zoneinfo import ZoneInfo

PARIS = ZoneInfo("Europe/Paris")
WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
GOAL = "I need it before Friday. A different address is fine, but please don't cancel."
TERMINAL = {"RESOLVED", "HANDOFF"}
LIMITS = dict(tools=20, decisions=12, ms=60000)


def stamp(day, hour=0):
    return datetime(2026, 3, day, hour, tzinfo=PARIS).astimezone(UTC).isoformat()


def local(value):
    dt = datetime.fromisoformat(value).astimezone(PARIS)
    return WEEKDAYS[dt.weekday()] + dt.strftime(" %H:%M")


@dataclass(frozen=True)
class Stock:
    site: str
    day: int = 19
    hour: int = 15
    fee: int = 0
    count: int = 1


@dataclass(frozen=True)
class Route:
    site: str
    action: str
    day: int
    hour: int
    cost: int
    count: int = 1


EXPRESS = Route("HOME", "expedite", 18, 18, 850)
OFFICE = Route("DESK", "redirect", 19, 10, 200)
LABELS = {
    "expedite": "Express delivery",
    "redirect": "Office reception",
    "reserve_inventory": "Free pickup",
}


@dataclass(frozen=True)
class Fixture:
    packages: tuple = ("delivered", "late")
    stock: tuple = (Stock("A"), Stock("B", 20, 10, count=0))
    fault: str = ""
    qty: int = 1
    routes: tuple[Route, ...] = ()
    budget: int = 1000


PRESETS = {
    "missed": Fixture(packages=("delivered", "missed"), routes=(OFFICE,)),
    "mixed": Fixture(routes=(EXPRESS, OFFICE), fault="timeout"),
    "capacity": Fixture(stock=(), routes=(EXPRESS, OFFICE)),
    "budget": Fixture(stock=(), routes=(EXPRESS, OFFICE), budget=300),
    "express": Fixture(stock=(), routes=(EXPRESS,), fault="timeout"),
    "change": Fixture(),
    "timeout": Fixture(fault="timeout"),
    "rollback": Fixture(fault="rollback"),
    "none": Fixture(stock=(Stock("A", fee=300), Stock("B", 21))),
    "simple": Fixture(("late",)),
}


class Conflict(Exception):
    pass


def exceptions(obs):
    if not obs["deadline"]:
        return []
    return [
        p
        for p in obs["shipments"].values()
        if p["status"] == "missed" or (p["status"] != "delivered" and p["eta"] >= obs["deadline"])
    ]


def target(obs):
    late = exceptions(obs)
    if len(late) == 1 and late[0]["qty"] == 1:
        return late[0]
    return None


def eligible(o, opt):
    if not o["deadline"] or opt["fee"] != 0 or opt["ready"] >= o["deadline"]:
        return False
    action = opt.get("action", "reserve_inventory")
    if action == "reserve_inventory":
        return o["pickup"] is True
    return (
        action in ("expedite", "redirect")
        and action in o.get("services", [])
        and o.get(action) is True
        and opt["cost"] <= opt["remaining"]
    )


def reason(obs):
    if not obs["deadline"]:
        return "Confirm the delivery deadline."
    late = exceptions(obs)
    if not late:
        return "All packages are on time. No action needed."
    if not target(obs):
        return "Only one item in one affected package can be handled automatically."
    if obs.get("services"):
        if obs["order"].get("delivery_changes") or obs["order"]["reservations"]:
            return "Check the existing fulfillment record before proceeding."
        if obs["pickup"] is False and not any(obs.get(a) for a in obs["services"]):
            return "The customer did not authorize any available method."
        if "options" in obs:
            return "No option meets the requirements for consent, timing, capacity and merchant budget."
        return "Review the available delivery options."
    if obs["pickup"] is False:
        return "The customer declined pickup."
    if obs["order"]["reservations"]:
        return "Check the existing reservation before proceeding."
    if obs.get("options") is not None:
        return "No free pickup option meets the deadline."
    return "The order needs further review."
