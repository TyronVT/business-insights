"""User filters over a report's records, shared by the records, export and dashboard slices.

A filter is {"field", "op", "value"}. Fields are the report type's table columns plus the
unmapped columns from the file ("extra:<header>"). Every field, operator and value is
checked here, at the boundary, and compiled to parameterised SQL. Several filters must all
match; "in" matches any of its values.
"""

import json
import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError
from sqlalchemy import Date, Numeric, Select, String, and_, cast, func, or_, select
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.core.exceptions import ApiError
from app.features.report_types.base import ReportTypePlugin
from app.features.reports.models import Report
from app.features.reports.schemas import TableColumn
from app.processing.normalize import parse_date, parse_number

EXTRA = "extra:"
MAX_FILTERS = 10
MAX_OPTIONS = 50

FieldType = Literal["text", "date", "number", "currency", "percent", "enum"]
NUMERIC = {"number", "currency", "percent"}
Op = Literal[
    "contains",
    "eq",
    "ne",
    "in",
    "not_in",
    "gt",
    "gte",
    "lt",
    "lte",
    "between",
    "before",
    "after",
    "empty",
    "not_empty",
]
OPERATORS: dict[str, tuple[str, ...]] = {
    "text": ("contains", "eq", "ne", "in", "not_in", "empty", "not_empty"),
    "enum": ("in", "not_in", "empty", "not_empty"),
    "number": ("eq", "ne", "gt", "gte", "lt", "lte", "between", "empty", "not_empty"),
    "date": ("eq", "before", "after", "between", "empty", "not_empty"),
}


def operators(field_type: str) -> tuple[str, ...]:
    return OPERATORS["number" if field_type in NUMERIC else field_type]


class Filter(BaseModel):
    model_config = ConfigDict(extra="forbid")

    field: str = Field(max_length=300)
    op: Op
    value: str | float | list[str | float] | None = None


_FILTERS = TypeAdapter(list[Filter])


@dataclass(frozen=True)
class FieldDef:
    key: str
    label: str
    type: FieldType
    options: list[str] | None
    header: str | None = None  # set for unmapped columns from the file


def report_fields(db: Session, plugin: ReportTypePlugin, report: Report) -> list[FieldDef]:
    """The report type's columns, then the file's own unmapped columns."""
    spec, model = plugin.table, plugin.model
    fields: list[FieldDef] = []
    for c in spec.columns:
        options: list[str] | None = None
        if c.key in spec.enums:
            options = [str(v) for v in spec.enums[c.key]]
        elif c.type == "text":
            column = getattr(model, c.key)
            values = list(
                db.scalars(
                    select(column)
                    .where(model.report_id == report.id, column.is_not(None))
                    .distinct()
                    .order_by(column)
                    .limit(MAX_OPTIONS + 1)
                )
            )
            options = [str(v) for v in values] if len(values) <= MAX_OPTIONS else None
        fields.append(FieldDef(c.key, c.label, c.type, options))

    profile = report.extra_fields
    if profile is None:  # saved before columns were profiled: offer them as text
        keys = db.scalars(
            select(func.jsonb_object_keys(model.extra))
            .where(model.report_id == report.id)
            .distinct()
        )
        profile = [{"header": k, "type": "text", "options": None} for k in sorted(keys)]
    for p in profile:
        fields.append(
            FieldDef(EXTRA + p["header"], p["header"], p["type"], p.get("options"), p["header"])
        )
    return fields


def as_columns(fields: list[FieldDef]) -> list[TableColumn]:
    return [
        TableColumn(
            key=f.key,
            label=f.label,
            type=f.type,
            filterable=True,
            options=f.options,
            source="file" if f.header else "report",
            operators=list(operators(f.type)),
        )
        for f in fields
    ]


