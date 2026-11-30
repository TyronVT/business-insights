"""Run one report through extract -> classify -> save, recording each finished step.

Safe to run more than once for the same report: a Postgres advisory lock lets only one run
work on a report at a time, final reports are skipped, and a run that died half-way resumes
from the stored status (the pure steps are re-run from the S3 file; finished transitions are
not repeated). Records are replaced, never appended.
"""

import logging
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, sessionmaker

from app.core.aws import Storage
from app.core.db import SessionLocal
from app.features.reports.models import Report, ReportStatus, ReportType
from app.features.reports.status import FINAL, STEP, advance, report_lock_key
from app.processing.classify import classify, map_columns
from app.processing.errors import ExtractionFailed, Rejected
from app.processing.extract import extract
from app.processing.save import build_records, persist

logger = logging.getLogger(__name__)
S = ReportStatus


def process_report(
    report_id: uuid.UUID,
    storage: Storage,
    session_factory: sessionmaker[Session] = SessionLocal,
) -> None:
    """Raises only when the database itself is unusable, so the message can be retried."""
    with session_factory() as session:
        lock_key = report_lock_key(report_id)
        if not session.execute(select(func.pg_try_advisory_lock(lock_key))).scalar():
            logger.info("report %s is being processed by another run; skipping", report_id)
            return
        try:
            _process_locked(session, report_id, storage)
        finally:
            session.rollback()
            session.execute(select(func.pg_advisory_unlock(lock_key)))
            session.commit()


def _process_locked(session: Session, report_id: uuid.UUID, storage: Storage) -> None:
    report = session.get(Report, report_id)
    if report is None:
        logger.warning("report %s does not exist; dropping message", report_id)
        return
    if report.status in FINAL:
        logger.info("report %s already %s; nothing to do", report_id, report.status)
        return
    try:
        _run_steps(session, report, storage)
    except Exception as exc:
        # Anything unexpected ends in FAILED. If even this write fails (database down), the
        # error propagates so the message is retried and, after max attempts, dead-lettered.
        logger.exception("report %s failed", report_id)
        session.rollback()
        session.refresh(report)
        if report.status not in FINAL:
            advance(
                session,
                report,
                S.FAILED,
                reason=f"The system stopped because of an unexpected error: {exc}",
            )
            session.commit()


def _step(session: Session, report: Report, target: ReportStatus, **values: object) -> None:
    """Record a finished step, unless a previous run already recorded it."""
    if STEP[report.status] >= STEP[target]:
        return
    advance(session, report, target, **values)
    session.commit()


def _finish(session: Session, report: Report, target: ReportStatus, reason: str) -> None:
    advance(session, report, target, reason=reason)
    session.commit()


def _run_steps(session: Session, report: Report, storage: Storage) -> None:
    try:
        table = extract(storage.get(report.s3_key))
    except ExtractionFailed as exc:
        _finish(session, report, S.FAILED, str(exc))
        return
    except Rejected as exc:
        # Readable but empty: the read finished, so EXTRACTED is recorded before REJECTED.
        _step(session, report, S.EXTRACTED, headers=[], row_count=0)
        _finish(session, report, S.REJECTED, str(exc))
        return
    _step(session, report, S.EXTRACTED, headers=table.headers, row_count=len(table.rows))

    if report.status == S.CLASSIFIED and report.report_type is not None:
        report_type = ReportType(report.report_type)
        mapping = report.column_mapping or map_columns(report_type, table)
    else:
        try:
            result = classify(table)
        except Rejected as exc:
            _finish(session, report, S.REJECTED, str(exc))
            return
        report_type, mapping = result.report_type, result.mapping
        _step(
            session,
            report,
            S.CLASSIFIED,
            report_type=report_type,
            column_mapping=mapping,
            classification_scores=result.scores,
        )

    try:
        built = build_records(report_type, table, mapping)
    except Rejected as exc:
        _finish(session, report, S.REJECTED, str(exc))
        return
    # Records and DONE commit together: a crash leaves either both or neither.
    persist(session, report.id, report_type, built)
    advance(
        session,
        report,
        S.DONE,
        record_count=len(built.records),
        rejected_count=len(built.rejected),
        extra_fields=built.extra_fields,
        reason=None,
    )
    session.commit()


def mark_failed(
    report_id: uuid.UUID, reason: str, session_factory: sessionmaker[Session] = SessionLocal
) -> None:
    """Used when retries are exhausted, so a report never stays in a non-final status."""
    with session_factory() as session:
        report = session.get(Report, report_id)
        if report is not None and report.status not in FINAL:
            advance(session, report, S.FAILED, reason=reason)
            session.commit()
