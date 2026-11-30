"""The report status model. Every status change goes through `advance`."""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import func, update
from sqlalchemy.orm import Session

from app.core.exceptions import ApiError
from app.features.reports.models import Report, ReportStatus

S = ReportStatus
ALLOWED: dict[ReportStatus, frozenset[ReportStatus]] = {
    S.UPLOADED: frozenset({S.EXTRACTED, S.FAILED}),
    S.EXTRACTED: frozenset({S.CLASSIFIED, S.REJECTED, S.FAILED}),
    S.CLASSIFIED: frozenset({S.DONE, S.REJECTED, S.FAILED}),
    S.DONE: frozenset(),
    S.REJECTED: frozenset(),
    S.FAILED: frozenset(),
}
FINAL = frozenset({S.DONE, S.REJECTED, S.FAILED})
# Progress order of the happy path, used to resume a half-finished run.
STEP = {S.UPLOADED: 0, S.EXTRACTED: 1, S.CLASSIFIED: 2, S.DONE: 3}


class InvalidTransition(ApiError):
    def __init__(self, current: ReportStatus, target: ReportStatus):
        super().__init__(
            409,
            "invalid_transition",
            f"A report cannot change from {current.value} to {target.value}.",
            {"from": current.value, "to": target.value},
        )
        self.current, self.target = current, target


def check_transition(current: ReportStatus, target: ReportStatus) -> None:
    if target not in ALLOWED[current]:
        raise InvalidTransition(current, target)


def advance(session: Session, report: Report, target: ReportStatus, **values: Any) -> None:
    """Compare-and-set: the UPDATE only applies if nobody changed the status meanwhile.
    Does not commit; the caller decides the transaction boundary."""
    current = report.status
    check_transition(current, target)
    result = session.execute(
        update(Report)
        .where(Report.id == report.id, Report.status == current)
        .values(status=target, **values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:  # type: ignore[attr-defined]
        raise InvalidTransition(current, target)
    session.refresh(report)


# Longer than any SQS attempt can last: 3 receives x 130 s visibility timeout, plus margin.
STALE_AFTER = timedelta(minutes=10)


def fail_stale(session: Session) -> None:
    """Fail reports whose job is gone (a lost message, a LocalStack reset), so none stays
    non-final forever. The status condition makes it safe against a run finishing meanwhile."""
    session.execute(
        update(Report)
        .where(
            Report.status.not_in(FINAL),
            Report.updated_at < func.now() - STALE_AFTER,
        )
        .values(
            status=S.FAILED,
            reason="Processing stopped before it finished. Upload the file again.",
        )
        .execution_options(synchronize_session=False)
    )
    session.commit()


def report_lock_key(report_id: uuid.UUID) -> int:
    return report_id.int & 0x7FFF_FFFF_FFFF_FFFF  # fits a Postgres bigint
