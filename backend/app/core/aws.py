"""S3 and SQS access. Endpoint and credentials come from the standard AWS_* environment."""

import json
import uuid
from typing import BinaryIO, Protocol

import boto3

from app.core.config import S3_BUCKET, SQS_QUEUE_URL


class Storage(Protocol):
    def put(self, key: str, body: BinaryIO, content_type: str) -> None: ...
    def get(self, key: str) -> bytes: ...


class JobQueue(Protocol):
    def send(self, report_id: uuid.UUID) -> None: ...


class S3Storage:
    def __init__(self, bucket: str = S3_BUCKET):
        self.bucket = bucket
        self.client = boto3.client("s3")

    def put(self, key: str, body: BinaryIO, content_type: str) -> None:
        # Streams in parts; the file is never read into memory as a whole.
        self.client.upload_fileobj(body, self.bucket, key, ExtraArgs={"ContentType": content_type})

    def get(self, key: str) -> bytes:
        # shortcut: whole object in memory (uploads are capped at 10 MB); stream for bigger files.
        data: bytes = self.client.get_object(Bucket=self.bucket, Key=key)["Body"].read()
        return data


class SqsQueue:
    def __init__(self, queue_url: str = SQS_QUEUE_URL):
        self.queue_url = queue_url
        self.client = boto3.client("sqs")

    def send(self, report_id: uuid.UUID) -> None:
        self.client.send_message(
            QueueUrl=self.queue_url, MessageBody=json.dumps({"report_id": str(report_id)})
        )
