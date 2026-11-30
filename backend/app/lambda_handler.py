"""SQS-triggered Lambda entry point. Thin: parsing, retry policy, and delegation."""

import json
import logging
import uuid
from typing import Any

from app.core.aws import S3Storage
from app.core.config import MAX_RECEIVE_COUNT
from app.processing.pipeline import mark_failed, process_report

logger = logging.getLogger()
logger.setLevel(logging.INFO)


def handler(event: dict[str, Any], context: Any) -> dict[str, Any]:
    storage = S3Storage()
    failures: list[dict[str, str]] = []
    for record in event.get("Records", []):
        try:
            report_id = uuid.UUID(json.loads(record["body"])["report_id"])
        except (ValueError, KeyError, TypeError):
            logger.error("dropping malformed message %s: %r", record.get("messageId"), record)
            continue  # retrying cannot fix a malformed message
        attempt = int(record.get("attributes", {}).get("ApproximateReceiveCount", "1"))
        try:
            process_report(report_id, storage)
        except Exception as exc:
            logger.exception("report %s attempt %s failed", report_id, attempt)
            if attempt < MAX_RECEIVE_COUNT:
                failures.append({"itemIdentifier": record["messageId"]})
                continue
            try:
                mark_failed(
                    report_id,
                    f"The system could not process the file after {attempt} attempts: {exc}",
                )
            except Exception:
                logger.exception("could not mark report %s failed; message goes to DLQ", report_id)
                failures.append({"itemIdentifier": record["messageId"]})
    # Partial batch response: only failed messages return to the queue.
    return {"batchItemFailures": failures}
