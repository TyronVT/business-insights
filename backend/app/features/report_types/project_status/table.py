from app.features.report_types.base import TableColumnSpec as Col
from app.features.report_types.base import TableSpec
from app.features.report_types.project_status.model import TaskStatus

TABLE = TableSpec(
    columns=(
        Col("project", "Project", "text", filterable=True),
        Col("task", "Task", "text"),
        Col("owner", "Owner", "text", filterable=True),
        Col("status", "Status", "enum", filterable=True),
        Col("percent_complete", "% complete", "percent"),
        Col("due_date", "Due date", "date"),
    ),
    search=("project", "task", "owner"),
    date_field="due_date",
    default_sort="due_date",
    enums={"status": tuple(TaskStatus)},
)
