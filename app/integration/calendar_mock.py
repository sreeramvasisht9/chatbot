"""
Mock Calendar API (Google Calendar / Microsoft Graph–style shape).

Simulated primary use case (for demos and tests)
-----------------------------------------------
**“Show my work-week schedule before I request PTO.”**

The assistant calls this integration when the user asks about meetings or their
schedule. The mock behaves like a read-only HTTP client: async entrypoint,
small artificial latency, and deterministic JSON-serializable data per
`employee_id` so you can assert on responses in tests.

This does **not** call a real calendar; replace `fetch_week_schedule` with
`httpx` to your vendor API in production.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import date, timedelta


SCENARIO_ANCHOR_WEEK_START: date = date(2025, 3, 24)  # Monday


@dataclass(frozen=True)
class CalendarEvent:
    """One calendar block returned by the mock provider."""

    title: str
    day: date
    start_time: str
    end_time: str
    location: str
    attendee_count: int
    event_type: str  


_MOCK_CALENDARS: dict[str, list[CalendarEvent]] = {
    "emp-001": [
        CalendarEvent(
            "Sprint planning",
            date(2025, 3, 24),
            "10:00",
            "11:00",
            "Conf Room A / Meet",
            8,
            "Meeting",
        ),
        CalendarEvent(
            "Focus block — no meetings",
            date(2025, 3, 24),
            "13:00",
            "15:00",
            "Remote",
            1,
            "Focus",
        ),
        CalendarEvent(
            "1:1 with manager",
            date(2025, 3, 25),
            "15:00",
            "15:30",
            "Zoom",
            2,
            "Meeting",
        ),
    ],
    "emp-002": [
        CalendarEvent(
            "Design review",
            date(2025, 3, 24),
            "14:00",
            "15:00",
            "Studio B",
            5,
            "Meeting",
        ),
        CalendarEvent(
            "Out of office (half day)",
            date(2025, 3, 26),
            "09:00",
            "13:00",
            "—",
            0,
            "Out of office",
        ),
    ],
}


async def fetch_week_schedule(employee_id: str) -> list[CalendarEvent]:
    """
    Simulates GET /employees/{id}/calendar/week?start=SCENARIO_ANCHOR_WEEK_START.

    Returns events overlapping the mock work week Mon–Fri starting
    SCENARIO_ANCHOR_WEEK_START, sorted by day and start time.
    """
    await asyncio.sleep(0.02)
    eid = employee_id.strip()
    events = list(_MOCK_CALENDARS.get(eid, []))
    week_end = _add_weekdays(SCENARIO_ANCHOR_WEEK_START, 4)
    filtered = [e for e in events if SCENARIO_ANCHOR_WEEK_START <= e.day <= week_end]
    return sorted(filtered, key=lambda e: (e.day, e.start_time))


def _add_weekdays(d: date, n: int) -> date:
    """Add n calendar days (simple; demo only)."""
    return d + timedelta(days=n)


async def fetch_events_for_employee(employee_id: str) -> list[CalendarEvent]:
    """Backward-compatible alias: full mock list for the employee (no week filter)."""
    await asyncio.sleep(0.02)
    return list(_MOCK_CALENDARS.get(employee_id.strip(), []))
