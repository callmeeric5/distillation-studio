from datetime import datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from fastapi import APIRouter, Cookie, Depends, HTTPException, Query, Request, Response
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ft_transcendence.demo import notify, scan
from backend.ft_transcendence.letters import Letter
from backend.ft_transcendence.models import Demo, Organisations
from backend.ft_transcendence.schemas import NotificationType
from backend.ft_transcendence.schemas.organisations import OrganisationFilters
from backend.ft_transcendence.services.export_handler import render_csv, render_json
from backend.ft_transcendence.services.notification_handler import (
    mark_batch_notifications_read_handler,
)
from backend.ft_transcendence.services.organisation_handler import (
    get_organisation,
    list_organisations,
    mark_erased,
    mark_requested,
)

from . import service, storage
from .schemas import ReadBatch, Scan, Snapshot

router = APIRouter(lifespan=storage.lifespan)
COOKIE = "transcendence_demo"
PATH = "/api/projects/transcendence"
Token = Annotated[UUID | None, Cookie(alias=COOKIE)]


async def connection(response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    await storage.store.ensure()
    async with storage.store.sessions.begin() as db:
        yield db


DB = Annotated[AsyncSession, Depends(connection)]


async def current(db: DB, request: Request, token: Token = None) -> Demo:
    demo = await service.active_demo(db, token, lock=request.method != "GET")
    if not demo:
        raise HTTPException(401, "Demo expired. Scan a new inbox.")
    return demo


Current = Annotated[Demo, Depends(current)]


async def owned(id: UUID, db: DB, demo: Current) -> Organisations:
    org = await get_organisation(db, demo.id, id)
    if not org:
        raise HTTPException(404, "Organisation not found")
    return org


Owned = Annotated[Organisations, Depends(owned)]


@router.get("/health")
async def health(db: DB) -> dict[str, bool]:
    return {"ready": await db.scalar(text("SELECT 1")) == 1}


@router.get("/session")
async def session(db: DB, token: Token = None) -> Snapshot | None:
    demo = await service.active_demo(db, token)
    return await service.snapshot(db, demo) if demo else None


@router.post("/scan")
async def start(
    payload: Scan, db: DB, request: Request, response: Response, token: Token = None
) -> Snapshot:
    previous = await service.active_demo(db, token, lock=True)
    if previous:
        await db.delete(previous)
    demo = await scan(db, payload.scenario)
    response.set_cookie(
        COOKIE,
        str(demo.id),
        path=PATH,
        max_age=86400,
        httponly=True,
        secure=request.url.hostname not in ("localhost", "127.0.0.1"),
        samesite="strict",
    )
    return await service.snapshot(db, demo)


@router.delete("/session", status_code=204)
async def reset(db: DB, response: Response, token: Token = None):
    demo = await service.active_demo(db, token, lock=True)
    if demo:
        await db.delete(demo)
    response.delete_cookie(COOKIE, path=PATH)


Filters = Annotated[OrganisationFilters, Query()]


@router.get("/search")
async def search(db: DB, demo: Current, filters: Filters) -> list[UUID]:
    return [org.id for org in await list_organisations(db, demo.id, filters)]


@router.get("/export/{format}")
async def export(
    format: Literal["csv", "json"], db: DB, demo: Current, filters: Filters
) -> Response:
    rows = await list_organisations(db, demo.id, filters)
    data = (
        render_csv(rows)
        if format == "csv"
        else render_json(rows, datetime.now(timezone.utc))
    )
    return Response(
        data,
        media_type="text/csv" if format == "csv" else "application/json",
        headers={
            "Content-Disposition": f'attachment; filename="organisations.{format}"',
            "Cache-Control": "no-store",
        },
    )


@router.post("/organisations/{id}/draft")
async def draft(db: DB, demo: Current, org: Owned) -> Letter:
    letter = await service.draft(org)
    await notify(db, demo, NotificationType.DRAFT_CREATED, org)
    return letter


@router.post("/organisations/{id}/{action}")
async def track(
    action: Literal["request", "erased"], db: DB, demo: Current, org: Owned
) -> Snapshot:
    if action == "request":
        await mark_requested(db, org)
        await notify(db, demo, NotificationType.DRAFT_SENT, org)
    else:
        try:
            await mark_erased(db, org)
        except ValueError as exc:
            raise HTTPException(409, "Mark the request as sent first.") from exc
        await notify(db, demo, NotificationType.ERASED, org)
    return await service.snapshot(db, demo)


@router.patch("/notifications/read")
async def read(payload: ReadBatch, db: DB, demo: Current) -> Snapshot:
    await mark_batch_notifications_read_handler(demo.id, payload.ids, db)
    return await service.snapshot(db, demo)
