import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.features.report_types.registry import plugin_for
from app.features.reports.filters import as_columns, report_fields
from app.features.reports.schemas import ReportFields
from app.features.reports.shared import Db, get_report_or_404, require_done

router = APIRouter()


@router.get(
    "/{report_id}/fields",
    response_model=ReportFields,
    summary="Fields you can filter by",
    description="The report type's fields, then the file's own unmapped columns "
    "(`extra:<header>`), each with its type, operators and, when there are few, its values.",
)
def get_fields(db: Db, report_id: uuid.UUID) -> ReportFields:
    report = get_report_or_404(db, report_id)
    plugin = plugin_for(require_done(report))
    model = plugin.model
    total = db.scalar(select(func.count()).where(model.report_id == report_id)) or 0
    return ReportFields(fields=as_columns(report_fields(db, plugin, report)), total=total)
