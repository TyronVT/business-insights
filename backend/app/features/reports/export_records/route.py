"""CSV export of exactly the records the user filtered to, streamed in batches."""

import csv
import io
import uuid
from collections.abc import Iterator
from pathlib import PurePath
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query
from fastapi.responses import StreamingResponse

from app.core.exceptions import ApiError
from app.features.report_types.registry import plugin_for
from app.features.reports.filters import column, record_json, scope
from app.features.reports.list_records.route import FiltersParam
from app.features.reports.shared import Db, get_report_or_404, require_done

router = APIRouter()

BATCH = 1000
# A cell starting with one of these runs as a formula in Excel (CSV injection).
FORMULA_START = ("=", "+", "-", "@", "\t", "\r")


@router.get(
    "/{report_id}/records.csv",
    summary="Export records as CSV",
    description="The same `filters`, `q`, `sort` and `order` as the records list, "
    "without pagination.",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/csv": {}}}},
)
def export_records(
    db: Db,
    report_id: uuid.UUID,
    sort: Annotated[str | None, Query(max_length=300)] = None,
    order: Literal["asc", "desc"] = "asc",
    q: Annotated[str | None, Query(max_length=200)] = None,
    filters: FiltersParam = None,
) -> StreamingResponse:
    report = get_report_or_404(db, report_id)
    plugin = plugin_for(require_done(report))
    s = scope(db, plugin, report, filters, q)
    by_key = {f.key: f for f in s.fields}
    sort = sort or plugin.table.default_sort
    if sort not in by_key and sort != "row_number":
        raise ApiError(422, "invalid_sort", f"You cannot sort by '{sort}'.")
    model = plugin.model
    sort_column: Any = model.row_number if sort == "row_number" else column(model, by_key[sort])
    ordering = sort_column.asc() if order == "asc" else sort_column.desc()
    stmt = (
        s.select(report_id)
        .order_by(ordering.nulls_last(), model.row_number)
        .execution_options(yield_per=BATCH)
    )

    def rows() -> Iterator[str]:
        buffer = io.StringIO()
        writer = csv.writer(buffer)
        writer.writerow(["Row", *(f.label for f in s.fields)])
        for record in db.scalars(stmt):
            values = record_json(record, s.fields)
            writer.writerow([values["row_number"], *(_cell(values[f.key]) for f in s.fields)])
            if buffer.tell() > 64_000:
                yield buffer.getvalue()
                buffer.seek(0)
                buffer.truncate()
        yield buffer.getvalue()

    name = PurePath(report.filename).stem or "report"
    return StreamingResponse(
        rows(),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{_safe(name)}-records.csv"'},
    )


def _cell(value: Any) -> Any:
    if isinstance(value, str) and value.startswith(FORMULA_START):
        return "'" + value
    return value


def _safe(name: str) -> str:
    return "".join(c if c.isalnum() or c in "-_ ." else "_" for c in name)[:100]
