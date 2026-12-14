from fastapi.testclient import TestClient

from recovery.api import create_app


def test_api_flow(tmp_path, monkeypatch):
    monkeypatch.delenv("RECOVERY_OPERATOR_KEY", raising=False)
    client = TestClient(create_app(tmp_path / "demo.db"))
    tokens = client.get("/demo").json()["tokens"]

    def post(path, role="customer", **data):
        return client.post(path, headers={"Authorization": "Bearer " + tokens[role]}, json=data)

    c = post("/cases", policy="fixed").json()
    path = "/cases/" + c["id"]
    assert client.get(path).json() == c
    assert (
        post(
            path + "/answers",
            revision=c["revision"],
            pickup=True,
            friday=True,
            role_override="operator",
        ).status_code
        == 422
    )
    a = post(path + "/answers", revision=c["revision"], pickup=True, friday=True).json()
    a = post("/demo/" + c["id"] + "/stock-change", "simulator", revision=a["revision"]).json()

    def data(c):
        return dict(
            version=c["version"],
            digest=c["proposal"]["digest"],
            approved=True,
            revision=c["revision"],
        )

    assert post(path + "/approvals", **data(a)).status_code == 403
    assert post(path + "/approvals", "operator", **data(a), site="B").status_code == 422
    b = post(path + "/approvals", "operator", **data(a)).json()
    assert post(path + "/approvals", "operator", **data(a)).status_code == 409
    final = post(path + "/approvals", "operator", **data(b)).json()
    assert len(final["reservations"]) == 1 and final["reservations"][0]["site"] == "B"
    assert post(path + "/resume").json() == final
    assert client.get("/cases/unknown").status_code == 404


def test_operator_secret(tmp_path, monkeypatch):
    monkeypatch.setenv("RECOVERY_OPERATOR_KEY", "private")
    client = TestClient(create_app(tmp_path / "demo.db"))
    assert "operator" not in client.get("/demo").json()["tokens"]
    assert client.post("/cases", json={}).status_code == 403


def test_english_workflow_from_goal_to_receipt(tmp_path, monkeypatch):
    monkeypatch.delenv("RECOVERY_OPERATOR_KEY", raising=False)
    client = TestClient(create_app(tmp_path / "english.db"))
    settings = client.get("/demo").json()
    assert "before Friday" in settings["goal"]
    assert '<html lang="en-GB"' in client.get("/").text

    def post(path, role="customer", **data):
        response = client.post(
            path, headers={"Authorization": "Bearer " + settings["tokens"][role]}, json=data
        )
        response.raise_for_status()
        assert response.text.isascii() or not any(
            "\u4e00" <= ch <= "\u9fff" for ch in response.text
        )
        return response.json()

    c = post(
        "/cases",
        policy="fixed",
        scenario="mixed",
        goal="I need it before Thursday at 6 PM. I prefer office reception.",
    )
    path = "/cases/" + c["id"]
    assert c["deadline_info"]["label"] == "Before Thursday 18:00"
    c = post(
        path + "/answers",
        revision=c["revision"],
        pickup=True,
        expedite=True,
        redirect=True,
        deadline=c["deadline_info"]["options"][0]["value"],
    )
    assert c["proposal"]["action"] == "redirect"
    c = post("/demo/" + c["id"] + "/capacity-change", "simulator", revision=c["revision"])
    for version in [1, 2]:
        assert c["phase"] == "WAIT_APPROVAL" and c["version"] == version
        c = post(
            path + "/approvals",
            "operator",
            revision=c["revision"],
            version=version,
            digest=c["proposal"]["digest"],
            approved=True,
        )
    assert c["phase"] == "RESOLVED"
    assert "Express delivery confirmed" in c["result"]
    assert len(c["delivery_changes"]) == 1
    assert [e["data"]["error"] for e in c["events"] if "error" in e["data"]] == [
        "STALE_SLOT",
        "UNKNOWN",
    ]
