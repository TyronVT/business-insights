"""All report types the system knows. Register a new type by adding its PLUGIN here."""

from app.features.report_types import attendance, financial, project_status
from app.features.report_types.base import ReportTypePlugin
from app.features.reports.models import ReportType

PLUGINS: dict[ReportType, ReportTypePlugin] = {
    p.report_type: p for p in (financial.PLUGIN, attendance.PLUGIN, project_status.PLUGIN)
}


def plugin_for(report_type: ReportType | str) -> ReportTypePlugin:
    return PLUGINS[ReportType(report_type)]
