"""The financial overview. It answers, in order: am I making money, where is it going, is the
business doing better or worse, what should I be concerned about and what should I do next."""

import uuid
from collections import defaultdict
from collections.abc import Sequence
from datetime import date

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session

from app.features.report_types.charts import (
    Bucket,
    all_periods,
    as_date,
    change,
    comparison,
    num,
    partial,
    period,
    period_label,
    period_name,
    time_bucket,
)
from app.features.report_types.financial.model import FinancialRecord, TransactionKind
from app.features.reports.models import ReportType
from app.features.reports.schemas import (
    CategoryRow,
    Dashboard,
    DashboardColumn,
    DashboardTable,
    DateBounds,
    Finance,
    FinancePoint,
    FinanceView,
    Insight,
    Kpi,
    KpiChange,
)

F = FinancialRecord
LARGEST = 5
VIEW_LABELS: dict[Bucket, str] = {
    "day": "Daily",
    "week": "Weekly",
    "month": "Monthly",
    "quarter": "Quarterly",
    "year": "Yearly",
}
# Days and weeks only for short files, where months alone would show one or two points.
MAX_SPAN_DAYS: dict[Bucket, int] = {"day": 31, "week": 182}

# Insight rules. Each threshold is the point where a business reader should look closer.
UNUSUAL_RATIO = 1.5  # a category's latest month against its average month before
UNUSUAL_MIN_SHARE = 0.05  # ...ignoring categories under 5% of that month's spending
CONCENTRATED = 40.0  # one category's percent of all spending
LARGE_PAYMENT = 25.0  # one payment's percent of all spending
ONE_SOURCE = 70.0  # one source's percent of all revenue
MAX_INSIGHTS = 5

REVENUE = func.coalesce(func.sum(F.amount).filter(F.kind == TransactionKind.REVENUE), 0)
EXPENSE = func.coalesce(func.sum(F.amount).filter(F.kind == TransactionKind.EXPENSE), 0)


def money(value: float) -> str:
    return f"{value:,.2f}"


