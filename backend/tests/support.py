"""Helpers shared by tests across slices."""

import uuid
from pathlib import Path
from typing import Any

from app.core.db import SessionLocal
from app.processing.extract import RawTable
from app.processing.pipeline import process_report

SAMPLES = Path(__file__).resolve().parents[2] / "samples"


class FakeStorage:
    def __init__(self) -> None:
        self.objects: dict[str, bytes] = {}

    def put(self, key: str, body, content_type: str) -> None:  # type: ignore[no-untyped-def]
        self.objects[key] = body.read()

    def get(self, key: str) -> bytes:
        return self.objects[key]


class FakeQueue:
    def __init__(self) -> None:
        self.sent: list[object] = []

    def send(self, report_id) -> None:  # type: ignore[no-untyped-def]
        self.sent.append(report_id)


def table(headers: list[str], *rows: list[Any]) -> RawTable:
    """A raw table as extraction would produce it; data rows start at row 2."""
    return RawTable(headers=headers, rows=[(i + 2, list(r)) for i, r in enumerate(rows)])


def upload(api: Any, name: str, data: bytes | None = None) -> dict[str, Any]:
    content = data if data is not None else (SAMPLES / name).read_bytes()
    res = api.post("/api/reports", files={"file": (name, content)})
    assert res.status_code == 201, res.text
    return res.json()  # type: ignore[no-any-return]


def processed(api: Any, name: str, data: bytes | None = None) -> dict[str, Any]:
    """Upload through the API, then run the background pipeline in-process."""
    report = upload(api, name, data)
    process_report(uuid.UUID(report["id"]), api.storage, session_factory=SessionLocal)
    return api.get(f"/api/reports/{report['id']}").json()  # type: ignore[no-any-return]


def assert_error(res: Any, status: int, code: str) -> dict[str, Any]:
    assert res.status_code == status, res.text
    body = res.json()
    assert set(body) == {"error"} and body["error"]["code"] == code and body["error"]["message"]
    return body["error"]  # type: ignore[no-any-return]
