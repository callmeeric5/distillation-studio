import json
import sqlite3
import time
from contextlib import contextmanager
from uuid import uuid4

import httpx

from . import customer, deadlines, logistics, policies, tools
from .db import Store, digest, dump, one, rows
from .domain import (
    GOAL,
    LABELS,
    LIMITS,
    Conflict,
    Fixture,
    eligible,
    local,
    reason,
    stamp,
    target,
)


def load(db, cid):
    row = one(db, "SELECT state FROM cases WHERE id=?", cid)
    if not row:
        raise KeyError(cid)
    return json.loads(row["state"])


def event(db, c, name, summary, actor="system", **data):
    c["seq"] += 1
    db.execute(
        "INSERT INTO events VALUES(?,?,?,?,?,?,?)",
        (c["id"], c["seq"], time.time(), name, actor, summary, dump(data)),
    )
    return c["seq"]


def tool(db, c, name, summary, **data):
    c["left"]["tools"] -= 1
    seq = event(db, c, name, summary, "tool", **data)
    c["refs"].append(seq)
    return seq


def end(db, c, msg, ok=False):
    c["phase"] = "RESOLVED" if ok else "HANDOFF"
    c["result"] = msg if ok else "Handed off · " + msg
    event(db, c, c["phase"], c["result"])


def uncertain(db, c):
    note = (
        "Delivery may have changed"
        if tools.proposal(db, c)["action"] != "reserve_inventory"
        else "Pickup may already be reserved"
    )
    end(db, c, note + ". Check action " + c["key"])


def invalidate(c, full=False):
    c["obs"].pop("options", None)
    if full:
        c["obs"].pop("order", None)
        c["obs"]["shipments"] = {}
        c["refs"] = []
    c["phase"] = "RUNNING"
    c["key"] = None


