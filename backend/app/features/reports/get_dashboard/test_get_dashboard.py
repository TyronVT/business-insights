import csv
import io
from decimal import Decimal

import pytest

from tests.support import SAMPLES, assert_error, processed, upload


def test_requires_done(api):
    report = upload(api, "financial_clean.csv")
    error = assert_error(api.get(f"/api/reports/{report['id']}/dashboard"), 409, "report_not_ready")
    assert error["details"] == {"status": "UPLOADED"}


def test_financial_figures_trend_breakdown_and_table(api):
    report = processed(api, "financial_clean.csv")
    rows = list(csv.DictReader(io.StringIO((SAMPLES / "financial_clean.csv").read_text())))
    revenue = sum(Decimal(r["Amount"]) for r in rows if r["Type"] == "Revenue")
    expense = sum(Decimal(r["Amount"]) for r in rows if r["Type"] == "Expense")

    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    kpis = {k["key"]: k for k in body["kpis"]}
    assert kpis["revenue"]["value"] == pytest.approx(float(revenue))
    assert kpis["expenses"]["value"] == pytest.approx(float(expense))
    assert kpis["net"]["value"] == pytest.approx(float(revenue - expense))
    assert kpis["margin"]["value"] == pytest.approx(
        float((revenue - expense) / revenue * 100), abs=0.1
    )
    # The file stops on 23 Mar, so March is partial: compare the latest complete months.
    assert kpis["revenue"]["change"]["compared"] == "Feb 2026 vs Jan 2026"
    assert kpis["margin"]["change"]["format"] == "points"
    assert kpis["expenses"]["change"]["tone"] in {"positive", "negative", "neutral"}

    finance = body["finance"]
    views = {v["key"]: v for v in finance["views"]}
    # 77 days: weeks and months; one quarter would be a single point, so it is left out.
    assert list(views) == ["week", "month"] and finance["default_view"] == "month"
    months = views["month"]["points"]
    assert [p["period"] for p in months] == ["2026-01-01", "2026-02-01", "2026-03-01"]
    # Data stops on 23 Mar: March is partial, and the chart says so.
    assert views["month"]["partial_to"] == "2026-03-23"
    for v in views.values():
        assert sum(p["revenue"] for p in v["points"]) == pytest.approx(float(revenue))
        assert all(p["net"] == pytest.approx(p["revenue"] - p["expense"]) for p in v["points"])
    assert body["main_chart"] is None and body["breakdown"] is None

    categories = finance["categories"]
    assert sum(c["share"] for c in categories) == pytest.approx(100, abs=0.2)
    assert [c["value"] for c in categories] == sorted(
        (c["value"] for c in categories), reverse=True
    )
    assert finance["categories_compared"] == "Feb 2026 vs Jan 2026"
    software = next(c for c in categories if c["category"] == "Software")
    assert software["change"]["value"] == pytest.approx((451.26 - 4497.89) / 4497.89 * 100, abs=0.1)
    assert software["change"]["tone"] == "positive"  # spending less is good
    # Only one complete month before February: too little history to call a month unusual.
    assert not any(c["unusual"] for c in categories)

    # Money in is positive and money out negative, largest amounts first.
    largest = body["table"]["rows"]
    assert len(largest) == 5
    assert [abs(r["amount"]) for r in largest] == sorted(
        (abs(r["amount"]) for r in largest), reverse=True
    )
    assert all((r["amount"] > 0) == (r["kind"] == "Money in") for r in largest)


def test_weekly_periods_have_no_gaps(api):
    report = processed(api, "financial_messy.csv")
    finance = api.get(f"/api/reports/{report['id']}/dashboard").json()["finance"]
    assert finance["default_view"] == "week"
    weekly = next(v for v in finance["views"] if v["key"] == "week")
    periods = [p["period"] for p in weekly["points"]]
    # Weeks between the first and last date appear even when nothing happened in them.
    assert periods[0] == "2026-01-05" and periods[-1] == "2026-02-09"
    assert len(periods) == 6


def test_attendance_lists_employees_needing_attention(api):
    report = processed(api, "attendance_clean.csv")
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    kpis = {k["key"]: k for k in body["kpis"]}
    assert 0 <= kpis["attendance_rate"]["value"] <= 100
    # Daily data: no day-over-day comparison.
    assert kpis["attendance_rate"]["change"] is None

    # Only Alice and Dan missed a scheduled day; Ben, Carla and Eve are on 100%.
    people = body["table"]["rows"]
    assert [(p["employee"], p["rate"]) for p in people] == [
        ("Alice Santos", 80.0),
        ("Dan Lim", 88.9),
    ]
    statuses = {i["label"]: i for i in body["breakdown"]["items"]}
    assert set(statuses) <= {"Present", "Late", "Absent", "On leave"}
    assert all(i["value"] > 0 for i in statuses.values())
    assert sum(i["value"] for i in statuses.values()) == 50


