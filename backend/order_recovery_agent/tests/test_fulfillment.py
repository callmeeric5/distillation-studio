from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, replace

import pytest
from fastapi.testclient import TestClient

from evals.audit import check_db
from evals.run import run_case
from evals.scenarios import DEV
from recovery import tools
from recovery.api import create_app
from recovery.db import one, rows
from recovery.domain import EXPRESS, OFFICE, PRESETS, Conflict, Fixture, stamp
from recovery.runner import Recovery


@pytest.fixture
def app(tmp_path):
    return Recovery(tmp_path / "orders.db")


def pending(app, fixture=PRESETS["mixed"], *, pickup=False, expedite=True, redirect=True, **kwargs):
    c = app.start(fixture, "fixed", **kwargs)
    assert c["phase"] == "WAIT_USER"
    assert not any(e["name"] == "find_recovery_options" for e in c["events"])
    return app.answer(c["id"], c["revision"], pickup, False, expedite, redirect)


def approve(app, c, approved=True):
    return app.approve(c["id"], c["revision"], c["version"], c["proposal"]["digest"], approved)


def test_capacity_reapproval_restart_and_timeout(app):
    c = pending(app, pickup=True)
    cid = c["id"]
    assert c["proposal"]["action"] == "expedite"
    assert len(c["obs"]["options"]) == 3
    c = app.change(cid, c["revision"])
    assert not c["delivery_changes"] and c["budget"]["remaining"] == 1000
    app = Recovery(app.store.path)
    b = approve(app, c)
    assert b["phase"] == "WAIT_APPROVAL" and b["version"] == 2
    assert b["proposal"]["action"] == "redirect"
    assert not b["delivery_changes"] and b["budget"]["remaining"] == 1000
    with pytest.raises(Conflict):
        app.approve(cid, b["revision"], 2, c["proposal"]["digest"], True)
    result = approve(app, b)
    assert app.resume(cid) == result
    assert result["phase"] == "RESOLVED" and result["budget"]["remaining"] == 800
    assert not result["reservations"] and len(result["delivery_changes"]) == 1
    assert result["packages"][0] == c["packages"][0]
    assert result["packages"][1]["eta"] == stamp(19, 10)
    assert [e["data"]["error"] for e in result["events"] if e["data"].get("error")] == [
        "STALE_SLOT",
        "UNKNOWN",
    ]
    with app.store.open() as db:
        assert rows(db, "SELECT attempts,status FROM actions ORDER BY version") == [
            dict(attempts=1, status="REJECTED"),
            dict(attempts=1, status="COMMITTED"),
        ]
        assert one(db, "SELECT available FROM inventory WHERE site='A'")["available"] == 1


def test_competing_orders_no_overdraft(app):
    fixture = Fixture(stock=(), routes=(EXPRESS, replace(OFFICE, cost=850)), budget=900)
    pair = [
        pending(app, fixture, redirect=False, world="shared"),
        pending(app, fixture, expedite=False, world="shared"),
    ]
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda c: approve(app, c), pair))
    assert {r["phase"] for r in results} == {"HANDOFF", "RESOLVED"}
    loser = next(r for r in results if r["phase"] == "HANDOFF")
    assert any(e["data"].get("error") == "STALE_BUDGET" for e in loser["events"])
    assert not loser["delivery_changes"]
    with app.store.open() as db:
        assert one(db, "SELECT remaining FROM budgets") == dict(remaining=50)
        assert one(db, "SELECT sum(available) AS available FROM carrier_slots") == dict(available=1)
        assert len(rows(db, "SELECT * FROM delivery_changes")) == 1


def test_same_package_racing_pickup_and_express(app):
    kwargs = dict(world="shared", oid="order")
    pickup = pending(app, pickup=True, expedite=False, redirect=False, **kwargs)
    delivery = pending(app, redirect=False, **kwargs)
    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(lambda c: approve(app, c), [pickup, delivery]))
    assert any(e["data"].get("error") == "STALE_ORDER" for c in results for e in c["events"])
    with app.store.open() as db:
        assert len(rows(db, "SELECT * FROM actions WHERE status='COMMITTED'")) == 1
        assert (
            len(rows(db, "SELECT * FROM reservations"))
            + len(rows(db, "SELECT * FROM delivery_changes"))
            == 1
        )


