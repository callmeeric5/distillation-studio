import asyncio
from datetime import datetime, timezone

import pytest

from backend.ft_transcendence.demo import deletion_url, inbox, letter_request
from backend.ft_transcendence.letters import LetterGenerator
from backend.ft_transcendence.models import Organisations
from backend.ft_transcendence.services.export_handler import safe_cell
from backend.ft_transcendence.services.scan_handler import group_mails


def test_synthetic_scenarios_use_real_mail_grouping():
    now = datetime(2026, 12, 16, tzinfo=timezone.utc)
    for scenario, size in (("everyday", 12), ("hoarder", 30), ("private", 6)):
        mails = inbox(scenario, now)
        groups = group_mails(mails)
        assert len(groups) == size
        assert sum(item.emails for item in groups.values()) == len(mails)
        assert all(item.signals for item in groups.values())
    assert deletion_url("news.spotify.com").startswith("https://")
    assert deletion_url("unknown.example") is None
    assert safe_cell("=formula") == "'=formula"


@pytest.mark.parametrize(
    "paragraph",
    [
        "Je demande l'effacement en application de l'article 999 du RGPD.",
        "J’aimerais que je puisse me connecter au service PayPal pour réduire mes actions numériques.",
        "Je vous prie de bien souhaiter fermer votre compte PayPal pour réduirez votre empreinte numérique.",
        "Je souhaite conserver mes données et ne pas fermer mon compte.",
    ],
)
def test_invalid_model_paragraph_is_replaced(paragraph):
    class Invalid:
        async def complete(self, prompt, candidates):
            return paragraph

    req = letter_request(
        Organisations(domain="github.com", site="GitHub", marketing=False)
    )
    result = asyncio.run(LetterGenerator(Invalid()).generate(req))
    assert result.generated_by == "template"
    assert result.warnings and paragraph not in result.body
    assert req.account_email in result.body
