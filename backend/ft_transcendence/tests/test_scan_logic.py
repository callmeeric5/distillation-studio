from datetime import datetime, timezone

from backend.ft_transcendence.services.scan_handler import (
    Mail,
    group_mails,
    subject_signals,
)


def mail(sender, subject="Welcome", day=1, unsubscribe=False):
    date = datetime(2025, 1, day, tzinfo=timezone.utc)
    return Mail(sender, subject, date, unsubscribe)


def test_subject_signals_in_several_languages():
    assert subject_signals("Welcome to Spotify") == {"welcome"}
    assert subject_signals("Bienvenue chez Zalando") == {"welcome"}
    assert subject_signals("Confirmez votre adresse") == {"verify"}
    assert subject_signals("Reset your password") == {"password"}
    assert subject_signals("Tu pedido ha sido enviado") == {"order"}
    assert subject_signals("Weekly digest") == set()


def test_group_mails_merges_subdomains_of_one_organisation():
    found = group_mails(
        [
            mail("no-reply@accounts.spotify.com", day=5),
            mail(
                "hello@mail.spotify.com",
                "Your order",
                day=2,
                unsubscribe=True,
            ),
            mail("team@spotify.com", "Reset your password", day=9),
        ]
    )
    assert list(found) == ["spotify.com"]
    spotify = found["spotify.com"]
    assert spotify.emails == 3
    assert spotify.first_seen.day == 2
    assert spotify.last_seen.day == 9
    assert spotify.marketing is True
    assert spotify.signals == {"welcome", "order", "password"}


def test_group_mails_handles_multi_part_suffixes():
    found = group_mails([mail("a@news.amazon.co.uk")])
    assert list(found) == ["amazon.co.uk"]


def test_group_mails_ignores_people_and_free_mailboxes():
    found = group_mails(
        [
            mail("friend@gmail.com"),
            mail("someone@outlook.com"),
            mail("root@localhost"),
            mail("a@shop.com"),
        ]
    )
    assert list(found) == ["shop.com"]
