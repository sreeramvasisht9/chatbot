from app.integration.calendar_mock import (
    SCENARIO_ANCHOR_WEEK_START,
    fetch_week_schedule,
)


async def list_calendar_events(employee_id: str) -> str:
    """
    Tool: weekly schedule view — backed by the mock calendar integration
    (`fetch_week_schedule`). Use case: see meetings before requesting leave.
    """
    events = await fetch_week_schedule(employee_id.strip())
    if not events:
        return (
            f"No calendar entries for `{employee_id}` in the week of "
            f"{SCENARIO_ANCHOR_WEEK_START.isoformat()} (mock data)."
        )
    lines = [
        f"Week of {SCENARIO_ANCHOR_WEEK_START.isoformat()} (Mon–Fri) — `{employee_id}`",
        "",
    ]
    for e in events:
        lines.append(
            f"- {e.day} {e.start_time}–{e.end_time} [{e.event_type}] {e.title} "
            f"— {e.location} ({e.attendee_count} attendees)"
        )
    lines.append("")
    lines.append(
        "(Mock integration: simulates fetching a work-week calendar before PTO planning.)"
    )
    return "\n".join(lines)
