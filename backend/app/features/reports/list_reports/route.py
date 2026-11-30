from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select

from app.features.reports.models import Report, ReportStatus, ReportType
from app.features.reports.schemas import Page, ReportSummary
from app.features.reports.shared import Db, PageNo, PageSize
from app.features.reports.status import fail_stale

router = APIRouter()


@router.get("", response_model=Page[ReportSummary], summary="List reports")
def list_reports(
    db: Db,
    page: PageNo = 1,
    page_size: PageSize = 20,
    report_type: Annotated[ReportType | None, Query(alias="type")] = None,
    status: ReportStatus | None = None,
) -> Page[ReportSummary]:
    fail_stale(db)  # the UI polls this while any report is non-final
    stmt = select(Report)
    if report_type:
        stmt = stmt.where(Report.report_type == report_type)
    if status:
        stmt = stmt.where(Report.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(
        stmt.order_by(Report.created_at.desc(), Report.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page[ReportSummary](
        items=[ReportSummary.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
