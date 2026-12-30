"""Parse simple Chinese natural-language event descriptions."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

WEEKDAYS = {"一": 0, "二": 1, "三": 2, "四": 3, "五": 4, "六": 5, "日": 6, "天": 6}
RELATIVE_DAYS = {"今天": 0, "明天": 1, "后天": 2, "大后天": 3}
SPECIAL_DAY_PERIODS = {
    "今晚": (0, "晚上"),
    "明晚": (1, "晚上"),
    "明早": (1, "早上"),
}

DATE_PATTERNS = [
    re.compile(r"(?P<year>\d{4})[-/](?P<month>\d{1,2})[-/](?P<day>\d{1,2})"),
    re.compile(r"(?P<month>\d{1,2})月(?P<day>\d{1,2})[日号]"),
    re.compile(r"(?P<next_month>下个?月)\s*(?P<next_day>\d{1,2})[日号]"),
    re.compile(r"(?P<days_ahead>\d+)\s*天(?:后|以后)"),
    re.compile(r"(?P<weeks_ahead>\d+)\s*(?:周|星期)(?:后|以后)"),
    re.compile(r"大后天|今天|明天|后天"),
    re.compile(r"今晚|明晚|明早"),
    re.compile(r"(?P<prefix>下下|下|本)?(?:周|星期)(?P<weekday>[一二三四五六日天])"),
]

TIME_PATTERN = re.compile(
    r"(?P<period>凌晨|早上|上午|中午|下午|傍晚|晚上)?\s*"
    r"(?P<hour>\d{1,2})"
    r"(?:(?::|：)(?P<minute_colon>\d{2})|"
    r"点(?:(?P<half>半)|(?P<minute_after>\d{1,2})分?)?)"
)

DURATION_PATTERN = re.compile(
    r"(?P<one_and_half>(?:一|1)个半小时)"
    r"|(?P<half_hour>半(?:个)?小时)"
    r"|(?P<combined_hours>\d+(?:\.\d+)?)\s*(?:个)?\s*小时"
    r"\s*(?P<combined_minutes>\d+)\s*分钟"
    r"|(?P<hours>\d+(?:\.\d+)?)\s*(?:个)?\s*小时"
    r"|(?P<minutes>\d+)\s*分钟"
)


class ParseError(ValueError):
    """Raised when an event description cannot be parsed."""


@dataclass(frozen=True)
class ParsedEvent:
    """The title, start time and optional duration parsed from a description."""

    title: str
    start: datetime
    duration_minutes: int | None = None


def parse_event_text(text: str, now: datetime | None = None) -> ParsedEvent:
    """Parse text like ``明天下午3点 项目组会`` into a title and start time."""
    if not text or not text.strip():
        raise ParseError("事件描述不能为空")

    now = now or datetime.now()
    today = now.date()

    date_match = _find_date(text, today)
    time_match = TIME_PATTERN.search(text)
    if time_match is None:
        raise ParseError("没有找到具体时间，请在描述中写明时间，例如：明天下午3点")

    event_date = date_match[0] if date_match else today
    default_period = date_match[2] if date_match else None
    event_time = _resolve_time(time_match, default_period)

    duration_match = DURATION_PATTERN.search(text)
    duration_minutes = (
        _resolve_duration(duration_match) if duration_match is not None else None
    )

    spans = [time_match.span()]
    if date_match:
        spans.append(date_match[1])
    if duration_match is not None:
        spans.append(duration_match.span())
    title = _remove_spans(text, spans)

    if not title:
        raise ParseError("没有找到事件标题，例如：明天下午3点 开会")

    return ParsedEvent(
        title=title,
        start=datetime.combine(event_date, event_time),
        duration_minutes=duration_minutes,
    )


def _find_date(
    text: str, today: date
) -> tuple[date, tuple[int, int], str | None] | None:
    candidates: list[tuple[int, int, re.Match[str]]] = []
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(text):
            candidates.append((match.start(), match.end(), match))
    if not candidates:
        return None

    candidates.sort(key=lambda item: (item[0], item[1]))
    _, _, match = candidates[0]
    parsed_date, default_period = _resolve_date(match, today)
    return parsed_date, match.span(), default_period


def _resolve_date(match: re.Match[str], today: date) -> tuple[date, str | None]:
    groups = match.groupdict()
    try:
        if groups.get("year") is not None:
            return (
                date(int(groups["year"]), int(groups["month"]), int(groups["day"])),
                None,
            )
        if groups.get("month") is not None:
            candidate = date(today.year, int(groups["month"]), int(groups["day"]))
            if candidate < today:
                candidate = candidate.replace(year=today.year + 1)
            return candidate, None
        if groups.get("next_month") is not None:
            year = today.year + (1 if today.month == 12 else 0)
            month = 1 if today.month == 12 else today.month + 1
            return date(year, month, int(groups["next_day"])), None
        if groups.get("days_ahead") is not None:
            return today + timedelta(days=int(groups["days_ahead"])), None
        if groups.get("weeks_ahead") is not None:
            return today + timedelta(weeks=int(groups["weeks_ahead"])), None
        if "weekday" in groups:
            return _resolve_weekday(groups["prefix"], groups["weekday"], today), None
    except ValueError as exc:
        raise ParseError(f"日期不合法：{match.group(0)}") from exc

    special = SPECIAL_DAY_PERIODS.get(match.group(0))
    if special is not None:
        offset, period = special
        return today + timedelta(days=offset), period

    relative = RELATIVE_DAYS[match.group(0)]
    return today + timedelta(days=relative), None


def _resolve_weekday(prefix: str | None, weekday_text: str, today: date) -> date:
    target = WEEKDAYS[weekday_text]
    monday = today - timedelta(days=today.weekday())

    if prefix == "下下":
        return monday + timedelta(days=14 + target)
    if prefix == "下":
        return monday + timedelta(days=7 + target)
    if prefix == "本":
        return monday + timedelta(days=target)

    days_ahead = (target - today.weekday()) % 7
    return today + timedelta(days=days_ahead)


def _resolve_duration(match: re.Match[str]) -> int:
    if match.group("one_and_half"):
        minutes = 90
    elif match.group("half_hour"):
        minutes = 30
    elif match.group("combined_hours") is not None:
        minutes = round(float(match.group("combined_hours")) * 60) + int(
            match.group("combined_minutes")
        )
    elif match.group("hours") is not None:
        minutes = round(float(match.group("hours")) * 60)
    else:
        minutes = int(match.group("minutes"))

    if minutes <= 0:
        raise ParseError("事件时长必须大于 0 分钟")
    return minutes


def _resolve_time(match: re.Match[str], default_period: str | None = None) -> time:
    hour = int(match.group("hour"))
    minute_text = match.group("minute_colon")
    if minute_text is not None:
        minute = int(minute_text)
    elif match.group("half"):
        minute = 30
    elif match.group("minute_after") is not None:
        minute = int(match.group("minute_after"))
    else:
        minute = 0

    period = match.group("period") or default_period
    if period in ("下午", "傍晚", "晚上", "中午") and hour < 12:
        hour += 12
    elif period == "凌晨" and hour == 12:
        hour = 0

    if not 0 <= hour <= 23 or not 0 <= minute <= 59:
        raise ParseError(f"时间不合法：{match.group(0)}")
    return time(hour, minute)


def _remove_spans(text: str, spans: list[tuple[int, int]]) -> str:
    result = text
    for start, end in sorted(spans, key=lambda span: span[0], reverse=True):
        result = result[:start] + " " + result[end:]
    result = re.sub(r"\s+", " ", result)
    return result.strip(" \t\r\n,，。.;；:：-—")
