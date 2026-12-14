"""Loopback-only demo API. Credentials represent simulated roles, not production users."""

import os
import secrets
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, ConfigDict, Field

from .domain import GOAL, PRESETS, Conflict
from .policies import MODEL
from .runner import Recovery

STATIC = Path(__file__).with_name("static")


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)


class New(Input):
    goal: str = Field(default=GOAL, min_length=1, max_length=240)
    scenario: Literal[
        "missed",
        "mixed",
        "capacity",
        "budget",
        "express",
        "change",
        "timeout",
        "rollback",
        "none",
        "simple",
    ] = "timeout"
    policy: Literal["fixed", "agent"] = "agent"


class Revision(Input):
    revision: int = Field(ge=0)


class Answer(Revision):
    pickup: bool
    friday: bool | None = None
    deadline: str | None = Field(default=None, max_length=32)
    expedite: bool = False
    redirect: bool = False


class Approval(Revision):
    version: int
    digest: str
    approved: bool


def create_app(path=None):
    service = Recovery(path or os.getenv("RECOVERY_DB", "var/demo.sqlite3"))
    app = FastAPI(title="Order Recovery Agent", version="0.1.0")
    app.state.service = service
    credentials = {
        role: secrets.token_urlsafe(24) for role in ["customer", "operator", "simulator"]
    }
    operator_key = os.getenv("RECOVERY_OPERATOR_KEY")
    if operator_key:
        credentials["operator"] = operator_key

    def require(request, role):
        token = request.headers.get("authorization", "")
        if not secrets.compare_digest(token, "Bearer " + credentials[role]):
            raise HTTPException(403, "This action requires the correct demo role.")

    @app.exception_handler(Conflict)
    def conflict(request, exc):
        return JSONResponse({"detail": str(exc)}, 409)

    @app.exception_handler(KeyError)
    def missing(request, exc):
        return JSONResponse({"detail": "Case not found."}, 404)

    @app.get("/")
    def index():
        return FileResponse(STATIC / "index.html")

    @app.get("/demo")
    def demo():
        tokens = {k: v for k, v in credentials.items() if not (k == "operator" and operator_key)}
        return JSONResponse(
            dict(tokens=tokens, model=MODEL, goal=GOAL), headers={"Cache-Control": "no-store"}
        )

    @app.post("/cases", status_code=201)
    def create(body: New, request: Request):
        require(request, "customer")
        return service.start(
            PRESETS[body.scenario], body.policy, body.goal, oid="OR-" + secrets.token_hex(6).upper()
        )

    @app.get("/cases/{cid}")
    def read(cid: str):
        return service.view(cid)

    @app.post("/cases/{cid}/answers")
    def answer(cid: str, body: Answer, request: Request):
        require(request, "customer")
        return service.answer(
            cid,
            body.revision,
            body.pickup,
            body.friday,
            body.expedite,
            body.redirect,
            deadline=body.deadline,
        )

    @app.post("/cases/{cid}/approvals")
    def approve(cid: str, body: Approval, request: Request):
        require(request, "operator")
        return service.approve(cid, body.revision, body.version, body.digest, body.approved)

    @app.post("/cases/{cid}/resume")
    def resume(cid: str, request: Request):
        require(request, "customer")
        return service.resume(cid)

    @app.post("/demo/{cid}/capacity-change")
    @app.post("/demo/{cid}/stock-change")
    def change(cid: str, body: Revision, request: Request):
        require(request, "simulator")
        return service.change(cid, body.revision)

    app.mount("/static", StaticFiles(directory=STATIC))
    return app
