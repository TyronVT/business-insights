import uuid
from collections import Counter, defaultdict
from collections.abc import Sequence
from datetime import date, timedelta
from typing import Any

from sqlalchemy import ColumnElement, and_, case, func, select
from sqlalchemy.orm import Session

from app.features.report_types.charts import breakdown_items, count, day, num
from app.features.report_types.project_status.model import ProjectTask, TaskStatus
from app.features.reports.models import ReportType
from app.features.reports.schemas import (
    Breakdown,
    Chart,
    Dashboard,
    DashboardColumn,
    DashboardTable,
    DeadlineGroup,
    DeadlineItem,
    Deadlines,
    Health,
    Kpi,
    ProjectRow,
    Projects,
    ProjectTaskRow,
    Series,
)

STATUS_LABELS = {
    TaskStatus.NOT_STARTED: "Not started",
    TaskStatus.IN_PROGRESS: "In progress",
    TaskStatus.BLOCKED: "Blocked",
    TaskStatus.DONE: "Done",
}
OVERDUE_ROWS = 10
DEADLINE_DAYS = 30
ATTENTION_ROWS = 10  # per group in "Needs attention"
CHART_PROJECTS = 15  # bars in "Progress per project"; the Projects card lists them all
AT_RISK_DAYS = 14  # a project due this soon...
AT_RISK_PROGRESS = 75  # ...and less complete than this is at risk
NO_PROJECT = "(No project)"
HEALTH_ORDER: dict[Health, int] = {"off_track": 0, "at_risk": 1, "on_track": 2, "completed": 3}


def _tasks(n: int) -> str:
    """'1 task is', '3 tasks are'."""
    return f"{count(n, 'task')} {'is' if n == 1 else 'are'}"


def project_health(
    tasks: list[dict[str, Any]], target: date | None, progress: float | None, today: date
) -> tuple[Health, str]:
    """Health from dates first, then blockers, then pace. Returns the health and why."""
    open_tasks = [t for t in tasks if t["status"] != TaskStatus.DONE]
    if not open_tasks:
        return "completed", "All tasks are done."
    late = [t for t in open_tasks if t["due"] is not None and t["due"] < today]
    if late:
        return "off_track", f"{_tasks(len(late))} overdue."
    if target is not None and target < today:
        return "off_track", "The target date is in the past and tasks are not done."
    blocked = sum(t["status"] == TaskStatus.BLOCKED for t in open_tasks)
    if blocked:
        return "at_risk", f"{_tasks(blocked)} blocked."
    if (
        target is not None
        and (target - today).days <= AT_RISK_DAYS
        and progress is not None
        and progress < AT_RISK_PROGRESS
    ):
        days = (target - today).days
        when = "today" if days == 0 else f"in {count(days, 'day')}"
        return "at_risk", f"The target date is {when} and the project is {progress}% complete."
    return "on_track", "No task is overdue or blocked."


def _projects(tasks: list[dict[str, Any]], today: date) -> list[ProjectRow]:
    by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in tasks:
        by_project[t["project"] or NO_PROJECT].append(t)
    rows = []
    for name, items in by_project.items():
        dues = [t["due"] for t in items if t["due"] is not None]
        target = max(dues) if dues else None
        percents = [t["percent"] for t in items if t["percent"] is not None]
        done = sum(t["status"] == TaskStatus.DONE for t in items)
        progress = (
            round(sum(percents) / len(percents), 1)
            if percents
            else round(100 * done / len(items), 1)  # no percent column: share of done tasks
        )
        owners = Counter(t["owner"] for t in items if t["owner"])
        lead = min(owners, key=lambda o: (-owners[o], o)) if owners else None
        health, reason = project_health(items, target, progress, today)
        ordered = sorted(items, key=lambda t: (t["due"] is None, t["due"] or today, t["row"]))
        rows.append(
            ProjectRow(
                name=name,
                health=health,
                reason=reason,
                lead=lead,
                target_date=target.isoformat() if target else None,
                progress=progress,
                done=done,
                total=len(items),
                tasks=[
                    ProjectTaskRow(
                        task=t["task"] or name,
                        owner=t["owner"],
                        status=t["status"].value,
                        percent=t["percent"],
                        due_date=t["due"].isoformat() if t["due"] else None,
                    )
                    for t in ordered
                ],
            )
        )
    # Soonest target first, like a roadmap; projects with no dates go last.
    rows.sort(key=lambda r: (r.target_date is None, r.target_date or "", r.name))
    return rows


