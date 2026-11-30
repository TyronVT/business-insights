"""Mounts every report slice under /reports. A new use case = a new folder + one line here."""

from fastapi import APIRouter

from app.core.errors import ERROR_RESPONSES
from app.features.reports.export_records.route import router as export_records
from app.features.reports.get_dashboard.route import router as get_dashboard
from app.features.reports.get_fields.route import router as get_fields
from app.features.reports.get_report.route import router as get_report
from app.features.reports.list_records.route import router as list_records
from app.features.reports.list_rejected_rows.route import router as list_rejected_rows
from app.features.reports.list_reports.route import router as list_reports
from app.features.reports.upload_report.route import router as upload_report

router = APIRouter(tags=["reports"], responses=ERROR_RESPONSES)
for slice_router in (
    upload_report,
    list_reports,
    get_report,
    get_dashboard,
    get_fields,
    list_records,
    export_records,
    list_rejected_rows,
):
    router.include_router(slice_router, prefix="/reports")
