from collections.abc import Iterator
from functools import cache

from sqlalchemy.orm import Session

from app.core.aws import JobQueue, S3Storage, SqsQueue, Storage
from app.core.db import SessionLocal


def get_db() -> Iterator[Session]:
    with SessionLocal() as session:
        yield session


@cache
def get_storage() -> Storage:
    return S3Storage()


@cache
def get_queue() -> JobQueue:
    return SqsQueue()
