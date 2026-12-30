"""SQLite storage for calendar events."""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path

from .models import Event


class EventStore:
    """Persist calendar events in a local SQLite database."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self) -> Iterator[sqlite3.Connection]:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    title TEXT NOT NULL,
                    start TEXT NOT NULL,
                    end TEXT NOT NULL
                )
                """
            )

    def add_event(self, title: str, start: datetime, end: datetime) -> Event:
        """Insert an event and return it with its new id."""
        with self._connect() as conn:
            cursor = conn.execute(
                "INSERT INTO events (title, start, end) VALUES (?, ?, ?)",
                (title, start.isoformat(), end.isoformat()),
            )
            event_id = cursor.lastrowid
        return Event(id=event_id, title=title, start=start, end=end)

    def update_event(
        self, event_id: int, title: str, start: datetime, end: datetime
    ) -> bool:
        """Update an event. Return whether the event existed."""
        with self._connect() as conn:
            cursor = conn.execute(
                """
                UPDATE events
                SET title = ?, start = ?, end = ?
                WHERE id = ?
                """,
                (title, start.isoformat(), end.isoformat(), event_id),
            )
            return cursor.rowcount > 0

    def list_events(self) -> list[Event]:
        """Return all events ordered by start time."""
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT id, title, start, end FROM events ORDER BY start"
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def list_between(self, start: datetime, end: datetime) -> list[Event]:
        """Return events that overlap the [start, end) interval."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, start, end
                FROM events
                WHERE start < ? AND end > ?
                ORDER BY start
                """,
                (end.isoformat(), start.isoformat()),
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def search(self, keyword: str) -> list[Event]:
        """Return events whose title contains keyword (case-insensitive)."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, title, start, end
                FROM events
                WHERE instr(lower(title), lower(?)) > 0
                ORDER BY start
                """,
                (keyword,),
            ).fetchall()
        return [self._row_to_event(row) for row in rows]

    def delete(self, event_id: int) -> bool:
        """Delete an event by id. Return whether a row was removed."""
        with self._connect() as conn:
            cursor = conn.execute("DELETE FROM events WHERE id = ?", (event_id,))
            return cursor.rowcount > 0

    @staticmethod
    def _row_to_event(row: sqlite3.Row) -> Event:
        return Event(
            id=row["id"],
            title=row["title"],
            start=datetime.fromisoformat(row["start"]),
            end=datetime.fromisoformat(row["end"]),
        )