def test_lowest_attendance_puts_zero_first_and_leaves_out_full_attendance(api):
    rows = [
        ("Zero", "Absent"), ("Zero", "Absent"),
        ("Half", "Present"), ("Half", "Absent"),
        ("Full", "Present"), ("Full", "Late"),
        ("Leave", "On Leave"),
    ]  # fmt: skip
    body = "\n".join(["Employee,Date,Status", *(f"{e},2026-03-02,{s}" for e, s in rows)])
    report = processed(api, "attendance.csv", body.encode())
    table = api.get(f"/api/reports/{report['id']}/dashboard").json()["table"]
    assert [(p["employee"], p["rate"]) for p in table["rows"]] == [("Zero", 0.0), ("Half", 50.0)]


def test_project_status_lists_overdue_tasks(api):
    report = processed(api, "project_status.csv")
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    kpis = {k["key"]: k["value"] for k in body["kpis"]}
    overdue = body["table"]["rows"]
    assert kpis["overdue"] == len(overdue)
    assert all(r["days_overdue"] >= 1 for r in overdue)
    assert [r["due_date"] for r in overdue] == sorted(r["due_date"] for r in overdue)
    assert sum(i["value"] for i in body["breakdown"]["items"]) == 11
    # Tasks by status as a key figure: done, with the other statuses in its hint.
    done = next(k for k in body["kpis"] if k["key"] == "done")
    by_status = {i["label"]: i["value"] for i in body["breakdown"]["items"]}
    assert done["value"] == by_status.get("Done", 0)
    assert done["hint"].startswith("Of 11 tasks: ")
    assert [k["key"] for k in body["kpis"]] == ["completion", "done", "overdue", "blocked"]
    progress = [d["progress"] for d in body["main_chart"]["data"]]
    assert progress == sorted(progress, reverse=True)


def test_project_chart_keeps_the_projects_needing_attention_most(api):
    # 20 projects at 5%..100%; P20 is 100% complete in percent but overdue, so off track.
    lines = ["Project,Task,Status,% Complete,Due Date"]
    lines += [f"P{i:02},T,In Progress,{5 * i},2099-01-01" for i in range(1, 20)]
    lines.append("P20,T,In Progress,100,2020-01-01")
    report = processed(api, "projects.csv", "\n".join(lines).encode())
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    chart = body["main_chart"]
    # The off-track project, then the 14 least complete, drawn from the highest progress.
    assert [d["project"] for d in chart["data"]] == ["P20", *(f"P{i:02}" for i in range(14, 0, -1))]
    assert "15 of 20 projects" in chart["subtitle"]
    assert len(body["projects"]["rows"]) == 20


@pytest.mark.parametrize(
    "name", ["stress/financial_one.csv", "stress/attendance_one.csv", "stress/project_one.csv"]
)
def test_single_row_files_build_a_dashboard(api, name):
    report = processed(api, name)
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    assert body["kpis"]
    if name.startswith("stress/project"):
        # No percent values: overall completion falls back to the done share, like the row.
        kpis = {k["key"]: k["value"] for k in body["kpis"]}
        assert kpis["completion"] == body["projects"]["rows"][0]["progress"] == 0.0
    if name.startswith("stress/attendance"):
        assert body["calendar"]["selection"]["first"] == body["calendar"]["selection"]["last"]
    if name.startswith("stress/financial"):
        assert body["table"]["subtitle"] == "The largest amount in the file"


def _ledger(rows: list[tuple[str, str, str, float]]) -> bytes:
    lines = ["Date,Category,Type,Amount", *(f"{d},{c},{t},{a}" for d, c, t, a in rows)]
    return "\n".join(lines).encode()


