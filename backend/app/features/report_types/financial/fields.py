"""How a financial report is recognised: header wording, required fields, value words."""

from app.features.report_types.base import Evidence, FieldSpec, Requirement
from app.features.report_types.financial.model import TransactionKind

# fmt: off
FIELDS = (
    FieldSpec("date", 1.0, (
        "date", "transaction date", "txn date", "trans date", "posting date", "posted date",
        "value date", "entry date", "period", "month", "invoice date", "payment date",
    )),
    FieldSpec("amount", 3.0, (
        "amount", "amt", "value", "total", "sum", "net", "net amount", "total amount",
        "transaction amount", "txn amount",
    )),
    FieldSpec("revenue", 3.0, (
        "revenue", "revenues", "income", "sales", "credit", "credits", "cr", "inflow",
        "money in", "receipts", "deposits", "earnings",
    )),
    FieldSpec("expense", 3.0, (
        "expense", "expenses", "cost", "costs", "debit", "debits", "dr", "outflow",
        "money out", "spend", "spending", "payments", "withdrawals", "expenditure",
    )),
    FieldSpec("kind", 1.5, (
        "type", "transaction type", "txn type", "entry type", "kind", "flow", "direction",
        "revenue expense", "income expense", "debit credit", "dr cr", "in out",
    )),
    FieldSpec("category", 1.5, (
        "category", "account", "account name", "gl account", "ledger", "ledger account",
        "cost center", "cost centre", "expense category", "class",
    )),
    FieldSpec("description", 1.0, (
        "description", "desc", "memo", "details", "detail", "narrative", "note", "notes",
        "particulars",
    )),
)

TRANSACTION_KIND = {
    TransactionKind.REVENUE: (
        "revenue", "income", "sales", "sale", "credit", "cr", "inflow", "in", "deposit",
        "receipt", "money in", "earning", "earnings",
    ),
    TransactionKind.EXPENSE: (
        "expense", "expenses", "cost", "debit", "dr", "outflow", "out", "payment", "spend",
        "spending", "withdrawal", "purchase", "bill", "money out",
    ),
}
# fmt: on

REQUIREMENTS = (
    Requirement(("date",), "a date column (for example, Date or Transaction Date)"),
    Requirement(
        ("amount", "revenue", "expense"),
        "an amount column (for example, Amount or Amt), or a Revenue column and an Expense column",
    ),
)

EVIDENCE = Evidence("kind", TRANSACTION_KIND)
