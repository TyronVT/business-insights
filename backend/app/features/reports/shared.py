"""Helpers used by more than one report slice."""

import uuid
from typing import Annotated

from fastapi import Depends, Query
from sqlalchemy.orm import Session

from app.core.deps import get_db
from app.core.exceptions import ApiError
from app.features.reports.models import Report, ReportStatus, ReportType

Db = Annotated[Session, Depends(get_db)]
PageNo = Annotated[int, Query(ge=1)]
PageSize = Annotated[int, Query(ge=1, le=100)]


def get_report_or_404(db: Session, report_id: uuid.UUID) -> Report:
    report = db.get(Report, report_id)
    if report is None:
        raise ApiError(404, "not_found", "The report does not exist.")
    return report


def require_done(report: Report) -> ReportType:
    if report.status != ReportStatus.DONE or report.report_type is None:
        raise ApiError(
            409,
            "report_not_ready",
            f"The report status is {report.status.value}. "
            "The data is available only when the status is DONE.",
            {"status": report.status.value},
        )
    return ReportType(report.report_type)