def test_financial_insights_flag_an_unusual_month(api):
    rows = []
    for month in ("01", "02", "03"):
        rows += [
            (f"2026-{month}-01", "Sales", "Revenue", 3000),
            (f"2026-{month}-02", "Rent", "Expense", 1000),
            (f"2026-{month}-03", "Marketing", "Expense", 500),
        ]
    rows += [
        ("2026-04-01", "Sales", "Revenue", 2500),
        ("2026-04-02", "Rent", "Expense", 1000),
        ("2026-04-30", "Marketing", "Expense", 2000),  # data to the 30th: April is complete
    ]
    report = processed(api, "ledger.csv", _ledger(rows))
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    finance = body["finance"]

    marketing = next(c for c in finance["categories"] if c["category"] == "Marketing")
    assert marketing["unusual"] and marketing["ratio"] == 4.0
    assert marketing["change"]["value"] == 300 and marketing["change"]["tone"] == "negative"
    assert not next(c for c in finance["categories"] if c["category"] == "Rent")["unusual"]

    # The unusual month leads; then the losing months. Totals and their change are
    # left to the key figures.
    insights = finance["insights"]
    assert insights[0] == {
        "tone": "warning",
        "figure": "4×",
        "title": "the usual month's spending on Marketing in Apr 2026.",
        "action": "Review its transactions to confirm they are expected.",
        "category": "Marketing",
    }
    assert (insights[1]["figure"], insights[1]["title"]) == (
        "1 of 4",
        "complete months spent more than they earned.",
    )
    # What the key figures already show (profit, revenue and spending moves) is left out.
    assert not any(i["tone"] == "positive" or "revenue (" in i["title"] for i in insights)
    assert len(insights) == 4 and all(i["tone"] == "warning" for i in insights)
    assert (
        finance["views"][[v["key"] for v in finance["views"]].index("month")]["partial_to"] is None
    )
    assert body["calendar"] is None and body["deadlines"] is None


def test_financial_loss_names_the_largest_costs(api):
    rows = [
        ("2026-01-05", "Sales", "Revenue", 1000),
        ("2026-01-06", "Rent", "Expense", 900),
        ("2026-01-07", "Travel", "Expense", 700),
        ("2026-02-05", "Sales", "Revenue", 1000),
        ("2026-02-06", "Rent", "Expense", 900),
        ("2026-02-28", "Travel", "Expense", 700),  # data to month end: February is complete
    ]
    report = processed(api, "loss.csv", _ledger(rows))
    first = api.get(f"/api/reports/{report['id']}/dashboard").json()["finance"]["insights"][0]
    assert first == {
        "tone": "negative",
        "figure": "2 of 2",
        "title": "complete months spent more than they earned.",
        "action": "Start with the largest costs: Rent and Travel.",
        "category": "Rent",
    }


def test_attendance_calendar_has_every_day_and_a_selection_summary(api):
    report = processed(api, "attendance_clean.csv")
    calendar = api.get(f"/api/reports/{report['id']}/dashboard").json()["calendar"]
    days = calendar["days"]
    assert len(days) == 10 and [d["date"] for d in days] == sorted(d["date"] for d in days)
    assert calendar["months"] == ["2026-03"]
    assert sum(d["present"] + d["late"] + d["absent"] + d["on_leave"] for d in days) == 50
    for d in days:
        scheduled = d["present"] + d["late"] + d["absent"]
        if scheduled:
            assert d["rate"] == round(100 * (d["present"] + d["late"]) / scheduled, 1)

    selected = calendar["selection"]
    assert (selected["first"], selected["last"]) == (days[0]["date"], days[-1]["date"])
    for key in ("present", "late", "absent", "on_leave"):
        assert selected[key] == sum(d[key] for d in days)
    for key in ("late", "absent", "on_leave"):
        assert selected[key] == sum(p[key] for p in selected["people"])
    absences = [p["absent"] for p in selected["people"]]
    assert absences == sorted(absences, reverse=True)
    assert all(p["absent"] or p["late"] or p["on_leave"] for p in selected["people"])


def test_date_range_narrows_figures_and_selection_but_not_the_calendar(api):
    import json

    report = processed(api, "attendance_clean.csv")
    url = f"/api/reports/{report['id']}/dashboard"
    whole = api.get(url).json()["calendar"]
    pick = [d["date"] for d in whole["days"][:3]]
    in_range = json.dumps([{"field": "date", "op": "between", "value": [pick[0], pick[-1]]}])
    body = api.get(url, params={"filters": in_range}).json()
    # The calendar keeps every day, so the days around the range can still be picked.
    assert body["calendar"]["days"] == whole["days"]
    selected = body["calendar"]["selection"]
    assert (selected["first"], selected["last"]) == (pick[0], pick[-1])
    absences = {k["key"]: k["value"] for k in body["kpis"]}["absences"]
    assert absences == selected["absent"] == sum(d["absent"] for d in whole["days"][:3])
    assert body["filtered"]["matched"] == 15


