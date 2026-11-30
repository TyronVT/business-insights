"""The contract every report type implements.

A report type is one folder (see financial/) that exports a `PLUGIN`. The shared engine
(classification, saving, records API, dashboards API) works only through this contract, so
adding a type never touches the engine.
"""

import uuid
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any, Literal

from sqlalchemy import BigInteger, ColumnElement, ForeignKey, Integer
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, Session, mapped_column

from app.features.reports.models import ReportType
from app.features.reports.schemas import Dashboard
from app.processing.rows import Row

# canonical value (usually a StrEnum member) -> accepted labels, in normalized form
Vocabulary = Mapping[Any, tuple[str, ...]]


@dataclass(frozen=True)
class FieldSpec:
    name: str
    # How strongly a header matching this field points to the report type.
    weight: float
    # Accepted header wording, in normalized form (see classify.normalize_header).
    synonyms: tuple[str, ...]


@dataclass(frozen=True)
class Requirement:
    any_of: tuple[str, ...]
    description: str  # shown to users when missing, e.g. "a date column (e.g. Date)"


@dataclass(frozen=True)
class Evidence:
    """Cell values that prove the type, and the field a column of such values maps to."""

    field: str
    vocabulary: Vocabulary


ColumnType = Literal["text", "date", "number", "currency", "percent", "enum"]


@dataclass(frozen=True)
class TableColumnSpec:
    key: str
    label: str
    type: ColumnType
    filterable: bool = False


@dataclass(frozen=True)
class TableSpec:
    columns: tuple[TableColumnSpec, ...]
    search: tuple[str, ...]
    date_field: str
    default_sort: str
    enums: dict[str, tuple[str, ...]]


class RecordMixin:
    """Columns every record table has."""

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    report_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("reports.id", ondelete="CASCADE")
    )
    row_number: Mapped[int] = mapped_column(Integer)
    # Unmapped source columns (original header -> raw value), kept for backfills/migrations.
    extra: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")
    # The same columns normalised when every value is a number or a date (see save.py), so
    # they can be filtered by range and summed.
    extra_values: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict, server_default="{}")


@dataclass(frozen=True)
class ReportTypePlugin:
    report_type: ReportType
    label: str  # with article, for messages: "a financial report"
    fields: tuple[FieldSpec, ...]
    requirements: tuple[Requirement, ...]
    evidence: Evidence
    model: type[RecordMixin]
    build_record: Callable[[Row], dict[str, Any]]  # raise RowError to reject the row
    # Arguments: the user's filters (empty means every record), then the same filters without
    # the date range, for views that show the dates around it.
    build_dashboard: Callable[
        [Session, uuid.UUID, Sequence[ColumnElement[bool]], Sequence[ColumnElement[bool]]],
        Dashboard,
    ]
    table: TableSpec
