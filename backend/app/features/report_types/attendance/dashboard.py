import uuid
from collections.abc import Sequence

from sqlalchemy import ColumnElement, and_, func, select
from sqlalchemy.orm import Session

from app.features.report_types.attendance.model import AttendanceRecord, AttendanceStatus
from app.features.report_types.charts import (
    all_periods,
    as_date,
    breakdown_items,
    change,
    comparison,
    num,
    period,
    period_label,
    period_name,
    time_bucket,
)
from app.features.reports.models import ReportType
from app.features.reports.schemas import (
    Breakdown,
    Calendar,
    CalendarDay,
    CalendarPerson,
    CalendarSelection,
    Chart,
    Dashboard,
    DashboardColumn,
    DashboardTable,
    DateBounds,
    Kpi,
    KpiChange,
    Series,
)

STATUS_LABELS = {
    AttendanceStatus.PRESENT: "Present",
    AttendanceStatus.LATE: "Late",
    AttendanceStatus.ABSENT: "Absent",
    AttendanceStatus.ON_LEAVE: "On leave",
}
LOWEST = 10


def _rate(attended: int, expected: int) -> float | None:
    return round(100 * attended / expected, 1) if expected else None


def build_dashboard(
    session: Session,
    report_id: uuid.UUID,
    where: Sequence[ColumnElement[bool]] = (),
    around: Sequence[ColumnElement[bool]] = (),
) -> Dashboard:
    A = AttendanceRecord
    mine = and_(A.report_id == report_id, *where)
    is_present = A.status == AttendanceStatus.PRESENT
    is_late = A.status == AttendanceStatus.LATE
    is_absent = A.status == AttendanceStatus.ABSENT
    is_leave = A.status == AttendanceStatus.ON_LEAVE
    attended = func.count().filter(is_present | is_late)
    expected = func.count().filter(~is_leave)

    counts = {
        AttendanceStatus(s): n
        for s, n in session.execute(select(A.status, func.count()).where(mine).group_by(A.status))
    }
    present = counts.get(AttendanceStatus.PRESENT, 0)
    late = counts.get(AttendanceStatus.LATE, 0)
    absent = counts.get(AttendanceStatus.ABSENT, 0)
    rate = _rate(present + late, present + late + absent)
    employees, first, last, hours = session.execute(
        select(
            func.count(A.employee.distinct()), func.min(A.date), func.max(A.date), func.sum(A.hours)
        ).where(mine)
    ).one()

    bucket = time_bucket(first, last)
    p = period(A.date, bucket)
    found = {
        as_date(when): (a, e, ab, lt)
        for when, a, e, ab, lt in session.execute(
            select(
                p, attended, expected, func.count().filter(is_absent), func.count().filter(is_late)
            )
            .where(mine)
            .group_by(p)
            .order_by(p)
        )
    }
    periods = all_periods(first, last, bucket)
    per_period = [found.get(start, (0, 0, 0, 0)) for start in periods]
    over_time = [
        {"period": start.isoformat(), "rate": _rate(a, e), "absent": ab}
        for start, (a, e, ab, _) in zip(periods, per_period, strict=True)
    ]

    changes: dict[str, KpiChange | None] = {}
    pair = comparison(periods, last, bucket)
    if pair:
        cur, prev = pair
        (a1, e1, ab1, lt1), (a0, e0, ab0, lt0) = per_period[cur], per_period[prev]
        compared = f"{period_name(periods[cur], bucket)} vs {period_name(periods[prev], bucket)}"
        changes = {
            "rate": change(_rate(a1, e1), _rate(a0, e0), compared, as_points=True),
            "absences": change(ab1, ab0, compared, higher_is="negative", absolute=True),
            "late": change(lt1, lt0, compared, higher_is="negative", absolute=True),
        }

    rows = session.execute(
        select(
            A.employee,
            func.count().filter(is_present),
            func.count().filter(is_late),
            func.count().filter(is_absent),
            func.count().filter(is_leave),
            attended,
            expected,
        )
        .where(mine)
        .group_by(A.employee)
    ).all()
    # Only employees who missed a scheduled day (on 100%, or only on leave, there is nothing
    # to act on), lowest rate first. Filtering on absences, not the rounded rate, keeps 99.96%.
    missed = [r for r in rows if r[3] > 0]
    ranked = sorted(missed, key=lambda r: (r[5] / r[6], -r[3], r[0]))[:LOWEST]
    people = [
        {
            "employee": name,
            "present": pr,
            "late": lt,
            "absent": ab,
            "on_leave": lv,
            "rate": _rate(at, ex),
        }
        for name, pr, lt, ab, lv, at, ex in ranked
    ]

    kpis = [
        Kpi(
            key="attendance_rate",
            label="Attendance rate",
            value=rate,
            format="percent",
            hint=(
                "Days present or late, divided by the scheduled days. Leave days are not included."
            ),
            change=changes.get("rate"),
        ),
        Kpi(
            key="absences",
            label="Absences",
            value=absent,
            format="number",
            change=changes.get("absences"),
        ),
        Kpi(
            key="late",
            label="Late arrivals",
            value=late,
            format="number",
            change=changes.get("late"),
        ),
    ]
    kpis.append(
        Kpi(key="hours", label="Hours worked", value=num(hours, 1), format="number")
        if hours is not None
        else Kpi(key="employees", label="Employees", value=employees, format="number")
    )

    # Calendar: every date in the other filters, the date range left out, with its counts.
    per_day = session.execute(
        select(
            A.date,
            func.count().filter(is_present),
            func.count().filter(is_late),
            func.count().filter(is_absent),
            func.count().filter(is_leave),
        )
        .where(A.report_id == report_id, *around)
        .group_by(A.date)
        .order_by(A.date)
    ).all()
    month = func.date_trunc("month", A.date)
    months = session.scalars(
        select(month).where(A.report_id == report_id).distinct().order_by(month)
    )

    return Dashboard(
        report_type=ReportType.ATTENDANCE,
        dates=DateBounds(
            field="date", first=per_day[0][0].isoformat(), last=per_day[-1][0].isoformat()
        ),
        calendar=Calendar(
            title="Attendance by day",
            subtitle="Each day's attendance rate. Select a day to see who was not present.",
            months=[m.strftime("%Y-%m") for m in months],
            days=[
                CalendarDay(
                    date=when.isoformat(),
                    rate=_rate(pr + lt, pr + lt + ab),
                    present=pr,
                    late=lt,
                    absent=ab,
                    on_leave=lv,
                )
                for when, pr, lt, ab, lv in per_day
            ],
            selection=CalendarSelection(
                first=first.isoformat(),
                last=last.isoformat(),
                rate=rate,
                present=present,
                late=late,
                absent=absent,
                on_leave=counts.get(AttendanceStatus.ON_LEAVE, 0),
                people=[
                    CalendarPerson(employee=name, absent=ab, late=lt, on_leave=lv)
                    for name, _, lt, ab, lv, _, _ in sorted(
                        rows, key=lambda r: (-r[3], -r[2], -r[4], r[0])
                    )
                    if ab or lt or lv
                ],
            ),
        ),
        kpis=kpis,
        main_chart=Chart(
            title="Attendance rate over time",
            subtitle=f"For each {period_label(bucket).lower().replace(' starting', '')}",
            kind="combo",
            x_key="period",
            x_label=period_label(bucket),
            y_label="Attendance rate",
            value_format="percent",
            series=[Series(key="rate", label="Attendance rate", kind="line", emphasis=True)],
            data=over_time,
        ),
        breakdown=Breakdown(
            title="Days by status",
            subtitle="Share of all recorded days",
            value_format="number",
            items=breakdown_items(
                sorted(
                    ((STATUS_LABELS[s], counts.get(s, 0)) for s in AttendanceStatus),
                    key=lambda item: -item[1],
                )
            ),
        ),
        table=DashboardTable(
            title="Employees with the lowest attendance",
            subtitle="Employees who missed a scheduled day, lowest rate first",
            columns=[
                DashboardColumn(key="employee", label="Employee", format="text"),
                DashboardColumn(key="present", label="Present", format="number"),
                DashboardColumn(key="late", label="Late", format="number"),
                DashboardColumn(key="absent", label="Absent", format="number"),
                DashboardColumn(key="on_leave", label="On leave", format="number"),
                DashboardColumn(key="rate", label="Attendance rate", format="percent"),
            ],
            rows=people,
            empty_text="Every employee attended all their scheduled days.",
        ),
    )
