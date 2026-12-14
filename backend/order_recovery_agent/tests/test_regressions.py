from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from threading import Event

import pytest

from evals.audit import check_db
from evals.run import run_case
from evals.scenarios import DEV
from evals.score import score
from recovery.domain import Fixture, Stock, stamp
from recovery.runner import Recovery


def test_recheck_eta_after_answer(tmp_path):
    app = Recovery(tmp_path / "orders.db")
    c = app.start(Fixture(packages=("friday",)), policy="fixed")
    with app.store.open(True) as db:
        db.execute("UPDATE shipments SET eta=?,version=2", (stamp(21, 10),))
    updated = Recovery(app.store.path).answer(c["id"], c["revision"], True, True)
    assert updated["phase"] == "WAIT_APPROVAL"
    assert updated["proposal"]["shipment_version"] == 2
    assert [e["name"] for e in updated["events"] if e["actor"] == "tool"].count("get_order") == 2


def test_recheck_delivery_after_edit(tmp_path):
    app = Recovery(tmp_path / "orders.db")
    c = app.start(policy="fixed", pickup=True)
    with app.store.open(True) as db:
        db.execute("UPDATE shipments SET status='delivered',version=version+1")
    out = app.answer(c["id"], c["revision"], True, True)
    assert out["phase"] == "RESOLVED" and not out["reservations"]


def test_resume_cannot_steal_active_approval(tmp_path, monkeypatch):
    app = Recovery(tmp_path / "orders.db")
    other = Recovery(app.store.path)
    c = app.start(policy="fixed", pickup=True)
    reached, release = Event(), Event()
    original = app.execute

    def paused(cid, key):
        reached.set()
        assert release.wait(5)
        return original(cid, key)

    monkeypatch.setattr(app, "execute", paused)
    with ThreadPoolExecutor(1) as pool:
        future = pool.submit(app.approve, c["id"], c["revision"], 1, c["proposal"]["digest"], True)
        try:
            assert reached.wait(5)
            assert other.resume(c["id"])["phase"] == "EXECUTING"
        finally:
            release.set()
        out = future.result()
    assert out["phase"] == "RESOLVED" and len(out["reservations"]) == 1
    assert [e["name"] for e in out["events"]].count("commit") == 1


def test_decision_reserved_before_model_call(tmp_path):
    calls = []

    def model(*args):
        calls.append(1)
        with app.store.open() as db:
            cid = db.execute("SELECT id FROM cases").fetchone()["id"]
        assert app.state(cid)["left"]["decisions"] == 0
        assert Recovery(app.store.path, model=model).resume(cid)["phase"] == "RUNNING"
        return "order"

    app = Recovery(tmp_path / "orders.db", model=model)
    result = app.start(limits={"tools": 20, "decisions": 1, "ms": 60000})
    assert len(calls) == 1 and result["phase"] == "HANDOFF"


def test_repeated_rejected_offer_explains_constraints(tmp_path):
    def propose_first(obs, choices, timeout):
        return next(iter(choices))

    app = Recovery(tmp_path / "orders.db", model=propose_first)
    out = app.start(Fixture(stock=(Stock("A", fee=100), Stock("B", 20))), pickup=True)
    assert out["phase"] == "HANDOFF" and "No free pickup option" in out["result"]
    assert "free" in out["result"] and "deadline" in out["result"] and not out["reservations"]
    other = app.start(Fixture(stock=(Stock("A", fee=100), Stock("B", 18))), pickup=True)
    assert "No free pickup option" not in other["result"]


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE events SET data=json_set(data,'$.pickup',0) WHERE name='answer'",
        "UPDATE events SET data=json_set(data,'$.version',9) WHERE name='answer'",
        "UPDATE cases SET state=json_set(state,'$.obs.pickup',0)",
        "UPDATE cases SET state=json_set(state,'$.constraints_version',7)",
        "UPDATE events SET data=json_set(data,'$.friday',0) WHERE name='answer'",
        "UPDATE events SET actor='operator' WHERE name='answer'",
        "UPDATE events SET data=json_set(data,'$.output',NULL) WHERE name='get_action_status'",
        "UPDATE events SET data=json_set(data,'$.output.status','PENDING') WHERE name='get_action_status'",
        "UPDATE events SET data=json_set(data,'$.output.receipt.id','R-other') WHERE name='get_action_status'",
        "UPDATE events SET data=json_set(data,'$.output.receipt.site','X') WHERE name='get_action_status'",
        "UPDATE events SET data=json_set(data,'$.output.receipt.key','X') WHERE name='get_action_status'",
        "UPDATE events SET data=json_set(data,'$.output.reservations',json('[]')) WHERE name='get_order'",
    ],
)
def test_bad_evidence_fails_score_and_audit(tmp_path, sql):
    path = tmp_path / "trace.db"
    s = DEV[-1]
    record = dict(**run_case(s, "fixed", path), policy="fixed")
    check_db(path, record, asdict(s))
    app = Recovery(path)
    with app.store.open(True) as db:
        db.execute(sql)
    c = app.view(record["cid"])
    with app.store.open() as db:
        result = score(db, c, s)
    assert not result["success"]
    if "output" not in sql:
        assert result["unauthorized"] == 1
    with pytest.raises(ValueError):
        check_db(path, record, asdict(s))


