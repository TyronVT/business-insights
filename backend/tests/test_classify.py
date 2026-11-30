import pytest

from app.features.reports.models import ReportType
from app.processing.classify import classify, normalize_header
from app.processing.errors import Rejected
from tests.support import table


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        ("Amount ($)", "amount"),
        (" AMT ", "amt"),
        ("% Complete", "percent complete"),
        ("empID", "emp id"),
        ("Hours_Worked", "hours worked"),
        ("Amount_2", "amount"),
        ("Total (USD)", "total"),
    ],
)
def test_normalize_header(header, expected):
    assert normalize_header(header) == expected


def test_messy_financial_headers():
    result = classify(
        table(["amount (USD)", "Txn Date", "Memo", "Cost Centre"], ["1", "x", "y", "z"])
    )
    assert result.report_type == ReportType.FINANCIAL
    assert result.mapping["amount"] == "amount (USD)"
    assert result.mapping["category"] == "Cost Centre"


def test_typos_are_tolerated():
    result = classify(table(["Emplyee", "Dat", "Hours Wroked"], ["a", "b", "c"]))
    assert result.report_type == ReportType.ATTENDANCE
    assert result.mapping["employee"] == "Emplyee"


def test_status_values_identify_type_and_column_with_unknown_header():
    rows = [["Ann", "2026-01-01", "Present"], ["Bo", "2026-01-01", "Absent"]]
    result = classify(table(["Staff", "Day", "Mark"], *rows))
    assert result.report_type == ReportType.ATTENDANCE
    assert result.mapping["status"] == "Mark"


def test_project_status_with_reordered_columns():
    rows = [["2026-12-01", "50%", "Build", "Ann", "WIP", "Apollo"]]
    headers = ["Deadline", "Progress", "Milestone", "Assigned To", "State", "Initiative"]
    result = classify(table(headers, *rows))
    assert result.report_type == ReportType.PROJECT_STATUS
    assert result.mapping == {
        "due_date": "Deadline",
        "percent_complete": "Progress",
        "task": "Milestone",
        "owner": "Assigned To",
        "status": "State",
        "project": "Initiative",
    }


def test_no_match_is_rejected():
    with pytest.raises(Rejected, match="do not match"):
        classify(table(["Product", "SKU", "Qty"], ["a", "b", "c"]))


def test_ambiguous_is_rejected():
    with pytest.raises(Rejected, match="almost equally"):
        classify(table(["Employee", "Hours", "Amount", "Category", "Date"], ["a"] * 5))


def test_scores_are_reported():
    result = classify(table(["Date", "Amount", "Category"], ["2026-01-01", "1", "x"]))
    assert set(result.scores) == {"financial", "attendance", "project_status"}
    assert result.scores["financial"] > result.scores["attendance"]
