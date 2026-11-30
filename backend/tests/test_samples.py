"""Every sample file ends in the expected outcome (covers the brief's edge-case list)."""

import uuid
from dataclasses import dataclass
from datetime import date
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.features.report_types.financial.model import FinancialRecord
from app.features.reports.models import RejectedRow, Report, ReportStatus, ReportType
from app.processing.classify import classify
from app.processing.errors import ExtractionFailed, Rejected
from app.processing.extract import extract
from app.processing.save import BuildResult, build_records, persist
from tests.support import SAMPLES


@dataclass
class Outcome:
    status: str
    report_type: ReportType | None = None
    records: int = 0
    rejected: int = 0
    reason: str = ""
    result: BuildResult | None = None


def run(name: str) -> Outcome:
    try:
        table = extract((SAMPLES / name).read_bytes())
        c = classify(table)
        result = build_records(c.report_type, table, c.mapping)
    except Rejected as exc:
        return Outcome("REJECTED", reason=str(exc))
    except ExtractionFailed as exc:
        return Outcome("FAILED", reason=str(exc))
    return Outcome("DONE", c.report_type, len(result.records), len(result.rejected), result=result)


FIN, ATT, PROJ = ReportType.FINANCIAL, ReportType.ATTENDANCE, ReportType.PROJECT_STATUS


@pytest.mark.parametrize(
    ("name", "status", "report_type", "records", "rejected"),
    [
        ("financial_clean.csv", "DONE", FIN, 24, 0),
        ("financial_messy.csv", "DONE", FIN, 12, 4),
        ("financial_debit_credit.xlsx", "DONE", FIN, 24, 0),
        ("numbers_and_dates.csv", "DONE", FIN, 7, 3),
        ("duplicate_columns.csv", "DONE", FIN, 2, 0),
        ("attendance_clean.csv", "DONE", ATT, 50, 0),
        ("attendance_messy.xlsx", "DONE", ATT, 30, 4),
        ("attendance_semicolon_cp1252.csv", "DONE", ATT, 4, 0),
        ("blank_and_invalid.csv", "DONE", ATT, 3, 4),
        ("project_status.csv", "DONE", PROJ, 11, 0),
        ("project_messy.xlsx", "DONE", PROJ, 11, 2),
    ],
)
def test_processed_samples(name, status, report_type, records, rejected):
    outcome = run(name)
    assert (outcome.status, outcome.report_type, outcome.records, outcome.rejected) == (
        status,
        report_type,
        records,
        rejected,
    ), outcome.reason


@pytest.mark.parametrize(
    ("name", "status", "reason"),
    [
        ("empty.csv", "REJECTED", "The file is empty."),
        ("header_only.csv", "REJECTED", "header row but no data rows"),
        ("unknown_type.csv", "REJECTED", "do not match"),
        ("ambiguous.csv", "REJECTED", "almost equally"),
        ("missing_required.csv", "REJECTED", "an amount column"),
        ("not_a_spreadsheet.png", "FAILED", "It is a PNG image."),
        ("corrupt.xlsx", "FAILED", "not a valid .xlsx"),
    ],
)
def test_unaccepted_samples(name, status, reason):
    outcome = run(name)
    assert outcome.status == status
    assert reason in outcome.reason


def test_numbers_and_dates_are_normalized():
    result = run("numbers_and_dates.csv").result
    assert result is not None
    got = [(r["date"], r["amount"]) for r in result.records]
    assert got == [
        (date(2026, 1, 5), Decimal("1234.56")),
        (date(2026, 1, 7), Decimal("1234.56")),
        (date(2026, 1, 7), Decimal("1234.50")),
        (date(2026, 1, 8), Decimal("50")),
        (date(2026, 1, 13), Decimal("50")),
        (date(2026, 1, 14), Decimal("1000")),
        (date(2026, 3, 1), Decimal("300")),
    ]


def test_duplicate_columns_first_wins():
    result = run("duplicate_columns.csv").result
    assert result is not None
    assert [r["amount"] for r in result.records] == [Decimal("100.00"), Decimal("40.00")]


def test_persist_is_idempotent(db):
    outcome = run("financial_messy.csv")
    assert outcome.result is not None
    report = Report(
        id=uuid.uuid4(), filename="f.csv", s3_key="k", size_bytes=1, status=ReportStatus.CLASSIFIED
    )
    db.add(report)
    db.flush()

    for _ in range(2):
        persist(db, report.id, FIN, outcome.result)
        db.flush()

    count = func.count()
    assert db.scalar(select(count).where(FinancialRecord.report_id == report.id)) == 12
    assert db.scalar(select(count).where(RejectedRow.report_id == report.id)) == 4
    total = db.scalar(
        select(func.sum(FinancialRecord.amount)).where(FinancialRecord.report_id == report.id)
    )
    assert total == sum(r["amount"] for r in outcome.result.records)
    extra = db.scalar(select(FinancialRecord.extra).where(FinancialRecord.row_number == 4))
    assert extra == {"Ref No": "R-000"}
