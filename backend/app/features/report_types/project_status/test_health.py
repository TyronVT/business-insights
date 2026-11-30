from datetime import date, timedelta

import pytest

from app.features.report_types.project_status.dashboard import project_health
from app.features.report_types.project_status.model import TaskStatus

TODAY = date(2026, 11, 26)


def task(status: TaskStatus, due_in: int | None = None) -> dict:
    return {"status": status, "due": TODAY + timedelta(days=due_in) if due_in is not None else None}


@pytest.mark.parametrize(
    ("tasks", "target_in", "progress", "health", "reason"),
    [
        ([task(TaskStatus.DONE, -5)], -5, 100.0, "completed", "All tasks are done."),
        (
            [task(TaskStatus.IN_PROGRESS, -1), task(TaskStatus.BLOCKED, 30)],
            30,
            40.0,
            "off_track",
            "1 task is overdue.",
        ),
        ([task(TaskStatus.IN_PROGRESS)], -3, 40.0, "off_track", "The target date is in the past"),
        ([task(TaskStatus.BLOCKED, 40)], 40, 90.0, "at_risk", "1 task is blocked."),
        (
            [task(TaskStatus.IN_PROGRESS, 9)],
            9,
            60.0,
            "at_risk",
            "in 9 days and the project is 60.0%",
        ),
        ([task(TaskStatus.IN_PROGRESS, 0)], 0, 10.0, "at_risk", "The target date is today"),
        ([task(TaskStatus.IN_PROGRESS, 9)], 9, 80.0, "on_track", "No task is overdue or blocked."),
        ([task(TaskStatus.NOT_STARTED, 60)], 60, 0.0, "on_track", "No task is overdue or blocked."),
    ],
)
def test_project_health(tasks, target_in, progress, health, reason):
    target = TODAY + timedelta(days=target_in)
    got, why = project_health(tasks, target, progress, TODAY)
    assert got == health
    assert why.startswith(reason) or reason in why
