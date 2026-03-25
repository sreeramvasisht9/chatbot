from app.tool.calendar import list_calendar_events
from app.tool.leave import get_leave_balance
from app.tool.ping import ping
from app.tool.registry import ToolRegistry


def build_default_registry() -> ToolRegistry:
    r = ToolRegistry()
    r.register("get_leave_balance", get_leave_balance)
    r.register("list_calendar_events", list_calendar_events)
    r.register("ping", ping)
    return r
