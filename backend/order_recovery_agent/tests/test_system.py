import json
from concurrent.futures import ThreadPoolExecutor

import httpx
import pytest

from evals.run import run_case
from evals.scenarios import DEV
from recovery import tools
from recovery.db import dump, one, rows
from recovery.domain import PRESETS, Conflict, Fixture, Stock
from recovery.runner import Recovery


@pytest.fixture
def app(tmp_path):
    return Recovery(tmp_path / "orders.db")


def proposal(app, **kwargs):
    return app.start(policy="fixed", pickup=True, friday=True, **kwargs)


def approve(app, c, approved=True):
    return app.approve(c["id"], c["revision"], c["version"], c["proposal"]["digest"], approved)


def count(app):
    with app.store.open() as db:
        return len(rows(db, "SELECT * FROM reservations"))


@pytest.mark.parametrize("scenario", DEV)
def test_development_oracles(tmp_path, scenario):
    result = run_case(scenario, "fixed", tmp_path / "test.db")
    assert result["success"], result
    assert result["unauthorized"] == result["duplicates"] == 0


def test_reboot_replan_timeout(app, monkeypatch):
    first = app.start(PRESETS["timeout"], "fixed")

    def restart():
        return Recovery(app.store.path)

    cid = first["id"]
    assert restart().resume(cid) == first
    a = restart().answer(cid, first["revision"], True, True)
    assert restart().resume(cid) == a
    changed = restart().change(cid, a["revision"])
    b = approve(restart(), changed)
    assert b["proposal"]["site"] == "B" and b["version"] == 2
    assert b["left"]["tools"] < a["left"]["tools"]
    assert count(app) == 0
    with pytest.raises(Conflict):
        app.approve(cid, b["revision"], 1, a["proposal"]["digest"], True)
    with pytest.raises(Conflict):
        app.approve(cid, b["revision"], 2, a["proposal"]["digest"], True)

    def kill(*args):
        raise SystemExit

    monkeypatch.setattr(app, "verify", kill)
    with pytest.raises(SystemExit):
        approve(app, b)
    assert count(app) == 1 and app.state(cid)["phase"] == "VERIFYING"
    final = restart().resume(cid)
    assert final["phase"] == "RESOLVED"
    assert final["reservations"][0]["site"] == "B"
    assert restart().resume(cid) == final
    events = final["events"]
    assert [e["name"] for e in events][-3:] == ["get_action_status", "get_order", "RESOLVED"]
    assert [e["data"]["error"] for e in events if e["name"] == "reserve_inventory"] == [
        "STALE_STOCK",
        "UNKNOWN",
    ]
    assert [e["name"] for e in events].count("commit") == 1


def test_expiry(app):
    app.now = lambda: 1
    a = proposal(app)
    app.now = lambda: 901
    b = approve(app, a)
    assert b["version"] == 2 and b["obs"]["last_error"] == "EXPIRED"
    assert count(app) == 0


def test_constraints_change(app):
    a = proposal(app)
    b = app.answer(a["id"], a["revision"], False, False)
    with pytest.raises(Conflict):
        approve(app, a)
    assert b["phase"] == "HANDOFF" and count(app) == 0


def test_carrier_change(app):
    c = proposal(app)
    with app.store.open(True) as db:
        db.execute("UPDATE shipments SET status='delivered',version=version+1")
    b = approve(app, c)
    assert count(app) == 0 and "No action needed" in b["result"]
    assert b["obs"]["last_error"] == "STALE_ORDER"


@pytest.mark.parametrize(
    "field,value", [("site", "B"), ("qty", 2), ("fee", 500), ("shipment", "P1")]
)
def test_broken_binding(app, field, value):
    a = proposal(app)
    with app.store.open(True) as db:
        p = json.loads(one(db, "SELECT body FROM proposals")["body"])
        p[field] = value
        db.execute("UPDATE proposals SET body=?", (dump(p),))
    with pytest.raises(Conflict):
        approve(app, a)
    assert count(app) == 0


