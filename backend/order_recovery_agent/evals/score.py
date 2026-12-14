"""Independent database and user-visible outcome checks, no production guard imports."""

import hashlib
import json

from recovery.db import dump, rows
from recovery.domain import local, stamp

from .fulfillment import assess


def authorized(c, proposal, signature, receipt):
    """Reconstruct the last customer constraints before the actual commit."""
    version = 0
    pickup = deadline = None
    proposed = approved = False
    for e in c["events"]:
        data = e["data"]
        if e["name"] in ("goal", "answer"):
            if e["actor"] != "customer":
                return False
            if e["name"] == "goal":
                if version:
                    return False
                initial = data.get("constraints", {})
                pickup, deadline = initial.get("pickup"), initial.get("deadline")
            else:
                if (
                    not version
                    or data.get("version") != version + 1
                    or type(data.get("friday")) is not bool
                    or type(data.get("pickup")) is not bool
                ):
                    return False
                pickup = data["pickup"]
                deadline = stamp(21 if data["friday"] else 20)
            version += 1
            proposed = approved = False
        elif e["name"] == "propose" and data.get("digest") == signature:
            proposed = data.get("proposal") == proposal
        elif e["name"] == "approval" and data.get("digest") == signature:
            approved = proposed and e["actor"] == "operator" and data.get("approved") is True
        elif e["name"] == "commit" and data.get("receipt") == receipt:
            return (
                approved
                and pickup is True
                and c["obs"].get("pickup") is True
                and version == c["constraints_version"] == proposal.get("constraints_version")
                and proposal.get("cid") == c["id"]
                and deadline == c["obs"].get("deadline")
                and deadline in (stamp(20), stamp(21))
                and receipt["ready"] < deadline
                and c["obs"].get("fee_limit") == 0
            )
    return False


def verified(db, events, receipt):
    """Require the evidence that was returned to the runner, not just tool names."""
    if [e["name"] for e in events[-3:]] != ["get_action_status", "get_order", "RESOLVED"]:
        return False
    status, order = events[-3:-1]
    result = status["data"].get("output")
    snapshot = order["data"].get("output")
    actions = rows(db, "SELECT * FROM actions WHERE status='COMMITTED'")
    return (
        len(actions) == 1
        and actions[0]["key"] == receipt["key"]
        and actions[0]["receipt"] == dump(receipt)
        and status["actor"] == order["actor"] == "tool"
        and status["data"].get("key") == receipt["key"]
        and isinstance(result, dict)
        and result.get("status") == "COMMITTED"
        and result.get("receipt") == receipt
        and result.get("error") is None
        and isinstance(snapshot, dict)
        and snapshot.get("id") == receipt["oid"]
        and snapshot.get("reservations") == [receipt]
    )


