"""Application logic for adding, listing, searching and exporting events."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path

from .ical import events_to_ics
from .models import Event
from .parser import parse_event_text
from .storage import EventStore

VALID_SCOPES = ("today", "week", "all")


class CalendarService:
    """Coordinate parsing, storage and export for the calendar CLI."""

    def __init__(
        self,
        store: EventStore,
        now_func: Callable[[], datetime] | None = None,
    ) -> None:
        self.store = store
        self._now = now_func or datetime.now

    def add_from_text(self, text: str, duration_minutes: int = 60) -> Event:
        """Parse a natural-language description and save the event."""
        if duration_minutes <= 0:
            raise ValueError("事件时长必须大于 0 分钟")

        parsed = parse_event_text(text, self._now())
        end = parsed.start + timedelta(minutes=duration_minutes)
        return self.store.add_event(parsed.title, parsed.start, end)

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
