from datetime import datetime

from auto_planning_calendar.ical import escape_ics_text, events_to_ics
from auto_planning_calendar.models import Event


def test_events_to_ics_contains_expected_fields():
    event = Event(
        id=3,
        title="项目组会",
        start=datetime(2026, 12, 25, 15, 0),
        end=datetime(2026, 12, 25, 16, 0),
    )

    text = events_to_ics([event])

    assert text.startswith("BEGIN:VCALENDAR\r\n")
    assert text.endswith("END:VCALENDAR\r\n")
    assert "UID:3@auto-planning-calendar" in text
    assert "DTSTART:20261225T150000" in text
    assert "DTEND:20261225T160000" in text
    assert "SUMMARY:项目组会" in text
    assert text.count("BEGIN:VEVENT") == 1


def test_events_to_ics_works_without_events():
    text = events_to_ics([])

    assert "BEGIN:VEVENT" not in text
    assert "END:VCALENDAR" in text


def test_escape_ics_text_escapes_special_characters():
    assert escape_ics_text("a,b;c\\d\ne") == "a\\,b\\;c\\\\d\\ne"
    assert escape_ics_text("line1\r\nline2") == "line1\\nline2"
