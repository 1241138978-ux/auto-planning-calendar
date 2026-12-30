"""Application logic for adding, listing, searching and exporting events."""

from __future__ import annotations

from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from pathlib import Path

from .ical import events_to_ics, parse_ics
from .models import Event
from .parser import ParsedEvent, parse_event_text
from .storage import EventStore

VALID_SCOPES = ("today", "week", "all")
ParseFunc = Callable[[str, datetime], ParsedEvent]


class CalendarService:
    """Coordinate parsing, storage and export for the calendar CLI."""

    def __init__(
        self,
        store: EventStore,
        now_func: Callable[[], datetime] | None = None,
        parse_func: ParseFunc | None = None,
    ) -> None:
        self.store = store
        self._now = now_func or datetime.now
        self._parse = parse_func or parse_event_text

    def add_from_text(self, text: str, duration_minutes: int | None = None) -> Event:
        """Parse a natural-language description and save the event."""
        parsed = self._parse(text, self._now())
        minutes = self._resolve_duration(parsed, duration_minutes)
        end = parsed.start + timedelta(minutes=minutes)
        return self.store.add_event(parsed.title, parsed.start, end)

    def edit_from_text(
        self,
        event_id: int,
        text: str,
        duration_minutes: int | None = None,
    ) -> Event | None:
        """Parse a description and replace an existing event."""
        parsed = self._parse(text, self._now())
        minutes = self._resolve_duration(parsed, duration_minutes)
        end = parsed.start + timedelta(minutes=minutes)
        if not self.store.update_event(event_id, parsed.title, parsed.start, end):
            return None
        return Event(
            id=event_id,
            title=parsed.title,
            start=parsed.start,
            end=end,
        )

    @staticmethod
    def _resolve_duration(parsed: ParsedEvent, duration_minutes: int | None) -> int:
        if duration_minutes is not None:
            if duration_minutes <= 0:
                raise ValueError("事件时长必须大于 0 分钟")
            return duration_minutes
        if parsed.duration_minutes is not None:
            return parsed.duration_minutes
        return 60

    def list_events(self, scope: str = "all") -> list[Event]:
        """List events for today, the next seven days, or all time."""
        if scope not in VALID_SCOPES:
            raise ValueError(f"不支持的范围：{scope}")

        if scope == "all":
            return self.store.list_events()

        now = self._now()
        start = now.replace(hour=0, minute=0, second=0, microsecond=0)
        days = 1 if scope == "today" else 7
        return self.store.list_between(start, start + timedelta(days=days))

    def search(self, keyword: str) -> list[Event]:
        """Search events by title keyword."""
        return self.store.search(keyword)

    def delete(self, event_id: int) -> bool:
        """Delete an event by id."""
        return self.store.delete(event_id)

    def export_ics(self, output_path: str | Path) -> int:
        """Write all events to an iCalendar file and return the event count."""
        events = self.store.list_events()
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(events_to_ics(events), encoding="utf-8")
        return len(events)

    def import_ics(self, input_path: str | Path) -> int:
        """Read an iCalendar file and add its events to the store."""
        text = Path(input_path).read_text(encoding="utf-8")
        imported = parse_ics(text)
        for event in imported:
            self.store.add_event(event.title, event.start, event.end)
        return len(imported)

    def free_slots(
        self,
        day: date,
        work_start: time,
        work_end: time,
        duration_minutes: int = 60,
    ) -> list[tuple[datetime, datetime]]:
        """Find free intervals of at least duration_minutes in a day."""
        if duration_minutes <= 0:
            raise ValueError("事件时长必须大于 0 分钟")
        if work_start >= work_end:
            raise ValueError("开始时间必须早于结束时间")

        window_start = datetime.combine(day, work_start)
        window_end = datetime.combine(day, work_end)
        events = self.store.list_between(window_start, window_end)
        busy = [
            (max(event.start, window_start), min(event.end, window_end))
            for event in events
        ]

        gaps: list[tuple[datetime, datetime]] = []
        cursor = window_start
        for busy_start, busy_end in busy:
            if busy_end <= cursor:
                continue
            if busy_start > cursor:
                self._append_gap(gaps, cursor, busy_start, duration_minutes)
            cursor = max(cursor, busy_end)
        if cursor < window_end:
            self._append_gap(gaps, cursor, window_end, duration_minutes)
        return gaps

    @staticmethod
    def _append_gap(
        gaps: list[tuple[datetime, datetime]],
        start: datetime,
        end: datetime,
        duration_minutes: int,
    ) -> None:
        if end - start >= timedelta(minutes=duration_minutes):
            gaps.append((start, end))

    def plan_event(
        self,
        title: str,
        day: date,
        work_start: time,
        work_end: time,
        duration_minutes: int = 60,
    ) -> Event | None:
        """Add an event in the earliest free slot of the given day."""
        title = title.strip()
        if not title:
            raise ValueError("事件标题不能为空")

        slots = self.free_slots(day, work_start, work_end, duration_minutes)
        if not slots:
            return None

        start = slots[0][0]
        end = start + timedelta(minutes=duration_minutes)
        return self.store.add_event(title, start, end)
