"""Small helpers shared by the per-type dashboard queries."""

from collections.abc import Iterable
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Literal

from sqlalchemy import ColumnElement, func
from sqlalchemy.orm import InstrumentedAttribute

from app.features.reports.schemas import BreakdownItem, KpiChange

Bucket = Literal["year", "quarter", "month", "week", "day"]


def num(value: Decimal | float | int | None, digits: int = 2) -> float | None:
    return None if value is None else round(float(value), digits)


def count(n: int, noun: str) -> str:
    """'1 absence', '2 absences'."""
    return f"{n} {noun}{'' if n == 1 else 's'}"


def time_bucket(first: date | None, last: date | None) -> Bucket:
    """Month for spans over ~2 months, week over 2 weeks, else day."""
    span = (last - first).days if first and last else 0
    return "month" if span > 62 else "week" if span > 14 else "day"


def period(column: InstrumentedAttribute[date], bucket: Bucket) -> ColumnElement[Any]:
    return func.date_trunc(bucket, column).label("period")


def period_label(bucket: Bucket) -> str:
    return {
        "year": "Year",
        "quarter": "Quarter",
        "month": "Month",
        "week": "Week starting",
        "day": "Date",
    }[bucket]


def _next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def _start(d: date, bucket: Bucket) -> date:
    if bucket == "year":
        return d.replace(month=1, day=1)
    if bucket == "quarter":
        return d.replace(month=(d.month - 1) // 3 * 3 + 1, day=1)
    if bucket == "month":
        return d.replace(day=1)
    if bucket == "week":
        return d - timedelta(days=d.weekday())  # Postgres weeks start on Monday
    return d


def all_periods(first: date, last: date, bucket: Bucket) -> list[date]:
    """Every period from first to last, so a chart has no silent gaps."""
    current, end, out = _start(first, bucket), _start(last, bucket), []
    while current <= end:
        out.append(current)
        if bucket == "year":
            current = current.replace(year=current.year + 1)
        elif bucket == "quarter":
            current = _next_month(_next_month(_next_month(current)))
        elif bucket == "month":
            current = _next_month(current)
        else:
            current += timedelta(days=7 if bucket == "week" else 1)
    return out


def as_date(value: date | datetime) -> date:
    return value.date() if isinstance(value, datetime) else value


def day(d: date) -> str:
    """One date style across the product: '5 Jan 2026'."""
    return f"{d.day} {d:%b %Y}"


def _period_end(start: date, bucket: Bucket) -> date:
    if bucket == "year":
        return start.replace(month=12, day=31)
    if bucket == "quarter":
        return _next_month(_next_month(_next_month(start))) - timedelta(days=1)
    if bucket == "month":
        return _next_month(start) - timedelta(days=1)
    if bucket == "week":
        return start + timedelta(days=4)  # business week: data on Friday completes it
    return start


def partial(start: date, last: date, bucket: Bucket) -> bool:
    """Whether the data stops before the period starting at `start` ends."""
    return bucket != "day" and last < _period_end(start, bucket)


def comparison(periods: list[date], last: date, bucket: Bucket) -> tuple[int, int] | None:
    """Indexes of the two latest complete periods, or None.

    A period is partial when the data stops before its end (data to 3 Apr in an April
    bucket); comparing it with a full period would read as a fake drop. Day-over-day
    changes are noise, so days are never compared."""
    if bucket == "day" or not periods:
        return None
    complete = len(periods) - (1 if partial(periods[-1], last, bucket) else 0)
    return (complete - 1, complete - 2) if complete >= 2 else None


def period_name(d: date, bucket: Bucket) -> str:
    if bucket == "year":
        return str(d.year)
    if bucket == "quarter":
        return f"Q{(d.month - 1) // 3 + 1} {d.year}"
    if bucket == "month":
        return f"{d:%b %Y}"
    if bucket == "week":
        return f"week of {d.day} {d:%b}"
    return f"{d.day} {d:%b}"


def change(
    current: float | None,
    previous: float | None,
    compared: str,
    *,
    higher_is: Literal["positive", "negative"] = "positive",
    as_points: bool = False,
    absolute: bool = False,
) -> KpiChange | None:
    """Percent change; a difference in points for rates, or in units for small counts.
    None when it cannot be computed."""
    if current is None or previous is None:
        return None
    fmt: Literal["percent", "points", "number"]
    if as_points or absolute:
        value = round(current - previous, 1)
        fmt = "points" if as_points else "number"
    else:
        if previous == 0:
            return None
        value = round((current - previous) / abs(previous) * 100, 1)
        fmt = "percent"
    tone: Literal["positive", "negative", "neutral"] = "neutral"
    if value != 0:
        up_good = higher_is == "positive"
        tone = "positive" if (value > 0) == up_good else "negative"
    return KpiChange(value=value, format=fmt, compared=compared, tone=tone)


def breakdown_items(
    rows: Iterable[tuple[str, float]], top: int | None = None
) -> list[BreakdownItem]:
    """Label/value pairs with their share of the total; extra rows fold into "Other"."""
    pairs = [(label, float(value)) for label, value in rows if value]  # empty rows add nothing
    total = sum(v for _, v in pairs) or 1.0
    if top is not None and len(pairs) > top:
        rest = sum(v for _, v in pairs[top:])
        pairs = [*pairs[:top], ("Other", rest)]
    return [
        BreakdownItem(label=label, value=round(v, 2), share=round(v / total * 100, 1))
        for label, v in pairs
    ]
