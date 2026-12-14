"""One private simulation store per browser session in the single API worker."""

import os
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import partial
from pathlib import Path
from threading import BoundedSemaphore, Lock
from typing import Literal

import httpx
from fastapi import HTTPException

from backend.order_recovery_agent.src.recovery.customer import start_case
from backend.order_recovery_agent.src.recovery.domain import PRESETS, Conflict
from backend.order_recovery_agent.src.recovery.providers import (
    select_deepseek,
    select_qwen,
)
from backend.order_recovery_agent.src.recovery.runner import Recovery
from backend.order_recovery_agent.src.recovery.workbench import snapshot

from .schemas import Answer, Approval, Change, NewCase

MODEL_URL = os.getenv("CALL_ME_MAYBE_MODEL_URL", "http://call-me-maybe-model:8001")
SLOTS = {"qwen": BoundedSemaphore(1), "deepseek": BoundedSemaphore(4)}
IDLE_SECONDS = 3600


@dataclass
class Session:
    directory: tempfile.TemporaryDirectory = field(default_factory=tempfile.TemporaryDirectory)
    last_used: float = field(default_factory=time.monotonic)
    count: int = 0
    busy: bool = False


_sessions: dict[str, Session] = {}
_lock = Lock()


def missing():
    return HTTPException(404, "Case not found or session expired. Start a new case.")


def cleanup():
    with _lock:
        cutoff = time.monotonic() - IDLE_SECONDS
        for key, session in list(_sessions.items()):
            if not session.busy and session.last_used < cutoff:
                del _sessions[key]
                session.directory.cleanup()


@contextmanager
def session_for(token: str, creating: bool):
    with _lock:
        session = _sessions.get(token)
        if session and not session.busy and time.monotonic() - session.last_used >= IDLE_SECONDS:
            _sessions.pop(token).directory.cleanup()
            session = None
        if session is None:
            if not creating:
                raise missing()
            if len(_sessions) >= 512:
                raise HTTPException(503, "Simulation capacity reached. Try again later.")
            session = _sessions[token] = Session()
        if session.busy:
            raise HTTPException(409, "Processing is in progress. Refresh the case.")
        if creating and session.count >= 50:
            raise HTTPException(429, "This session has reached its limit of 50 cases.")
        session.busy = True
    try:
        yield session
    finally:
        with _lock:
            session.last_used = time.monotonic()
            session.busy = False
            if session.count == 0:
                _sessions.pop(token).directory.cleanup()


@contextmanager
def model_for(engine: Recovery, policy: str, key: str):
    if policy == "fixed":
        yield
        return
    if policy == "deepseek" and (
        not key or len(key) > 512 or not key.isascii() or not key.isprintable()
    ):
        raise HTTPException(400, "Enter a valid DeepSeek API key.")
    slot = SLOTS[policy]
    if not slot.acquire(blocking=False):
        raise HTTPException(429, "The model is busy. Please try again shortly.")
    try:
        with httpx.Client(trust_env=False) as client:
            engine.model = (
                partial(select_qwen, client, MODEL_URL)
                if policy == "qwen"
                else partial(select_deepseek, client, key)
            )
            yield
    finally:
        slot.release()


def run(
    token: str,
    key: str,
    body: NewCase | Answer | Approval | Change | Literal["resume"] | None,
    cid: str = "",
):
    creating = isinstance(body, NewCase)
    if creating and body.scenario not in PRESETS:
        raise HTTPException(422, "Unknown simulation scenario.")
    with session_for(token, creating) as session:
        engine = Recovery(Path(session.directory.name) / "orders.sqlite3")
        try:
            if creating:
                with model_for(engine, body.policy, key):
                    case = start_case(engine, **body.model_dump())
                    session.count += 1
            else:
                try:
                    state = engine.state(cid)
                except KeyError:
                    raise missing() from None
                if body is None:
                    case = engine.view(cid)
                elif isinstance(body, Change):
                    case = engine.change(cid, body.revision)
                else:
                    with model_for(engine, state["policy"], key):
                        if isinstance(body, Answer):
                            case = engine.answer(cid, **body.model_dump())
                        elif isinstance(body, Approval):
                            case = engine.approve(
                                cid,
                                body.revision,
                                body.version,
                                body.digest,
                                body.approved,
                            )
                        else:
                            case = engine.resume(cid)
            return snapshot(case)
        except Conflict as exc:
            raise HTTPException(409, str(exc)) from exc