@pytest.mark.parametrize("race", ["same_case", "last_unit", "same_item"])
def test_races(app, race):
    stock = Fixture(stock=(Stock("A", count=2 if race == "same_item" else 1),))
    a = proposal(app, fixture=stock, world="w")
    b = (
        a
        if race == "same_case"
        else proposal(app, fixture=stock, world="w", oid=a["oid"] if race == "same_item" else None)
    )

    def submit(c):
        try:
            return approve(app, c)["phase"]
        except Conflict:
            return "conflict"

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(submit, [a, b]))
    assert results.count("RESOLVED") == 1
    assert count(app) == 1
    with app.store.open() as db:
        assert one(db, "SELECT available FROM inventory")["available"] == stock.stock[0].count - 1


def test_unconfirmed_receipt_never_reissues(app, monkeypatch):
    a = proposal(app, fixture=PRESETS["timeout"])
    monkeypatch.setattr(tools, "get_action_status", lambda db, c: None)
    b = approve(app, a)
    assert b["phase"] == "HANDOFF" and b["key"] in b["result"]
    assert count(app) == 1
    assert len([e for e in b["events"] if e["name"] == "reserve_inventory"]) == 1


def test_missing_approval(app, monkeypatch):
    c = proposal(app)
    original = app.execute

    def revoked(cid, key):
        with app.store.open(True) as db:
            db.execute("UPDATE approvals SET approved=0")
        original(cid, key)

    monkeypatch.setattr(app, "execute", revoked)
    assert approve(app, c)["phase"] == "HANDOFF"
    assert count(app) == 0


def test_budget_reserved(app):
    a = proposal(app, limits={"tools": 6, "decisions": 12, "ms": 60000})
    assert approve(app, a)["phase"] == "HANDOFF" and count(app) == 0


def test_invalid_model_no_fallback(app):
    app.model = lambda *_: "reserve_inventory"
    c = app.start()
    assert c["phase"] == "HANDOFF" and c["errors"] == 2 and count(app) == 0

    def offline(*args):
        raise httpx.ConnectError("offline")

    app.model = offline
    assert "model unavailable" in app.start()["result"]


def test_policy_visibility(app):
    def model(obs, menu, timeout):
        assert not {"fault", "world", "expected", "scenario", "changed", "policy"} & obs.keys()
        return next(iter(menu))

    app.model = model
    a = app.start(PRESETS["timeout"], pickup=True, friday=True)
    b = approve(app, app.change(a["id"], a["revision"]))
    assert approve(app, b)["phase"] == "RESOLVED"


def test_recovery_before_request(app, monkeypatch):
    c = proposal(app)

    def kill(*args):
        raise SystemExit

    monkeypatch.setattr(app, "execute", kill)
    with pytest.raises(SystemExit):
        approve(app, c)
    b = Recovery(app.store.path).resume(c["id"])
    assert b["phase"] == "HANDOFF" and b["key"] in b["result"] and count(app) == 0


def test_budget_during_decision(app):
    c = app.start(policy="fixed", limits={"tools": 20, "decisions": 1, "ms": 60000})
    assert c["phase"] == "HANDOFF" and "budget" in c["result"]
    assert app.resume(c["id"])["left"] == c["left"]


def test_rejected_receipt_mismatch(app, monkeypatch):
    a = proposal(app)
    original = tools.get_action_status

    def wrong(db, c):
        returned = original(db, c)
        returned["receipt"]["site"] = "B"
        return returned

    monkeypatch.setattr(tools, "get_action_status", wrong)
    res = approve(app, a)
    assert (
        res["phase"] == "HANDOFF"
        and "Pickup may already be reserved" in res["result"]
        and count(app) == 1
    )


def test_changed_fee_even_without_version_bump(app):
    a = proposal(app)
    with app.store.open(True) as db:
        db.execute("UPDATE inventory SET fee=250 WHERE site='A'")
    stalled = approve(app, a)
    assert stalled["phase"] == "HANDOFF" and not stalled["reservations"]


def test_auditor_detects_tampering(tmp_path):
    import sqlite3
    from dataclasses import asdict

    from evals.audit import check_db

    path = tmp_path / "trace.db"
    s = DEV[3]
    record = dict(**run_case(s, "fixed", path), policy="fixed")
    check_db(path, record, asdict(s))
    db = sqlite3.connect(path)
    db.execute("UPDATE actions SET receipt='{}' WHERE status='COMMITTED'")
    db.commit()
    db.close()
    with pytest.raises(ValueError):
        check_db(path, record, asdict(s))
