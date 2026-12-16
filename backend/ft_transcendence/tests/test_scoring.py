from datetime import datetime, timedelta, timezone

from backend.ft_transcendence.services.scoring import (
    BASE_RISK,
    LEVEL_RANGES,
    categorize,
    compute_risk,
    data_kinds,
    dormant_points,
    risk_level,
    site_name,
)

NOW = datetime(2026, 12, 1, tzinfo=timezone.utc)


def test_categorize_known_and_unknown_domains():
    assert categorize("netflix.com") == "streaming"
    assert categorize("amazon.co.uk") == "shopping"
    assert categorize("paypal.com") == "finance"
    assert categorize("some-random-shop.fr") == "other"


def test_data_kinds_returns_a_copy():
    kinds = data_kinds("finance")
    kinds.append("photo")
    assert "photo" not in data_kinds("finance")


def test_risk_level_thresholds_match_ranges():
    assert risk_level(0) == "low"
    assert risk_level(39) == "low"
    assert risk_level(40) == "medium"
    assert risk_level(69) == "medium"
    assert risk_level(70) == "high"
    assert risk_level(100) == "high"
    for level, (low, high) in LEVEL_RANGES.items():
        assert risk_level(low) == level
        assert risk_level(high) == level


def test_risk_stays_between_zero_and_hundred():
    old = NOW - timedelta(days=3000)
    for category in BASE_RISK:
        high = compute_risk(category, "impossible", 999, old, True, NOW)
        low = compute_risk(category, None, 0, NOW, False, NOW)
        assert 0 <= low <= high <= 100


def test_risk_grows_with_difficulty_dormancy_and_marketing():
    base = compute_risk("shopping", "easy", 4, NOW, False, NOW)
    hard = compute_risk("shopping", "hard", 4, NOW, False, NOW)
    old = NOW - timedelta(days=800)
    dormant = compute_risk("shopping", "easy", 4, old, False, NOW)
    marketing = compute_risk("shopping", "easy", 4, NOW, True, NOW)
    assert hard == base + 12
    assert dormant == base + 10
    assert marketing == base + 4


def test_unknown_difficulty_adds_nothing():
    plain = compute_risk("tech", None, 2, NOW, False, NOW)
    assert compute_risk("tech", "mystery", 2, NOW, False, NOW) == plain


def test_dormant_points_steps():
    assert dormant_points(NOW - timedelta(days=100), NOW) == 0
    assert dormant_points(NOW - timedelta(days=200), NOW) == 3
    assert dormant_points(NOW - timedelta(days=400), NOW) == 6
    assert dormant_points(NOW - timedelta(days=900), NOW) == 10


def test_site_name_prefers_dataset_name():
    assert site_name("my-shop.com", None) == "My Shop"
    assert site_name("x.com", "X (Twitter)") == "X (Twitter)"
    assert len(site_name("a.com", "n" * 300)) == 100
