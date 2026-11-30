import uuid

from fastapi import APIRouter

from app.features.reports.models import Report
from app.features.reports.schemas import ReportDetail
from app.features.reports.shared import Db, get_report_or_404
from app.features.reports.status import fail_stale

router = APIRouter()


@router.get("/{report_id}", response_model=ReportDetail, summary="Get one report")
def get_report(db: Db, report_id: uuid.UUID) -> Report:
    fail_stale(db)
    return get_report_or_404(db, report_id)