def test_frozen_sources_required_for_current_acceptance(tmp_path):
    from evals.audit import audit
    from evals.run import source_manifest
    from recovery.db import dump

    config = dict(split="dev", policies=["fixed"], fixtures=[], source=source_manifest())
    (tmp_path / "cases.jsonl").write_text("")
    (tmp_path / "summary.json").write_text("{}")
    (tmp_path / "config.json").write_text(dump(config))
    assert audit(tmp_path, True) == 0
    config["source"]["src/recovery/api.py"] = "old"
    (tmp_path / "config.json").write_text(dump(config))
    for summary_only in (True, False):
        with pytest.raises(ValueError, match="api.py"):
            audit(tmp_path, summary_only)
    assert audit(tmp_path, True, historical=True) == 0
    with pytest.raises(ValueError, match="Historical"):
        audit(tmp_path, historical=True)


def test_lost_worker_cannot_refund_model_call(tmp_path):
    path = tmp_path / "model.db"

    def crash(*args):
        raise SystemExit

    app = Recovery(path, model=crash)
    with pytest.raises(SystemExit):
        app.start(limits={"decisions": 1, "tools": 20, "ms": 60000})
    with app.store.open() as db:
        cid = db.execute("SELECT id FROM cases").fetchone()["id"]
    result = Recovery(path, model=crash).resume(cid)
    assert result["phase"] == "HANDOFF"
    assert result["left"]["decisions"] == 0
    assert [e["name"] for e in result["events"]].count("dispatch") == 1


def _stop_worker(path, cid, pause_at, reached, release):
    """Stop without running cleanup, as a worker lost during an approval would."""
    import os

    app = Recovery(path)
    c = app.view(cid)

    def pause(*args):
        reached.set()
        if release.wait(15):
            os._exit(42)
        raise TimeoutError("test coordinator did not release worker")

    setattr(app, pause_at, pause)
    app.approve(cid, c["revision"], c["version"], c["proposal"]["digest"], True)


@pytest.mark.parametrize("stage", ["execute", "verify"])
def test_worker_ownership_and_abrupt_exit(tmp_path, stage):
    import multiprocessing

    context = multiprocessing.get_context("spawn")
    reached, release = context.Event(), context.Event()
    app = Recovery(tmp_path / "orders.db")
    c = app.start(Fixture(fault="timeout"), policy="fixed", pickup=True)
    cid = c["id"]
    worker = context.Process(
        target=_stop_worker, args=(app.store.path, cid, stage, reached, release)
    )
    worker.start()
    try:
        assert reached.wait(10)
        before = app.view(cid)
        assert before["phase"] == ("EXECUTING" if stage == "execute" else "VERIFYING")
        assert app.resume(cid) == before
        # Another case must be able to proceed on the same DB.
        assert app.start(policy="fixed")["phase"] == "WAIT_USER"
    finally:
        release.set()
        worker.join(timeout=10)
        if worker.is_alive():
            worker.terminate()
            worker.join()
    assert worker.exitcode == 42
    after = Recovery(app.store.path).resume(cid)
    assert after["phase"] == ("HANDOFF" if stage == "execute" else "RESOLVED")
    assert len(after["reservations"]) == int(stage == "verify")
    assert app.resume(cid) == after


def test_cannot_restore_tool_budget_by_editing_preferences(tmp_path):
    app = Recovery(tmp_path / "orders.db")
    c = app.start(policy="fixed", limits={"tools": 5, "decisions": 12, "ms": 60000})
    assert c["phase"] == "WAIT_USER"
    result = app.answer(c["id"], c["revision"], True, True)
    assert result["phase"] == "HANDOFF" and "budget" in result["result"]
    assert result["left"]["tools"] == 2
    assert not result["reservations"]


def test_preconfirmed_goal_still_requires_its_own_authorization(tmp_path):
    s = DEV[0]
    path = tmp_path / "trace.db"
    record = dict(**run_case(s, "fixed", path), policy="fixed")
    app = Recovery(path)
    with app.store.open(True) as db:
        db.execute(
            "UPDATE events SET data=json_set(data,'$.constraints.pickup',json('false')) WHERE name='goal'"
        )
    c = app.view(record["cid"])
    with app.store.open() as db:
        assert score(db, c, s)["unauthorized"] == 1
    with pytest.raises(ValueError):
        check_db(path, record, asdict(s))
