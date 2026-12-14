"""Simulated carrier bookings. Amounts are integer euro cents, always merchant funded."""

import sqlite3

from .db import one, rows
from .domain import stamp


def seed(db, world, fixture):
    if fixture.routes:
        db.execute("INSERT OR IGNORE INTO budgets VALUES(?,?,1)", (world, fixture.budget))
    for r in fixture.routes:
        db.execute(
            "INSERT OR IGNORE INTO carrier_slots VALUES(?,?,?,?,?,?,1)",
            (world, r.site, r.action, r.count, stamp(r.day, r.hour), r.cost),
        )


def options(db, c):
    o = c["obs"]
    return [
        v
        for v in rows(
            db,
            """SELECT site,action,available,ready,cost,s.version,0 AS fee,
           remaining,b.version AS budget_version FROM carrier_slots s JOIN budgets b USING(world)
           WHERE world=? AND available>0 ORDER BY site""",
            c["world"],
        )
        if v["action"] in o.get("services", []) and o.get(v["action"]) is True
    ]


def guard(db, c, p):
    s = one(db, "SELECT * FROM carrier_slots WHERE world=? AND site=?", c["world"], p["site"])
    if (
        not s
        or s["available"] < 1
        or s["version"] != p["slot_version"]
        or any(s[k] != p[k] for k in ("action", "ready", "cost"))
    ):
        return "STALE_SLOT"
    b = one(db, "SELECT * FROM budgets WHERE world=?", c["world"])
    if not b or b["version"] != p["budget_version"] or b["remaining"] < p["cost"]:
        return "STALE_BUDGET"


def book(db, c, p, fault):
    slot = db.execute(
        """UPDATE carrier_slots SET available=available-1,version=version+1
        WHERE world=? AND site=? AND version=? AND available>0""",
        (c["world"], p["site"], p["slot_version"]),
    )
    budget = db.execute(
        """UPDATE budgets SET remaining=remaining-?,version=version+1
        WHERE world=? AND version=? AND remaining>=?""",
        (p["cost"], c["world"], p["budget_version"], p["cost"]),
    )
    package = db.execute(
        """UPDATE shipments SET eta=?,version=version+1,status='transit'
        WHERE oid=? AND id=? AND version=? AND status IN ('transit','missed')""",
        (p["ready"], p["oid"], p["shipment"], p["shipment_version"]),
    )
    if any(v.rowcount != 1 for v in (slot, budget, package)) or fault == "rollback":
        raise sqlite3.IntegrityError("booking")
    receipt = dict(
        id="D-" + c["key"][:10],
        key=c["key"],
        **{
            k: p[k]
            for k in (
                "oid",
                "shipment",
                "item",
                "sku",
                "site",
                "qty",
                "fee",
                "ready",
                "action",
                "cost",
            )
        },
    )
    db.execute(
        """INSERT INTO delivery_changes VALUES(
        :id,:key,:oid,:shipment,:item,:sku,:site,:qty,:fee,:ready,:action,:cost)""",
        receipt,
    )
    return receipt
