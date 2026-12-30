"""Export events as an iCalendar (.ics) file."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from .models import Event


def escape_ics_text(text: str) -> str:
    """Escape characters that have special meaning in iCalendar text."""
    return (
        text.replace("\\", "\\\\")
        .replace(";", "\\;")
        .replace(",", "\\,")
        .replace("\r\n", "\\n")
        .replace("\n", "\\n")
        .replace("\r", "\\n")
    )


def events_to_ics(events: list[Event]) -> str:
    """Convert events to an iCalendar document."""
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    lines = [
        "BEGIN:VCALENDAR",
        "VERSION:2.0",
        "PRODID:-//Auto Planning Calendar//OSSDT-26//CN",
        "CALSCALE:GREGORIAN",
        "X-WR-CALNAME:自动规划日历",
    ]
    for event in events:
        lines.extend(
            [
                "BEGIN:VEVENT",
                f"UID:{event.id}@auto-planning-calendar",
                f"DTSTAMP:{timestamp}",
                f"DTSTART:{event.start.strftime('%Y%m%dT%H%M%S')}",
                f"DTEND:{event.end.strftime('%Y%m%dT%H%M%S')}",
                f"SUMMARY:{escape_ics_text(event.title)}",
                "END:VEVENT",
            ]
        )
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def parse_ics(text: str) -> list[Event]:
    """Parse VEVENT entries from an iCalendar document."""
    lines = _unfold_ics_lines(text)
    events: list[Event] = []
    current: dict[str, str] | None = None
    for raw_line in lines:
        line = raw_line.strip("\r\n")
        if line == "BEGIN:VEVENT":
            current = {}
            continue
        if line == "END:VEVENT":
            if current is not None:
                event = _build_imported_event(current)
                if event is not None:
                    events.append(event)
            current = None
            continue
        if current is None or ":" not in line:
            continue

        name, value = line.split(":", 1)
        name = name.split(";", 1)[0].upper()
        if name in ("DTSTART", "DTEND", "SUMMARY"):
            current[name] = value
    return events


def _unfold_ics_lines(text: str) -> list[str]:
    lines: list[str] = []
    for raw_line in text.splitlines():
        if raw_line.startswith((" ", "\t")) and lines:
            lines[-1] += raw_line[1:]
        else:
            lines.append(raw_line)
    return lines


def _build_imported_event(data: dict[str, str]) -> Event | None:
    title = _unescape_ics_text(data.get("SUMMARY", "")).strip()
    if not title or "DTSTART" not in data:
        return None

    try:
        start = _parse_ics_datetime(data["DTSTART"])
    except ValueError:
        return None

    if "DTEND" in data:
        try:
            end = _parse_ics_datetime(data["DTEND"])
        except ValueError:
            return None
    else:
        end = start + timedelta(hours=1)

    if end <= start:
        return None
    return Event(id=None, title=title, start=start, end=end)


def _parse_ics_datetime(value: str) -> datetime:
    raw = value.strip()
    is_utc = raw.endswith("Z")
    if is_utc:
        raw = raw[:-1]

    parsed: datetime | None = None
    for fmt in ("%Y%m%dT%H%M%S", "%Y%m%d"):
        try:
            parsed = datetime.strptime(raw, fmt)
            break
        except ValueError:
            continue
    if parsed is None:
        raise ValueError(f"无法识别的 iCalendar 时间：{value}")

    if is_utc:
        parsed = parsed.replace(tzinfo=timezone.utc).astimezone().replace(tzinfo=None)
    return parsed


def _unescape_ics_text(text: str) -> str:
    result: list[str] = []
    index = 0
    mapping = {"n": "\n", "N": "\n", ",": ",", ";": ";", "\\": "\\"}
    while index < len(text):
        if text[index] == "\\" and index + 1 < len(text):
            escaped = text[index + 1]
            if escaped in mapping:
                result.append(mapping[escaped])
                index += 2
                continue
        result.append(text[index])
        index += 1
    return "".join(result)
