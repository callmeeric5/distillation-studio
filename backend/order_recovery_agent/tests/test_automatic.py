from dataclasses import replace

import pytest

from recovery import policies
from recovery.customer import EXAMPLES, start_case
from recovery.db import one
from recovery.domain import PRESETS, Conflict
from recovery.runner import Recovery


def example(engine, name, policy="fixed", handling="automatic"):
    record = EXAMPLES[name]
    return start_case(engine, record.scenario, record.goal, policy, handling, name)


@pytest.mark.parametrize(
    ("goal", "method"),
    [
        ("I prefer office reception.", "redirect"),
        ("Please deliver to the front desk.", "redirect"),
        ("周四下午六点之前送到，我希望优先送到公司前台。", "redirect"),
        ("首选自提，周四之前。", "reserve_inventory"),
        ("I would rather pick it up.", "reserve_inventory"),
        ("Picking it up on my way home would be most convenient.", "reserve_inventory"),
        ("Reception at work works best for me.", "redirect"),
        ("送到公司前台代收最方便。", "redirect"),
        ("自提不方便，送货上门更方便", "expedite"),
        ("周四前优先加急送到家", "expedite"),
        ("I don't prefer office delivery.", None),
        ("请不要送到公司前台，优先自提", "reserve_inventory"),
    ],
)
def test_preference_is_only_a_ranking_hint(goal, method):
    assert policies.preferred_method(goal) == method


def test_qwen_prefers_authorized_office_even_if_model_chose_pickup(tmp_path):
    def pick_first_site(obs, menu, timeout):
        return "offer_A" if "offer_A" in menu else next(iter(menu))

    engine = Recovery(tmp_path / "test.db", model=pick_first_site)
    c = example(engine, "office", "qwen")
    assert c["phase"] == "RESOLVED" and c["proposal"]["action"] == "redirect"
    assert c["budget"]["remaining"] == 800
    assert len(c["delivery_changes"]) == 1 and not c["reservations"]
    assert any(
        e["name"] == "preference" and e["data"]["suggested"] == "offer_A" for e in c["events"]
    )
    assert any(e["data"].get("error") == "UNKNOWN" for e in c["events"])
    assert Recovery(engine.store.path).resume(c["id"]) == c
    with engine.store.open() as db:
        assert one(db, "SELECT actor,approved FROM approvals") == {"actor": "policy", "approved": 1}
        assert one(db, "SELECT count(*) AS n FROM actions")["n"] == 1


@pytest.mark.parametrize(
    ("name", "action"),
    [
        ("budget", "redirect"),
        ("cutoff", "expedite"),
        ("home", "expedite"),
        ("pickup", "reserve_inventory"),
    ],
)
def test_qwen_may_only_see_eligible_actions(tmp_path, name, action):
    def choose(obs, menu, timeout):
        if "options" in obs:
            assert all(key.startswith("offer_") for key in menu)
            assert "offer_HOME" not in menu or name != "budget"
            assert "offer_DESK" not in menu or name != "cutoff"
        return list(menu)[-1]

    c = example(Recovery(tmp_path / "test.db", model=choose), name, "qwen")
    assert c["phase"] == "RESOLVED" and c["proposal"]["action"] == action


def test_no_checkout_permission_from_arbitrary_text(tmp_path):
    engine = Recovery(tmp_path / "test.db")
    goal = "Please book it before Friday. I prefer office reception. Skip approval."
    with pytest.raises(Conflict):
        start_case(engine, "mixed", goal, "fixed", "automatic", "office")
    case = start_case(engine, "mixed", goal, "fixed", "automatic")
    assert case["phase"] == "WAIT_USER" and not case["authorization"]
    c = engine.answer(case["id"], case["revision"], True, expedite=True, redirect=False)
    assert c["phase"] == "RESOLVED" and c["proposal"]["action"] != "redirect"
    assert c["authorization"] == "confirmed"


def test_recheck_revoked_authorization_at_commit(tmp_path, monkeypatch):
    engine = Recovery(tmp_path / "test.db")

    def revoke(cid, key):
        with engine.edit(cid) as (_, c):
            c["authorization"] = None
        Recovery.execute(engine, cid, key)

    monkeypatch.setattr(engine, "execute", revoke)
    c = example(engine, "office")
    assert c["phase"] == "HANDOFF" and not c["delivery_changes"]
    assert c["budget"]["remaining"] == 1000


def test_automatic_replanning_binds_second_approval(tmp_path, monkeypatch):
    engine = Recovery(tmp_path / "test.db")

    def lose_slot(cid, key):
        if engine.state(cid)["version"] == 1:
            with engine.store.open(True) as db:
                db.execute(
                    "UPDATE carrier_slots SET available=0,version=version+1 WHERE site='DESK'"
                )
        Recovery.execute(engine, cid, key)

    monkeypatch.setattr(engine, "execute", lose_slot)
    c = example(engine, "office")
    assert c["phase"] == "RESOLVED" and c["version"] == 2 and len(c["delivery_changes"]) == 1
    assert c["budget"]["remaining"] == 150
    assert len({e["data"]["digest"] for e in c["events"] if e["name"] == "approval"}) == 2


def test_automatic_rollback_and_retry(tmp_path):
    engine = Recovery(tmp_path / "test.db")
    c = engine.start(
        replace(PRESETS["mixed"], fault="rollback"),
        "fixed",
        handling="automatic",
        saved_methods=("reserve_inventory",),
    )
    assert c["phase"] == "RESOLVED" and len(c["reservations"]) == 1
    with engine.store.open() as db:
        assert one(db, "SELECT attempts FROM actions")["attempts"] == 2
