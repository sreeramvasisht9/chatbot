from collections.abc import Awaitable, Callable
from typing import Any

ToolFn = Callable[..., Awaitable[str]]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolFn] = {}

    def register(self, name: str, fn: ToolFn) -> None:
        self._tools[name] = fn

    async def call(self, name: str, **kwargs: Any) -> str:
        if name not in self._tools:
            return f"Unknown tool `{name}`."
        return await self._tools[name](**kwargs)

    def describe(self) -> str:
        lines = [
            "- get_leave_balance(employee_id: str) — HR leave balance (mock Zoho)",
            "- list_calendar_events(employee_id: str) — work-week calendar (mock Calendar API)",
            "- ping() — connectivity check",
        ]
        return "\n".join(lines)
