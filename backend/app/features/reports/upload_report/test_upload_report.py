import uuid

from app import main
from app.features.reports.upload_report import route
from tests.support import SAMPLES, assert_error, upload


def test_upload_stores_file_and_queues_job(api):
    report = upload(api, "financial_clean.csv")
    assert report["status"] == "UPLOADED"
    assert report["filename"] == "financial_clean.csv"
    assert api.queue.sent == [uuid.UUID(report["id"])]
    stored = api.storage.objects[f"uploads/{report['id']}.csv"]
    assert stored == (SAMPLES / "financial_clean.csv").read_bytes()


def test_rejects_wrong_extension(api):
    res = api.post("/api/reports", files={"file": ("photo.png", b"\x89PNG")})
    assert_error(res, 415, "unsupported_file_type")


def test_missing_file_is_a_validation_error(api):
    error = assert_error(api.post("/api/reports"), 422, "validation_error")
    assert error["details"][0]["field"] == "file"


def test_too_large(api, monkeypatch):
    monkeypatch.setattr(route, "MAX_UPLOAD_BYTES", 10)
    res = api.post("/api/reports", files={"file": ("a.csv", b"x" * 100)})
    assert_error(res, 413, "file_too_large")


def test_rejected_by_declared_length_before_reading(api, monkeypatch):
    monkeypatch.setattr(main, "_MAX_BODY", 10)
    res = api.post("/api/reports", files={"file": ("a.csv", b"x" * 100)})
    assert_error(res, 413, "file_too_large")


def test_queue_failure_marks_report_failed(api):
    def broken(_):
        raise RuntimeError("sqs down")

    api.queue.send = broken
    res = api.post("/api/reports", files={"file": ("a.csv", b"a,b\n1,2\n")})
    assert_error(res, 503, "queue_unavailable")
    (item,) = api.get("/api/reports").json()["items"]
    assert item["status"] == "FAILED"
