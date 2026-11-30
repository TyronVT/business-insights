import uuid
from pathlib import PurePath
from typing import Annotated

from fastapi import APIRouter, Depends, File, UploadFile

from app.core.aws import JobQueue, Storage
from app.core.config import MAX_UPLOAD_BYTES
from app.core.deps import get_queue, get_storage
from app.core.exceptions import ApiError
from app.features.reports.models import Report, ReportStatus
from app.features.reports.schemas import ReportDetail
from app.features.reports.shared import Db
from app.features.reports.status import advance

router = APIRouter()

ALLOWED_EXTENSIONS = {
    ".csv": "text/csv",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
}


@router.post(
    "", status_code=201, response_model=ReportDetail, summary="Upload a CSV or XLSX report"
)
def upload_report(
    db: Db,
    file: Annotated[UploadFile, File(description="CSV or XLSX, up to 10 MB")],
    storage: Annotated[Storage, Depends(get_storage)],
    queue: Annotated[JobQueue, Depends(get_queue)],
) -> Report:
    filename = PurePath(file.filename or "").name[:255]
    extension = PurePath(filename).suffix.lower()
    if extension not in ALLOWED_EXTENSIONS:
        raise ApiError(415, "unsupported_file_type", "Use a .csv or .xlsx file.")
    # The multipart body is spooled to a temp file on disk, not held in memory.
    size = file.size if file.size is not None else file.file.seek(0, 2)
    file.file.seek(0)
    if size > MAX_UPLOAD_BYTES:
        raise ApiError(
            413,
            "file_too_large",
            f"The file is too large. The maximum size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )

    report_id = uuid.uuid4()
    key = f"uploads/{report_id}{extension}"
    try:
        storage.put(key, file.file, ALLOWED_EXTENSIONS[extension])
    except Exception as exc:
        raise ApiError(
            503, "storage_unavailable", "The system cannot save the file. Upload the file again."
        ) from exc

    report = Report(
        id=report_id, filename=filename, s3_key=key, size_bytes=size, status=ReportStatus.UPLOADED
    )
    db.add(report)
    db.commit()
    try:
        queue.send(report_id)
    except Exception as exc:
        advance(
            db,
            report,
            ReportStatus.FAILED,
            reason="The system saved the file but could not start the processing.",
        )
        db.commit()
        raise ApiError(
            503,
            "queue_unavailable",
            "The system saved the file but could not start the processing. Upload the file again.",
        ) from exc
    db.refresh(report)
    return report
