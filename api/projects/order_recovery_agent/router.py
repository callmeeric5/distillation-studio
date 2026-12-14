import asyncio
import re
from contextlib import asynccontextmanager, suppress
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, Response

from backend.order_recovery_agent.src.recovery.customer import EXAMPLE, EXAMPLES
from backend.order_recovery_agent.src.recovery.providers import DEEPSEEK_MODEL
from backend.order_recovery_agent.src.recovery.workbench import SCENARIOS

from . import service
from .schemas import Answer, Approval, Case, Change, Config, NewCase


async def expire_sessions():
    while True:
        await asyncio.sleep(60)
        await asyncio.to_thread(service.cleanup)


@asynccontextmanager
async def lifespan(_):
    task = asyncio.create_task(expire_sessions())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


router = APIRouter(lifespan=lifespan)


def credentials(request: Request, response: Response):
    response.headers["Cache-Control"] = "no-store"
    auth = re.fullmatch(r"Bearer ([a-f0-9]{64})", request.headers.get("authorization", ""))
    if not auth:
        raise HTTPException(401, "A simulation session is required.")
    return auth[1], request.headers.get("x-deepseek-key", "").strip()


Credentials = Annotated[tuple[str, str], Depends(credentials)]


@router.get("/config")
def config() -> Config:
    return Config(
        goal=EXAMPLE,
        examples=EXAMPLES,
        scenarios=SCENARIOS,
        policies={
            "fixed": "Fixed workflow",
            "qwen": "Hosted Qwen · Qwen3-0.6B",
            "deepseek": f"DeepSeek · {DEEPSEEK_MODEL}",
        },
    )


@router.post("/cases", response_model=Case, status_code=201)
def create(body: NewCase, auth: Credentials):
    return service.run(*auth, body)


@router.get("/cases/{cid}", response_model=Case)
def read(cid: str, auth: Credentials):
    return service.run(*auth, None, cid)


@router.post("/cases/{cid}/answers", response_model=Case)
def answer(cid: str, body: Answer, auth: Credentials):
    return service.run(*auth, body, cid)


@router.post("/cases/{cid}/approvals", response_model=Case)
def approve(cid: str, body: Approval, auth: Credentials):
    return service.run(*auth, body, cid)


@router.post("/cases/{cid}/change", response_model=Case)
def change(cid: str, body: Change, auth: Credentials):
    return service.run(*auth, body, cid)


@router.post("/cases/{cid}/resume", response_model=Case)
def resume(cid: str, auth: Credentials):
    return service.run(*auth, "resume", cid)
