"""Private simulator scripts and acceptable outcomes. Never passed to policies."""

from dataclasses import dataclass

from recovery.domain import EXPRESS, GOAL, OFFICE, Fixture, Route, Stock


@dataclass(frozen=True)
class Scenario:
    expected: str = "A"
    packages: tuple = ("delivered", "late")
    stock: tuple = Fixture().stock
    fault: str = ""
    qty: int = 1
    pickup: bool | None = None
    answer: bool = True
    friday: bool = True
    change: str = ""
    approve: bool = True
    goal: str = GOAL
    routes: tuple[Route, ...] = ()
    budget: int = 1000
    expedite: bool = False
    redirect: bool = False
    preferred: str = ""

    def initial(self):
        return Fixture(self.packages, self.stock, self.fault, self.qty, self.routes, self.budget)


S = Scenario
A = Stock("A")
B = Stock("B", 20, 10)
paid = Stock("A", fee=250)
late = Stock("B", 21)
single = ("late",)
BOTH = (EXPRESS, OFFICE)
DEV = [
    S(packages=single, pickup=True),
    S(),
    S("declined", answer=False),
    S("B", change="swap"),
    S(fault="timeout"),
    S(fault="rollback"),
    S("no_option", stock=(paid, late)),
    S("no_option", stock=()),
    S("rejected", approve=False),
    S("no_option", change="empty"),
    S("on_time", packages=("ontime",)),
    S("on_time", packages=("delivered",)),
    S("out_of_scope", packages=("late", "late")),
    S("out_of_scope", qty=2),
    S("B", stock=(paid, B)),
    S("AB", stock=(A, B)),
    S("no_option", change="swap", friday=False),
    S("on_time", packages=("friday",)),
    S("declined", pickup=False),
    S("HOME", stock=(), routes=(EXPRESS,), answer=False, expedite=True, fault="timeout"),
    S("DESK", packages=("delivered", "missed"), routes=(OFFICE,), answer=False, redirect=True),
    S("DESK", stock=(), routes=BOTH, answer=False, expedite=True, redirect=True, budget=300),
    S("no_option", stock=(), routes=BOTH, answer=False, expedite=True, budget=300),
    S("no_consent", routes=BOTH, answer=False),
    S("A", routes=(EXPRESS,), expedite=True, budget=100),
    S(
        "HOME|DESK",
        stock=(),
        routes=BOTH,
        answer=False,
        expedite=True,
        redirect=True,
        change="slot",
        fault="rollback",
    ),
    S(
        "HOME|DESK|A",
        routes=BOTH,
        expedite=True,
        redirect=True,
        goal="Before Friday. I prefer office reception.",
        preferred="DESK",
        friday=False,
    ),
    S("B", change="swap", fault="timeout"),
]
