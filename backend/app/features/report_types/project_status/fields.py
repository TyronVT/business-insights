"""How a project status report is recognised: header wording, required fields, value words."""

from app.features.report_types.base import Evidence, FieldSpec, Requirement
from app.features.report_types.project_status.model import TaskStatus

# fmt: off
FIELDS = (
    FieldSpec("project", 2.5, (
        "project", "project name", "project title", "programme", "program", "initiative",
        "workstream",
    )),
    FieldSpec("task", 2.5, (
        "task", "task name", "task description", "milestone", "deliverable", "work item",
        "activity", "item", "ticket", "story",
    )),
    FieldSpec("owner", 1.0, (
        "owner", "assignee", "assigned to", "responsible", "lead", "project manager", "pm",
        "resource",
    )),
    FieldSpec("status", 1.0, (
        "status", "state", "stage", "task status", "project status",
    )),
    FieldSpec("percent_complete", 2.5, (
        "percent complete", "percent", "percentage complete", "complete percent",
        "completion", "completion percent", "progress", "percent done", "done percent",
        "pct complete", "complete",
    )),
    FieldSpec("due_date", 2.0, (
        "due date", "due", "deadline", "target date", "end date", "finish date", "due by",
        "completion date", "planned end",
    )),
)

TASK_STATUS = {
    TaskStatus.NOT_STARTED: (
        "not started", "todo", "to do", "open", "new", "planned", "pending", "backlog",
        "not yet started", "queued",
    ),
    TaskStatus.IN_PROGRESS: (
        "in progress", "wip", "ongoing", "started", "active", "doing", "in review", "review",
        "testing", "underway", "on track", "at risk", "delayed", "behind",
    ),
    TaskStatus.BLOCKED: ("blocked", "on hold", "hold", "stuck", "waiting", "paused"),
    TaskStatus.DONE: (
        "done", "complete", "completed", "closed", "finished", "resolved", "delivered", "shipped",
    ),
}
# fmt: on

REQUIREMENTS = (
    Requirement(("project", "task"), "a project column or a task column"),
    Requirement(("status", "percent_complete"), "a status column or a percent-complete column"),
)

EVIDENCE = Evidence("status", TASK_STATUS)