def test_project_attention_is_open_and_dated(api):
    from datetime import date, timedelta

    report = processed(api, "project_status.csv")
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    today = date.fromisoformat(body["as_of"])
    groups = body["deadlines"]["groups"]
    order = ["Overdue", "This week", "Next week", "Later"]
    assert [g["label"] for g in groups] == [x for x in order if x in {g["label"] for g in groups}]
    items = [i for g in groups for i in g["items"]]
    assert all(i["status"] != "done" for i in items)
    assert all(date.fromisoformat(i["due_date"]) <= today + timedelta(days=30) for i in items)
    for g in groups:
        dues = [date.fromisoformat(i["due_date"]) for i in g["items"]]
        assert dues == sorted(dues)
        assert all((d < today) == (g["label"] == "Overdue") for d in dues)


def test_projects_have_target_progress_and_health(api):
    report = processed(api, "project_status.csv")
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    rows = body["projects"]["rows"]
    assert sum(r["total"] for r in rows) == 11
    for r in rows:
        dues = [t["due_date"] for t in r["tasks"] if t["due_date"]]
        assert r["target_date"] == max(dues)
        assert dues == sorted(dues)
        assert r["done"] == sum(t["status"] == "done" for t in r["tasks"])
        assert r["health"] in {"completed", "off_track", "at_risk", "on_track"} and r["reason"]
    targets = [r["target_date"] for r in rows]
    assert targets == sorted(targets)
    assert body["dates"] is None  # no date range control on projects


def test_project_progress_without_percent_column_matches_overall(api):
    # No percent column: done counts as 100, not started as 0, in progress has no value.
    rows = ["A,Done", "B,Done", "C,In Progress", "D,Not started"]
    csv_text = "Project,Task,Status,Due Date\n" + "".join(
        f"Alpha,{r},2026-01-0{i + 5}\n" for i, r in enumerate(rows)
    )
    report = processed(api, "no_percent.csv", csv_text.encode())
    body = api.get(f"/api/reports/{report['id']}/dashboard").json()
    (row,) = body["projects"]["rows"]
    overall = next(k["value"] for k in body["kpis"] if k["key"] == "completion")
    assert row["progress"] == overall == 66.7 and row["done"] == 2 and row["total"] == 4


def test_filters_narrow_every_figure(api):
    import json

    report = processed(api, "financial_clean.csv")
    url = f"/api/reports/{report['id']}/dashboard"
    rent = json.dumps([{"field": "category", "op": "in", "value": ["Rent"]}])
    body = api.get(url, params={"filters": rent}).json()
    records = api.get(
        f"/api/reports/{report['id']}/records", params={"filters": rent, "page_size": 100}
    ).json()
    kpis = {k["key"]: k["value"] for k in body["kpis"]}
    assert kpis["expenses"] == pytest.approx(sum(r["amount"] for r in records["items"]))
    assert kpis["revenue"] == 0
    assert body["filtered"] == {"matched": records["total"], "total": 24}
    assert [c["category"] for c in body["finance"]["categories"]] == ["Rent"]
    assert api.get(url).json()["filtered"] is None

    nothing = json.dumps([{"field": "amount", "op": "gt", "value": 10**12}])
    error = assert_error(api.get(url, params={"filters": nothing}), 422, "no_matching_records")
    assert error["details"] == {"total": 24}


def test_other_filters_still_narrow_the_calendar(api):
    import json

    report = processed(api, "stress/attendance_worst_case.csv")
    url = f"/api/reports/{report['id']}/dashboard"
    months = api.get(url).json()["calendar"]["months"]
    assert months == ["2026-01", "2026-02", "2026-03", "2026-04"]
    filters = json.dumps(
        [
            {"field": "date", "op": "between", "value": ["2026-03-01", "2026-03-31"]},
            {"field": "status", "op": "in", "value": ["absent"]},
        ]
    )
    calendar = api.get(url, params={"filters": filters}).json()["calendar"]
    assert calendar["months"] == months
    assert {d["date"][:7] for d in calendar["days"]} == set(months)
    assert all(d["present"] == d["late"] == d["on_leave"] == 0 for d in calendar["days"])
    assert calendar["selection"]["first"].startswith("2026-03")


def test_financial_date_bounds_ignore_the_date_range(api):
    import json

    report = processed(api, "financial_clean.csv")
    url = f"/api/reports/{report['id']}/dashboard"
    bounds = api.get(url).json()["dates"]
    assert (bounds["first"], bounds["last"]) == ("2026-01-05", "2026-03-23")
    january = json.dumps(
        [{"field": "date", "op": "between", "value": ["2026-01-01", "2026-01-31"]}]
    )
    body = api.get(url, params={"filters": january}).json()
    assert body["dates"] == bounds
    for view in body["finance"]["views"]:
        assert all(p["period"].startswith("2026-01") for p in view["points"])