def build_dashboard(
    session: Session,
    report_id: uuid.UUID,
    where: Sequence[ColumnElement[bool]] = (),
    around: Sequence[ColumnElement[bool]] = (),  # unused: no date range on projects
) -> Dashboard:
    P = ProjectTask
    mine = and_(P.report_id == report_id, *where)
    today = session.scalar(select(func.current_date()))
    assert today is not None
    open_task = P.status != TaskStatus.DONE
    overdue_filter = (P.due_date < today) & open_task

    counts = {
        TaskStatus(s): n
        for s, n in session.execute(select(P.status, func.count()).where(mine).group_by(P.status))
    }
    total = sum(counts.values())
    avg_percent, overdue = session.execute(
        select(
            func.avg(P.percent_complete),
            func.count().filter(overdue_filter),
        ).where(mine)
    ).one()
    completion = num(avg_percent, 1)
    blocked = counts.get(TaskStatus.BLOCKED, 0)
    done = counts.get(TaskStatus.DONE, 0)
    if completion is None and total:
        completion = round(100 * done / total, 1)  # same fallback as each project row

    project = func.coalesce(P.project, NO_PROJECT).label("project")
    progress = func.coalesce(
        func.avg(P.percent_complete),
        # No percent column: share of done tasks.
        100.0 * func.avg(case((P.status == TaskStatus.DONE, 1), else_=0)),
    )
    per_project = [
        {"project": name, "progress": num(avg, 1), "tasks": n, "overdue": od}
        for name, avg, n, od in session.execute(
            select(project, progress, func.count(), func.count().filter(overdue_filter))
            .where(mine)
            .group_by(project)
            .order_by(progress.desc(), project)
        )
    ]

    overdue_rows = [
        {
            "task": task or name or "—",
            "project": name or "—",
            "owner": owner or "—",
            "due_date": due.isoformat(),
            "days_overdue": (today - due).days,
        }
        for task, name, owner, due in session.execute(
            select(P.task, P.project, P.owner, P.due_date)
            .where(mine, overdue_filter)
            .order_by(P.due_date, P.row_number)
            .limit(OVERDUE_ROWS)
        )
        if due is not None  # always true here: the overdue filter needs a due date
    ]

    tasks: list[dict[str, Any]] = [
        {
            "project": name,
            "task": task,
            "owner": owner,
            "status": TaskStatus(status),
            "percent": num(pct, 1),
            "due": due,
            "row": row,
        }
        for name, task, owner, status, pct, due, row in session.execute(
            select(
                P.project, P.task, P.owner, P.status, P.percent_complete, P.due_date, P.row_number
            )
            .where(mine)
            .order_by(P.row_number)
        )
    ]
    projects = _projects(tasks, today)
    chart_note = "Average percent complete"
    if len(per_project) > CHART_PROJECTS:
        # Too many bars to read: keep those that need attention most (worst health, then least
        # complete), still drawn in the usual order.
        rank = {p.name: HEALTH_ORDER[p.health] for p in projects}
        keep = {
            d["project"]
            for d in sorted(per_project, key=lambda d: (rank.get(d["project"], 0), d["progress"]))[
                :CHART_PROJECTS
            ]
        }
        per_project = [d for d in per_project if d["project"] in keep]
        chart_note += (
            f". The {CHART_PROJECTS} of {len(projects):,} projects that need attention most:"
            " off track first, then the least complete."
        )

    # Needs attention: overdue open tasks, then open tasks due in the next 30 days by week.
    week_end = today + timedelta(days=6 - today.weekday())
    groups: dict[str, list[DeadlineItem]] = {
        "Overdue": [],
        "This week": [],
        "Next week": [],
        "Later": [],
    }
    for t in sorted(
        (t for t in tasks if t["status"] != TaskStatus.DONE and t["due"] is not None),
        key=lambda t: (t["due"], t["row"]),
    ):
        due = t["due"]
        if due > today + timedelta(days=DEADLINE_DAYS):
            break
        group = (
            "Overdue"
            if due < today
            else "This week"
            if due <= week_end
            else "Next week"
            if due <= week_end + timedelta(days=7)
            else "Later"
        )
        groups[group].append(
            DeadlineItem(
                task=t["task"] or t["project"] or "—",
                project=t["project"],
                owner=t["owner"],
                due_date=due.isoformat(),
                status=t["status"].value,
            )
        )

    return Dashboard(
        report_type=ReportType.PROJECT_STATUS,
        deadlines=Deadlines(
            title="Needs attention",
            subtitle=f"Tasks that are not done: overdue, or due in the next {DEADLINE_DAYS} days",
            groups=[
                DeadlineGroup(
                    label=k, items=v[:ATTENTION_ROWS], more=max(0, len(v) - ATTENTION_ROWS)
                )
                for k, v in groups.items()
                if v
            ],
            empty_text=f"No open task is overdue or due in the next {DEADLINE_DAYS} days.",
        ),
        projects=Projects(
            title="Projects",
            subtitle="Sorted by target date. The target date is the latest due date of its tasks.",
            rows=projects,
        ),
        as_of=today.isoformat(),
        kpis=[
            Kpi(
                key="completion",
                label="Overall completion",
                value=completion,
                format="percent",
                hint=(
                    "The average percent complete of the tasks that have a value. "
                    "If no task has a value: the share of tasks that are done."
                ),
            ),
            Kpi(
                key="done",
                label="Tasks done",
                value=done,
                format="number",
                # Tasks by status, in words: the full split sits under the figure.
                hint=f"Of {count(total, 'task')}: "
                + ", ".join(
                    f"{counts.get(s, 0)} {STATUS_LABELS[s].lower()}"
                    for s in (TaskStatus.IN_PROGRESS, TaskStatus.BLOCKED, TaskStatus.NOT_STARTED)
                )
                + ".",
            ),
            Kpi(
                key="overdue",
                label="Overdue tasks",
                value=overdue,
                format="number",
                hint="The due date is in the past and the task is not done.",
            ),
            Kpi(key="blocked", label="Blocked tasks", value=blocked, format="number"),
        ],
        main_chart=Chart(
            title="Progress per project",
            subtitle=chart_note,
            kind="bar_horizontal",
            x_key="project",
            x_label="Project",
            y_label="Percent complete",
            value_format="percent",
            series=[Series(key="progress", label="Complete", emphasis=True)],
            data=per_project,
        ),
        breakdown=Breakdown(
            title="Tasks by status",
            subtitle="Share of all tasks",
            value_format="number",
            items=breakdown_items(
                sorted(
                    ((STATUS_LABELS[s], counts.get(s, 0)) for s in TaskStatus),
                    key=lambda item: -item[1],
                )
            ),
        ),
        table=DashboardTable(
            title="Overdue tasks",
            subtitle=f"Sorted from the oldest due date, on {day(today)}",
            columns=[
                DashboardColumn(key="task", label="Task", format="text"),
                DashboardColumn(key="project", label="Project", format="text"),
                DashboardColumn(key="owner", label="Owner", format="text"),
                DashboardColumn(key="due_date", label="Due date", format="date"),
                DashboardColumn(key="days_overdue", label="Days overdue", format="number"),
            ],
            rows=overdue_rows,
            empty_text="No task is overdue.",
        ),
    )
