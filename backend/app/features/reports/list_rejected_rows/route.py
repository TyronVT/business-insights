import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.features.reports.models import RejectedRow
from app.features.reports.schemas import Page, RejectedRowOut
from app.features.reports.shared import Db, PageNo, PageSize, get_report_or_404

router = APIRouter()


@router.get(
    "/{report_id}/rejected-rows",
    response_model=Page[RejectedRowOut],
    summary="Rows that could not be saved, with reasons",
)
def list_rejected_rows(
    db: Db, report_id: uuid.UUID, page: PageNo = 1, page_size: PageSize = 25
) -> Page[RejectedRowOut]:
    get_report_or_404(db, report_id)
    where = RejectedRow.report_id == report_id
    total = db.scalar(select(func.count()).where(where)) or 0
    rows = db.scalars(
        select(RejectedRow)
        .where(where)
        .order_by(RejectedRow.row_number)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    return Page[RejectedRowOut](
        items=[RejectedRowOut.model_validate(r) for r in rows],
        total=total,
        page=page,
        page_size=page_size,
    )