def build_dashboard(
    session: Session,
    report_id: uuid.UUID,
    where: Sequence[ColumnElement[bool]] = (),
    around: Sequence[ColumnElement[bool]] = (),
) -> Dashboard:
    mine = and_(F.report_id == report_id, *where)
    rev_total, exp_total, first, last = session.execute(
        select(REVENUE, EXPENSE, func.min(F.date), func.max(F.date)).where(mine)
    ).one()
    bounds = session.execute(
        select(func.min(F.date), func.max(F.date)).where(F.report_id == report_id, *around)
    ).one()
    rev, exp = num(rev_total) or 0.0, num(exp_total) or 0.0
    net = round(rev - exp, 2)
    margin = round(net / rev * 100, 1) if rev else None

    views = _views(session, mine, first, last)
    default = time_bucket(first, last)
    if default not in {v.key for v in views}:
        default = views[0].key
    view = next(v for v in views if v.key == default)

    changes: dict[str, KpiChange | None] = {}
    pair = comparison([date.fromisoformat(p.period) for p in view.points], last, default)
    if pair:
        cur, prev = view.points[pair[0]], view.points[pair[1]]
        compared = (
            f"{period_name(date.fromisoformat(cur.period), default)} vs "
            f"{period_name(date.fromisoformat(prev.period), default)}"
        )
        changes = {
            "revenue": change(cur.revenue, prev.revenue, compared),
            "expenses": change(cur.expense, prev.expense, compared, higher_is="negative"),
            "net": change(cur.net, prev.net, compared),
            "margin": change(
                cur.net / cur.revenue * 100 if cur.revenue else None,
                prev.net / prev.revenue * 100 if prev.revenue else None,
                compared,
                as_points=True,
            ),
        }

    categories, categories_compared = _categories(session, mine, first, last, exp)

    largest = session.execute(
        select(F.date, F.description, F.category, F.kind, F.amount)
        .where(mine)
        .order_by(F.amount.desc(), F.date)
        .limit(LARGEST)
    ).all()
    biggest_payment = session.execute(
        select(F.description, F.category, F.amount)
        .where(mine, F.kind == TransactionKind.EXPENSE)
        .order_by(F.amount.desc(), F.date)
        .limit(1)
    ).first()
    payments = (
        session.scalar(select(func.count()).where(mine, F.kind == TransactionKind.EXPENSE)) or 0
    )
    sources = [
        (name, float(amount))
        for name, amount in session.execute(
            select(F.category, func.sum(F.amount))
            .where(mine, F.kind == TransactionKind.REVENUE)
            .group_by(F.category)
            .order_by(func.sum(F.amount).desc())
        )
    ]

    insights = _insights(
        rev=rev,
        exp=exp,
        net=net,
        view=next((v for v in views if v.key == "month"), view),
        categories=categories,
        compared_month=categories_compared,
        biggest_payment=(
            (biggest_payment[0], biggest_payment[1], float(biggest_payment[2]))
            if biggest_payment and payments >= 3
            else None
        ),
        sources=sources,
    )

    return Dashboard(
        report_type=ReportType.FINANCIAL,
        dates=DateBounds(field="date", first=bounds[0].isoformat(), last=bounds[1].isoformat()),
        kpis=[
            Kpi(
                key="revenue",
                label="Money earned",
                term="Revenue",
                value=rev,
                format="currency",
                change=changes.get("revenue"),
            ),
            Kpi(
                key="expenses",
                label="Money spent",
                term="Expenses",
                value=exp,
                format="currency",
                change=changes.get("expenses"),
            ),
            Kpi(
                key="net",
                label="Profit / loss",
                term="Net result",
                value=net,
                format="currency",
                signed=True,
                change=changes.get("net"),
            ),
            Kpi(
                key="margin",
                label="Profit per 100 earned",
                term="Net margin",
                value=margin,
                format="percent",
                signed=True,
                change=changes.get("margin"),
            ),
        ],
        finance=Finance(
            views=views,
            default_view=default,
            categories=categories,
            categories_compared=categories_compared,
            insights=insights,
        ),
        table=DashboardTable(
            title="Largest transactions",
            subtitle=(
                "The largest amount in the file"
                if len(largest) == 1
                else f"The {len(largest)} largest amounts in the file"
            ),
            columns=[
                DashboardColumn(key="date", label="Date", format="date"),
                DashboardColumn(key="description", label="Description", format="text"),
                DashboardColumn(key="category", label="Category", format="text"),
                DashboardColumn(key="kind", label="Type", format="text"),
                DashboardColumn(key="amount", label="Amount", format="currency", signed=True),
            ],
            rows=[
                {
                    "date": d.isoformat(),
                    "description": desc or "—",
                    "category": cat,
                    "kind": "Money in" if kind == TransactionKind.REVENUE else "Money out",
                    "amount": (num(amount) or 0.0) * (1 if kind == TransactionKind.REVENUE else -1),
                }
                for d, desc, cat, kind, amount in largest
            ],
            empty_text="This report has no transactions.",
        ),
    )


def _views(
    session: Session, mine: ColumnElement[bool], first: date, last: date
) -> list[FinanceView]:
    """Every granularity that shows at least two periods; one period when nothing does."""
    span = (last - first).days
    views = []
    for bucket, label in VIEW_LABELS.items():
        if span > MAX_SPAN_DAYS.get(bucket, span):
            continue
        periods = all_periods(first, last, bucket)
        if len(periods) < 2:
            continue
        views.append(_view(session, mine, first, last, bucket, label))
    return views or [_view(session, mine, first, last, "day", VIEW_LABELS["day"])]


def _view(
    session: Session,
    mine: ColumnElement[bool],
    first: date,
    last: date,
    bucket: Bucket,
    label: str,
) -> FinanceView:
    p = period(F.date, bucket)
    found = {
        as_date(when): (num(r) or 0.0, num(e) or 0.0)
        for when, r, e in session.execute(select(p, REVENUE, EXPENSE).where(mine).group_by(p))
    }
    points = []
    periods = all_periods(first, last, bucket)
    for start in periods:
        r, e = found.get(start, (0.0, 0.0))
        points.append(
            FinancePoint(period=start.isoformat(), revenue=r, expense=e, net=round(r - e, 2))
        )
    return FinanceView(
        key=bucket,
        label=label,
        x_label=period_label(bucket),
        points=points,
        partial_to=last.isoformat() if partial(periods[-1], last, bucket) else None,
    )


