import csv
import io
import json
from datetime import datetime

from backend.ft_transcendence.models import Organisations
from backend.ft_transcendence.schemas.organisations import OrganisationOut
from backend.ft_transcendence.services.scoring import risk_level

COLUMNS = (
    "site",
    "domain",
    "type",
    "risk",
    "level",
    "found",
    "signals",
    "emails",
    "marketing",
    "first_seen",
    "last_seen",
    "status",
    "requested_at",
    "erased_at",
)
FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def records(rows: list[Organisations]) -> list[dict]:
    items = []
    for org in rows:
        item = OrganisationOut.model_validate(org).model_dump(mode="json")
        item["level"] = risk_level(org.risk)
        items.append(item)
    return items


def safe_cell(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return str(value).lower()
    if isinstance(value, list):
        value = ";".join(value)
    text = str(value)
    return "'" + text if text.startswith(FORMULA_PREFIXES) else text


def render_csv(rows: list[Organisations]) -> bytes:
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(COLUMNS)
    for item in records(rows):
        writer.writerow([safe_cell(item[column]) for column in COLUMNS])
    return buffer.getvalue().encode("utf-8-sig")


def render_json(rows: list[Organisations], now: datetime) -> bytes:
    payload = {
        "exported_at": now.isoformat(),
        "count": len(rows),
        "organisations": records(rows),
    }
    return json.dumps(payload, ensure_ascii=False, indent=2).encode()
