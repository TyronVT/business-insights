import os

# Defaults are dummy local values; real deployments override via environment.
DATABASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://bi:bi@localhost:5432/bi")
S3_BUCKET = os.environ.get("S3_BUCKET", "reports")
SQS_QUEUE_URL = os.environ.get("SQS_QUEUE_URL", "http://localhost:4566/000000000000/report-jobs")
MAX_UPLOAD_BYTES = int(os.environ.get("MAX_UPLOAD_BYTES", str(10 * 1024 * 1024)))
MAX_RECEIVE_COUNT = int(os.environ.get("MAX_RECEIVE_COUNT", "3"))
