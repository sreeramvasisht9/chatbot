from __future__ import annotations

import json
import logging
import re
from typing import Any

import httpx

from app.config import Settings
from app.memory.protocol import ChatMessage
from app.tool.registry import ToolRegistry

logger = logging.getLogger(__name__)


def _extract_employee_id(text: str) -> str:
    m = re.search(r"emp-\d{3}", text, re.IGNORECASE)
    if m:
        return m.group(0).lower()
    return "emp-001"


async def run_stateless_agent(
    *,
    settings: Settings,
    user_message: str,
    history: list[ChatMessage],
    tools: ToolRegistry,
) -> dict[str, Any]:
    """
    Stateless agent: history is read-only context; no hidden server-side agent state.
    Returns: { "reply": str, "tool_name": str|None, "tool_payload": dict|None }
    """
    if settings.openai_api_key:
        return await _openai_agent(settings, user_message, history, tools)
    return await _mock_agent(user_message, tools)


async def _mock_agent(user_message: str, tools: ToolRegistry) -> dict[str, Any]:
    text = user_message.lower()
    employee_id = _extract_employee_id(user_message)

    tool_name: str | None = None
    tool_payload: dict[str, Any] | None = None
    reply: str

    if "ping" in text or text.strip() == "ping":
        tool_name = "ping"
        tool_payload = {}
        reply = await tools.call("ping")
    elif any(k in text for k in ("leave", "pto", "vacation", "time off", "holiday")):
        tool_name = "get_leave_balance"
        tool_payload = {"employee_id": employee_id}
        reply = await tools.call("get_leave_balance", employee_id=employee_id)
    elif any(
        k in text
        for k in (
            "calendar",
            "meeting",
            "schedule",
            "event",
            "this week",
            "my week",
            "week's",
        )
    ):
        tool_name = "list_calendar_events"
        tool_payload = {"employee_id": employee_id}
        reply = await tools.call("list_calendar_events", employee_id=employee_id)
    else:
        reply = (
            "I can check **leave balances**, **weekly calendar (meetings / PTO planning)**, "
            "or **ping**. Try: `Leave balance for emp-002`, "
            "`What's my schedule this week for emp-001?`, or `ping`."
        )

    return {"reply": reply, "tool_name": tool_name, "tool_payload": tool_payload}


async def _openai_agent(
    settings: Settings,
    user_message: str,
    history: list[ChatMessage],
    tools: ToolRegistry,
) -> dict[str, Any]:
    messages: list[dict[str, Any]] = [
        {
            "role": "system",
            "content": (
                "You are a helpful assistant. Use tools when the user asks about "
                "leave/PTO or calendar/meetings. Employee ids look like emp-001."
            ),
        }
    ]
    for m in history[-20:]:
        messages.append({"role": m.role, "content": m.content})
    messages.append({"role": "user", "content": user_message})

    tool_defs = [
        {
            "type": "function",
            "function": {
                "name": "get_leave_balance",
                "description": "Get remaining leave days for an employee",
                "parameters": {
                    "type": "object",
                    "properties": {"employee_id": {"type": "string"}},
                    "required": ["employee_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "list_calendar_events",
                "description": "List upcoming calendar events",
                "parameters": {
                    "type": "object",
                    "properties": {"employee_id": {"type": "string"}},
                    "required": ["employee_id"],
                },
            },
        },
        {
            "type": "function",
            "function": {
                "name": "ping",
                "description": "Health check",
                "parameters": {"type": "object", "properties": {}},
            },
        },
    ]

    url = "https://api.openai.com/v1/chat/completions"
    headers = {"Authorization": f"Bearer {settings.openai_api_key}"}
    payload = {
        "model": settings.openai_model,
        "messages": messages,
        "tools": tool_defs,
        "tool_choice": "auto",
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        r = await client.post(url, headers=headers, json=payload)
        r.raise_for_status()
        data = r.json()
    choice = data["choices"][0]["message"]
    tool_calls = choice.get("tool_calls") or []

    if not tool_calls:
        return {
            "reply": choice.get("content") or "",
            "tool_name": None,
            "tool_payload": None,
        }

    tc = tool_calls[0]
    fname = tc["function"]["name"]
    args = json.loads(tc["function"].get("arguments") or "{}")
    tool_result = await tools.call(fname, **args)

    messages.append(choice)
    messages.append(
        {
            "role": "tool",
            "tool_call_id": tc["id"],
            "content": tool_result,
        }
    )
    payload2 = {
        "model": settings.openai_model,
        "messages": messages,
    }
    async with httpx.AsyncClient(timeout=60.0) as client:
        r2 = await client.post(url, headers=headers, json=payload2)
        r2.raise_for_status()
        data2 = r2.json()
    final = data2["choices"][0]["message"].get("content") or tool_result
    return {"reply": final, "tool_name": fname, "tool_payload": args}
