from app.features.report_types.attendance.model import AttendanceStatus
from app.features.report_types.base import TableColumnSpec as Col
from app.features.report_types.base import TableSpec

TABLE = TableSpec(
    columns=(
        Col("employee", "Employee", "text", filterable=True),
        Col("date", "Date", "date"),
        Col("status", "Status", "enum", filterable=True),
        Col("hours", "Hours", "number"),
    ),
    search=("employee",),
    date_field="date",
    default_sort="date",
    enums={"status": tuple(AttendanceStatus)},
)
