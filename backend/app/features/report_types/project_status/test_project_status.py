from decimal import Decimal

from app.features.report_types.project_status.fields import TASK_STATUS
from app.features.report_types.project_status.model import TaskStatus
from app.features.reports.models import ReportType
from app.processing.normalize import parse_label
from app.processing.save import build_records
from tests.support import table


def test_status_and_percent_fill_each_other():
    t = table(
        ["Task", "Status", "Progress"],
        ["a", None, "0"],
        ["b", None, "100%"],
        ["c", None, "40"],
        ["d", "Done", None],
        ["e", "WIP", None],
        [None, "Done", "100"],
    )
    mapping = {"task": "Task", "status": "Status", "percent_complete": "Progress"}
    result = build_records(ReportType.PROJECT_STATUS, t, mapping)
    assert [(r["status"], r["percent_complete"]) for r in result.records] == [
        (TaskStatus.NOT_STARTED, Decimal(0)),
        (TaskStatus.DONE, Decimal(100)),
        (TaskStatus.IN_PROGRESS, Decimal(40)),
        (TaskStatus.DONE, Decimal(100)),
        (TaskStatus.IN_PROGRESS, None),
    ]
    assert result.rejected[0].reason == "Project and task are both empty."


def test_fraction_percent_column_is_scaled_and_outliers_rejected():
    # Excel % cells arrive as 0-1 fractions; one stray 1.5 (150%) must not flip the column.
    progress = [0, 0.1, 0.2, 0.25, 0.4, 0.5, 0.75, 0.9, 1, 1.5]
    t = table(["Task", "Progress"], *[[f"t{i}", p] for i, p in enumerate(progress)])
    result = build_records(
        ReportType.PROJECT_STATUS, t, {"task": "Task", "percent_complete": "Progress"}
    )
    assert [float(r["percent_complete"]) for r in result.records] == [
        0,
        10,
        20,
        25,
        40,
        50,
        75,
        90,
        100,
    ]
    (rejected,) = result.rejected
    assert "between 0 and 100" in rejected.reason


def test_status_words():
    assert parse_label("In-Progress", TASK_STATUS, "s") == TaskStatus.IN_PROGRESS
    assert parse_label(" WIP ", TASK_STATUS, "s") == TaskStatus.IN_PROGRESS
    assert parse_label("On hold", TASK_STATUS, "s") == TaskStatus.BLOCKED
