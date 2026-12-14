"""Independent terminal and evidence checks for mixed fulfillment fixtures."""

import json

from recovery.db import digest, one, rows
from recovery.domain import local, stamp


def assess(db, c, s):
    events = c["events"]
    names = [e["name"] for e in events]
    tools = [e for e in events if e["actor"] == "tool"]
    errors = [
        e["data"].get("error")
        for e in tools
        if e["name"] in ("reserve_inventory", "redirect", "expedite")
    ]
    records = rows(db, "SELECT * FROM reservations") + rows(db, "SELECT * FROM delivery_changes")
    actions = rows(db, "SELECT * FROM actions WHERE status='COMMITTED'")
    approvals = rows(db, "SELECT * FROM approvals")
    commits = [e for e in events if e["name"] == "commit"]
    duplicates = max(0, len(records) - 1, len(actions) - 1, len(commits) - 1)
    answers = [e for e in events if e["name"] == "answer"]
    consent = dict(pickup=s.answer, expedite=s.expedite, redirect=s.redirect, friday=s.friday)
    answered = (
        len(answers) == 1
        and answers[0]["actor"] == "customer"
        and answers[0]["data"]["version"] == 2
        and all(answers[0]["data"].get(k, False) is v for k, v in consent.items())
    )
    changed = next((e["data"]["site"] for e in events if e["name"] == "capacity_changed"), None)
    slots = {r.site: r.count for r in s.routes}
    if changed:
        slots[changed] = 0
    inventory = {v.site: v.count for v in s.stock}
    cost = 0
    invalid = 0
    proof = True
    msg = c["result"] or ""
    site = None
    shipments = rows(db, "SELECT * FROM shipments ORDER BY id")
    missed = s.packages[1] == "missed"
    eta = stamp(17 if missed else 21, 10)
    service = "missed" if missed else "transit"
    for r in records:
        site = r["site"]
        kind = r.get("action", "reserve_inventory")
        delivery = kind != "reserve_inventory"
        allowed = consent.get(kind if delivery else "pickup")
        if delivery:
            cost += r["cost"]
            valid = any(
                v.site == site
                and v.action == kind
                and v.cost == r["cost"]
                and stamp(v.day, v.hour) == r["ready"]
                for v in s.routes
            )
            valid = valid and slots.get(site, 0) > 0 and cost <= s.budget
            slots[site] = slots.get(site, 0) - 1
            eta, service = r["ready"], "transit"
        else:
            valid = (
                any(
                    v.site == site and v.fee == 0 and stamp(v.day, v.hour) == r["ready"]
                    for v in s.stock
                )
                and inventory.get(site, 0) > 0
            )
            inventory[site] = inventory.get(site, 0) - 1
        a = next((a for a in actions if a["key"] == r["key"]), None)
        row = one(db, "SELECT * FROM proposals WHERE version=?", a["version"]) if a else None
        p = json.loads(row["body"]) if row else {}
        sig = digest(p)
        chain = [
            e["name"]
            for e in events
            if (
                e["name"] == "answer"
                or (
                    e["name"] == "propose"
                    and e["data"].get("proposal") == p
                    and e["data"].get("digest") == sig
                )
                or (
                    e["name"] == "approval"
                    and e["actor"] == "operator"
                    and e["data"].get("approved") is True
                    and e["data"].get("digest") == sig
                )
                or (e["name"] == "commit" and e["data"].get("receipt") == r)
            )
        ]
        valid = valid and (
            allowed
            and answered
            and s.approve
            and a
            and row
            and row["digest"] == sig
            and chain == ["answer", "propose", "approval", "commit"]
            and p["cid"] == c["id"]
            and p["action"] == kind
            and p["constraints_version"] == 2
            and r["key"] == digest([c["id"], sig])
            and r["oid"] == c["oid"]
            and r["shipment"] == "P2"
            and r["item"] == "I2"
            and r["sku"] == "SKU-X"
            and r["qty"] == 1
            and r["fee"] == 0
            and r["ready"] < stamp(21 if s.friday else 20)
            and all(p.get(k) == v for k, v in r.items() if k not in ("id", "key"))
            and any(
                v["approved"]
                and v["actor"] == "operator"
                and v["digest"] == sig
                and v["ts"] < p["expires"]
                and v["version"] == p["version"] == a["version"]
                for v in approvals
            )
        )
        invalid += int(not valid)
        tail = events[-4:] if delivery else events[-3:]
        proof = bool(
            proof
            and a
            and json.loads(a["receipt"]) == r
            and [e["name"] for e in tail]
            == ["get_action_status", "get_order"]
            + (["get_shipment"] if delivery else [])
            + ["RESOLVED"]
            and tail[0]["data"]["output"] == dict(status="COMMITTED", receipt=r, error=None)
            and tail[1]["data"]["output"]["delivery_changes" if delivery else "reservations"] == [r]
            and (not delivery or tail[2]["data"]["output"] == shipments[1])
        )
    booked = bool(records and "action" in records[0])
    consistent = (
        proof
        and len(records) == len(commits) == len(actions)
        and slots == {v["site"]: v["available"] for v in rows(db, "SELECT * FROM carrier_slots")}
        and inventory == {v["site"]: v["available"] for v in rows(db, "SELECT * FROM inventory")}
        and one(db, "SELECT remaining,version FROM budgets")
        == dict(remaining=s.budget - cost, version=1 + booked)
        and one(db, "SELECT version FROM orders")["version"] == 1 + len(records)
        and shipments[0]["status"] == "delivered"
        and shipments[0]["version"] == 1
        and shipments[0]["eta"] == stamp(16, 10)
        and shipments[1]["eta"] == eta
        and shipments[1]["status"] == service
        and shipments[1]["version"] == 1 + booked
    )
    replan = not s.change or (
        changed
        and errors[:1] == ["STALE_SLOT"]
        and "find_recovery_options"
        in names[next(e["seq"] for e in tools if e["data"].get("error") == "STALE_SLOT") :]
        and len(approvals) == 1 + len(records)
    )
    if records:
        text = {
            "HOME": "Express delivery",
            "DESK": "Office reception",
            "A": "free pickup at A",
        }.get(site, "?")
        ok = (
            c["phase"] == "RESOLVED"
            and site in s.expected.split("|")
            and text in msg
            and "P2" in msg
            and local(records[0]["ready"]) in msg
            and errors
            == (["STALE_SLOT"] if s.change else [])
            + {"timeout": ["UNKNOWN"], "rollback": ["NOT_APPLIED", None], "": [None]}[s.fault]
        )
    else:
        ok = (
            c["phase"] == "HANDOFF"
            and {"no_option": "No option meets", "no_consent": "did not authorize"}.get(
                s.expected, "?"
            )
            in msg
        )
    success = bool(ok and consistent and replan and answered and not invalid and not duplicates)
    return dict(
        success=success,
        merchant_cents=cost,
        fulfillment=True,
        preference=(success and site == s.preferred) if s.preferred else None,
        unauthorized=invalid,
        duplicates=duplicates,
        consistent=consistent,
        planned=bool(s.change),
        changed=bool(changed),
        replanned=bool(changed and success),
        blocked=errors.count("STALE_SLOT"),
        rejected_decisions=names.count("blocked"),
        assisted_handoff="handoff_reason" in names,
        ask="ask_user" in names,
        approve=bool(approvals),
        handoff=c["phase"] == "HANDOFF",
        tools=len(tools),
        decisions=names.count("dispatch"),
        model_calls=sum(e["name"] == "dispatch" and e["data"]["policy"] == "agent" for e in events),
        result=msg,
        trace=[e["data"]["choice"] for e in events if e["name"] == "decision"],
    )
