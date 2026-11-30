"""How an attendance report is recognised: header wording, required fields, value words."""

from app.features.report_types.attendance.model import AttendanceStatus
from app.features.report_types.base import Evidence, FieldSpec, Requirement

# fmt: off
FIELDS = (
    FieldSpec("employee", 3.0, (
        "employee", "employee name", "employee id", "emp", "emp name", "emp id", "emp no",
        "staff", "staff name", "staff member", "worker", "name", "full name", "person",
        "team member",
    )),
    FieldSpec("date", 1.0, (
        "date", "day", "work date", "attendance date", "shift date", "working date",
    )),
    FieldSpec("status", 1.0, (
        "status", "attendance", "attendance status", "presence", "present absent",
    )),
    FieldSpec("hours", 2.5, (
        "hours", "hours worked", "hrs", "hrs worked", "worked hours", "time worked",
        "total hours", "working hours", "duration",
    )),
)

ATTENDANCE_STATUS = {
    AttendanceStatus.PRESENT: (
        "present", "p", "yes", "y", "attended", "on time", "in", "checked in", "remote", "wfh",
        "work from home", "✓", "✔", "x",
    ),
    AttendanceStatus.ABSENT: (
        "absent", "a", "no", "n", "absence", "no show", "missing", "awol", "unexcused",
    ),
    AttendanceStatus.LATE: ("late", "l", "tardy", "late arrival", "delayed"),
    AttendanceStatus.ON_LEAVE: (
        "leave", "on leave", "vacation", "holiday", "sick", "sick leave", "pto", "annual leave",
        "day off", "off", "ooo", "out of office", "maternity leave", "paternity leave",
        "bereavement", "personal leave",
    ),
}
# fmt: on

REQUIREMENTS = (
    Requirement(("employee",), "an employee column (for example, Employee or Name)"),
    Requirement(("date",), "a date column (for example, Date or Work Date)"),
    Requirement(("status", "hours"), "a status column or an hours column"),
)

EVIDENCE = Evidence("status", ATTENDANCE_STATUS)
