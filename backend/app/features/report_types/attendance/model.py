import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Index, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, pg_enum
from app.features.report_types.base import RecordMixin


class AttendanceStatus(enum.StrEnum):
    PRESENT = "present"
    ABSENT = "absent"
    LATE = "late"
    ON_LEAVE = "on_leave"


class AttendanceRecord(RecordMixin, Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("report_id", "row_number"),
        Index("ix_attendance_records_report_date", "report_id", "date"),
    )

    employee: Mapped[str] = mapped_column(Text)
    date: Mapped[date] = mapped_column(Date)
    status: Mapped[AttendanceStatus] = mapped_column(pg_enum(AttendanceStatus, "attendance_status"))
    hours: Mapped[Decimal | None] = mapped_column(Numeric(6, 2))
