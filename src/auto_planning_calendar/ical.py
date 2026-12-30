"""Export events as an iCalendar (.ics) file."""

from __future__ import annotations

from datetime import datetime, timezone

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
