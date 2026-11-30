"""The report itself: one uploaded file and its processing state. Shared by all slices."""

import enum
import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, pg_enum


class ReportStatus(enum.StrEnum):
    UPLOADED = "UPLOADED"
    EXTRACTED = "EXTRACTED"
    CLASSIFIED = "CLASSIFIED"
    DONE = "DONE"
    REJECTED = "REJECTED"
    FAILED = "FAILED"


class ReportType(enum.StrEnum):
    # A new report type adds a member here (plus ALTER TYPE in its migration).
    FINANCIAL = "financial"
    ATTENDANCE = "attendance"
    PROJECT_STATUS = "project_status"


class Report(Base):
    __tablename__ = "reports"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    filename: Mapped[str] = mapped_column(String(255))
    s3_key: Mapped[str] = mapped_column(String(512))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    status: Mapped[ReportStatus] = mapped_column(
        pg_enum(ReportStatus, "report_status"), default=ReportStatus.UPLOADED, index=True
    )
    report_type: Mapped[ReportType | None] = mapped_column(
        pg_enum(ReportType, "report_type"), index=True
    )
    reason: Mapped[str | None] = mapped_column(Text)
    headers: Mapped[list[str] | None] = mapped_column(JSONB)
    column_mapping: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    classification_scores: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    # Unmapped columns and their value type: [{"header", "type", "options"}] (see save.py).
    extra_fields: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    row_count: Mapped[int | None] = mapped_column(Integer)
    record_count: Mapped[int | None] = mapped_column(Integer)
    rejected_count: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RejectedRow(Base):
    __tablename__ = "rejected_rows"
    __table_args__ = (UniqueConstraint("report_id", "row_number"),)

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reports.id", ondelete="CASCADE")
    )
    row_number: Mapped[int] = mapped_column(Integer)
    reason: Mapped[str] = mapped_column(Text)
    raw: Mapped[dict[str, Any]] = mapped_column(JSONB)
