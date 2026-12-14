from datetime import datetime

import pytest
from fastapi.testclient import TestClient

from recovery.api import create_app
from recovery.deadlines import parse_goal
from recovery.domain import PARIS, Conflict, Fixture, Stock, stamp
from recovery.runner import Recovery

GOAL = "Please deliver before 6 PM on Thursday."


@pytest.mark.parametrize(
    ("goal", "wall"),
    [
        (GOAL, "19 18:00"),
        ("I am at work on Thursday at 2pm.", "19 14:00"),
        ("Thursday before 6:00 p.m.", "19 18:00"),
        ("Thursday 18:00", "19 18:00"),
        ("Before this Friday", "20 00:00"),
        ("By the end of Friday", "21 00:00"),
        ("Saturday by noon", "21 12:00"),
        ("Sunday 12:15 am", "22 00:15"),
        ("Mon at 12 PM", "16 12:00"),
        ("Tues 09:45", "17 09:45"),
        ("Wed 4:30 PM", "18 16:30"),
        ("周四下午6点前送达", "19 18:00"),
        ("星期四 下午 六点 前到", "19 18:00"),
        ("礼拜四18：00前收到", "19 18:00"),
        ("这周四下午三点半送达", "19 15:30"),
        ("周三上午九点十五分之前到", "18 09:15"),
        ("周六晚上八点零五分前", "21 20:05"),
        ("周日中午十二点前", "22 12:00"),
        ("周四送达", "20 00:00"),
        ("周四之前送达", "19 00:00"),
        ("周五前必须到", "20 00:00"),
        ("周五当天也行", "21 00:00"),
        ("星期天内", "23 00:00"),
    ],
)
def test_goal_deadline(goal, wall):
    assert datetime.fromisoformat(parse_goal(goal)).astimezone(PARIS).strftime("%d %H:%M") == wall


@pytest.mark.parametrize(
    "goal",
    [
        "As soon as possible",
        "Next Thursday",
        "Thursday afternoon",
        "Tuesday or Friday",
        "Wednesday by midnight",
        "Thursday 18:99",
        "Friday by 25:00",
        "Friday after 4 pm",
        "Thursday 6 to 8 PM",
        "Friday by 6",
        "尽快送到",
        "周四下午",
        "周四或周五",
        "下周四下午6点前",
        "周四25:00",
        "周四18:65",
        "周四6点到8点",
        "周四下午6点以后",
    ],
)
def test_unclear_time_does_not_guess_friday(tmp_path, goal):
    app = Recovery(tmp_path / "orders.db")
    c = app.start(policy="fixed", goal=goal)
    assert c["phase"] == "WAIT_USER" and c["obs"]["deadline"] is None
    assert not c["deadline_info"]["options"]
    with pytest.raises(Conflict):
        app.answer(c["id"], c["revision"], True)
    result = app.answer(c["id"], c["revision"], True, deadline="2026-03-19T15:01")
    assert result["phase"] == "WAIT_APPROVAL"
    assert result["deadline_info"]["label"] == "Before Thursday 15:01"


def test_api_confirmation_preserves_goal_clock_and_audit(tmp_path):
    api = TestClient(create_app(tmp_path / "orders.db"))
    token = api.get("/demo").json()["tokens"]["customer"]

    def post(path, **data):
        return api.post(path, json=data, headers={"Authorization": "Bearer " + token})

    c = post("/cases", policy="fixed", goal=GOAL, scenario="simple").json()
    path = "/cases/" + c["id"]
    assert c["obs"]["deadline"] == "2026-03-19T17:00:00+00:00"
    assert [v["label"] for v in c["deadline_info"]["options"]] == [
        "Before Thursday 18:00",
        "By end of Thursday",
    ]
    assert c["events"][-1]["name"] == "ask_user"
    assert "Before Thursday 18:00" in c["events"][-1]["summary"]
    data = dict(revision=c["revision"], pickup=True)
    for bad in [
        {"friday": True},
        {"deadline": "2026-03-26T18:00"},
        {"deadline": "2026-03-19T18:00:30"},
        {"deadline": "bad"},
    ]:
        assert post(path + "/answers", **data, **bad).status_code == 409
    assert api.get(path).json() == c
    d = post(path + "/answers", **data, deadline=c["deadline_info"]["options"][0]["value"]).json()
    assert d["phase"] == "WAIT_APPROVAL" and d["proposal"]["deadline"] == stamp(19, 18)
    answer = next(e for e in d["events"] if e["name"] == "answer")
    assert answer["data"]["deadline"] == stamp(19, 18)
    assert "Before Thursday 18:00" in answer["summary"]
    assert all("Friday" not in e["summary"] for e in d["events"])
    assert api.get(path).json() == d


def test_exclusive_cutoff_and_revision_on_edit(tmp_path):
    app = Recovery(tmp_path / "orders.db")
    c = app.start(Fixture(stock=(Stock("A", 19, 18), Stock("B", 20, 10))), "fixed", GOAL)
    c = app.answer(c["id"], c["revision"], True, deadline="2026-03-19T18:01")
    assert c["phase"] == "WAIT_APPROVAL"
    b = app.answer(c["id"], c["revision"], True, deadline="2026-03-19T18:00")
    assert b["phase"] == "HANDOFF" and not b["reservations"]
    assert b["obs"]["deadline"] == stamp(19, 18)
    with pytest.raises(Conflict):
        app.approve(c["id"], b["revision"], 1, c["proposal"]["digest"], True)


def test_goals_drive_shipment_check_before_asking(tmp_path):
    app = Recovery(tmp_path / "orders.db")
    fixture = Fixture(packages=("ontime",))
    c = app.start(fixture, "fixed", "Before 10 am Wednesday")
    assert c["phase"] == "WAIT_USER"
    c = app.start(fixture, "fixed", "Before 10:01 am Wednesday")
    assert c["phase"] == "RESOLVED"


def test_guard_binds_exact_deadline_even_if_option_still_fits(tmp_path):
    app = Recovery(tmp_path / "orders.db")
    c = app.start(policy="fixed", goal=GOAL)
    c = app.answer(c["id"], c["revision"], True)
    assert c["proposal"]["deadline"] == stamp(19, 18)
    with app.edit(c["id"]) as (_, state):
        state["obs"]["deadline"] = stamp(19, 19)
    b = app.approve(c["id"], app.state(c["id"])["revision"], 1, c["proposal"]["digest"], True)
    assert b["phase"] == "HANDOFF" and not b["reservations"]
    assert any(e["data"].get("error") == "CONSTRAINT" for e in b["events"])
