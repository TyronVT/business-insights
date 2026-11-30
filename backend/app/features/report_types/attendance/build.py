"""One spreadsheet row -> one attendance record."""

from typing import Any

from app.features.report_types.attendance.fields import ATTENDANCE_STATUS
from app.features.report_types.attendance.model import AttendanceStatus
from app.processing.normalize import parse_label, parse_number, text
from app.processing.rows import Row, RowError


def build_record(row: Row) -> dict[str, Any]:
    employee = row.require("employee", text)
    day = row.require("date", row.date_parser("date"))
    status = row.get("status", lambda v: parse_label(v, ATTENDANCE_STATUS, "attendance status"))
    hours = row.get("hours", parse_number)
    if hours is not None and not 0 <= hours <= 24:
        raise RowError(f"The hours value {hours} is not between 0 and 24.")
    if status is None:
        if hours is None:
            raise RowError("Status and hours are both empty.")
        status = AttendanceStatus.PRESENT if hours > 0 else AttendanceStatus.ABSENT
    return {"employee": employee, "date": day, "status": status, "hours": hours}