class Recovery:
    def __init__(self, path, clock=time.time, model=policies.agent):
        self.store = Store(path)
        self.now = clock
        self.model = model

    @contextmanager
    def edit(self, cid, revision=None):
        with self.store.open(True) as db:
            c = load(db, cid)
            if revision is not None and c["revision"] != revision:
                raise Conflict("This case has changed. Refresh and try again.")
            before = dump(c)
            start = time.monotonic()
            yield db, c
            if dump(c) != before:
                c["revision"] += 1
                c["left"]["ms"] -= round(1000 * (time.monotonic() - start), 3)
                db.execute("UPDATE cases SET state=? WHERE id=?", (dump(c), cid))

    def start(
        self,
        fixture=None,
        policy="agent",
        goal=GOAL,
        pickup=None,
        friday=None,
        world=None,
        oid=None,
        limits=None,
        *,
        handling=None,
        saved_methods=(),
        scenario=None,
    ):
        fixture = fixture or Fixture()
        cid = uuid4().hex[:12]
        world = world or cid
        oid = oid or "OR-" + cid[:6].upper()
        c = dict(
            id=cid,
            oid=oid,
            world=world,
            phase="RUNNING",
            revision=0,
            seq=0,
            policy=policy,
            version=0,
            key=None,
            constraints_version=1,
            refs=[],
            obs=dict(
                goal=goal,
                pickup=pickup,
                deadline=deadlines.parse_goal(goal)
                if friday is None
                else stamp(21 if friday else 20),
                fee_limit=0,
                shipments={},
            ),
            left=dict(limits or LIMITS),
            fault=fixture.fault,
            changed=False,
            errors=0,
            result=None,
        )
        with self.store.open(True) as db:
            if db.execute("INSERT OR IGNORE INTO orders(id) VALUES(?)", (oid,)).rowcount:
                for n, status in enumerate(fixture.packages, 1):
                    db.execute(
                        "INSERT INTO shipments VALUES(?,?,?,?,?,?,?,1)",
                        (
                            oid,
                            f"P{n}",
                            f"I{n}",
                            "SKU-X",
                            fixture.qty,
                            status if status in ("missed", "delivered") else "transit",
                            stamp(
                                {
                                    "missed": 17,
                                    "delivered": 16,
                                    "ontime": 18,
                                    "late": 21,
                                    "friday": 20,
                                }[status],
                                10,
                            ),
                        ),
                    )
            if fixture.routes:
                c["obs"].update(
                    services=sorted({r.action for r in fixture.routes}),
                    expedite=False,
                    redirect=False,
                )
                logistics.seed(db, world, fixture)
            if handling is not None:
                c.update(handling=handling, scenario=scenario, authorization=None)
                if saved_methods and c["obs"]["deadline"]:
                    c["authorization"] = "checkout"
                    c["obs"]["pickup"] = "reserve_inventory" in saved_methods
                    for method in c["obs"].get("services", []):
                        c["obs"][method] = method in saved_methods
            for s in fixture.stock:
                db.execute(
                    "INSERT OR IGNORE INTO inventory VALUES(?,?,?,?,?,?,7)",
                    (world, s.site, "SKU-X", s.count, stamp(s.day, s.hour), s.fee),
                )
            db.execute("INSERT INTO cases VALUES(?,?,?,?)", (cid, oid, world, dump(c)))
            event(db, c, "goal", goal, "customer", constraints=c["obs"])
            if c.get("authorization") == "checkout":
                event(
                    db,
                    c,
                    "consent",
                    "Loaded saved checkout permissions",
                    "customer",
                    allowed=saved_methods,
                    deadline=c["obs"]["deadline"],
                )
            db.execute("UPDATE cases SET state=? WHERE id=?", (dump(c), cid))
        return self.resume(cid)

    def state(self, cid):
        with self.store.open() as db:
            return load(db, cid)

    def view(self, cid):
        with self.store.open() as db:
            c = load(db, cid)
            events = rows(db, "SELECT * FROM events WHERE cid=? ORDER BY seq", cid)
            for e in events:
                e["data"] = json.loads(e["data"])
            order = tools.get_order(db, c)
            return dict(
                **c,
                events=events,
                deadline_info=deadlines.form(c["obs"]),
                proposal=tools.proposal(db, c),
                packages=rows(db, "SELECT * FROM shipments WHERE oid=? ORDER BY id", c["oid"]),
                reservations=order["reservations"],
                delivery_changes=order["delivery_changes"],
                budget=one(db, "SELECT * FROM budgets WHERE world=?", c["world"]),
            )

    def answer(
        self,
        cid,
        revision,
        pickup,
        friday=None,
        expedite=False,
        redirect=False,
        *,
        deadline=None,
        preferred="request",
    ):
        with self.store.claim(cid) as owner:
            if not owner:
                raise Conflict("Processing is in progress. Refresh the case.")
            return self._answer(
                cid, revision, pickup, friday, expedite, redirect, deadline, preferred
            )

    def _answer(self, cid, revision, pickup, friday, expedite, redirect, deadline, preferred):
        with self.edit(cid, revision) as (db, c):
            if c["phase"] not in ("WAIT_USER", "WAIT_APPROVAL"):
                raise Conflict("Preferences cannot be changed at this stage.")
            services = c["obs"].get("services", [])
            consent = {
                k: v for k, v in (("expedite", expedite), ("redirect", redirect)) if k in services
            }
            if (expedite and "expedite" not in services) or (
                redirect and "redirect" not in services
            ):
                raise Conflict("This scenario does not support the selected method.")
            o = c["obs"]
            if friday is not None:
                # The original API only represented Friday start/end. Never let a stale
                # client silently replace a more precise goal or an edited cutoff.
                if (
                    deadline is not None
                    or o["deadline"] not in (None, stamp(20), stamp(21))
                    or deadlines.parse_goal(o["goal"]) not in (None, stamp(20), stamp(21))
                ):
                    raise Conflict("Confirm the exact delivery deadline.")
                cutoff = stamp(21 if friday else 20)
            elif deadline is not None:
                cutoff = deadlines.normalize(deadline)
            else:
                cutoff = deadlines.parse_goal(o["goal"]) if o["pickup"] is None else o["deadline"]
                if not cutoff:
                    raise Conflict("Confirm the delivery deadline.")
            if "handling" in c:
                c["authorization"] = "confirmed"
                c.pop("alternative", None)
                if preferred == "request":
                    o.pop("preferred", None)
                elif preferred == "earliest":
                    o["preferred"] = None
                elif (preferred == "reserve_inventory" and pickup) or consent.get(preferred):
                    o["preferred"] = preferred
                else:
                    raise Conflict("Allow the preferred method or choose a different preference.")
            c["obs"].update(consent)
            c["constraints_version"] += 1
            c["obs"].update(pickup=pickup, deadline=cutoff)
            observed = set(c["obs"]["shipments"])
            invalidate(c, full=True)
            event(
                db,
                c,
                "answer",
                " · ".join(
                    [
                        "Pickup allowed" if pickup else "Pickup declined",
                        *(
                            LABELS[k] + (" allowed" if v else " declined")
                            for k, v in consent.items()
                        ),
                        deadlines.label(cutoff, o["goal"]),
                    ]
                ),
                "customer",
                pickup=pickup,
                deadline=cutoff,
                **({"friday": friday} if friday is not None else {}),
                **consent,
                version=c["constraints_version"],
                preferred=policies.preference(o),
            )
            # Refresh only evidence the policy had collected before the pause.
            # Unseen packages still require an explicit policy decision.
            if c["left"]["tools"] < 1 + len(observed):
                end(db, c, "Insufficient tool budget to recheck tracking.")
            else:
                self.apply(db, c, "order")
                for item in c["obs"]["order"]["items"]:
                    if item["id"] in observed:
                        self.apply(db, c, "track_" + item["id"])
        return self._advance(cid)

    def change(self, cid, revision, restock=True):
        with self.edit(cid, revision) as (db, c):
            p = tools.proposal(db, c)
            if c["phase"] != "WAIT_APPROVAL" or c["changed"]:
                raise Conflict("An unchanged proposal awaiting approval is required.")
            c["changed"] = True
            c["changed_version"] = p["version"]
            if p["action"] != "reserve_inventory":
                db.execute(
                    "UPDATE carrier_slots SET available=0,version=version+1 WHERE world=? AND site=?",
                    (c["world"], p["site"]),
                )
                event(
                    db,
                    c,
                    "capacity_changed",
                    LABELS[p["action"]] + " is fully booked.",
                    "simulator",
                    site=p["site"],
                )
            elif p["site"] != "A":
                raise Conflict("An unchanged proposal for site A is required.")
            else:
                db.execute(
                    "UPDATE inventory SET available=0,version=version+1 WHERE world=? AND site='A'",
                    (c["world"],),
                )
                if restock:
                    db.execute(
                        "UPDATE inventory SET available=1,version=version+1 WHERE world=? AND site='B'",
                        (c["world"],),
                    )
                event(
                    db,
                    c,
                    "stock_changed",
                    "Site A sold out." + (" Site B received 1 unit." if restock else ""),
                    "simulator",
                    restock=restock,
                )
        return self.view(cid)

    def decide(self, c):
        o = c["obs"]
        choices = policies.menu(o)
        actor = c["policy"]
        if "handling" in c or actor in ("qwen", "deepseek"):
            if o.get("order") and len(o["order"]["items"]) == len(o["shipments"]):
                outcome = customer.support_outcome(o)
                if outcome:
                    success, message = outcome
                    with self.edit(c["id"], c["revision"]) as (db, current):
                        end(db, current, message, success)
                    return
            if (
                c.get("handling") == "automatic"
                and "options" in o
                and not c.get("offered_extension")
                and not policies.ranked_options(o)
            ):
                # When time is the only blocker, give the customer one opportunity
                # to change the deadline. Never silently move their cutoff.
                package = target(o)
                later = sorted(
                    v["ready"]
                    for v in o["options"]
                    if package
                    and (package["status"] == "missed" or v["ready"] < package["eta"])
                    and v["ready"] >= o["deadline"]
                    and not v["fee"]
                    and v.get("cost", 0) <= v.get("remaining", 0)
                )
                if later:
                    with self.edit(c["id"], c["revision"]) as (db, current):
                        current.update(
                            phase="WAIT_USER", alternative=later[0], offered_extension=True
                        )
                        event(
                            db,
                            current,
                            "ask_user",
                            f"Earliest available: {local(later[0])}. Can you accept a later deadline?",
                        )
                    return
            choices = policies.web_menu(o, choices, enforce_preference=actor != "qwen")
            if actor == "qwen" and len(choices) == 1:
                # A forced step is a workflow rule. Spend inference only on real choices.
                actor = "workflow"
        # Charge before dispatch. A crash must not restore a spent call.
        with self.edit(c["id"], c["revision"]) as (db, c):
            c["left"]["decisions"] -= 1
            c["pending_decision"] = time.time()
            event(db, c, "dispatch", "Request a policy decision", policy=actor)
        start = time.monotonic()
        try:
            if actor == "workflow":
                choice = next(iter(choices))
            elif actor == "fixed":
                choice = policies.fixed(o, choices)
            else:
                choice = self.model(o, choices, c["left"]["ms"] / 1000)
            if not isinstance(choice, str) or choice not in choices:
                choice = "invalid"
        except (ValueError, TypeError, KeyError, IndexError):
            choice = "invalid"
        except httpx.HTTPError:
            choice = "unavailable"
        elapsed = round((time.monotonic() - start) * 1000, 3)
        with self.edit(c["id"], c["revision"]) as (db, current):
            c = current
            c.pop("pending_decision")
            c["left"]["ms"] -= elapsed
            event(
                db,
                c,
                "decision",
                choices.get(choice, "The model returned no valid decision."),
                actor,
                choice=choice,
                evidence=c["refs"],
                ms=elapsed,
            )
            if c["left"]["ms"] <= 0:
                return end(db, c, "Time budget exhausted.")
            if choice == "unavailable":
                return end(
                    db, c, "Selected model unavailable. Check the provider or try a new case."
                )
            if choice == "invalid" and actor in ("qwen", "deepseek"):
                return end(db, c, "The model returned an invalid menu choice.")
            if actor == "qwen" and choice.startswith("offer_"):
                preferred_menu = policies.web_menu(o, choices)
                if choice not in preferred_menu:
                    suggestion = choice
                    choice = next(iter(preferred_menu))
                    event(
                        db,
                        c,
                        "preference",
                        "Prioritized the customer's eligible first choice",
                        "policy",
                        suggested=suggestion,
                        selected=choice,
                    )
            try:
                self.apply(db, c, choice)
                if c["phase"] == "WAIT_APPROVAL" and c.get("handling") == "automatic":
                    return self.authorize(db, c, tools.proposal(db, c), True, "policy")
            except Conflict as exc:
                c["errors"] += 1
                c["obs"]["last_error"] = f"{choice} rejected. {exc}"
                event(db, c, "blocked", str(exc))
                if c["errors"] >= 2:
                    if "options" in o and not any(eligible(o, v) for v in o["options"]):
                        event(
                            db,
                            c,
                            "handoff_reason",
                            "Checked all options. None meet the requirements.",
                        )
                        end(db, c, reason(o))
                    else:
                        end(db, c, "The proposed action failed validation.")

    def apply(self, db, c, choice):
        o = c["obs"]
        if choice == "order":
            o["order"] = tools.get_order(db, c)
            tool(
                db,
                c,
                "get_order",
                f"Packages in this order · {len(o['order']['items'])}",
                output=o["order"],
            )
        elif choice.startswith("track_"):
            sid = choice[6:]
            s = tools.get_shipment(db, c, sid)
            o["shipments"][sid] = s
            note = "Delivered" if s["status"] == "delivered" else "Expected " + local(s["eta"])
            if s["status"] == "missed":
                note = "Delivery missed · No one was home"
            tool(db, c, "get_shipment", sid + " · " + note, output=s)
        elif choice == "ask":
            c["phase"] = "WAIT_USER"
            event(
                db,
                c,
                "ask_user",
                (
                    deadlines.label(o["deadline"], o["goal"]) + " — is that deadline correct? "
                    if o["deadline"]
                    else "When do you need the order? "
                )
                + (
                    "Which no-cost options work for you?"
                    if o.get("services")
                    else "Would free pickup work for you?"
                ),
                deadline=o["deadline"],
            )
        elif choice == "find":
            o["options"] = tools.find_recovery_options(db, c)
            note = " · ".join(
                (
                    LABELS[v["action"]] + f" · Merchant €{v['cost'] / 100:.2f}"
                    if "action" in v
                    else v["site"] + (" · Fee applies" if v["fee"] else " · Free")
                )
                + " "
                + local(v["ready"])
                + (" (ineligible)" if not eligible(o, v) else "")
                for v in o["options"]
            )
            tool(db, c, "find_recovery_options", note or "No availability", output=o["options"])
        elif choice.startswith("offer_"):
            opt = next(v for v in o["options"] if v["site"] == choice[6:])
            p = tools.build_proposal(c, opt, self.now())
            db.execute(
                "INSERT INTO proposals VALUES(?,?,?,?)",
                (c["id"], p["version"], dump(p), digest(p)),
            )
            c.update(version=p["version"], phase="WAIT_APPROVAL")
            event(
                db,
                c,
                "propose",
                f"Proposal v{p['version']} · "
                + (
                    f"Reserve 1 unit at {p['site']}"
                    if p["action"] == "reserve_inventory"
                    else LABELS[p["action"]] + f" · Merchant €{p['cost'] / 100:.2f}"
                ),
                proposal=p,
                digest=digest(p),
            )
        elif choice == "finish":
            end(db, c, reason(o), True)
        elif choice == "handoff":
            msg = "Insufficient evidence to proceed."
            if o.get("order") and len(o["order"]["items"]) == len(o["shipments"]):
                msg = reason(o)
                if any(eligible(o, v) for v in o.get("options", [])):
                    msg = "An operator needs to review eligible options."
            end(db, c, msg)
        else:
            raise Conflict("Invalid decision")

    def approve(self, cid, revision, version, signature, approved):
        with self.store.claim(cid) as owner:
            if not owner:
                raise Conflict("Processing is in progress. Refresh the case.")
            return self._approve(cid, revision, version, signature, approved)

    def _approve(self, cid, revision, version, signature, approved):
        with self.edit(cid, revision) as (db, c):
            p = tools.proposal(db, c)
            if (
                c["phase"] != "WAIT_APPROVAL"
                or version != c["version"]
                or signature != p["digest"]
                or digest({k: v for k, v in p.items() if k != "digest"}) != signature
            ):
                raise Conflict("The proposal version or digest does not match.")
            key = self.authorize(db, c, p, approved, "operator")
        if key:
            self.execute(cid, key)
        return self._advance(cid)

    def authorize(self, db, c, p, approved, actor):
        """Both paths bind an approval to the exact proposal before a business write."""
        if actor == "policy" and not tools.automatic_allowed(c, p):
            raise Conflict("Automatic processing requires confirmed permissions.")
        cid, version, signature = c["id"], p["version"], p["digest"]
        db.execute(
            "INSERT INTO approvals VALUES(?,?,?,?,?,?)",
            (cid, version, signature, actor, approved, self.now()),
        )
        event(
            db,
            c,
            "approval",
            f"Automatically authorized proposal v{version}"
            if actor == "policy"
            else f"Operator {'approved' if approved else 'rejected'} proposal v{version}",
            actor,
            digest=signature,
            approved=approved,
        )
        if not approved:
            end(db, c, "The operator rejected the proposal.")
        elif (
            c["left"]["tools"] < (3 if p["action"] == "reserve_inventory" else 4)
            or c["left"]["ms"] < 100
        ):
            end(db, c, "Insufficient budget to execute and verify the action.")
        else:
            c.update(phase="EXECUTING", key=digest([cid, signature]))
            db.execute(
                "INSERT INTO actions(key,cid,version,status) VALUES(?,?,?,'PENDING')",
                (c["key"], cid, version),
            )
            return c["key"]

    def execute(self, cid, key):
        # Only the approval owner calls this. Recovery always reconciles first.
        for _ in range(2):
            with self.edit(cid) as (db, c):
                if c["phase"] != "EXECUTING" or key != c["key"]:
                    return
                p = tools.proposal(db, c)
                a = one(
                    db,
                    "SELECT * FROM actions WHERE key=? AND cid=? AND version=?",
                    key,
                    cid,
                    c["version"],
                )
                if not a or a["status"] not in ("PENDING", "NOT_APPLIED") or a["attempts"] >= 2:
                    c["phase"] = "VERIFYING"
                    return
                if (
                    c["left"]["tools"] < (3 if p["action"] == "reserve_inventory" else 4)
                    or c["left"]["ms"] < 100
                ):
                    return end(db, c, "Insufficient budget to execute and verify the action.")
                error = tools.guard(db, c, p, self.now())
                db.execute("UPDATE actions SET attempts=attempts+1 WHERE key=?", (key,))
                if error:
                    db.execute(
                        "UPDATE actions SET status='REJECTED',error=? WHERE key=?",
                        (error, key),
                    )
                    tool(
                        db,
                        c,
                        p["action"],
                        "Blocked · " + error,
                        key=key,
                        error=error,
                    )
                    if error in {
                        "STALE_STOCK",
                        "STALE_SLOT",
                        "STALE_BUDGET",
                        "STALE_ORDER",
                        "EXPIRED",
                    }:
                        invalidate(c, error == "STALE_ORDER")
                        c["obs"]["last_error"] = error
                    else:
                        end(db, c, "The write failed authorization checks.")
                    return
                fault = c["fault"]
                db.execute("SAVEPOINT reserve")
                try:
                    if p["action"] == "reserve_inventory":
                        self.commit_stock(db, c, p, fault)
                    else:
                        receipt = logistics.book(db, c, p, fault)
                        self.record(
                            db,
                            c,
                            receipt,
                            LABELS[p["action"]] + f" · Merchant cost €{p['cost'] / 100:.2f}",
                            p["remaining"],
                            p["remaining"] - p["cost"],
                        )
                except sqlite3.IntegrityError:
                    db.execute("ROLLBACK TO reserve")
                    db.execute(
                        "UPDATE actions SET status='NOT_APPLIED',error='ROLLBACK' WHERE key=?",
                        (key,),
                    )
                    c["fault"] = ""
                    tool(
                        db,
                        c,
                        p["action"],
                        "Transaction rolled back · No changes made",
                        key=key,
                        error="NOT_APPLIED",
                    )
                    if fault == "rollback" and a["attempts"] == 0:
                        continue
                    return end(db, c, "Fulfillment failed. All changes were rolled back.")
                c["phase"] = "VERIFYING"
                # Charge the call even if the worker dies before receiving its response.
                c["left"]["tools"] -= 1
            # The business transaction is durable before the simulated transport fails.
            with self.edit(cid) as (db, c):
                if c["phase"] != "VERIFYING":
                    return
                if fault == "timeout":
                    event(
                        db,
                        c,
                        p["action"],
                        "Request timed out · Verifying the outcome",
                        "tool",
                        key=key,
                        error="UNKNOWN",
                    )
                else:
                    event(
                        db,
                        c,
                        p["action"],
                        "Write acknowledged · Awaiting verification",
                        "tool",
                        key=key,
                    )
            return

    def commit_stock(self, db, c, p, fault):
        key = c["key"]
        before = one(
            db,
            "SELECT available FROM inventory WHERE world=? AND site=? AND sku=?",
            c["world"],
            p["site"],
            p["sku"],
        )["available"]
        change = db.execute(
            """UPDATE inventory SET available=available-1,version=version+1
                WHERE world=? AND site=? AND sku=? AND version=? AND available>=1""",
            (c["world"], p["site"], p["sku"], p["stock_version"]),
        )
        if change.rowcount != 1 or fault == "rollback":
            raise sqlite3.IntegrityError("stock")
        receipt = dict(
            id="R-" + key[:10],
            key=key,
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
                )
            },
        )
        db.execute(
            "INSERT INTO reservations VALUES(:id,:key,:oid,:shipment,:item,:sku,:site,:qty,:fee,:ready)",
            receipt,
        )
        self.record(db, c, receipt, "Inventory reduced by 1 unit", before, before - 1)

    def record(self, db, c, receipt, summary, before, after):
        key = c["key"]
        db.execute("UPDATE orders SET version=version+1 WHERE id=?", (c["oid"],))
        db.execute(
            "UPDATE actions SET status='COMMITTED',receipt=?,error=NULL WHERE key=?",
            (dump(receipt), key),
        )
        event(
            db,
            c,
            "commit",
            summary,
            "database",
            receipt=receipt,
            before=before,
            after=after,
        )

    def verify(self, cid):
        with self.edit(cid) as (db, c):
            if c["phase"] not in ("VERIFYING", "EXECUTING"):
                return
            for _ in range(2):
                if c["left"]["tools"] < 2 or c["left"]["ms"] <= 0:
                    break
                a = tools.get_action_status(db, c)
                order = tools.get_order(db, c)
                tool(
                    db,
                    c,
                    "get_action_status",
                    "Action status · " + (a["status"] if a else "Unknown"),
                    output=a,
                    key=c["key"],
                )
                tool(db, c, "get_order", "Verify the order fulfillment record", output=order)
                if a and a["status"] == "COMMITTED":
                    r = a["receipt"]
                    p = tools.proposal(db, c)
                    if p["action"] != "reserve_inventory":
                        if c["left"]["tools"] < 1:
                            break
                        shipment = tools.get_shipment(db, c, p["shipment"])
                        tool(
                            db,
                            c,
                            "get_shipment",
                            "Verify the delivery time and package version",
                            output=shipment,
                        )
                        if (
                            r
                            and r.get("key") == c["key"]
                            and r in order["delivery_changes"]
                            and all(
                                r[k] == p[k]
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
                            )
                            and shipment
                            and shipment["eta"] == r["ready"]
                            and shipment["version"] == p["shipment_version"] + 1
                            and order["version"] == p["order_version"] + 1
                        ):
                            return end(
                                db,
                                c,
                                f"{r['shipment']} · {LABELS[r['action']]} confirmed. Expected {local(r['ready'])} at no extra charge.",
                                True,
                            )
                        break
                    if (
                        r
                        and r["key"] == c["key"]
                        and r in order["reservations"]
                        and all(
                            r[k] == p[k]
                            for k in (
                                "oid",
                                "shipment",
                                "item",
                                "sku",
                                "site",
                                "qty",
                                "fee",
                                "ready",
                            )
                        )
                    ):
                        return end(
                            db,
                            c,
                            f"{r['shipment']} · 1 unit of {r['sku']} reserved for free pickup at {r['site']} from {local(r['ready'])}.",
                            True,
                        )
                    break
                if (
                    a
                    and a["status"] == "NOT_APPLIED"
                    and not order["reservations"]
                    and not order["delivery_changes"]
                ):
                    return end(
                        db, c, "The transaction rolled back before restart. No changes were made."
                    )
            uncertain(db, c)

    def resume(self, cid):
        self.state(cid)  # Reject unknown IDs before allocating a lock file.
        with self.store.claim(cid) as owner:
            if not owner:
                return self.view(cid)
            return self._advance(cid)

    def _advance(self, cid):
        while True:
            c = self.state(cid)
            if c["phase"] == "RUNNING":
                if "pending_decision" in c:
                    # Only possible after losing the previous worker. No result
                    # was applied, but time and dispatch still count.
                    with self.edit(cid, c["revision"]) as (db, current):
                        started = current.pop("pending_decision")
                        current["left"]["ms"] -= max(0, (time.time() - started) * 1000)
                        event(
                            db,
                            current,
                            "interrupted",
                            "Interrupted decision counted against the call budget",
                        )
                    continue
                if min(c["left"].values()) <= 0:
                    with self.edit(cid, c["revision"]) as (db, current):
                        end(db, current, "Call or time budget exhausted.")
                else:
                    key = self.decide(c)
                    if key:
                        self.execute(cid, key)
            elif c["phase"] in ("EXECUTING", "VERIFYING"):
                self.verify(cid)
            else:
                return self.view(cid)
