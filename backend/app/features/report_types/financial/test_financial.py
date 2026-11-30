from decimal import Decimal

import pytest

from app.features.report_types.financial.fields import TRANSACTION_KIND
from app.features.report_types.financial.model import TransactionKind
from app.features.reports.models import ReportType
from app.processing.errors import Rejected
from app.processing.normalize import parse_label
from app.processing.save import build_records
from tests.support import table

FIN = ReportType.FINANCIAL


def test_sign_decides_kind_without_type_column():
    t = table(["Date", "Amount"], ["2026-01-01", "100"], ["2026-01-02", "(40)"])
    result = build_records(FIN, t, {"date": "Date", "amount": "Amount"})
    assert [(r["kind"], r["amount"]) for r in result.records] == [
        (TransactionKind.REVENUE, Decimal(100)),
        (TransactionKind.EXPENSE, Decimal(40)),
    ]
    assert result.records[0]["category"] == "Uncategorized"


def test_type_column_wins_over_sign():
    t = table(["Date", "Amount", "Type"], ["2026-01-01", "-100", "Expense"])
    mapping = {"date": "Date", "amount": "Amount", "kind": "Type"}
    (record,) = build_records(FIN, t, mapping).records
    assert (record["kind"], record["amount"]) == (TransactionKind.EXPENSE, Decimal(100))


def test_split_revenue_expense_columns():
    t = table(
        ["Date", "Debit", "Credit"],
        ["2026-01-01", None, "500"],
        ["2026-01-02", "20", None],
        ["2026-01-03", "5", "5"],
        ["2026-01-04", None, None],
    )
    mapping = {"date": "Date", "expense": "Debit", "revenue": "Credit"}
    result = build_records(FIN, t, mapping)
    assert [(r["kind"], r["amount"]) for r in result.records] == [
        (TransactionKind.REVENUE, Decimal(500)),
        (TransactionKind.EXPENSE, Decimal(20)),
    ]
    assert [r.row_number for r in result.rejected] == [4, 5]


def test_missing_amount_column_is_rejected():
    t = table(["Date", "Category"], ["2026-01-01", "x"])
    with pytest.raises(Rejected, match="an amount column"):
        build_records(FIN, t, {"date": "Date", "category": "Category"})


def test_transaction_kind_words():
    assert parse_label("Income", TRANSACTION_KIND, "type") == TransactionKind.REVENUE
    assert parse_label("DR", TRANSACTION_KIND, "type") == TransactionKind.EXPENSE
