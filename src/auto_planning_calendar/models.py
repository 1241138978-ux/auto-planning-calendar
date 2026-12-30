"""Data models for the calendar."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class Event:
    """A single calendar event."""

    id: int | None
    title: str
    start: datetime
    end: datetime
