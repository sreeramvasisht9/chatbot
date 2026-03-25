from app.service.leave_service import get_leave_summary


async def get_leave_balance(employee_id: str) -> str:
    return await get_leave_summary(employee_id.strip())
