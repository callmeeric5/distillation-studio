import json
import secrets
from pathlib import Path

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.order_recovery_agent.src.recovery.domain import PRESETS

from . import service
from .router import router


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as browser:
        browser.headers["Authorization"] = "Bearer " + secrets.token_hex(32)
        yield browser


def post(client, path, **body):
    response = client.post(path, json=body)
    assert response.is_success, response.text
    assert response.headers["cache-control"] == "no-store"
    return response.json()


def answer(client, case):
    return post(
        client,
        f"/cases/{case['id']}/answers",
        pickup=True,
        revision=case["revision"],
        deadline=case["deadline"]["options"][0]["value"],
        **{key: True for key in case["services"]},
    )


def approval(case):
    proposal = case["proposal"]
    return {
        "revision": case["revision"],
        "version": proposal["version"],
        "digest": proposal["digest"],
        "approved": True,
    }


@pytest.mark.parametrize("scenario", PRESETS)
def test_presets(client, scenario):
    assert set(client.get("/config").json()["scenarios"]) == PRESETS.keys()
    case = post(client, "/cases", scenario=scenario)
    assert case["phase"] == "WAIT_USER"
    assert case["deadline"]["label"] == "Before Thursday 18:00"
    case = answer(client, case)
    if scenario == "none":
        assert case["phase"] == "HANDOFF"
        assert not any(option["eligible"] for option in case["options"])
    else:
        assert case["phase"] == "WAIT_APPROVAL"
        result = post(client, f"/cases/{case['id']}/approvals", **approval(case))
        assert result["phase"] == "RESOLVED"
        assert sum(bool(p["receipt"]) for p in result["packages"]) == 1


def test_replan_timeout_and_verify(client):
    case = answer(client, post(client, "/cases"))
    path = "/cases/" + case["id"]
    assert case["proposal"]["action"] == "redirect"
    assert case["change"] == "capacity" and len(case["options"]) == 3
    changed = post(client, path + "/change", revision=case["revision"])
    assert changed["stale"]
    assert client.post(path + "/approvals", json=approval(case)).status_code == 409
    updated = post(client, path + "/approvals", **approval(changed))
    assert updated["remaining"] == 1000 and updated["proposal"]["version"] == 2
    assert updated["proposal"]["action"] == "expedite"
    result = post(client, path + "/approvals", **approval(updated))
    assert post(client, path + "/resume") == result == client.get(path).json()
    assert result["remaining"] == 150
    assert [e["data"]["error"] for e in result["events"] if "error" in e["data"]] == [
        "STALE_SLOT",
        "UNKNOWN",
    ]


def test_isolated_session_and_cleanup(client):
    case = post(client, "/cases")
    token = client.headers["authorization"].split()[1]
    path = "/cases/" + case["id"]
    assert client.get(path, headers={"Authorization": ""}).status_code == 401
    assert (
        client.get(path, headers={"Authorization": "Bearer " + secrets.token_hex(32)}).status_code
        == 404
    )
    session = service._sessions[token]
    folder = Path(session.directory.name)
    session.last_used -= 3601
    service.cleanup()
    assert not folder.exists() and client.get(path).status_code == 404


@pytest.mark.parametrize("provider", ["qwen", "deepseek"])
def test_model_menu_and_key(client, monkeypatch, provider):
    calls = []
    secret = "test-key-not-for-storage"
    if provider == "deepseek":
        assert client.post("/cases", json={"policy": provider}).status_code == 400
        client.headers["X-DeepSeek-Key"] = secret

    def fake_request(self, request):
        url = str(request.url)
        headers = request.headers
        body = json.loads(request.content)
        calls.append(url)
        assert secret not in str(body)
        if provider == "qwen":
            assert url.endswith("/select-function") and "Authorization" not in headers
            assert body["function_names"][0] == "A"
            payload = {"name": "A"}
        else:
            assert url == "https://api.deepseek.com/chat/completions"
            assert headers["Authorization"] == "Bearer " + secret
            assert body["response_format"]["type"] == "json_object"
            choices = ["order", "track_P1", "track_P2", "ask", "find", "offer_DESK"]
            payload = {
                "choices": [
                    {"message": {"content": '{"choice":"' + choices[len(calls) - 1] + '"}'}}
                ]
            }
        return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.HTTPTransport, "handle_request", fake_request)
    case = answer(client, post(client, "/cases", policy=provider))
    assert case["phase"] == "WAIT_APPROVAL"
    # Qwen ranks packages and delivery options. Mandatory actions are local.
    assert len(calls) == (2 if provider == "qwen" else 6)
    assert case["proposal"]["action"] == "redirect"
    if provider == "qwen":
        assert [e["actor"] for e in case["events"] if e["name"] == "decision"] == [
            "workflow",
            "qwen",
            "workflow",
            "workflow",
            "workflow",
            "qwen",
        ]
    assert secret not in json.dumps(case)
    folder = service._sessions[client.headers["authorization"].split()[1]].directory.name
    assert secret.encode() not in (Path(folder) / "orders.sqlite3").read_bytes()


