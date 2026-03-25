from __future__ import annotations

"""Simulated Zoho People / HR API for leave balances."""

import asyncio
from dataclasses import dataclass


@dataclass(frozen=True)
class LeaveBalance:
    employee_id: str
    annual_remaining_days: float
    sick_remaining_days: float



_MOCK_DB: dict[str, LeaveBalance] = {
    "emp-001": LeaveBalance("emp-001", annual_remaining_days=12.5, sick_remaining_days=5.0),
    "emp-002": LeaveBalance("emp-002", annual_remaining_days=3.0, sick_remaining_days=2.0),
}


async def fetch_leave_balance(employee_id: str) -> LeaveBalance | None:
    """Async to mirror real HTTP latency."""
    await asyncio.sleep(0.02)
    return _MOCK_DB.get(employee_id)


def list_known_employee_ids() -> list[str]:
    return list(_MOCK_DB.keys())
