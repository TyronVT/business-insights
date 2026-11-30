from logging.config import fileConfig

from alembic import context
from sqlalchemy import create_engine

import app.features.report_types.registry  # noqa: F401  (imports every record model)
import app.features.reports.models  # noqa: F401
from app.core.config import DATABASE_URL
from app.core.db import Base

if context.config.config_file_name:
    fileConfig(context.config.config_file_name)

with create_engine(DATABASE_URL).connect() as connection:
    context.configure(connection=connection, target_metadata=Base.metadata)
    with context.begin_transaction():
        context.run_migrations()
