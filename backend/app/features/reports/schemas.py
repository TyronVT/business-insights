import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict

from app.features.reports.models import ReportStatus, ReportType


class Page[T](BaseModel):
    items: list[T]
    total: int
    page: int
    page_size: int


class ReportSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    filename: str
    size_bytes: int
    status: ReportStatus
    report_type: ReportType | None
    reason: str | None
    record_count: int | None
    rejected_count: int | None
    created_at: datetime
    updated_at: datetime


class ReportDetail(ReportSummary):
    headers: list[str] | None
    column_mapping: dict[str, str] | None
    classification_scores: dict[str, float] | None
    row_count: int | None


ValueFormat = Literal["number", "currency", "percent"]


class KpiChange(BaseModel):
    """Movement of the latest period against the one before it."""

    value: float
    # "points" = percentage points (rates); "number" = units (small counts)
    format: Literal["number", "currency", "percent", "points"]
    compared: str  # "Feb 2026 vs Jan 2026"
    tone: Literal["positive", "negative", "neutral"]


class Kpi(BaseModel):
    key: str
    label: str  # plain words: "Money earned"
    value: float | None
    format: ValueFormat
    hint: str | None = None
    change: KpiChange | None = None
    term: str | None = None  # the business term under the figure: "Revenue"
    # The sign is the message (profit or loss): the value is coloured by it, and its change
    # reads as improving or worsening.
    signed: bool = False


class Series(BaseModel):
    key: str
    label: str
    kind: Literal["bar", "line"] = "bar"
    # The one series that matters gets the brand colour; the rest stay neutral.
    emphasis: bool = False
    # Drawn below zero (money out under money in). Values stay positive in the data and table.
    mirror: bool = False


class Chart(BaseModel):
    title: str
    subtitle: str | None = None
    kind: Literal["combo", "bar_horizontal"]
    x_key: str
    x_label: str
    y_label: str
    value_format: ValueFormat
    series: list[Series]
    data: list[dict[str, Any]]


class BreakdownItem(BaseModel):
    label: str
    value: float
    share: float  # percent of the total, 0-100


class Breakdown(BaseModel):
    title: str
    subtitle: str | None = None
    value_format: ValueFormat
    items: list[BreakdownItem]


class DashboardColumn(BaseModel):
    key: str
    label: str
    format: Literal["text", "number", "currency", "percent", "date"]
    signed: bool = False  # money in (+) and out (-): shown with its sign and colour


class DashboardTable(BaseModel):
    title: str
    subtitle: str | None = None
    columns: list[DashboardColumn]
    rows: list[dict[str, Any]]
    empty_text: str


class FinancePoint(BaseModel):
    period: str  # first day of the period
    revenue: float
    expense: float
    net: float


class FinanceView(BaseModel):
    """Revenue and expenses for every period at one granularity, zero where nothing happened."""

    key: Literal["day", "week", "month", "quarter", "year"]
    label: str  # "Monthly"
    x_label: str  # "Month"
    points: list[FinancePoint]
    # The last date with data when it falls before the end of the last period: that period
    # is partial, so it reads as a drop on a chart.
    partial_to: str | None = None


class CategoryRow(BaseModel):
    """One spending category; every category is listed, largest first."""

    category: str
    value: float
    share: float  # percent of all expenses
    change: KpiChange | None = None  # latest complete month against the one before
    # The latest complete month, against the average month before it.
    ratio: float | None = None
    unusual: bool = False


class Insight(BaseModel):
    """One finding: what to be concerned about and what to do next. It leads with one figure;
    the title reads on from it as one sentence ("59.2%" "of all spending goes to Wages.")."""

    tone: Literal["negative", "warning"]
    figure: str
    title: str
    action: str | None = None
    category: str | None = None  # the category whose transactions the action points to


class Finance(BaseModel):
    """The financial overview (financial)."""

    views: list[FinanceView]
    default_view: str
    categories: list[CategoryRow]
    categories_compared: str | None  # "Feb 2026 vs Jan 2026", when months can be compared
    insights: list[Insight]