def column(model: Any, f: FieldDef) -> ColumnElement[Any]:
    if f.header is None:
        return getattr(model, f.key)  # type: ignore[no-any-return]
    if f.type in NUMERIC:
        return cast(model.extra_values[f.header].astext, Numeric)
    if f.type == "date":
        return cast(model.extra_values[f.header].astext, Date)
    return model.extra[f.header].astext  # type: ignore[no-any-return]


def parse_filters(raw: str | None, fields: list[FieldDef]) -> list[tuple[FieldDef, Filter]]:
    if not raw:
        return []
    try:
        filters = _FILTERS.validate_python(json.loads(raw))
    except (ValueError, ValidationError) as exc:
        raise ApiError(
            422,
            "invalid_filter",
            'Filters must be a JSON list of {"field", "op", "value"}.',
        ) from exc
    if len(filters) > MAX_FILTERS:
        raise ApiError(422, "invalid_filter", f"Use {MAX_FILTERS} filters or fewer.")
    by_key = {f.key: f for f in fields}
    result = []
    for flt in filters:
        field = by_key.get(flt.field)
        if field is None:
            raise ApiError(
                422,
                "invalid_filter",
                f"You cannot filter by '{flt.field}'.",
                {"allowed": sorted(by_key)},
            )
        if flt.op not in operators(field.type):
            raise ApiError(
                422,
                "invalid_filter",
                f"'{flt.op}' does not apply to {field.label}.",
                {"allowed": list(operators(field.type))},
            )
        result.append((field, flt))
    return result


def compile_filters(model: Any, parsed: list[tuple[FieldDef, Filter]]) -> list[ColumnElement[bool]]:
    return [_condition(column(model, f), f, flt) for f, flt in parsed]


def _condition(col: ColumnElement[Any], f: FieldDef, flt: Filter) -> ColumnElement[bool]:
    op = flt.op
    if op == "empty":
        return col.is_(None) if f.type != "text" else or_(col.is_(None), col == "")
    if op == "not_empty":
        return col.is_not(None) if f.type != "text" else and_(col.is_not(None), col != "")
    if op in ("in", "not_in"):
        values = [_value(f, v) for v in _list(flt, f)]
        matched = cast(col, String).in_([str(v) for v in values])
        # "Is not" keeps blank rows: a business reader expects them to stay.
        return matched if op == "in" else or_(~matched, col.is_(None))
    if op == "between":
        low, high = (_value(f, v) for v in _list(flt, f, exactly=2))
        return col.between(low, high)
    value = _value(f, _single(flt, f))
    if op == "contains":
        escaped = str(value).replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        return cast(col, String).ilike(f"%{escaped}%", escape="\\")
    if op == "eq":
        return col == value if f.type != "text" else func.lower(col) == str(value).lower()
    if op == "ne":
        same = col == value if f.type != "text" else func.lower(col) == str(value).lower()
        return or_(~same, col.is_(None))
    comparisons: dict[str, ColumnElement[bool]] = {
        "gt": col > value,
        "gte": col >= value,
        "lt": col < value,
        "lte": col <= value,
        "before": col < value,
        "after": col > value,
    }
    return comparisons[op]


def _single(flt: Filter, f: FieldDef) -> str | float:
    if flt.value is None or isinstance(flt.value, list) or str(flt.value).strip() == "":
        raise ApiError(422, "invalid_filter", f"Give one value for {f.label}.")
    return flt.value


def _list(flt: Filter, f: FieldDef, exactly: int | None = None) -> list[str | float]:
    values = flt.value if isinstance(flt.value, list) else None
    if not values or (exactly is not None and len(values) != exactly):
        need = f"exactly {exactly} values" if exactly else "one or more values"
        raise ApiError(422, "invalid_filter", f"Give {need} for {f.label}.")
    return values


