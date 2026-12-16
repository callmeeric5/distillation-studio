import os
from datetime import datetime, timedelta, timezone

import httpx
import pytest
from fastapi import FastAPI
from sqlalchemy import func, select, update
from sqlalchemy.engine import make_url

from backend.ft_transcendence.models import Demo, Notifications, Organisations
from . import service, storage
from .router import COOKIE, PATH, router


@pytest.fixture
def anyio_backend():
    return "asyncio"


@pytest.fixture
async def store(monkeypatch):
    url = os.getenv("TRANSCENDENCE_TEST_URL")
    if not url:
        pytest.skip(
            "Set TRANSCENDENCE_TEST_URL to a disposable PostgreSQL _test database"
        )
    assert make_url(url).database.endswith("_test")
    store = storage.Store(url)
    monkeypatch.setattr(storage, "store", store)
    await store.ensure()
    try:
        yield store
    finally:
        async with store.engine.begin() as conn:
            await conn.run_sync(storage.Base.metadata.drop_all)
        await store.engine.dispose()


def browser():
    app = FastAPI()
    app.include_router(router, prefix=PATH)
    return httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app),
        base_url="https://testserver" + PATH + "/",
    )


@pytest.mark.anyio
async def test_scan_export_isolation_and_expiry(store):
    async with browser() as a, browser() as b:
        assert (await a.get("session")).json() is None
        assert (await a.post("scan", json={"scenario": "invalid"})).status_code == 422
        result = await a.post("scan", json={"scenario": "everyday"})
        assert "HttpOnly" in result.headers["set-cookie"]
        assert result.json()["summary"]["total"] == 12
        assert result.json()["summary"]["levels"]["high"] > 0
        org = result.json()["organisations"][0]
        assert org["deletion_url"].startswith("https://")
        assert (await a.get("search?type=finance")).json() == [org["id"]]
        assert (await a.get("export/json?q=paypal")).json()["count"] == 1
        assert "paypal.com" in (await a.get("export/csv?level=high")).text
        big = (await b.post("scan", json={"scenario": "hoarder"})).json()
        assert big["summary"]["total"] == 30
        assert any(o["days_left"] == -3 for o in big["organisations"])
        assert (await b.post(f"organisations/{org['id']}/request")).status_code == 404
        assert (await a.delete("session")).status_code == 204
        assert COOKIE not in a.cookies
        async with store.sessions.begin() as db:
            assert (
                await db.scalar(select(func.count()).select_from(Organisations)) == 30
            )
            await db.execute(
                update(Demo).values(
                    expires_at=datetime.now(timezone.utc) - timedelta(seconds=1)
                )
            )
        assert (await b.get("session")).json() is None
        assert (await b.get("search")).status_code == 401
        await store.purge()
        async with store.sessions() as db:
            for model in (Demo, Organisations, Notifications):
                assert not await db.scalar(select(func.count()).select_from(model))


@pytest.mark.anyio
async def test_letter_tracking_and_notifications(store, monkeypatch):
    async def complete(self, prompt, candidates):
        assert "Camille" not in prompt + str(candidates)
        assert all("mon compte" in phrase for phrase in candidates)
        return candidates[-1]

    monkeypatch.setattr(service.Qwen, "complete", complete)
    async with browser() as client:
        demo = (await client.post("scan", json={"scenario": "private"})).json()
        assert {o["status"] for o in demo["organisations"]} == {
            "todo",
            "pending",
            "erased",
        }
        org = next(o for o in demo["organisations"] if o["status"] == "todo")
        path = f"organisations/{org['id']}/"
        assert (await client.post(path + "erased")).status_code == 409
        draft = (await client.post(path + "draft")).json()
        assert draft["generated_by"] == "llm"
        assert "article 17" in draft["body"]

        async def offline(self, prompt, candidates):
            raise service.LLMError("offline")

        monkeypatch.setattr(service.Qwen, "complete", offline)
        assert (await client.post(path + "draft")).json()["generated_by"] == "template"
        for action in ["request", "request", "erased", "erased"]:
            data = (await client.post(path + action)).json()
        assert (
            next(o for o in data["organisations"] if o["id"] == org["id"])["status"]
            == "erased"
        )
        ids = [n["id"] for n in data["notifications"]]
        assert len(ids) == 4
        read = (await client.patch("notifications/read", json={"ids": ids})).json()
        assert all(n["read_at"] for n in read["notifications"])
        again = (await client.post("scan", json={"scenario": "everyday"})).json()
        assert len(again["notifications"]) == 1
        assert (await client.post(path + "draft")).status_code == 404
