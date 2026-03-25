from app.integration import zoho_mock


async def get_leave_summary(employee_id: str) -> str:
    bal = await zoho_mock.fetch_leave_balance(employee_id)
    if not bal:
        return f"No leave record found for employee `{employee_id}`."
    return (
        f"Leave balance for `{bal.employee_id}`: "
        f"{bal.annual_remaining_days:.1f} annual days remaining, "
        f"{bal.sick_remaining_days:.1f} sick days remaining."
    )
