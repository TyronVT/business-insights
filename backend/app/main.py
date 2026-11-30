from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from sqlalchemy import text

from app.core import errors
from app.core.config import MAX_UPLOAD_BYTES
from app.core.db import engine
from app.features.reports.router import router as reports_router

app = FastAPI(
    title="Business Insights API",
    version="1.0.0",
    description="Upload business report spreadsheets and read their dashboards. "
    'Errors always use the shape `{"error": {"code", "message", "details"}}`.',
)
errors.register(app)
app.include_router(reports_router, prefix="/api")

# Multipart overhead allowance on top of the file size limit.
_MAX_BODY = MAX_UPLOAD_BYTES + 64 * 1024


@app.middleware("http")
async def reject_oversized_uploads(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    # Refuse before the body is read when the declared size is already too big.
    length = request.headers.get("content-length")
    if request.method == "POST" and length and length.isdigit() and int(length) > _MAX_BODY:
        return errors.error_response(
            413,
            "file_too_large",
            f"The file is too large. The maximum size is {MAX_UPLOAD_BYTES // (1024 * 1024)} MB.",
        )
    return await call_next(request)


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    with engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}
