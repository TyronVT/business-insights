from app.features.report_types.base import ReportTypePlugin
from app.features.report_types.project_status.build import build_record
from app.features.report_types.project_status.dashboard import build_dashboard
from app.features.report_types.project_status.fields import EVIDENCE, FIELDS, REQUIREMENTS
from app.features.report_types.project_status.model import ProjectTask
from app.features.report_types.project_status.table import TABLE
from app.features.reports.models import ReportType

PLUGIN = ReportTypePlugin(
    report_type=ReportType.PROJECT_STATUS,
    label="a project status report",
    fields=FIELDS,
    requirements=REQUIREMENTS,
    evidence=EVIDENCE,
    model=ProjectTask,
    build_record=build_record,
    build_dashboard=build_dashboard,
    table=TABLE,
)
