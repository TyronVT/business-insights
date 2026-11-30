from app.features.report_types.base import TableColumnSpec as Col
from app.features.report_types.base import TableSpec
from app.features.report_types.financial.model import TransactionKind

TABLE = TableSpec(
    columns=(
        Col("date", "Date", "date"),
        Col("category", "Category", "text", filterable=True),
        Col("description", "Description", "text"),
        Col("kind", "Type", "enum", filterable=True),
        Col("amount", "Amount", "currency"),
    ),
    search=("category", "description"),
    date_field="date",
    default_sort="date",
    enums={"kind": tuple(TransactionKind)},
)
