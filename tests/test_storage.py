from datetime import datetime

from auto_planning_calendar.storage import EventStore


def test_add_event_assigns_id_and_persists(tmp_path):
    db_path = tmp_path / "data" / "calendar.db"
    store = EventStore(db_path)
    start = datetime(2026, 12, 25, 15, 0)
    end = datetime(2026, 12, 25, 16, 0)

    event = store.add_event("项目组会", start, end)

    assert event.id == 1
    assert event.title == "项目组会"
    assert event.start == start
    assert event.end == end

    reopened = EventStore(db_path)
    assert reopened.list_events() == [event]


def test_list_events_is_ordered_by_start(tmp_path):
    store = EventStore(tmp_path / "calendar.db")
    later = store.add_event(
        "晚一点", datetime(2026, 12, 22, 18, 0), datetime(2026, 12, 22, 19, 0)
    )
    earlier = store.add_event(
        "早一点", datetime(2026, 12, 22, 9, 0), datetime(2026, 12, 22, 10, 0)
    )

    assert store.list_events() == [earlier, later]


def test_list_between_returns_overlapping_events(tmp_path):
    store = EventStore(tmp_path / "calendar.db")
    yesterday = store.add_event(
        "跨天事件",
        datetime(2026, 12, 21, 23, 0),
        datetime(2026, 12, 22, 1, 0),
    )
    today = store.add_event(
        "今天事件",
        datetime(2026, 12, 22, 10, 0),
        datetime(2026, 12, 22, 11, 0),
    )
    store.add_event(
        "明天事件",
        datetime(2026, 12, 23, 10, 0),
        datetime(2026, 12, 23, 11, 0),
    )

    events = store.list_between(
        datetime(2026, 12, 22, 0, 0), datetime(2026, 12, 23, 0, 0)
    )

    assert events == [yesterday, today]


def test_search_is_case_insensitive_and_literal(tmp_path):
    store = EventStore(tmp_path / "calendar.db")
    store.add_event(
        "Project Meeting",
        datetime(2026, 12, 22, 9, 0),
        datetime(2026, 12, 22, 10, 0),
    )
    store.add_event(
        "project review",
        datetime(2026, 12, 22, 11, 0),
        datetime(2026, 12, 22, 12, 0),
    )
    store.add_event(
        "100% 完成",
        datetime(2026, 12, 22, 13, 0),
        datetime(2026, 12, 22, 14, 0),
    )

    assert [event.title for event in store.search("PROJECT")] == [
        "Project Meeting",
        "project review",
    ]
    assert [event.title for event in store.search("%")] == ["100% 完成"]
    assert store.search("不存在") == []


def test_delete_reports_whether_event_existed(tmp_path):
    store = EventStore(tmp_path / "calendar.db")
    event = store.add_event(
        "待删除", datetime(2026, 12, 22, 9, 0), datetime(2026, 12, 22, 10, 0)
    )

    assert store.delete(event.id) is True
    assert store.delete(event.id) is False
    assert store.list_events() == []


def test_update_event_reports_whether_event_existed(tmp_path):
    store = EventStore(tmp_path / "calendar.db")
    event = store.add_event(
        "旧标题", datetime(2026, 12, 22, 9, 0), datetime(2026, 12, 22, 10, 0)
    )

    assert store.update_event(
        event.id, "新标题", datetime(2026, 12, 23, 14, 0), datetime(2026, 12, 23, 15, 0)
    )
    assert store.list_events()[0].title == "新标题"
    assert (
        store.update_event(
            99, "不存在", datetime(2026, 12, 23, 14, 0), datetime(2026, 12, 23, 15, 0)
        )
        is False
    )
