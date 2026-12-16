"""Synthetic headers are the only inbox input. All scenarios share the scan pipeline."""

from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import uuid5

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from .letters import LetterRequest
from .models import Demo, Organisations
from .schemas import NotificationEvent, NotificationType
from .services.notification_handler import create_notification_event_handler
from .services.scan_handler import Mail, group_mails, load_dataset, save_findings

Scenario = Literal["everyday", "hoarder", "private"]
EVERYDAY = "paypal.com spotify.com amazon.com github.com netflix.com instagram.com booking.com reddit.com etsy.com nytimes.com dropbox.com uber.com"
DOMAINS = {
    "everyday": EVERYDAY.split(),
    "hoarder": (
        EVERYDAY
        + " facebook.com linkedin.com discord.com coinbase.com revolut.com twitch.tv pinterest.com adobe.com ebay.com airbnb.com zoom.us medium.com slack.com apple.com tiktok.com canva.com notion.so steamcommunity.com"
    ).split(),
    "private": "github.com spotify.com figma.com bitwarden.com gitlab.com lemonde.fr".split(),
}
SUBJECTS = (
    "Welcome",
    "Verify your email",
    "Account created",
    "Reset your password",
    "Your receipt",
)


def inbox(scenario: Scenario, now: datetime) -> list[Mail]:
    mails = []
    for i, domain in enumerate(DOMAINS[scenario]):
        age = (i * 97 + 3) % 740
        count = 4 + (i * 7) % 15
        if scenario == "hoarder":
            age += 420
            count += 12
        elif scenario == "private":
            age, count = 8 * i + 1, 3
        if i == 0 and scenario != "private":
            count, age = 24, 880
        for j in range(count):
            mails.append(
                Mail(
                    sender=f"team@{'mail.' if j % 2 else ''}{domain}",
                    subject=SUBJECTS[(i + j) % len(SUBJECTS)]
                    if j < 3
                    else "Your monthly summary",
                    date=now - timedelta(days=age + j * (17 + i % 6 * 15)),
                    unsubscribe=scenario != "private" and i % 3 == 0 and j == 3,
                )
            )
    return mails


async def notify(
    db: AsyncSession,
    demo: Demo,
    kind: NotificationType,
    org: Organisations | None = None,
):
    await create_notification_event_handler(
        NotificationEvent(
            event_id=uuid5(org.id if org else demo.id, kind.value),
            user_id=demo.id,
            type=kind,
            created_at=datetime.now(timezone.utc),
            meta_data={"platform_name": org.site if org else "Demo inbox"},
        ),
        db,
    )


async def scan(db: AsyncSession, scenario: Scenario) -> Demo:
    now = datetime.now(timezone.utc)
    mails = inbox(scenario, now)
    demo = Demo(
        scenario=scenario, messages=len(mails), expires_at=now + timedelta(hours=24)
    )
    db.add(demo)
    await db.flush()
    await save_findings(db, demo.id, group_mails(mails))
    # Seed examples of the tracking states without changing the computed scores.
    for org in await db.scalars(
        select(Organisations).where(Organisations.user_id == demo.id)
    ):
        if org.domain == "spotify.com":
            org.requested_at = now - timedelta(days=12)
        if scenario == "hoarder" and org.domain == "adobe.com":
            org.requested_at = now - timedelta(days=33)
        if scenario == "private" and org.domain == "gitlab.com":
            org.requested_at = now - timedelta(days=18)
            org.erased_at = now - timedelta(days=5)
    await notify(db, demo, NotificationType.SCAN_COMPLETED)
    return demo


def remaining_days(org: Organisations, now: datetime) -> int | None:
    if org.requested_at and not org.erased_at:
        return 30 - (now - org.requested_at).days
    return None


def deletion_url(domain: str) -> str | None:
    entry = load_dataset().lookup(domain)
    url = entry["url"] if entry else ""
    return url if url.startswith("https://") else None


def letter_request(org: Organisations) -> LetterRequest:
    return LetterRequest(
        full_name="Camille Martin",
        account_email="camille@example.com",
        service_name=org.site,
        contact_url=deletion_url(org.domain),
        oppose_marketing=org.marketing,
        extra_context=(
            "mettre fin aux communications commerciales et réduire mon empreinte numérique"
            if org.marketing
            else "réduire mon empreinte numérique"
        ),
    )