def _categories(
    session: Session, mine: ColumnElement[bool], first: date, last: date, total: float
) -> tuple[list[CategoryRow], str | None]:
    """Spending per category, largest first, with its month-over-month change and whether
    the latest complete month was unusually expensive for it."""
    m = period(F.date, "month")
    months = all_periods(first, last, "month")
    at = {start: i for i, start in enumerate(months)}
    by_month: dict[str, list[float]] = defaultdict(lambda: [0.0] * len(months))
    for name, when, amount in session.execute(
        select(F.category, m, func.sum(F.amount))
        .where(mine, F.kind == TransactionKind.EXPENSE)
        .group_by(F.category, m)
    ):
        by_month[name][at[as_date(when)]] = float(amount)
    ranked = sorted(by_month.items(), key=lambda kv: (-sum(kv[1]), kv[0]))
    month_totals = [sum(col) for col in zip(*by_month.values(), strict=True)] if by_month else []

    pair = comparison(months, last, "month")
    compared = (
        f"{period_name(months[pair[0]], 'month')} vs {period_name(months[pair[1]], 'month')}"
        if pair
        else None
    )
    rows = []
    for name, series in ranked:
        value = round(sum(series), 2)
        row = CategoryRow(category=name, value=value, share=_share(value, total))
        if pair:
            cur, prev = pair
            row.change = change(series[cur], series[prev], compared or "", higher_is="negative")
            if cur >= 2:  # a usual month needs at least two months before it
                usual = sum(series[:cur]) / cur
                spent = series[cur]
                big_enough = spent >= UNUSUAL_MIN_SHARE * month_totals[cur]
                row.ratio = round(spent / usual, 1) if usual else None
                row.unusual = big_enough and spent > 0 and spent >= UNUSUAL_RATIO * usual
        rows.append(row)
    return rows, compared


def _share(value: float, total: float) -> float:
    return round(value / total * 100, 1) if total else 0.0


def _insights(
    *,
    rev: float,
    exp: float,
    net: float,
    view: FinanceView,
    categories: list[CategoryRow],
    compared_month: str | None,
    biggest_payment: tuple[str | None, str, float] | None,
    sources: list[tuple[str, float]],
) -> list[Insight]:
    """Fixed rules over the figures above, most telling first, at most MAX_INSIGHTS. Each
    leads with one figure. What the key figures already show (totals, profit, their change)
    is left out: these are what the totals hide."""
    out: list[Insight] = []
    named = categories

    # A category far above its usual month: the finding totals cannot show, so it leads.
    month = compared_month.split(" vs ")[0] if compared_month else ""
    for c in sorted((c for c in named if c.unusual), key=lambda c: -(c.ratio or 0))[:2]:
        out.append(
            Insight(
                tone="warning",
                figure=f"{c.ratio:g}×" if c.ratio else "New",
                title=(
                    f"the usual month's spending on {c.category} in {month}."
                    if c.ratio
                    else f"spending on {c.category} in {month}, the first in this file."
                ),
                action="Review its transactions to confirm they are expected.",
                category=c.category,
            )
        )

    unit = view.key
    complete = view.points[:-1] if view.partial_to else view.points
    losing = [p for p in complete if p.expense > p.revenue]
    if len(complete) >= 2 and losing:
        top = named[:2] if net < 0 else []
        out.append(
            Insight(
                tone="negative" if net < 0 else "warning",
                figure=f"{len(losing)} of {len(complete)}",
                title=f"complete {unit}s spent more than they earned.",
                action=(
                    f"Start with the largest costs: {' and '.join(c.category for c in top)}."
                    if top
                    else f"Compare those {unit}s in Revenue vs expenses."
                ),
                category=top[0].category if top else None,
            )
        )

    if len(named) >= 2 and named[0].share >= CONCENTRATED:
        out.append(
            Insight(
                tone="warning",
                figure=f"{named[0].share:g}%",
                title=f"of all spending goes to {named[0].category}.",
                action="Check whether this cost can be reduced or renegotiated.",
                category=named[0].category,
            )
        )

    if biggest_payment and exp:
        description, category, amount = biggest_payment
        share = round(amount / exp * 100, 1)
        if share >= LARGE_PAYMENT:
            out.append(
                Insight(
                    tone="warning",
                    figure=f"{share:g}%",
                    title=(
                        f"of all spending was one payment: {description or category} "
                        f"({money(amount)})."
                    ),
                    action="Confirm it is correct and expected.",
                    category=category,
                )
            )

    if len(sources) >= 2 and rev:
        name, amount = sources[0]
        share = round(amount / rev * 100, 1)
        if share >= ONE_SOURCE:
            out.append(
                Insight(
                    tone="warning",
                    figure=f"{share:g}%",
                    title=f"of revenue comes from {name}.",
                    action="Losing it would hit results hard: look for other sources.",
                    category=name,
                )
            )
    return out[:MAX_INSIGHTS]
