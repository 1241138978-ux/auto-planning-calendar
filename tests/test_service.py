from datetime import date, datetime, time

import pytest

from auto_planning_calendar.parser import ParseError
from auto_planning_calendar.service import CalendarService
from auto_planning_calendar.storage import EventStore

NOW = datetime(2026, 12, 22, 10, 0)


def make_service(tmp_path):
    store = EventStore(tmp_path / "calendar.db")
    return CalendarService(store, now_func=lambda: NOW)


def test_add_from_text_uses_default_duration(tmp_path):
    service = make_service(tmp_path)

    event = service.add_from_text("明天下午3点 项目组会")

    assert event.id == 1
    assert event.title == "项目组会"
    assert event.start == datetime(2026, 12, 23, 15, 0)
    assert event.end == datetime(2026, 12, 23, 16, 0)


def test_add_from_text_supports_custom_duration(tmp_path):
    service = make_service(tmp_path)

    event = service.add_from_text("2026-12-25 14:00 组会", duration_minutes=90)

    assert event.start == datetime(2026, 12, 25, 14, 0)
    assert event.end == datetime(2026, 12, 25, 15, 30)


@pytest.mark.parametrize("duration", [0, -15])
def test_add_rejects_non_positive_duration(tmp_path, duration):
    service = make_service(tmp_path)

    with pytest.raises(ValueError, match="时长"):
        service.add_from_text("明天下午3点 项目组会", duration_minutes=duration)


def test_add_uses_duration_from_text(tmp_path):
    service = make_service(tmp_path)

    event = service.add_from_text("明天下午3点 项目组会 2小时")

    assert event.start == datetime(2026, 12, 23, 15, 0)
    assert event.end == datetime(2026, 12, 23, 17, 0)


def test_explicit_duration_overrides_text_duration(tmp_path):
    service = make_service(tmp_path)

    event = service.add_from_text("明天下午3点 项目组会 2小时", duration_minutes=30)

    assert event.start == datetime(2026, 12, 23, 15, 0)
    assert event.end == datetime(2026, 12, 23, 15, 30)


def test_edit_from_text_replaces_event(tmp_path):
    service = make_service(tmp_path)
    event = service.add_from_text("2026-12-25 14:00 项目组会")

    updated = service.edit_from_text(event.id, "2026-12-26 09:30 项目复盘 90分钟")

    assert updated is not None
    assert updated.id == event.id
    assert updated.title == "项目复盘"
    assert updated.start == datetime(2026, 12, 26, 9, 30)
    assert updated.end == datetime(2026, 12, 26, 11, 0)
    assert service.list_events("all") == [updated]


def test_edit_missing_event_returns_none(tmp_path):
    service = make_service(tmp_path)

    assert service.edit_from_text(99, "2026-12-26 09:30 项目复盘") is None


def test_edit_rejects_invalid_duration(tmp_path):
    service = make_service(tmp_path)
    event = service.add_from_text("2026-12-25 14:00 项目组会")

    with pytest.raises(ValueError, match="时长"):
        service.edit_from_text(
            event.id, "2026-12-26 09:30 项目复盘", duration_minutes=0
        )


def test_add_propagates_parse_error(tmp_path):
    service = make_service(tmp_path)

    with pytest.raises(ParseError):
        service.add_from_text("明天 项目组会")


def test_list_events_scope(tmp_path):
    service = make_service(tmp_path)
    service.store.add_event(
        "跨天事件",
        datetime(2026, 12, 21, 23, 0),
        datetime(2026, 12, 22, 0, 30),
    )
    service.store.add_event(
        "今天事件",
        datetime(2026, 12, 22, 10, 0),
        datetime(2026, 12, 22, 11, 0),
    )
    service.store.add_event(
        "本周事件",
        datetime(2026, 12, 28, 10, 0),
        datetime(2026, 12, 28, 11, 0),
    )
    service.store.add_event(
        "下周事件",
        datetime(2026, 12, 29, 10, 0),
        datetime(2026, 12, 29, 11, 0),
    )

    assert [event.title for event in service.list_events("today")] == [
        "跨天事件",
        "今天事件",
    ]
    assert [event.title for event in service.list_events("week")] == [
        "跨天事件",
        "今天事件",
        "本周事件",
    ]
    assert len(service.list_events("all")) == 4


def test_list_events_rejects_unknown_scope(tmp_path):
    service = make_service(tmp_path)

    with pytest.raises(ValueError, match="范围"):
        service.list_events("month")


def test_search_and_delete_delegate_to_store(tmp_path):
    service = make_service(tmp_path)
    event = service.add_from_text("2026-12-25 14:00 项目组会")

    assert [item.title for item in service.search("项目")] == ["项目组会"]
    assert service.delete(event.id) is True
    assert service.search("项目") == []


