from datetime import datetime, timezone

from auto_planning_calendar.ical import escape_ics_text, events_to_ics, parse_ics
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


def test_parse_ics_reads_events_and_properties():
    text = """BEGIN:VCALENDAR
VERSION:2.0
BEGIN:VEVENT
UID:1@example
DTSTAMP:20261222T000000Z
DTSTART:20261225T150000
DTEND:20261225T160000
SUMMARY:项目组会
END:VEVENT
BEGIN:VEVENT
UID:2@example
DTSTART;TZID=Asia/Shanghai:20261226T090000
DTEND;TZID=Asia/Shanghai:20261226T103000
SUMMARY:读书\\,讨论
END:VEVENT
END:VCALENDAR
"""

    events = parse_ics(text)

    assert events == [
        Event(
            id=None,
            title="项目组会",
            start=datetime(2026, 12, 25, 15, 0),
            end=datetime(2026, 12, 25, 16, 0),
        ),
        Event(
            id=None,
            title="读书,讨论",
            start=datetime(2026, 12, 26, 9, 0),
            end=datetime(2026, 12, 26, 10, 30),
        ),
    ]


def test_parse_ics_unfolds_continuation_lines():
    text = (
        "BEGIN:VCALENDAR\r\n"
        "BEGIN:VEVENT\r\n"
        "DTSTART:20261225T150000\r\n"
        "DTEND:20261225T160000\r\n"
        "SUMMARY:第一行\r\n"
        " 第二行\r\n"
        "END:VEVENT\r\n"
        "END:VCALENDAR\r\n"
    )

    events = parse_ics(text)

    assert events[0].title == "第一行第二行"


def test_parse_ics_handles_all_day_and_missing_end():
    text = """BEGIN:VEVENT
DTSTART;VALUE=DATE:20261225
DTEND;VALUE=DATE:20261226
SUMMARY:全天事件
END:VEVENT
BEGIN:VEVENT
DTSTART:20261225T150000
SUMMARY:默认时长
END:VEVENT
"""

    events = parse_ics(text)

    assert events[0].start == datetime(2026, 12, 25, 0, 0)
    assert events[0].end == datetime(2026, 12, 26, 0, 0)
    assert events[1].end == datetime(2026, 12, 25, 16, 0)


def test_parse_ics_converts_utc_times_to_local():
    text = """BEGIN:VEVENT
DTSTART:20261225T150000Z
DTEND:20261225T160000Z
SUMMARY:UTC 事件
END:VEVENT
"""

    events = parse_ics(text)

    expected = (
        datetime(2026, 12, 25, 15, 0, tzinfo=timezone.utc)
        .astimezone()
        .replace(tzinfo=None)
    )
    assert events[0].start == expected


def test_parse_ics_unescapes_text():
    text = """BEGIN:VEVENT
DTSTART:20261225T150000
DTEND:20261225T160000
SUMMARY:A\\,B\\;C\\\\D\\nE
END:VEVENT
"""

    events = parse_ics(text)

    assert events[0].title == "A,B;C\\D\nE"


def test_parse_ics_skips_invalid_events():
    text = """BEGIN:VEVENT
DTSTART:bad
DTEND:20261225T160000
SUMMARY:坏日期
END:VEVENT
BEGIN:VEVENT
DTSTART:20261225T150000
DTEND:20261225T160000
END:VEVENT
BEGIN:VEVENT
DTEND:20261225T160000
SUMMARY:缺开始
END:VEVENT
BEGIN:VEVENT
DTSTART:20261225T150000
DTEND:20261225T150000
SUMMARY:结束不晚于开始
END:VEVENT
"""

    assert parse_ics(text) == []
