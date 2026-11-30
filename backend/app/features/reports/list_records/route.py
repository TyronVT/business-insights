"""Server-side filtering, search, sorting, totals and pagination over a report's records."""

import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query

from app.core.exceptions import ApiError
from app.features.report_types.registry import plugin_for
from app.features.reports.filters import as_columns, column, record_json, scope, totals
from app.features.reports.schemas import RecordsPage, Totals
from app.features.reports.shared import Db, PageNo, PageSize, get_report_or_404, require_done

router = APIRouter()

FiltersParam = Annotated[
    str | None,
    Query(
        max_length=4000,
        description='JSON list of {"field", "op", "value"}; all must match. '
        'Example: [{"field":"amount","op":"gte","value":1000},'
        '{"field":"category","op":"in","value":["Rent","Travel"]}]. '
        'The file\'s own columns are "extra:<header>". '
        "GET /reports/{id}/fields lists every field and its operators.",
    ),
]


@router.get(
    "/{report_id}/records",
    response_model=RecordsPage,
    summary="Extracted records",
    description="Filter with `filters`, search text with `q`, sort with `sort`/`order`. "
    "`totals` covers every matching record, not only the page.",
)
def list_records(
    db: Db,
    report_id: uuid.UUID,
    page: PageNo = 1,
    page_size: PageSize = 25,
    sort: Annotated[str | None, Query(max_length=300)] = None,
    order: Literal["asc", "desc"] = "asc",
    q: Annotated[str | None, Query(max_length=200)] = None,
    filters: FiltersParam = None,
) -> RecordsPage:
    report = get_report_or_404(db, report_id)
    plugin = plugin_for(require_done(report))
    s = scope(db, plugin, report, filters, q)
    by_key = {f.key: f for f in s.fields}
    sort = sort or plugin.table.default_sort
    if sort not in by_key and sort != "row_number":
        raise ApiError(
            422, "invalid_sort", f"You cannot sort by '{sort}'.", {"allowed": sorted(by_key)}
        )

    model = plugin.model
    stmt = s.select(report_id)
    sort_column: Any = model.row_number if sort == "row_number" else column(model, by_key[sort])
    ordering = sort_column.asc() if order == "asc" else sort_column.desc()
    rows = db.scalars(
        stmt.order_by(ordering.nulls_last(), model.row_number)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    summary = totals(db, s, report_id)
    return RecordsPage(
        items=[record_json(r, s.fields) for r in rows],
        total=summary["count"],
        page=page,
        page_size=page_size,
        columns=as_columns(s.fields),
        sort=sort,
        order=order,
        totals=Totals.model_validate(summary),
    )