class CalendarDay(BaseModel):
    date: str
    rate: float | None  # None when every record that day is leave
    present: int
    late: int
    absent: int
    on_leave: int


class CalendarPerson(BaseModel):
    """One employee's days that were not present, in the selected dates."""

    employee: str
    absent: int
    late: int
    on_leave: int


class CalendarSelection(BaseModel):
    """The dates the dashboard covers (the date range, or all dates): totals and who was out."""

    first: str  # first and last date with data in the selection
    last: str
    rate: float | None
    present: int
    late: int
    absent: int
    on_leave: int
    people: list[CalendarPerson]  # most absences first


class Calendar(BaseModel):
    """One entry per date with data (attendance). Dates are the report's context."""

    title: str
    subtitle: str | None = None
    # Months with data in the whole file ("2026-03"), whatever the filters: where the
    # calendar can go.
    months: list[str]
    # Every date in the other filters, whatever the date range, so the calendar shows the
    # days around the range and a new range can be picked from them.
    days: list[CalendarDay]
    selection: CalendarSelection


class DeadlineItem(BaseModel):
    task: str
    project: str | None
    owner: str | None
    due_date: str
    status: str


class DeadlineGroup(BaseModel):
    label: str
    items: list[DeadlineItem]
    more: int = 0  # items left out of this group to keep the list short


Health = Literal["completed", "off_track", "at_risk", "on_track"]


class ProjectTaskRow(BaseModel):
    task: str
    owner: str | None
    status: str
    percent: float | None
    due_date: str | None


class ProjectRow(BaseModel):
    name: str
    health: Health
    reason: str  # why the project has this health, in one sentence
    lead: str | None  # the owner with the most tasks
    target_date: str | None  # the latest due date of its tasks
    progress: float | None
    done: int
    total: int
    tasks: list[ProjectTaskRow]


class Projects(BaseModel):
    """One row per project: health, target date and progress (project status)."""

    title: str
    subtitle: str | None = None
    rows: list[ProjectRow]


class Deadlines(BaseModel):
    title: str
    subtitle: str | None = None
    groups: list[DeadlineGroup]
    empty_text: str


class DateBounds(BaseModel):
    """The first and last date in the other filters, the date range left out: the dates a
    date range can be picked from."""

    field: str  # the date field the range filters, e.g. "date" or "due_date"
    first: str
    last: str


class FilteredBy(BaseModel):
    matched: int
    total: int


class Dashboard(BaseModel):
    report_type: ReportType
    kpis: list[Kpi]
    table: DashboardTable
    main_chart: Chart | None = None
    breakdown: Breakdown | None = None
    # One centrepiece per report type; the frontend lays each type out differently.
    finance: Finance | None = None
    calendar: Calendar | None = None
    deadlines: Deadlines | None = None
    projects: Projects | None = None
    # Set when the user's filters narrowed the records the dashboard was built from.
    filtered: FilteredBy | None = None
    # Set when the overview has a date range control; None when there are no dates.
    dates: DateBounds | None = None
    # The server's date: relative dates ("in 3 days", "5 days late") count from here.
    as_of: str | None = None


class TableColumn(BaseModel):
    key: str  # "extra:<header>" for the file's own unmapped columns
    label: str
    type: Literal["text", "date", "number", "currency", "percent", "enum"]
    filterable: bool
    options: list[str] | None = None
    source: Literal["report", "file"] = "report"
    operators: list[str] = []


class ColumnTotals(BaseModel):
    sum: float | None
    avg: float | None
    min: float | None
    max: float | None


class Totals(BaseModel):
    """Over every record that matches the filters, not only the page shown."""

    count: int
    fields: dict[str, ColumnTotals]


class RecordsPage(Page[dict[str, Any]]):
    columns: list[TableColumn]
    sort: str
    order: Literal["asc", "desc"]
    totals: Totals


class ReportFields(BaseModel):
    fields: list[TableColumn]
    total: int  # records in the report, before filters


class RejectedRowOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    row_number: int
    reason: str
    raw: dict[str, Any]