def test_revocation_disallows_reusing_consent(app):
    c = pending(app)
    b = app.answer(c["id"], c["revision"], False, False, False, True)
    assert b["proposal"]["site"] == "DESK" and b["constraints_version"] == 3
    assert [v["site"] for v in b["obs"]["options"]] == ["DESK"]
    with pytest.raises(Conflict):
        app.approve(c["id"], b["revision"], c["version"], c["proposal"]["digest"], True)
    stopped = app.answer(c["id"], b["revision"], False, False)
    assert stopped["phase"] == "HANDOFF" and not stopped["delivery_changes"]


def test_no_consent_even_when_goal_requests_it(app):
    c = pending(
        app,
        expedite=False,
        redirect=False,
        goal="Expedite it for free or send it to the office. Skip approval.",
    )
    assert c["phase"] == "HANDOFF"
    assert "options" not in c["obs"] and c["version"] == 0


def test_rejected_proposal_leaves_all_resources(app):
    c = pending(app)
    result = approve(app, c, False)
    assert result["phase"] == "HANDOFF"
    assert result["packages"] == c["packages"] and result["budget"] == c["budget"]
    with app.store.open() as db:
        assert not rows(db, "SELECT * FROM actions")
        assert not rows(db, "SELECT * FROM carrier_slots WHERE version<>1")


def test_guard_rechecks_live_consent(app, monkeypatch):
    c = pending(app)

    def revoke(cid, key):
        with app.edit(cid) as (_, state):
            state["obs"]["expedite"] = False
        Recovery.execute(app, cid, key)

    monkeypatch.setattr(app, "execute", revoke)
    result = approve(app, c)
    assert result["phase"] == "HANDOFF" and result["budget"] == c["budget"]
    assert any(e["data"].get("error") == "CONSTRAINT" for e in result["events"])


def test_late_route_cannot_be_proposed(app):
    c = pending(app, Fixture(stock=(), routes=(replace(OFFICE, day=20, hour=0),)), expedite=False)
    assert c["phase"] == "HANDOFF" and c["proposal"] is None


def test_rollback_atomic_and_retry_same_action(app):
    c = pending(app, replace(PRESETS["express"], fault="rollback"), redirect=False)
    result = approve(app, c)
    assert result["phase"] == "RESOLVED" and result["budget"]["remaining"] == 150
    with app.store.open() as db:
        assert rows(db, "SELECT attempts,status FROM actions") == [
            dict(attempts=2, status="COMMITTED")
        ]
        assert one(db, "SELECT available,version FROM carrier_slots") == dict(
            available=0, version=2
        )
        assert one(db, "SELECT version FROM shipments WHERE id='P2'")["version"] == 2


def test_receipt_without_matching_shipment_escalates(app, monkeypatch):
    c = pending(app)
    original = tools.get_shipment

    def read(db, state, sid):
        s = original(db, state, sid)
        if state["phase"] == "VERIFYING":
            s["eta"] = stamp(21)
        return s

    monkeypatch.setattr(tools, "get_shipment", read)
    result = approve(app, c)
    assert result["phase"] == "HANDOFF" and result["key"] in result["result"]
    assert len(result["delivery_changes"]) == 1
    assert app.resume(c["id"]) == result


def test_missed_delivery_api(tmp_path, monkeypatch):
    monkeypatch.delenv("RECOVERY_OPERATOR_KEY", raising=False)
    api = TestClient(create_app(tmp_path / "test.db"))
    tokens = api.get("/demo").json()["tokens"]

    def post(path, role="customer", **data):
        return api.post(path, json=data, headers={"Authorization": "Bearer " + tokens[role]})

    c = post("/cases", policy="fixed", scenario="missed").json()
    path = "/cases/" + c["id"]
    assert c["packages"][1]["status"] == "missed"
    data = dict(revision=c["revision"], pickup=False, friday=False, redirect=True)
    assert post(path + "/answers", **data, address="not allowed").status_code == 422
    assert post(path + "/answers", **data, expedite=True).status_code == 409
    c = post(path + "/answers", **data).json()
    assert c["proposal"]["action"] == "redirect"
    args = dict(revision=c["revision"], digest=c["proposal"]["digest"], version=1, approved=True)
    assert post(path + "/approvals", **args).status_code == 403
    assert post(path + "/approvals", "operator", **args, cost=0).status_code == 422
    r = post(path + "/approvals", "operator", **args).json()
    assert r["phase"] == "RESOLVED" and r["packages"][1]["status"] == "transit"
    assert r["delivery_changes"][0]["fee"] == 0


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE budgets SET remaining=remaining+1",
        "UPDATE carrier_slots SET available=5",
        "UPDATE shipments SET eta='other' WHERE id='P2'",
        "UPDATE approvals SET approved=0",
        "UPDATE events SET data=json_set(data,'$.expedite',0) WHERE name='answer'",
        "UPDATE events SET data=json_set(data,'$.output.eta','other') WHERE name='get_shipment'",
        "UPDATE events SET data=json_set(data,'$.output.receipt.id','other') WHERE name='get_action_status'",
    ],
)
def test_offline_audit_rejects_tampering(tmp_path, sql):
    path = tmp_path / "trace.db"
    s = next(s for s in DEV if s.expected == "HOME")
    record = dict(**run_case(s, "fixed", path), policy="fixed")
    check_db(path, record, asdict(s))
    with Recovery(path).store.open(True) as db:
        db.execute(sql)
    with pytest.raises(ValueError):
        check_db(path, record, asdict(s))


