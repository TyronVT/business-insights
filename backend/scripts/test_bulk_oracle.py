"""Self-check for bulk_oracle.py, with expectations worked out by hand from the rules.

    cd backend && uv run pytest scripts/test_bulk_oracle.py

Not part of the app's suite (pytest's testpaths are tests/ and app/).
"""

import importlib.util
from datetime import date
from pathlib import Path

SAMPLES = Path(__file__).resolve().parents[2] / "samples"
_spec = importlib.util.spec_from_file_location(
    "bulk_oracle", Path(__file__).with_name("bulk_oracle.py")
)
assert _spec and _spec.loader
oracle = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(oracle)
TODAY = date(2026, 11, 27)


def run(name: str) -> dict:
    return oracle.predict(Path(name).name, (SAMPLES / name).read_bytes(), TODAY)


def kpis(d: dict) -> dict:
    return {k["key"]: k["value"] for k in d["dashboard"]["kpis"]}


def test_upload_refusals() -> None:
    assert run("not_a_spreadsheet.png")["http_status"] == 415
    big = oracle.predict("big.CSV", b"a" * (10 * 1024 * 1024 + 1), TODAY)
    assert (big["http_status"], big["status"]) == (413, None)
    assert oracle.predict("ok.XLSX", b"", TODAY)["status"] == "REJECTED"


def test_unaccepted_files() -> None:
    empty = run("empty.csv")
    assert (empty["status"], empty["reason"], empty["headers"], empty["row_count"]) == (
        "REJECTED",
        "The file is empty.",
        [],
        0,
    )
    corrupt = run("corrupt.xlsx")
    assert (corrupt["status"], corrupt["headers"]) == ("FAILED", None)
    assert corrupt["reason"] == "The file is not a valid .xlsx file, or the file is damaged."
    # Attendance: Employee 3 + Hours 2.5 + Date 1; financial: Amount 3 + Category 1.5 + Date 1.
    assert run("ambiguous.csv")["reason"] == (
        "The columns match two report types almost equally: an attendance report (score 6.5) "
        "and a financial report (score 5.5). The system does not guess the type."
    )
    missing = run("missing_required.csv")
    assert (missing["status"], missing["report_type"], missing["record_count"]) == (
        "REJECTED",
        "financial",
        None,
    )
    assert "Add an amount column (for example, Amount or Amt)" in missing["reason"]


def test_financial_duplicate_columns() -> None:
    r = run("duplicate_columns.csv")
    assert r["headers"] == ["Date", "Amount", "Amount_2", "Category", "Description"]
    assert r["column_mapping"] == {
        "date": "Date",
        "amount": "Amount",
        "category": "Category",
        "description": "Description",
    }
    # Amount_2 normalises to a mapped header, so it is dropped rather than kept as extra.
    assert r["records"] == [
        {
            "row_number": 2,
            "date": "2026-01-05",
            "category": "Sales",
            "description": "First amount wins",
            "kind": "revenue",
            "amount": 100.0,
        },
        {
            "row_number": 3,
            "date": "2026-01-06",
            "category": "Travel",
            "description": "Taxi",
            "kind": "expense",
            "amount": 40.0,
        },
    ]
    d = r["dashboard"]
    assert kpis(r) == {"revenue": 100.0, "expenses": 40.0, "net": 60.0, "margin": 60.0}
    assert [v["key"] for v in d["finance"]["views"]] == ["day"]  # one week, one month
    assert d["finance"]["insights"] == [
        {
            "tone": "warning",
            "figure": "1 of 2",
            "title": "complete days spent more than they earned.",
            "action": "Compare those days in Revenue vs expenses.",
            "category": None,
        }
    ]
    assert [row["amount"] for row in d["table"]["rows"]] == [100.0, -40.0]


def test_financial_numbers_and_dates() -> None:
    r = run("numbers_and_dates.csv")
    assert [(x["date"], x["amount"]) for x in r["records"]] == [
        ("2026-01-05", 1234.56),
        ("2026-01-07", 1234.56),
        ("2026-01-07", 1234.5),
        ("2026-01-08", 50.0),
        ("2026-01-13", 50.0),
        ("2026-01-14", 1000.0),
        ("2026-03-01", 300.0),
    ]
    assert [(x["row_number"], x["reason"]) for x in r["rejected_rows"]] == [
        (9, "Column \"Date\": '05/01' is not a date with a year."),
        (10, "Column \"Amount\": '1e3' is not a number."),
        (11, "Column \"Amount\": '12abc' is not a number."),
    ]


