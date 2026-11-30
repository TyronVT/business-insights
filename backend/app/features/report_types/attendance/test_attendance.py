from datetime import date

from app.features.report_types.attendance.fields import ATTENDANCE_STATUS
from app.features.report_types.attendance.model import AttendanceStatus
from app.features.reports.models import ReportType
from app.processing.normalize import parse_label
from app.processing.save import build_records
from tests.support import table

ATT = ReportType.ATTENDANCE


def test_status_derived_from_hours():
    t = table(["Employee", "Date", "Hours"], ["Ann", "2026-01-01", "8"], ["Bo", "2026-01-01", "0"])
    mapping = {"employee": "Employee", "date": "Date", "hours": "Hours"}
    result = build_records(ATT, t, mapping)
    assert [r["status"] for r in result.records] == [
        AttendanceStatus.PRESENT,
        AttendanceStatus.ABSENT,
    ]


def test_dayfirst_detected_per_column():
    t = table(["Employee", "Date", "Status"], ["A", "01/02/2026", "P"], ["B", "25/02/2026", "P"])
    mapping = {"employee": "Employee", "date": "Date", "status": "Status"}
    result = build_records(ATT, t, mapping)
    assert result.records[0]["date"] == date(2026, 2, 1)


def test_hours_outside_a_day_reject_the_row():
    t = table(["Employee", "Date", "Hours"], ["Ann", "2026-01-01", "8"], ["Bo", "2026-01-01", "25"])
    result = build_records(ATT, t, {"employee": "Employee", "date": "Date", "hours": "Hours"})
    assert result.rejected[0].reason == "The hours value 25 is not between 0 and 24."


def test_status_words():
    assert parse_label("P", ATTENDANCE_STATUS, "s") == AttendanceStatus.PRESENT
    assert parse_label("✓", ATTENDANCE_STATUS, "s") == AttendanceStatus.PRESENT
    assert parse_label("Sick Leave", ATTENDANCE_STATUS, "s") == AttendanceStatus.ON_LEAVE
    assert parse_label("Tardy", ATTENDANCE_STATUS, "s") == AttendanceStatus.LATE
