from datetime import timedelta

from sqlalchemy import func, update

from app.core.db import SessionLocal
from app.features.reports.models import Report
from tests.support import assert_error, processed, upload


def test_pagination_and_filters(api):
    processed(api, "financial_clean.csv")
    processed(api, "attendance_clean.csv")
    processed(api, "empty.csv")
    upload(api, "project_status.csv")

    body = api.get("/api/reports", params={"page_size": 2}).json()
    assert (body["total"], len(body["items"]), body["page"]) == (4, 2, 1)
    assert body["items"][0]["filename"] == "project_status.csv"  # newest first

    page2 = api.get("/api/reports", params={"page_size": 2, "page": 2}).json()
    assert len(page2["items"]) == 2

    financial = api.get("/api/reports", params={"type": "financial"}).json()
    assert [r["filename"] for r in financial["items"]] == ["financial_clean.csv"]

    rejected = api.get("/api/reports", params={"status": "REJECTED"}).json()
    assert rejected["items"][0]["reason"] == "The file is empty."


def test_invalid_query_parameters(api):
    assert_error(api.get("/api/reports", params={"status": "NOPE"}), 422, "validation_error")
    assert_error(api.get("/api/reports", params={"type": "inventory"}), 422, "validation_error")
    assert_error(api.get("/api/reports", params={"page_size": 500}), 422, "validation_error")


def test_report_whose_job_was_lost_ends_failed(api):
    lost = upload(api, "financial_clean.csv")
    fresh = upload(api, "attendance_clean.csv")
    with SessionLocal() as session:
        session.execute(
            update(Report)
            .where(Report.id == lost["id"])
            .values(updated_at=func.now() - timedelta(minutes=11))
        )
        session.commit()

    items = {r["id"]: r for r in api.get("/api/reports").json()["items"]}
    assert items[lost["id"]]["status"] == "FAILED"
    assert "Upload the file again" in items[lost["id"]]["reason"]
    assert items[fresh["id"]]["status"] == "UPLOADED"
