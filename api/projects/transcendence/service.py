import asyncio
import os
from datetime import datetime, timezone
from uuid import UUID

import httpx
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ft_transcendence.demo import deletion_url, letter_request, remaining_days
from backend.ft_transcendence.letters import Letter, LetterGenerator
from backend.ft_transcendence.letters.generator import LLMError
from backend.ft_transcendence.models import Demo, Organisations
from backend.ft_transcendence.schemas import NotificationReadStatus
from backend.ft_transcendence.schemas.organisations import OrganisationFilters
from backend.ft_transcendence.services.analytics_handler import build_summary
from backend.ft_transcendence.services.notification_handler import (
    list_notification_handler,
)
from backend.ft_transcendence.services.organisation_handler import list_organisations
from backend.ft_transcendence.services.scoring import risk_level

from .schemas import Site, Snapshot

MODEL_URL = os.getenv(
    "CALL_ME_MAYBE_MODEL_URL", "http://call-me-maybe-model:8001"
).rstrip("/")
generation_slot = asyncio.Semaphore(1)


class Qwen:
    async def complete(self, prompt: str, candidates: list[str]) -> str:
        # The shared endpoint performs prefix-constrained token decoding for
        # any candidate strings, including complete French sentences.
        try:
            async with httpx.AsyncClient(timeout=40) as client:
                response = await client.post(
                    f"{MODEL_URL}/select-function",
                    json={"prompt": prompt, "function_names": candidates},
                )
                response.raise_for_status()
                result = response.json()
        except (httpx.HTTPError, ValueError) as error:
            raise LLMError("Model unavailable") from error
        if not isinstance(result, dict) or not isinstance(result.get("name"), str):
            raise LLMError("Invalid response")
        return result["name"]


async def draft(org: Organisations) -> Letter:
    req = letter_request(org)
    # Bound CPU demand on the shared model. No free-form user prompts.
    if generation_slot.locked():
        return LetterGenerator(None).template(req, ["Model busy"])
    async with generation_slot:
        return await LetterGenerator(Qwen()).generate(req)


async def active_demo(
    db: AsyncSession, token: UUID | None, *, lock: bool = False
) -> Demo | None:
    demo = await db.get(Demo, token, with_for_update=lock) if token else None
    if demo and demo.expires_at > datetime.now(timezone.utc):
        return demo
    return None


async def snapshot(db: AsyncSession, demo: Demo) -> Snapshot:
    now = datetime.now(timezone.utc)
    rows = await list_organisations(db, demo.id, OrganisationFilters())
    notices = await list_notification_handler(
        demo.id, db, limit=100, read_status=NotificationReadStatus.ALL
    )
    return Snapshot(
        scenario=demo.scenario,
        messages=demo.messages,
        expires_at=demo.expires_at,
        organisations=[
            Site.model_validate(
                {
                    **vars(org),
                    "level": risk_level(org.risk),
                    "deletion_url": deletion_url(org.domain),
                    "days_left": remaining_days(org, now),
                }
            )
            for org in rows
        ],
        notifications=notices,
        summary=await build_summary(db, demo.id, now),
    )
