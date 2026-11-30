import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Date, Numeric, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.core.db import Base, pg_enum
from app.features.report_types.base import RecordMixin


class TaskStatus(enum.StrEnum):
    NOT_STARTED = "not_started"
    IN_PROGRESS = "in_progress"
    BLOCKED = "blocked"
    DONE = "done"


class ProjectTask(RecordMixin, Base):
    __tablename__ = "project_tasks"
    __table_args__ = (UniqueConstraint("report_id", "row_number"),)

    project: Mapped[str | None] = mapped_column(Text)
    task: Mapped[str | None] = mapped_column(Text)
    owner: Mapped[str | None] = mapped_column(Text)
    status: Mapped[TaskStatus] = mapped_column(pg_enum(TaskStatus, "task_status"))
    percent_complete: Mapped[Decimal | None] = mapped_column(Numeric(5, 2))
    due_date: Mapped[date | None] = mapped_column(Date)
