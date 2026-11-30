"""One spreadsheet row -> one project task."""

from decimal import Decimal
from typing import Any

from app.features.report_types.project_status.fields import TASK_STATUS
from app.features.report_types.project_status.model import TaskStatus
from app.processing.normalize import parse_label, text
from app.processing.rows import Row, RowError


def build_record(row: Row) -> dict[str, Any]:
    project, task = row.get("project", text), row.get("task", text)
    if project is None and task is None:
        raise RowError("Project and task are both empty.")
    status = row.get("status", lambda v: parse_label(v, TASK_STATUS, "task status"))
    percent = row.get("percent_complete", row.percent_parser("percent_complete"))
    if status is None:
        if percent is None:
            raise RowError("Status and percent complete are both empty.")
        status = (
            TaskStatus.NOT_STARTED
            if percent == 0
            else TaskStatus.DONE
            if percent == 100
            else TaskStatus.IN_PROGRESS
        )
    if percent is None:
        percent = {TaskStatus.DONE: Decimal(100), TaskStatus.NOT_STARTED: Decimal(0)}.get(
            TaskStatus(status)
        )
    return {
        "project": project,
        "task": task,
        "owner": row.get("owner", text),
        "status": status,
        "percent_complete": percent,
        "due_date": row.get("due_date", row.date_parser("due_date")),
    }