def test_export_ics_creates_parent_directory_and_writes_file(tmp_path):
    service = make_service(tmp_path)
    service.add_from_text("2026-12-25 14:00 项目组会")
    output = tmp_path / "exports" / "calendar.ics"

    count = service.export_ics(output)

    assert count == 1
    text = output.read_bytes().decode("utf-8")
    assert "BEGIN:VCALENDAR" in text
    assert "SUMMARY:项目组会" in text


def test_free_slots_without_events_returns_whole_window(tmp_path):
    service = make_service(tmp_path)
    day = date(2026, 12, 25)

    slots = service.free_slots(day, time(9, 0), time(12, 0), 60)

    assert slots == [(datetime(2026, 12, 25, 9, 0), datetime(2026, 12, 25, 12, 0))]


def test_free_slots_merges_overlapping_events_and_checks_duration(tmp_path):
    service = make_service(tmp_path)
    day = date(2026, 12, 25)
    service.store.add_event(
        "A", datetime(2026, 12, 25, 9, 30), datetime(2026, 12, 25, 10, 15)
    )
    service.store.add_event(
        "B", datetime(2026, 12, 25, 10, 0), datetime(2026, 12, 25, 11, 0)
    )

    slots = service.free_slots(day, time(9, 0), time(12, 0), 60)

    assert slots == [(datetime(2026, 12, 25, 11, 0), datetime(2026, 12, 25, 12, 0))]


def test_free_slots_ignores_events_outside_window(tmp_path):
    service = make_service(tmp_path)
    day = date(2026, 12, 25)
    service.store.add_event(
        "早", datetime(2026, 12, 25, 8, 0), datetime(2026, 12, 25, 9, 0)
    )
    service.store.add_event(
        "晚", datetime(2026, 12, 25, 12, 0), datetime(2026, 12, 25, 13, 0)
    )

    slots = service.free_slots(day, time(9, 0), time(12, 0), 60)

    assert slots == [(datetime(2026, 12, 25, 9, 0), datetime(2026, 12, 25, 12, 0))]


@pytest.mark.parametrize(
    ("work_start", "work_end", "duration"),
    [(time(18, 0), time(9, 0), 60), (time(9, 0), time(12, 0), 0)],
)
def test_free_slots_rejects_invalid_arguments(tmp_path, work_start, work_end, duration):
    service = make_service(tmp_path)

    with pytest.raises(ValueError):
        service.free_slots(date(2026, 12, 25), work_start, work_end, duration)


def test_plan_event_uses_earliest_free_slot(tmp_path):
    service = make_service(tmp_path)
    service.store.add_event(
        "已有会议",
        datetime(2026, 12, 25, 10, 0),
        datetime(2026, 12, 25, 11, 0),
    )

    event = service.plan_event(
        "新会议",
        date(2026, 12, 25),
        time(9, 0),
        time(12, 0),
        60,
    )

    assert event is not None
    assert event.title == "新会议"
    assert event.start == datetime(2026, 12, 25, 9, 0)
    assert event.end == datetime(2026, 12, 25, 10, 0)


def test_plan_event_returns_none_without_free_slot(tmp_path):
    service = make_service(tmp_path)
    service.store.add_event(
        "占满上午",
        datetime(2026, 12, 25, 9, 0),
        datetime(2026, 12, 25, 12, 0),
    )

    assert (
        service.plan_event("新会议", date(2026, 12, 25), time(9, 0), time(12, 0), 60)
        is None
    )


def test_plan_event_rejects_empty_title(tmp_path):
    service = make_service(tmp_path)

    with pytest.raises(ValueError, match="标题"):
        service.plan_event("   ", date(2026, 12, 25), time(9, 0), time(12, 0), 60)


def test_import_ics_adds_events(tmp_path):
    service = make_service(tmp_path)
    ics_file = tmp_path / "import.ics"
    ics_file.write_text(
        """BEGIN:VCALENDAR
BEGIN:VEVENT
DTSTART:20261225T150000
DTEND:20261225T160000
SUMMARY:导入会议
END:VEVENT
BEGIN:VEVENT
DTSTART:20261226T090000
DTEND:20261226T103000
SUMMARY:另一场会议
END:VEVENT
END:VCALENDAR
""",
        encoding="utf-8",
    )

    count = service.import_ics(ics_file)

    assert count == 2
    assert [event.title for event in service.list_events("all")] == [
        "导入会议",
        "另一场会议",
    ]


def test_import_ics_without_events_returns_zero(tmp_path):
    service = make_service(tmp_path)
    ics_file = tmp_path / "empty.ics"
    ics_file.write_text("BEGIN:VCALENDAR\nEND:VCALENDAR\n", encoding="utf-8")

    assert service.import_ics(ics_file) == 0
    assert service.list_events("all") == []