def _value(f: FieldDef, raw: str | float) -> Any:
    """Parse a filter value with the same rules as the file's own values."""
    try:
        if f.type in NUMERIC:
            number = parse_number(raw)
            if number is None:
                raise ValueError
            return number
        if f.type == "date":
            parsed = parse_date(raw)
            if parsed is None:
                raise ValueError
            return parsed
    except ValueError as exc:
        kind = "number" if f.type in NUMERIC else "date"
        raise ApiError(
            422, "invalid_filter", f"'{raw}' is not a {kind}. Correct the filter on {f.label}."
        ) from exc
    if f.type == "enum" and f.options is not None and str(raw) not in f.options:
        raise ApiError(
            422,
            "invalid_filter",
            f"'{raw}' is not a valid {f.label}.",
            {"allowed": f.options},
        )
    return str(raw)


def search(model: Any, fields: list[FieldDef], q: str) -> ColumnElement[bool]:
    """Text search over the text columns and the file's own columns."""
    pattern = "%" + q.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"
    columns = [column(model, f) for f in fields if f.type in ("text", "enum") and f.header is None]
    columns.append(cast(model.extra, String))
    return or_(*(cast(c, String).ilike(pattern, escape="\\") for c in columns))


@dataclass
class Scope:
    """The records a request works on: one report, narrowed by the user's filters."""

    plugin: ReportTypePlugin
    fields: list[FieldDef]
    conditions: list[ColumnElement[bool]]
    # The same without the date range ("<date field> is between"): for views that show the
    # dates around the range, such as the attendance calendar.
    around: list[ColumnElement[bool]]

    def select(self, report_id: uuid.UUID) -> Select[Any]:
        model = self.plugin.model
        return select(model).where(model.report_id == report_id, *self.conditions)


def scope(
    db: Session, plugin: ReportTypePlugin, report: Report, raw: str | None, q: str | None = None
) -> Scope:
    fields = report_fields(db, plugin, report)
    parsed = parse_filters(raw, fields)
    conditions = compile_filters(plugin.model, parsed)
    date_range = [
        (f, flt) for f, flt in parsed if f.key == plugin.table.date_field and flt.op == "between"
    ]
    around = compile_filters(plugin.model, [p for p in parsed if p not in date_range])
    if q and q.strip():
        conditions.append(search(plugin.model, fields, q))
        around.append(search(plugin.model, fields, q))
    return Scope(plugin, fields, conditions, around)


def totals(db: Session, s: Scope, report_id: uuid.UUID) -> dict[str, Any]:
    """Count, plus sum, average, minimum and maximum of every number column, in SQL."""
    model = s.plugin.model
    numeric = [f for f in s.fields if f.type in NUMERIC]
    aggregates: list[Any] = [func.count()]
    for f in numeric:
        col = column(model, f)
        aggregates += [func.sum(col), func.avg(col), func.min(col), func.max(col)]
    row = db.execute(select(*aggregates).where(model.report_id == report_id, *s.conditions)).one()
    result: dict[str, Any] = {"count": row[0], "fields": {}}
    for i, f in enumerate(numeric):
        total, avg, low, high = row[1 + 4 * i : 5 + 4 * i]
        if total is None:
            continue
        result["fields"][f.key] = {
            "sum": _num(total),
            "avg": _num(avg),
            "min": _num(low),
            "max": _num(high),
        }
    return result


def _num(value: Decimal | float | None) -> float | None:
    return None if value is None else round(float(value), 4)


def record_json(record: Any, fields: list[FieldDef]) -> dict[str, Any]:
    """One record as the table shows it: typed values for the file's own number and date
    columns, the original text for the rest."""
    out: dict[str, Any] = {"row_number": record.row_number}
    for f in fields:
        if f.header is None:
            value = getattr(record, f.key)
        elif f.header in record.extra_values:
            value = record.extra_values[f.header]
        else:
            value = record.extra.get(f.header)
        out[f.key] = _json(value)
    return out


def _json(value: Any) -> Any:
    if isinstance(value, float) and value.is_integer():
        return int(value)  # 1164, not 1164.0, for the file's own whole numbers
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, date):
        return value.isoformat()
    return value
