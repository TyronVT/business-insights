import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Index, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, pg_enum
from app.features.report_types.base import RecordMixin


class TransactionKind(enum.StrEnum):
    REVENUE = "revenue"
    EXPENSE = "expense"


class FinancialRecord(RecordMixin, Base):
    __tablename__ = "financial_records"
    __table_args__ = (
        UniqueConstraint("report_id", "row_number"),
        Index("ix_financial_records_report_date", "report_id", "date"),
    )

    date: Mapped[date] = mapped_column(Date)
    category: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    kind: Mapped[TransactionKind] = mapped_column(pg_enum(TransactionKind, "transaction_kind"))
    amount: Mapped[Decimal] = mapped_column(Numeric(18, 2))
