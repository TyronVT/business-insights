import os

# Point the app at a dedicated test database before any app module creates an engine.
os.environ.setdefault("TEST_DATABASE_URL", "postgresql+psycopg://bi:bi@localhost:5432/bi_test")
os.environ["DATABASE_URL"] = os.environ["TEST_DATABASE_URL"]

from collections.abc import Iterator  # noqa: E402
from pathlib import Path  # noqa: E402

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import make_url  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

BACKEND = Path(__file__).resolve().parent


@pytest.fixture(scope="session")
def migrated_engine():  # type: ignore[no-untyped-def]
    url = make_url(os.environ["DATABASE_URL"])
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        exists = conn.execute(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": url.database}
        ).scalar()
        if not exists:
            conn.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()

    config = Config(str(BACKEND / "alembic.ini"))
    config.set_main_option("script_location", str(BACKEND / "alembic"))
    command.downgrade(config, "base")
    command.upgrade(config, "head")

    from app.core.db import engine

    yield engine


@pytest.fixture
def db(migrated_engine) -> Iterator[Session]:  # type: ignore[no-untyped-def]
    """Session inside an outer transaction that is rolled back after each test."""
    with migrated_engine.connect() as conn:
        trans = conn.begin()
        session = Session(bind=conn, join_transaction_mode="create_savepoint")
        yield session
        session.close()
        trans.rollback()


@pytest.fixture
def clean_db(migrated_engine):  # type: ignore[no-untyped-def]
    """For code that commits through its own sessions (pipeline, API)."""
    with migrated_engine.begin() as conn:
        conn.execute(text("TRUNCATE reports CASCADE"))
    yield migrated_engine


@pytest.fixture
def api(clean_db):  # type: ignore[no-untyped-def]
    """HTTP client against the real app and test database, with fake S3 and SQS."""
    from fastapi.testclient import TestClient

    from app.core.deps import get_queue, get_storage
    from app.main import app
    from tests.support import FakeQueue, FakeStorage

    storage, queue = FakeStorage(), FakeQueue()
    app.dependency_overrides[get_storage] = lambda: storage
    app.dependency_overrides[get_queue] = lambda: queue
    client = TestClient(app, raise_server_exceptions=False)
    client.storage, client.queue = storage, queue  # type: ignore[attr-defined]
    yield client
    app.dependency_overrides.clear()
