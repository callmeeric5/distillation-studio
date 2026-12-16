from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ft_transcendence.links.dataset import DeletionDataset
from backend.ft_transcendence.links.domains import normalize_domain, registrable_domain
from backend.ft_transcendence.models import Organisations
from backend.ft_transcendence.services.scoring import (
    categorize,
    compute_risk,
    data_kinds,
    site_name,
)

DATASET_PATH = Path(__file__).resolve().parents[1] / "links" / "sites.json"


@dataclass(frozen=True)
class Mail:
    sender: str
    subject: str
    date: datetime
    unsubscribe: bool


SIGNAL_PHRASES = {
    "welcome": ("welcome", "bienvenue", "bienvenido", "willkommen"),
    "verify": (
        "verify your",
        "confirm your",
        "activate your",
        "vérifiez",
        "confirmez",
        "verifica tu",
        "confirma tu",
        "bestätigen sie",
    ),
    "signup": (
        "thanks for signing up",
        "thank you for registering",
        "your registration",
        "account created",
        "votre inscription",
        "compte créé",
        "tu registro",
        "ihre registrierung",
    ),
    "password": (
        "password reset",
        "reset your password",
        "réinitialisation",
        "mot de passe",
        "contraseña",
        "passwort",
    ),
    "order": (
        "your order",
        "order confirmation",
        "your receipt",
        "votre commande",
        "tu pedido",
        "ihre bestellung",
    ),
}
IGNORED_DOMAINS = set(
    (
        "gmail.com googlemail.com outlook.com hotmail.com live.com "
        "msn.com yahoo.com icloud.com me.com proton.me protonmail.com "
        "aol.com gmx.com gmx.de web.de laposte.net"
    ).split()
)


@dataclass
class Finding:
    domain: str
    first_seen: datetime
    last_seen: datetime
    emails: int = 0
    marketing: bool = False
    signals: set[str] = field(default_factory=set)


@lru_cache
def load_dataset() -> DeletionDataset:
    return DeletionDataset.from_file(DATASET_PATH)


def subject_signals(subject: str) -> set[str]:
    text = subject.lower()
    return {
        name
        for name, phrases in SIGNAL_PHRASES.items()
        if any(phrase in text for phrase in phrases)
    }


def group_mails(mails: Iterable[Mail]) -> dict[str, Finding]:
    found: dict[str, Finding] = {}
    for mail in mails:
        domain = registrable_domain(normalize_domain(mail.sender))
        if "." not in domain or domain in IGNORED_DOMAINS:
            continue
        finding = found.setdefault(domain, Finding(domain, mail.date, mail.date))
        finding.emails += 1
        finding.first_seen = min(finding.first_seen, mail.date)
        finding.last_seen = max(finding.last_seen, mail.date)
        finding.marketing = finding.marketing or mail.unsubscribe
        finding.signals |= subject_signals(mail.subject)
    return found


def merge(
    org: Organisations,
    finding: Finding,
    difficulty: str | None,
    now: datetime,
) -> None:
    org.emails = max(org.emails, finding.emails)
    org.first_seen = min(org.first_seen, finding.first_seen)
    org.last_seen = max(org.last_seen, finding.last_seen)
    org.marketing = org.marketing or finding.marketing
    org.signals = sorted(set(org.signals) | finding.signals)
    org.risk = compute_risk(
        org.type, difficulty, org.emails, org.last_seen, org.marketing, now
    )


async def save_findings(
    session: AsyncSession, user_id: UUID, findings: dict[str, Finding]
) -> int:
    now = datetime.now(timezone.utc)
    dataset = load_dataset()
    rows = await session.scalars(
        select(Organisations).where(Organisations.user_id == user_id)
    )
    existing = {org.domain: org for org in rows}
    created = 0
    for domain, finding in findings.items():
        entry = dataset.lookup(domain)
        service = entry["service"] if entry else None
        difficulty = entry["difficulty"] if entry else None
        org = existing.get(domain)
        if org is None:
            category = categorize(domain)
            org = Organisations(
                user_id=user_id,
                domain=domain,
                site=site_name(domain, service),
                type=category,
                found=data_kinds(category),
                signals=[],
                emails=0,
                marketing=False,
                risk=0,
                first_seen=finding.first_seen,
                last_seen=finding.last_seen,
            )
            session.add(org)
            created += 1
        merge(org, finding, difficulty, now)
    return created
