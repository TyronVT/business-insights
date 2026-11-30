from app.features.report_types.attendance.build import build_record
from app.features.report_types.attendance.dashboard import build_dashboard
from app.features.report_types.attendance.fields import EVIDENCE, FIELDS, REQUIREMENTS
from app.features.report_types.attendance.model import AttendanceRecord
from app.features.report_types.attendance.table import TABLE
from app.features.report_types.base import ReportTypePlugin
from app.features.reports.models import ReportType

PLUGIN = ReportTypePlugin(
    report_type=ReportType.ATTENDANCE,
    label="an attendance report",
    fields=FIELDS,
    requirements=REQUIREMENTS,
    evidence=EVIDENCE,
    model=AttendanceRecord,
    build_record=build_record,
    build_dashboard=build_dashboard,
    table=TABLE,
)
