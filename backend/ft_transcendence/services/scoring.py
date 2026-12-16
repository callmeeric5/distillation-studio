from datetime import datetime

from backend.ft_transcendence.schemas.organisations import Level

MEDIUM_FROM = 40
HIGH_FROM = 70
LEVEL_RANGES: dict[Level, tuple[int, int]] = {
    "low": (0, MEDIUM_FROM - 1),
    "medium": (MEDIUM_FROM, HIGH_FROM - 1),
    "high": (HIGH_FROM, 100),
}

BRANDS = {
    "social": (
        "facebook facebookmail instagram linkedin twitter x tiktok "
        "snapchat pinterest reddit discord telegram tumblr meetup quora "
        "vk bereal whatsapp tinder bumble badoo meetic"
    ).split(),
    "shopping": (
        "amazon ebay etsy aliexpress alibaba zalando shein temu vinted "
        "cdiscount fnac leboncoin asos ikea decathlon zara hm nike adidas "
        "rakuten walmart target wayfair boulanger darty carrefour auchan "
        "lidl wish otto bol mediamarkt backmarket veepee sephora lego "
        "shopify bestbuy"
    ).split(),
    "finance": (
        "paypal revolut stripe wise n26 klarna coinbase binance kraken "
        "boursorama bnpparibas societegenerale creditagricole lcl ing "
        "hsbc barclays santander monzo lydia qonto boursobank fortuneo "
        "degiro traderepublic payoneer skrill americanexpress"
    ).split(),
    "streaming": (
        "netflix spotify disneyplus deezer twitch hbo hbomax hulu "
        "crunchyroll canalplus molotov dailymotion soundcloud vimeo "
        "tidal audible primevideo paramountplus plex youtube"
    ).split(),
    "travel": (
        "booking airbnb ryanair easyjet uber blablacar expedia "
        "tripadvisor lufthansa airfrance klm sncf trainline skyscanner "
        "kayak bolt flixbus getyourguide lastminute hotels agoda vueling "
        "transavia iberia ouigo eurostar hostelworld"
    ).split(),
    "tech": (
        "google microsoft apple github gitlab dropbox notion slack zoom "
        "atlassian adobe openai anthropic figma canva cloudflare "
        "digitalocean heroku vercel netlify npmjs docker jetbrains ovh "
        "ovhcloud ionos namecheap godaddy mailchimp scaleway gandi "
        "1password lastpass bitwarden proton trello asana airtable "
        "stackoverflow wordpress wix squarespace sentry twilio hubspot "
        "salesforce"
    ).split(),
    "gaming": (
        "steampowered steamcommunity epicgames ea ubisoft blizzard "
        "riotgames playstation xbox nintendo gog roblox minecraft mojang "
        "supercell king battle itch humblebundle"
    ).split(),
    "news": (
        "nytimes lemonde theguardian medium substack lefigaro liberation "
        "bbc cnn washingtonpost bloomberg economist mediapart lesechos "
        "20minutes spiegel elpais ft wsj forbes reuters"
    ).split(),
}
BRAND_CATEGORY = {
    label: category for category, labels in BRANDS.items() for label in labels
}

BASE_RISK = {
    "finance": 40,
    "social": 35,
    "shopping": 30,
    "travel": 30,
    "tech": 25,
    "gaming": 25,
    "streaming": 20,
    "news": 15,
    "other": 15,
}
DATA_KINDS = {
    "finance": ["name", "email", "phone", "address", "birthdate"],
    "social": ["name", "email", "photo", "birthdate"],
    "shopping": ["name", "email", "phone", "address"],
    "travel": ["name", "email", "phone", "birthdate"],
    "tech": ["name", "email"],
    "gaming": ["name", "email"],
    "streaming": ["name", "email"],
    "news": ["name", "email"],
    "other": ["name", "email"],
}
DIFFICULTY_RISK = {
    "easy": 0,
    "medium": 6,
    "limited": 6,
    "hard": 12,
    "impossible": 18,
}
DORMANT_BONUS = ((730, 10), (365, 6), (180, 3))
KIND_POINTS = 3
MARKETING_POINTS = 4
MAX_EMAIL_POINTS = 10


def categorize(domain: str) -> str:
    return BRAND_CATEGORY.get(domain.split(".")[0], "other")


def data_kinds(category: str) -> list[str]:
    return list(DATA_KINDS[category])


def site_name(domain: str, service: str | None) -> str:
    fallback = domain.split(".")[0].replace("-", " ").title()
    return (service or fallback)[:100]


def dormant_points(last_seen: datetime, now: datetime) -> int:
    days = (now - last_seen).days
    for limit, points in DORMANT_BONUS:
        if days > limit:
            return points
    return 0


def compute_risk(
    category: str,
    difficulty: str | None,
    emails: int,
    last_seen: datetime,
    marketing: bool,
    now: datetime,
) -> int:
    risk = BASE_RISK[category]
    risk += KIND_POINTS * len(DATA_KINDS[category])
    risk += DIFFICULTY_RISK.get(difficulty or "", 0)
    risk += min(emails // 2, MAX_EMAIL_POINTS)
    risk += dormant_points(last_seen, now)
    risk += MARKETING_POINTS if marketing else 0
    return max(0, min(100, risk))


def risk_level(risk: int) -> Level:
    if risk >= HIGH_FROM:
        return "high"
    if risk >= MEDIUM_FROM:
        return "medium"
    return "low"
