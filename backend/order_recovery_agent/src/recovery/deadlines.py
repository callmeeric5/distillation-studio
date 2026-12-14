"""Paris simulation week. Every stored deadline is an exclusive UTC bound."""

import re
import unicodedata
from datetime import UTC, datetime, timedelta

from .domain import PARIS, WEEKDAYS, Conflict, local

START = datetime(2026, 3, 16, tzinfo=PARIS)
END = START + timedelta(days=7)
DAYS = "一二三四五六日"
WEEKDAY = re.compile(r"(?:星期|礼拜|周)([一二三四五六日天1-7])")
NUMBER = r"(?:[0-9]{1,2}|[零〇一二两三四五六七八九十]{1,3})"
CLOCK = re.compile(
    rf"(?P<period>凌晨|早上|上午|中午|下午|傍晚|晚上)?(?P<hour>{NUMBER})"
    rf"(?::(?P<mm>[0-9]{{2}})|[点时](?:(?P<half>半)|(?P<minute>{NUMBER})分?)?)"
)


def number(value):
    if value.isascii():
        return int(value)
    digits = "零一二三四五六七八九"
    value = value.replace("两", "二").replace("〇", "零")
    if not re.fullmatch(
        r"[一二三四五六七八九]?十[一二三四五六七八九]?|零?[零一二三四五六七八九]", value
    ):
        raise ValueError
    if "十" in value:
        tens, ones = value.split("十")
        return 10 * digits.index(tens or "一") + digits.index(ones or "零")
    return int("".join(str(digits.index(v)) for v in value))


def utc(dt):
    return dt.astimezone(UTC).isoformat()


EN_DAY = re.compile(
    r"\b(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:nesday)?|thu(?:rs?(?:day)?)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b"
)
EN_CLOCK = re.compile(
    r"\b(?:(?P<named>noon)|(?P<hour>[0-9]{1,2})"
    r"(?::(?P<minute>[0-9]{2}))?\s*(?P<period>[ap]\.?m\.?)?)(?![\w:])"
)


def parse_goal(goal):
    """Accept one weekday and at most one cutoff in the Paris simulation week."""
    text = unicodedata.normalize("NFKC", goal).casefold()
    days = list(EN_DAY.finditer(text))
    if not days:
        return parse_chinese(re.sub(r"\s+", "", text))
    if (
        len(days) != 1
        or WEEKDAY.search(text)
        or re.search(
            r"\b(next|last|today|tomorrow|yesterday|after|between|morning|afternoon|evening|tonight|midnight)\b",
            text,
        )
    ):
        return None
    day = days[0]
    index = next(i for i, d in enumerate(WEEKDAYS) if d.lower().startswith(day[0][:3]))
    start = START + timedelta(days=index)
    clocks = list(EN_CLOCK.finditer(text))
    rest = EN_CLOCK.sub(" ", text)
    if re.search(r"[0-9:]|\b(?:pm|o'clock)\b", rest) or len(clocks) > 1:
        return None
    if not clocks:
        if re.search(r"\bat\s*$", text) or re.search(
            r"\b(?:one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve)\b", text
        ):
            return None
        before = re.search(r"\b(?:before|prior to)\s+(?:this\s+)?$", text[: day.start()])
        return utc(start if before else start + timedelta(days=1))
    clock = clocks[0]
    if clock["named"]:
        return utc(start.replace(hour=12))
    hour = int(clock["hour"])
    minute = int(clock["minute"] or 0)
    if clock["period"]:
        if not 1 <= hour <= 12:
            return None
        hour = hour % 12 + (12 if clock["period"].startswith("p") else 0)
    elif not clock["minute"]:
        return None
    if hour > 23 or minute > 59:
        return None
    return utc(start.replace(hour=hour, minute=minute))


def parse_chinese(text):
    days = list(WEEKDAY.finditer(text))
    if len(days) != 1 or re.search(r"(?:上|下)(?:个)?(?:周|星期|礼拜)|今天|明天|后天|\d+月", text):
        return None
    match = days[0]
    day = match[1].replace("天", "日")
    index = int(day) - 1 if day.isascii() else DAYS.index(day)
    start = START + timedelta(days=index)
    tail = text[match.end() :]
    clocks = list(CLOCK.finditer(text))
    if not clocks:
        if re.search(r"凌晨|早上|上午|中午|下午|傍晚|晚上|[0-9]|点|时|:|之后|以后|^后", tail):
            return None
        return utc(start if tail.startswith(("前", "之前", "以前")) else start + timedelta(days=1))
    if len(clocks) != 1:
        return None
    clock = clocks[0]
    if re.match(r"[0-9:点分半]|一刻|三刻|之后|以后|后|至|到\d", text[clock.end() :]):
        return None
    if clock.start() and text[clock.start() - 1].isdigit():
        return None
    try:
        hour = number(clock["hour"])
        minute = 30 if clock["half"] else number(clock["mm"] or clock["minute"] or "0")
        period = clock["period"]
        if period and not 1 <= hour <= 12:
            return None
        if period in ("下午", "傍晚", "晚上") or (period == "中午" and hour <= 2):
            hour = hour % 12 + 12
        elif period == "凌晨" and hour == 12:
            hour = 0
        elif period == "中午" and hour < 11:
            return None
        return utc(start.replace(hour=hour, minute=minute))
    except ValueError:
        return None


def normalize(value):
    """A datetime-local form submits Paris wall time. API callers may include an offset."""
    try:
        if not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d(?::00)?(?:Z|[+-]\d\d:\d\d)?", value):
            raise ValueError
        dt = datetime.fromisoformat(value)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=PARIS)
        if START <= dt <= END:
            return utc(dt)
    except ValueError:
        pass
    raise Conflict(
        "Choose a valid deadline within the simulation week, in Paris time to the minute."
    )


def label(value, goal):
    if not value:
        return "Deadline unconfirmed"
    dt = datetime.fromisoformat(value).astimezone(PARIS)
    if dt.hour or dt.minute:
        return "Before " + local(value)
    before_day = re.search(
        r"\b(?:before|prior to)\s+(?:this\s+)?(?:mon|tue|wed|thu|fri|sat|sun)|(?:周|星期|礼拜)[一二三四五六日天1-7](?:之|以)?前",
        goal,
        re.IGNORECASE,
    )
    if dt == START or (before_day and parse_goal(goal) == value):
        return "Before " + WEEKDAYS[dt.weekday()]
    return "By end of " + WEEKDAYS[dt.weekday() - 1]


def form(obs):
    goal = obs["goal"]
    parsed = parse_goal(goal)
    saved = obs["deadline"]
    # Old unconfirmed cases may still carry the previous hard-coded Friday default.
    default = parsed if obs["pickup"] is None else saved
    choices = {}
    for value in (default, parsed):
        if not value:
            continue
        choices[value] = label(value, goal)
        dt = datetime.fromisoformat(value).astimezone(PARIS)
        if dt.hour or dt.minute or choices[value].startswith("Before "):
            midnight = dt.replace(hour=0, minute=0) + timedelta(days=1)
            if midnight <= END:
                choices[utc(midnight)] = "By end of " + WEEKDAYS[dt.weekday()]

    def wall(dt):
        return dt.astimezone(PARIS).isoformat(timespec="minutes")[:16]

    return dict(
        label=label(default, goal),
        goal_label=label(parsed, goal) if parsed else None,
        options=[dict(value=k, label=v) for k, v in choices.items()],
        local=wall(datetime.fromisoformat(default)) if default else "",
        minimum=wall(START),
        maximum=wall(END),
    )
