from collections import Counter
from datetime import datetime, timedelta
from uuid import UUID

from sqlalchemy import case, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from backend.ft_transcendence.models import Organisations
from backend.ft_transcendence.schemas.analytics import (
    LevelCounts,
    Summary,
    TypeStat,
    YearStat,
)
from backend.ft_transcendence.schemas.organisations import OrganisationOut
from backend.ft_transcendence.services.scoring import HIGH_FROM, MEDIUM_FROM

DORMANT_AFTER = timedelta(days=365)
TOP_SIZE = 5
YEARS_SHOWN = 10


def count_by_year(firsts: list[datetime], now: datetime) -> list[YearStat]:
    if not firsts:
        return []
    counts = Counter(first.year for first in firsts)
    start = max(min(counts), now.year - YEARS_SHOWN + 1)
    return [
        YearStat(year=year, count=counts.get(year, 0))
        for year in range(start, now.year + 1)
    ]


async def build_summary(session: AsyncSession, user_id: UUID, now: datetime) -> Summary:
    risk = Organisations.risk
    mine = Organisations.user_id == user_id
    level = case(
        (risk >= HIGH_FROM, "high"),
        (risk >= MEDIUM_FROM, "medium"),
        else_="low",
    )
    total, average = (
        await session.execute(select(func.count(), func.avg(risk)).where(mine))
    ).one()
    levels = (
        await session.execute(select(level, func.count()).where(mine).group_by(level))
    ).all()
    types = (
        await session.execute(
            select(Organisations.type, func.count(), func.avg(risk))
            .where(mine)
            .group_by(Organisations.type)
            .order_by(func.count().desc(), Organisations.type)
        )
    ).all()
    dormant = await session.scalar(
        select(func.count()).where(mine, Organisations.last_seen < now - DORMANT_AFTER)
    )
    firsts = await session.scalars(select(Organisations.first_seen).where(mine))
    top = await session.scalars(
        select(Organisations)
        .where(mine)
        .order_by(risk.desc(), Organisations.site)
        .limit(TOP_SIZE)
    )
    return Summary(
        total=total,
        average_risk=round(float(average or 0)),
        dormant=dormant or 0,
        levels=LevelCounts(**dict(levels)),
        types=[
            TypeStat(type=name, count=count, average_risk=round(float(avg)))
            for name, count, avg in types
        ],
        years=count_by_year(list(firsts), now),
        top=[OrganisationOut.model_validate(org) for org in top],
    )
