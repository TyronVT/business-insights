"""Map raw rows to typed, validated records (via the report type's builder) and persist them."""

import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import delete, insert
from sqlalchemy.orm import Session

from app.features.report_types.base import ReportTypePlugin
from app.features.report_types.registry import plugin_for
from app.features.reports.models import RejectedRow, ReportType
from app.processing.classify import normalize_header
from app.processing.errors import Rejected
from app.processing.extract import RawTable
from app.processing.normalize import detect_dayfirst, parse_date, parse_number, to_json
from app.processing.rows import Columns, Row, RowError


@dataclass
class RejectedRowData:
    row_number: int
    reason: str
    raw: dict[str, Any]


@dataclass
class BuildResult:
    records: list[dict[str, Any]] = field(default_factory=list)
    rejected: list[RejectedRowData] = field(default_factory=list)
    # One entry per unmapped column: {"header", "type", "options"}.
    extra_fields: list[dict[str, Any]] = field(default_factory=list)


MAX_EXTRA_OPTIONS = 50


def profile_extra(headers: list[str], records: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Type each unmapped column from its values, so users can filter and total it.

    A column is a number if every value parses as one, else a date if every value parses as
    one, else text. Typed values are written to each record's `extra_values`; text columns
    with few distinct values get a list of options."""
    fields: list[dict[str, Any]] = []
    for header in headers:
        values = [r["extra"][header] for r in records if header in r["extra"]]
        if not values:
            continue
        kind, parsed = _infer(values)
        options: list[str] | None = None
        if kind == "text":
            distinct = sorted({str(v) for v in values})
            if len(distinct) <= MAX_EXTRA_OPTIONS and len(distinct) < len(values):
                options = distinct
        else:
            it = iter(parsed)
            for r in records:
                if header in r["extra"]:
                    r["extra_values"][header] = next(it)
        fields.append({"header": header, "type": kind, "options": options})
    return fields


def _infer(values: list[Any]) -> tuple[str, list[Any]]:
    try:
        return "number", [float(n) for n in map(parse_number, values) if n is not None]
    except ValueError:
        pass
    dayfirst = detect_dayfirst(values)
    try:
        dates = [parse_date(v, dayfirst) for v in values]
        return "date", [d.isoformat() for d in dates if d is not None]
    except (ValueError, OverflowError):
        return "text", []


def check_required(plugin: ReportTypePlugin, mapping: dict[str, str], headers: list[str]) -> None:
    missing = [
        r.description for r in plugin.requirements if not any(n in mapping for n in r.any_of)
    ]
    if missing:
        raise Rejected(
            f"The columns match {plugin.label}, but necessary columns are missing. "
            f"Add {' and '.join(missing)}. Columns in the file: {', '.join(headers)}."
        )


def build_records(report_type: ReportType, table: RawTable, mapping: dict[str, str]) -> BuildResult:
    plugin = plugin_for(report_type)
    check_required(plugin, mapping, table.headers)
    columns = Columns(table, mapping)
    mapped_norms = {normalize_header(h) for h in mapping.values()}
    # Unmapped columns go to `extra`; duplicates of a mapped column are ignored.
    extra_headers = [
        h
        for h in table.headers
        if h not in mapping.values() and normalize_header(h) not in mapped_norms
    ]

    result = BuildResult()
    for row_number, cells in table.rows:
        try:
            record = plugin.build_record(Row(cells, columns))
        except RowError as exc:
            raw = {
                h: to_json(c) for h, c in zip(table.headers, cells, strict=True) if c is not None
            }
            result.rejected.append(RejectedRowData(row_number, str(exc), raw))
            continue
        record["row_number"] = row_number
        record["extra_values"] = {}
        record["extra"] = {
            h: to_json(cells[columns.index[h]])
            for h in extra_headers
            if cells[columns.index[h]] is not None
        }
        result.records.append(record)

    result.extra_fields = profile_extra(extra_headers, result.records)
    if not result.records:
        examples = " ".join(f"Row {r.row_number}: {r.reason}" for r in result.rejected[:3])
        raise Rejected(f"No data row has valid values. Examples: {examples}")
    return result


def persist(
    session: Session, report_id: uuid.UUID, report_type: ReportType, result: BuildResult
) -> None:
    """Replace the report's records. Run inside the transaction that marks the report DONE,
    so a repeated run rewrites the same rows instead of duplicating them."""
    model = plugin_for(report_type).model
    session.execute(delete(model).where(model.report_id == report_id))
    session.execute(delete(RejectedRow).where(RejectedRow.report_id == report_id))
    if result.records:
        session.execute(insert(model), [r | {"report_id": report_id} for r in result.records])
    if result.rejected:
        session.execute(
            insert(RejectedRow),
            [
                {
                    "report_id": report_id,
                    "row_number": r.row_number,
                    "reason": r.reason,
                    "raw": r.raw,
                }
                for r in result.rejected
            ],
        )