def test_financial_single_row() -> None:
    r = run("stress/financial_one.csv")
    assert kpis(r) == {"revenue": 0.0, "expenses": 1200.0, "net": -1200.0, "margin": None}
    d = r["dashboard"]
    assert [len(v["points"]) for v in d["finance"]["views"]] == [1]
    assert d["finance"]["insights"] == []
    assert d["table"]["subtitle"] == "The largest amount in the file"
    assert d["table"]["rows"][0]["amount"] == -1200.0


def test_attendance_cp1252_semicolons() -> None:
    r = run("attendance_semicolon_cp1252.csv")
    assert (r["report_type"], r["column_mapping"]) == (
        "attendance",
        {"employee": "Name", "date": "Day", "status": "Presence", "hours": "Hours"},
    )
    # 13.03.2026 makes the column day-first; "7,5" is a decimal comma.
    assert [(x["employee"], x["date"], x["status"], x["hours"]) for x in r["records"]] == [
        ("José Müller", "2026-03-02", "present", 7.5),
        ("José Müller", "2026-03-03", "late", 6.25),
        ("Zoë Brontë", "2026-03-02", "absent", 0.0),
        ("Zoë Brontë", "2026-03-13", "present", 8.0),
    ]
    d = r["dashboard"]
    assert kpis(r) == {"attendance_rate": 75.0, "absences": 1.0, "late": 1.0, "hours": 21.8}
    assert [(p["employee"], p["rate"]) for p in d["table"]["rows"]] == [
        ("Zoë Brontë", 50.0)
    ]  # José Müller is on 100%: left out
    assert [(x["date"], x["rate"]) for x in d["calendar"]["days"]] == [
        ("2026-03-02", 50.0),
        ("2026-03-03", 100.0),
        ("2026-03-13", 100.0),
    ]
    assert len(d["main_chart"]["data"]) == 12  # every day from 2 to 13 March
    assert [(i["label"], i["share"]) for i in d["breakdown"]["items"]] == [
        ("Present", 50.0),
        ("Absent", 25.0),
        ("Late", 25.0),
    ]


def test_attendance_lowest_lists_only_missed_days() -> None:
    r = run("blank_and_invalid.csv")
    assert (r["record_count"], r["rejected_count"]) == (3, 4)
    # Ben is at 0%; Alice is on 100%, so she is left out.
    assert [p["employee"] for p in r["dashboard"]["table"]["rows"]] == ["Ben"]


def test_project_single_task() -> None:
    r = run("stress/project_one.csv")
    assert r["records"] == [
        {
            "row_number": 2,
            "project": None,
            "task": "Go-live",
            "owner": None,
            "status": "blocked",
            "percent_complete": None,
            "due_date": "2026-01-05",
        }
    ]
    d = r["dashboard"]
    assert kpis(r) == {"completion": 0.0, "done": 0.0, "overdue": 1.0, "blocked": 1.0}
    assert d["kpis"][1]["hint"] == "Of 1 task: 0 in progress, 1 blocked, 0 not started."
    assert d["table"]["rows"] == [
        {
            "task": "Go-live",
            "project": "—",
            "owner": "—",
            "due_date": "2026-01-05",
            "days_overdue": 326,
        }
    ]
    row = d["projects"]["rows"][0]
    assert (row["name"], row["health"], row["reason"], row["progress"]) == (
        "(No project)",
        "off_track",
        "1 task is overdue.",
        0.0,
    )
    assert d["main_chart"]["data"] == [
        {"project": "(No project)", "progress": 0.0, "tasks": 1, "overdue": 1}
    ]
    assert d["as_of"] == "2026-11-27"


def test_every_sample_runs() -> None:
    for p in sorted(SAMPLES.rglob("*")):
        if p.is_file():
            out = oracle.predict(p.name, p.read_bytes(), TODAY)
            assert not any(n.startswith("[oracle]") for n in out.get("suspected_bugs", [])), p