def test_invalid_and_offline(client, monkeypatch):
    def offline(*args, **kwargs):
        raise httpx.ConnectError("private details")

    monkeypatch.setattr(service, "select_qwen", offline)
    case = post(client, "/cases", policy="qwen")
    assert case["phase"] == "HANDOFF" and "unavailable" in case["result"]
    assert "private details" not in str(case)
    monkeypatch.setattr(service, "select_qwen", lambda *args: "untrusted")
    assert "invalid menu" in post(client, "/cases", policy="qwen")["result"]
    with service.SLOTS["qwen"]:
        assert client.post("/cases", json={"policy": "qwen"}).status_code == 429
        assert post(client, "/cases")["phase"] == "WAIT_USER"


def simulate(client, name, handling="automatic"):
    item = client.get("/config").json()["examples"][name]
    return post(
        client,
        "/cases",
        example=name,
        handling=handling,
        goal=item["goal"],
        scenario=item["scenario"],
    )


@pytest.mark.parametrize(
    ("name", "phase"),
    [
        ("office", "RESOLVED"),
        ("home", "RESOLVED"),
        ("pickup", "RESOLVED"),
        ("budget", "RESOLVED"),
        ("cutoff", "RESOLVED"),
        ("stock", "HANDOFF"),
        ("tracking", "RESOLVED"),
        ("unclear", "WAIT_USER"),
        ("flexible", "WAIT_USER"),
        ("missing", "HANDOFF"),
        ("damage", "HANDOFF"),
        ("refund", "HANDOFF"),
        ("address", "HANDOFF"),
    ],
)
def test_customer_journeys(client, name, phase):
    c = simulate(client, name)
    assert c["phase"] == phase
    changed = phase == "RESOLVED" and name != "tracking"
    assert sum(bool(pkg["receipt"]) for pkg in c["packages"]) == int(changed)
    assert sum(e["name"] == "approval" for e in c["events"]) == int(changed)
    if name == "tracking":
        assert "P1" in c["result"] and "P2" in c["result"]
    if name == "budget":
        assert "over budget" in c["explanation"]
    if name == "cutoff":
        assert "too late" in c["explanation"]


def test_confirm_preference_once(client):
    c = post(client, "/cases", handling="automatic", goal="周四下午六点前送达，优先公司前台")
    assert c["preferred"] == "redirect" and c["phase"] == "WAIT_USER"
    path = "/cases/" + c["id"] + "/answers"
    body = {
        "revision": c["revision"],
        "deadline": c["deadline"]["local"],
        "expedite": True,
        "redirect": True,
        "pickup": False,
        "preferred": "reserve_inventory",
    }
    assert client.post(path, json=body).status_code == 409
    body["pickup"] = True
    result = post(client, path, **body)
    assert result["phase"] == "RESOLVED" and result["preferred"] == "reserve_inventory"
    assert result["proposal"]["action"] == "reserve_inventory"
    assert client.post(path, json=body).status_code == 409


@pytest.mark.parametrize("extend", [True, False])
def test_later_deadline_requires_customer_consent(client, extend):
    c = simulate(client, "flexible")
    assert c["alternative"] and c["proposal"] is None
    cutoff = "2026-03-19T12:00" if extend else c["deadline"]["local"]
    result = post(
        client,
        "/cases/" + c["id"] + "/answers",
        revision=c["revision"],
        pickup=False,
        expedite=True,
        deadline=cutoff,
    )
    assert result["phase"] == ("RESOLVED" if extend else "HANDOFF")
    assert result["remaining"] == (150 if extend else 1000)


def test_review_and_explicit_rejection(client):
    c = simulate(client, "office", "review")
    assert c["phase"] == "WAIT_APPROVAL" and c["remaining"] == 1000
    body = approval(c)
    body["approved"] = False
    result = post(client, "/cases/" + c["id"] + "/approvals", **body)
    assert result["phase"] == "HANDOFF" and result["remaining"] == 1000