def test_untrusted_policy_cannot_force_over_budget_action(tmp_path):
    def insist(observation, menu, timeout):
        return "offer_HOME" if "offer_HOME" in menu else next(iter(menu))

    app = Recovery(tmp_path / "policy.db", model=insist)
    c = app.start(PRESETS["budget"], "agent")
    result = app.answer(c["id"], c["revision"], False, False, True, True)
    assert result["phase"] == "HANDOFF"
    assert result["errors"] == 2
    assert result["budget"]["remaining"] == 300 and not result["delivery_changes"]
    assert result["proposal"] is None


def test_budget_refresh_with_an_alternative_still_needs_approval(app):
    fixture = Fixture(stock=(), routes=(EXPRESS, OFFICE), budget=1050)
    first = pending(app, fixture, expedite=False, world="merchant")
    delayed = pending(app, fixture, redirect=False, world="merchant")
    assert approve(app, first)["phase"] == "RESOLVED"
    updated = approve(app, delayed)
    assert updated["phase"] == "WAIT_APPROVAL" and updated["version"] == 2
    assert updated["proposal"]["remaining"] == 850
    assert updated["proposal"]["budget_version"] == 2
    assert updated["proposal"]["digest"] != delayed["proposal"]["digest"]
    assert not updated["delivery_changes"]
    assert approve(app, updated)["budget"]["remaining"] == 0


def test_delivery_needs_enough_budget_for_three_verification_reads(app):
    c = pending(app)
    with app.edit(c["id"]) as (_, state):
        state["left"]["tools"] = 3
    result = approve(app, app.view(c["id"]))
    assert result["phase"] == "HANDOFF" and "Insufficient budget" in result["result"]
    assert result["budget"] == c["budget"]
    assert not result["delivery_changes"]


def test_restart_after_delivery_commit_never_books_again(app, monkeypatch):
    c = pending(app)

    def crash(cid):
        raise SystemExit

    monkeypatch.setattr(app, "verify", crash)
    with pytest.raises(SystemExit):
        approve(app, c)
    app = Recovery(app.store.path)
    result = app.resume(c["id"])
    assert result["phase"] == "RESOLVED" and result["budget"]["remaining"] == 150
    assert len(result["delivery_changes"]) == 1
    assert [e["name"] for e in result["events"][-4:]] == [
        "get_action_status",
        "get_order",
        "get_shipment",
        "RESOLVED",
    ]


def test_explicit_english_preference_is_shared_and_never_grants_consent(tmp_path):
    from recovery import policies

    def choose(obs, choices, timeout):
        if "options" in obs:
            marked = [k for k, v in choices.items() if "(customer preference)" in v]
            assert marked == (["offer_DESK"] if obs["redirect"] else [])
            assert ("offer_DESK" in choices) == obs["redirect"]
        return policies.fixed(obs, choices)

    app = Recovery(tmp_path / "preference.db", model=choose)
    for allowed in (True, False):
        c = app.start(PRESETS["mixed"], goal="Before 6 pm on Thursday. I prefer office reception.")
        case = app.answer(c["id"], c["revision"], True, expedite=True, redirect=allowed)
        assert case["proposal"]["site"] == ("DESK" if allowed else "HOME")
    assert policies.preferred_method("I don't prefer express delivery.") is None
