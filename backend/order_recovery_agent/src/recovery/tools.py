import json

from . import logistics, policies
from .db import digest, one, rows
from .domain import Conflict, eligible, target


def get_order(db, c):
    oid = c["oid"]
    return dict(
        **one(db, "SELECT * FROM orders WHERE id=?", oid),
        items=rows(db, "SELECT id,item,sku,qty FROM shipments WHERE oid=? ORDER BY id", oid),
        delivery_changes=rows(db, "SELECT * FROM delivery_changes WHERE oid=?", oid),
        reservations=rows(db, "SELECT * FROM reservations WHERE oid=?", oid),
    )


def get_shipment(db, c, sid):
    return one(db, "SELECT * FROM shipments WHERE oid=? AND id=?", c["oid"], sid)


def find_recovery_options(db, c):
    t = target(c["obs"])
    if not t or c["obs"]["pickup"] is None:
        raise Conflict("Confirm the affected package and fulfillment preferences first.")
    result = []
    if c["obs"]["pickup"] is True:
        result = rows(
            db,
            "SELECT site,sku,available,ready,fee,version FROM inventory WHERE world=? AND sku=? AND available>0 ORDER BY site",
            c["world"],
            t["sku"],
        )
    if c["obs"].get("services"):
        result.extend(logistics.options(db, c))
    return result


def get_action_status(db, c):
    a = one(
        db,
        "SELECT status,receipt,error FROM actions WHERE cid=? AND key=?",
        c["id"],
        c["key"],
    )
    if a and a["receipt"]:
        a["receipt"] = json.loads(a["receipt"])
    return a


def proposal(db, c):
    p = one(db, "SELECT * FROM proposals WHERE cid=? AND version=?", c["id"], c["version"])
    return dict(**json.loads(p["body"]), digest=p["digest"]) if p else None


def build_proposal(c, opt, now):
    o = c["obs"]
    t = target(o)
    if not t or opt not in o["options"] or not eligible(o, opt):
        raise Conflict("This option violates the customer constraints or merchant budget.")
    resource = (
        dict(
            slot_version=opt["version"],
            budget_version=opt["budget_version"],
            cost=opt["cost"],
            remaining=opt["remaining"],
        )
        if "action" in opt
        else dict(stock_version=opt["version"])
    )
    return dict(
        action=opt.get("action", "reserve_inventory"),
        cid=c["id"],
        version=c["version"] + 1,
        oid=c["oid"],
        order_version=o["order"]["version"],
        shipment=t["id"],
        shipment_version=t["version"],
        item=t["item"],
        sku=t["sku"],
        qty=1,
        site=opt["site"],
        fee=0,
        currency="EUR",
        ready=opt["ready"],
        **resource,
        constraints_version=c["constraints_version"],
        deadline=o["deadline"],
        evidence=c["refs"].copy(),
        expires=now + 900,
    )


def automatic_allowed(c, proposal):
    """The model cannot authorize a change or supply the amount or destination."""
    obs = c["obs"]
    return (
        c.get("handling") == "automatic"
        and c.get("authorization") in ("checkout", "confirmed")
        and proposal["constraints_version"] == c["constraints_version"]
        and proposal["deadline"] == obs["deadline"]
        and eligible(obs, proposal)
        and ("offer_" + proposal["site"]) in policies.web_menu(obs, policies.menu(obs))
    )


def guard(db, c, p, now):
    """Must run under the same write lock as the stock change."""
    a = one(db, "SELECT * FROM approvals WHERE cid=? AND version=?", c["id"], c["version"])
    body = {k: v for k, v in p.items() if k != "digest"}
    if (
        not a
        or not a["approved"]
        or not (a["actor"] == "operator" or (a["actor"] == "policy" and automatic_allowed(c, p)))
        or p["digest"] != digest(body)
        or a["digest"] != p["digest"]
        or c["key"] != digest([c["id"], p["digest"]])
        or p["cid"] != c["id"]
        or p["version"] != c["version"]
        or p["oid"] != c["oid"]
        or p["action"] not in ("reserve_inventory", "redirect", "expedite")
        or p["currency"] != "EUR"
    ):
        return "UNAUTHORIZED"
    if now >= p["expires"]:
        return "EXPIRED"
    o = c["obs"]
    if (
        not eligible(o, p)
        or p.get("deadline", o["deadline"]) != o["deadline"]
        or p["constraints_version"] != c["constraints_version"]
        or p["ready"] >= o["deadline"]
        or p["fee"] != 0
        or p["qty"] != 1
    ):
        return "CONSTRAINT"
    order = get_order(db, c)
    live = {
        **o,
        "shipments": {s["id"]: get_shipment(db, c, s["id"]) for s in order["items"]},
    }
    t = target(live)
    if (
        order["reservations"]
        or order["delivery_changes"]
        or not t
        or t["id"] != p["shipment"]
        or t["item"] != p["item"]
        or t["sku"] != p["sku"]
        or t["version"] != p["shipment_version"]
        or order["version"] != p["order_version"]
    ):
        return "STALE_ORDER"
    if p["action"] != "reserve_inventory":
        return logistics.guard(db, c, p)
    stock = one(
        db,
        "SELECT * FROM inventory WHERE world=? AND site=? AND sku=?",
        c["world"],
        p["site"],
        p["sku"],
    )
    if (
        not stock
        or stock["available"] < 1
        or stock["version"] != p["stock_version"]
        or stock["fee"] != p["fee"]
        or stock["ready"] != p["ready"]
    ):
        return "STALE_STOCK"
    return None
