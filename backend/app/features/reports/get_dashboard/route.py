import uuid

from fastapi import APIRouter
from sqlalchemy import func, select

from app.core.exceptions import ApiError
from app.features.report_types.registry import plugin_for
from app.features.reports.filters import scope
from app.features.reports.list_records.route import FiltersParam
from app.features.reports.schemas import Dashboard, FilteredBy
from app.features.reports.shared import Db, get_report_or_404, require_done

router = APIRouter()


@router.get(
    "/{report_id}/dashboard",
    response_model=Dashboard,
    summary="Dashboard data",
    description="With `filters`, every figure, graph and table is built from the matching "
    "records only. 422 `no_matching_records` when nothing matches.",
)
def get_dashboard(db: Db, report_id: uuid.UUID, filters: FiltersParam = None) -> Dashboard:
    report = get_report_or_404(db, report_id)
    plugin = plugin_for(require_done(report))
    s = scope(db, plugin, report, filters)
    filtered: FilteredBy | None = None
    if s.conditions:
        model = plugin.model
        total = db.scalar(select(func.count()).where(model.report_id == report_id)) or 0
        matched = db.scalar(select(func.count()).select_from(s.select(report_id).subquery())) or 0
        if matched == 0:
            raise ApiError(
                422,
                "no_matching_records",
                "No records match these filters. Change or remove a filter.",
                {"total": total},
            )
        filtered = FilteredBy(matched=matched, total=total)
    # Each report type aggregates its own data in SQL, inside the filtered scope.
    dashboard = plugin.build_dashboard(db, report_id, s.conditions, s.around)
    dashboard.filtered = filtered
    return dashboard
