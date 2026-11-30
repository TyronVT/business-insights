import uuid

import pytest
from sqlalchemy import func, select, text
from sqlalchemy.exc import DBAPIError

from app import lambda_handler
from app.core.db import SessionLocal
from app.features.report_types.financial.model import FinancialRecord
from app.features.reports.models import RejectedRow, Report, ReportStatus, ReportType
from app.features.reports.status import InvalidTransition, check_transition, report_lock_key
from app.processing.pipeline import mark_failed, process_report
from tests.support import SAMPLES, FakeStorage

S = ReportStatus


def new_report(storage: FakeStorage, data: bytes, **values: object) -> uuid.UUID:
    report_id = uuid.uuid4()
    key = f"uploads/{report_id}"
    storage.objects[key] = data
    with SessionLocal() as s:
        s.add(Report(id=report_id, filename="f", s3_key=key, size_bytes=len(data), **values))
        s.commit()
    return report_id


def load(report_id: uuid.UUID) -> Report:
    with SessionLocal() as s:
        report = s.get(Report, report_id)
        assert report is not None
        return report


@pytest.mark.parametrize(
    ("name", "status"),
    [
        ("financial_messy.csv", S.DONE),
        ("attendance_messy.xlsx", S.DONE),
        ("project_messy.xlsx", S.DONE),
        ("empty.csv", S.REJECTED),
        ("header_only.csv", S.REJECTED),
        ("unknown_type.csv", S.REJECTED),
        ("ambiguous.csv", S.REJECTED),
        ("missing_required.csv", S.REJECTED),
        ("not_a_spreadsheet.png", S.FAILED),
        ("corrupt.xlsx", S.FAILED),
    ],
)
def test_samples_reach_a_final_status(clean_db, name, status):
    storage = FakeStorage()
    report_id = new_report(storage, (SAMPLES / name).read_bytes())
    process_report(report_id, storage)
    report = load(report_id)
    assert report.status == status
    if status != S.DONE:
        assert report.reason


def test_done_report_has_type_mapping_and_counts(clean_db):
    storage = FakeStorage()
    report_id = new_report(storage, (SAMPLES / "financial_messy.csv").read_bytes())
    process_report(report_id, storage)
    report = load(report_id)
    assert report.report_type == ReportType.FINANCIAL
    assert report.column_mapping is not None and report.column_mapping["amount"] == "AMT ($)"
    assert (report.row_count, report.record_count, report.rejected_count) == (16, 12, 4)
    assert report.reason is None


def test_running_twice_does_not_duplicate(clean_db):
    storage = FakeStorage()
    report_id = new_report(storage, (SAMPLES / "financial_messy.csv").read_bytes())
    process_report(report_id, storage)
    process_report(report_id, storage)
    with SessionLocal() as s:
        count = func.count()
        assert s.scalar(select(count).where(FinancialRecord.report_id == report_id)) == 12
        assert s.scalar(select(count).where(RejectedRow.report_id == report_id)) == 4


def test_resumes_a_half_finished_run(clean_db):
    storage = FakeStorage()
    report_id = new_report(
        storage,
        (SAMPLES / "financial_clean.csv").read_bytes(),
        status=S.CLASSIFIED,
        report_type=ReportType.FINANCIAL,
        column_mapping={"date": "Date", "amount": "Amount", "kind": "Type"},
    )
    process_report(report_id, storage)
    report = load(report_id)
    assert (report.status, report.record_count) == (S.DONE, 24)


def test_storage_error_ends_failed(clean_db):
    storage = FakeStorage()
    report_id = new_report(storage, b"")
    storage.objects.clear()  # object missing -> KeyError, like a lost S3 object
    process_report(report_id, storage)
    report = load(report_id)
    assert report.status == S.FAILED
    assert report.reason is not None and report.reason.startswith(
        "The system stopped because of an unexpected error"
    )


def test_concurrent_run_is_skipped(clean_db):
    storage = FakeStorage()
    report_id = new_report(storage, (SAMPLES / "financial_clean.csv").read_bytes())
    with clean_db.connect() as other:
        other.execute(select(func.pg_advisory_lock(report_lock_key(report_id))))
        process_report(report_id, storage)
        assert load(report_id).status == S.UPLOADED
        other.execute(select(func.pg_advisory_unlock(report_lock_key(report_id))))
    process_report(report_id, storage)
    assert load(report_id).status == S.DONE


def test_mark_failed_only_touches_non_final(clean_db):
    storage = FakeStorage()
    stuck = new_report(storage, b"x")
    done = new_report(storage, (SAMPLES / "financial_clean.csv").read_bytes())
    process_report(done, storage)
    mark_failed(stuck, "gave up")
    mark_failed(done, "gave up")
    assert (load(stuck).status, load(stuck).reason) == (S.FAILED, "gave up")
    assert load(done).status == S.DONE


def test_status_guard():
    check_transition(S.UPLOADED, S.EXTRACTED)
    check_transition(S.CLASSIFIED, S.REJECTED)
    for current, target in [(S.UPLOADED, S.DONE), (S.DONE, S.FAILED), (S.FAILED, S.UPLOADED)]:
        with pytest.raises(InvalidTransition):
            check_transition(current, target)


def test_database_trigger_rejects_invalid_transition(clean_db):
    storage = FakeStorage()
    report_id = new_report(storage, b"x")
    with clean_db.begin() as conn:
        conn.execute(
            text("UPDATE reports SET status = 'EXTRACTED' WHERE id = :id"), {"id": report_id}
        )
    with (
        pytest.raises(DBAPIError, match="invalid report status transition"),
        clean_db.begin() as conn,
    ):
        conn.execute(text("UPDATE reports SET status = 'DONE' WHERE id = :id"), {"id": report_id})


def _event(*bodies: str, attempt: int = 1) -> dict:
    return {
        "Records": [
            {
                "messageId": f"m{i}",
                "body": b,
                "attributes": {"ApproximateReceiveCount": str(attempt)},
            }
            for i, b in enumerate(bodies)
        ]
    }


def test_handler_drops_malformed_messages(monkeypatch):
    calls = []
    monkeypatch.setattr(lambda_handler, "S3Storage", lambda: None)
    monkeypatch.setattr(lambda_handler, "process_report", lambda rid, st: calls.append(rid))
    rid = uuid.uuid4()
    result = lambda_handler.handler(
        _event("not json", '{"x": 1}', f'{{"report_id": "{rid}"}}'), None
    )
    assert result == {"batchItemFailures": []}
    assert calls == [rid]


def test_handler_retries_then_marks_failed(monkeypatch):
    failed = []

    def boom(rid, st):
        raise RuntimeError("db down")

    monkeypatch.setattr(lambda_handler, "S3Storage", lambda: None)
    monkeypatch.setattr(lambda_handler, "process_report", boom)
    monkeypatch.setattr(lambda_handler, "mark_failed", lambda rid, reason: failed.append(reason))
    body = f'{{"report_id": "{uuid.uuid4()}"}}'

    assert lambda_handler.handler(_event(body, attempt=1), None) == {
        "batchItemFailures": [{"itemIdentifier": "m0"}]
    }
    assert lambda_handler.handler(_event(body, attempt=3), None) == {"batchItemFailures": []}
    assert failed == ["The system could not process the file after 3 attempts: db down"]
