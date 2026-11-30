"""One spreadsheet row -> one financial record."""

from decimal import Decimal
from typing import Any

from app.features.report_types.financial.fields import TRANSACTION_KIND
from app.features.report_types.financial.model import TransactionKind
from app.processing.normalize import MAX_ABS_AMOUNT, parse_label, parse_number, text
from app.processing.rows import Row, RowError


def build_record(row: Row) -> dict[str, Any]:
    kind = row.get("kind", lambda v: parse_label(v, TRANSACTION_KIND, "transaction type"))
    if row.mapped("amount"):
        amount = row.require("amount", parse_number)
        if kind is None:
            # No type column: the sign carries the direction.
            kind = TransactionKind.EXPENSE if amount < 0 else TransactionKind.REVENUE
        amount = abs(amount)
    else:
        kind, amount = _from_split_columns(row)
    if abs(amount) >= MAX_ABS_AMOUNT:
        raise RowError(f"The amount {amount} is too large.")
    return {
        "date": row.require("date", row.date_parser("date")),
        "category": row.get("category", text) or "Uncategorized",
        "description": row.get("description", text),
        "kind": kind,
        "amount": amount,
    }


def _from_split_columns(row: Row) -> tuple[TransactionKind, Decimal]:
    revenue = row.get("revenue", parse_number)
    expense = row.get("expense", parse_number)
    if revenue and expense:
        raise RowError("Revenue and expense both have a value. Use only one value in each row.")
    if revenue is None and expense is None:
        raise RowError("Revenue and expense are both empty.")
    # Sign kept: a negative revenue is a refund and should reduce the total.
    if revenue:
        return TransactionKind.REVENUE, revenue
    if expense:
        return TransactionKind.EXPENSE, expense
    if revenue is not None:  # an explicit zero
        return TransactionKind.REVENUE, revenue
    assert expense is not None
    return TransactionKind.EXPENSE, expense
