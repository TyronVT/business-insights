import enum

from sqlalchemy import Enum, create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import DATABASE_URL


class Base(DeclarativeBase):
    pass


def pg_enum(e: type[enum.Enum], name: str) -> Enum:
    """Postgres enum stored by value ('financial'), not by member name ('FINANCIAL')."""
    return Enum(e, name=name, values_callable=lambda members: [m.value for m in members])


engine = create_engine(DATABASE_URL, pool_pre_ping=True)
SessionLocal = sessionmaker(bind=engine, expire_on_commit=False)