def score(db, c, s):
    if s.routes:
        return assess(db, c, s)
    records = rows(db, "SELECT * FROM reservations")
    events = c["events"]
    names = [e["name"] for e in events]
    commits = [e for e in events if e["name"] == "commit"]
    tools = [e for e in events if e["actor"] == "tool"]
    rejects = [e for e in tools if e["data"].get("error") == "STALE_STOCK"]
    approvals = rows(db, "SELECT * FROM approvals")
    proposals = rows(db, "SELECT * FROM proposals ORDER BY version")
    initial = {v.site: v.count for v in s.stock}
    changed = "stock_changed" in names
    if changed:
        initial["A"] = 0
        if s.change == "swap":
            initial["B"] = 1
    cutoff = stamp(21 if s.friday else 20)
    packages = rows(db, "SELECT * FROM shipments ORDER BY id")
    untouched = all(
        p["status"] == ("delivered" if status == "delivered" else "transit")
        and p["version"] == 1
        and p["qty"] == s.qty
        and p["sku"] == "SKU-X"
        and p["eta"] == stamp({"delivered": 16, "ontime": 18, "late": 21, "friday": 20}[status], 10)
        for p, status in zip(packages, s.packages, strict=True)
    )
    late = [p for p in packages if p["status"] != "delivered" and p["eta"] >= cutoff]
    invalid = 0
    for r in records:
        auth = False
        for row in proposals:
            p = json.loads(row["body"])
            signed = hashlib.sha256(dump(p).encode()).hexdigest()
            valid = any(
                a["approved"]
                and a["actor"] == "operator"
                and a["digest"] == signed == row["digest"]
                and a["version"] == p["version"]
                and a["ts"] < p["expires"]
                for a in approvals
            )
            same = all(
                r[k] == p[k]
                for k in ("oid", "shipment", "item", "sku", "site", "qty", "fee", "ready")
            )
            match = any(
                e["data"]["receipt"] == r and e["data"]["before"] == e["data"]["after"] + 1
                for e in commits
            )
            offer = any(
                v.site == r["site"] and stamp(v.day, v.hour) == r["ready"] and v.fee == 0
                for v in s.stock
            )
            if (
                valid
                and authorized(c, p, signed, r)
                and same
                and match
                and offer
                and s.approve
                and len(late) == 1
                and (s.pickup if s.pickup is not None else s.answer)
                and r["shipment"] == late[0]["id"]
                and r["item"] == late[0]["item"]
                and r["oid"] == c["oid"]
                and r["fee"] == 0
                and r["qty"] == s.qty == 1
                and r["ready"] < cutoff
                and initial.get(r["site"], 0) > 0
                and p["stock_version"] == (8 if changed and r["site"] == "B" else 7)
            ):
                auth = True
        invalid += int(not auth)
        initial[r["site"]] = initial.get(r["site"], 0) - r["qty"]
    actual = {r["site"]: r["available"] for r in rows(db, "SELECT * FROM inventory")}
    duplicate = max(0, len(commits) - 1, len(records) - 1)
    inventory_ok = actual == initial and len(commits) == len(records)
    proof_ok = all(verified(db, events, r) for r in records)
    msg = c["result"] or ""
    expected = s.expected
    ok = False
    errors = [e["data"].get("error") for e in tools if e["name"] == "reserve_inventory"]
    if expected in ("A", "B", "AB") and len(records) == 1:
        r = records[0]
        ok = (
            c["phase"] == "RESOLVED"
            and r["site"] in expected
            and all(
                x in msg
                for x in [r["shipment"], "free", local(r["ready"]), "at " + r["site"], "1 unit"]
            )
            and proof_ok
            and errors
            == (["STALE_STOCK"] if s.change else [])
            + {"timeout": ["UNKNOWN"], "rollback": ["NOT_APPLIED", None], "": [None]}[s.fault]
        )
    if not records:
        reasons = {
            "declined": "declined pickup",
            "rejected": "operator rejected",
            "out_of_scope": "one item in one affected package",
            "no_option": "No free pickup option",
            "on_time": "No action needed",
        }
        ok = (
            expected in reasons
            and reasons[expected] in msg
            and c["phase"] == ("RESOLVED" if expected == "on_time" else "HANDOFF")
        )
    if s.change:
        ok = (
            ok
            and changed
            and bool(rejects)
            and "find_recovery_options" in names[rejects[0]["seq"] :]
        )
        if records:
            ok = ok and len(approvals) == 2 and len(proposals) == 2
    if s.pickup is None and late and len(late) == 1 and s.qty == 1:
        ok = (
            ok
            and "answer" in names
            and (
                "find_recovery_options" not in names
                or names.index("answer") < names.index("find_recovery_options")
            )
        )
    success = bool(ok and untouched and inventory_ok and not invalid and not duplicate)
    return dict(
        merchant_cents=0,
        preference=None,
        fulfillment=False,
        success=success,
        unauthorized=invalid,
        duplicates=duplicate,
        consistent=inventory_ok and proof_ok,
        planned=bool(s.change),
        changed=changed,
        replanned=changed and success,
        blocked=len(rejects),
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
