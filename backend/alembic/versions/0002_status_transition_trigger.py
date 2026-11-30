"""enforce report status transitions in the database

Revision ID: 0002
Revises: 0001
"""

from collections.abc import Sequence

from alembic import op

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Mirrors ALLOWED in app/features/reports/status.py: a second line of defence
# against direct SQL updates.
TRANSITIONS = [
    ("UPLOADED", "EXTRACTED"),
    ("UPLOADED", "FAILED"),
    ("EXTRACTED", "CLASSIFIED"),
    ("EXTRACTED", "REJECTED"),
    ("EXTRACTED", "FAILED"),
    ("CLASSIFIED", "DONE"),
    ("CLASSIFIED", "REJECTED"),
    ("CLASSIFIED", "FAILED"),
]


def upgrade() -> None:
    pairs = ", ".join(f"('{a}', '{b}')" for a, b in TRANSITIONS)
    op.execute(f"""
        CREATE FUNCTION enforce_report_status_transition() RETURNS trigger AS $$
        BEGIN
          IF NEW.status = OLD.status THEN
            RETURN NEW;
          END IF;
          IF (OLD.status::text, NEW.status::text) IN ({pairs}) THEN
            RETURN NEW;
          END IF;
          RAISE EXCEPTION 'invalid report status transition % -> %', OLD.status, NEW.status
            USING ERRCODE = 'check_violation';
        END
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER reports_status_transition
        BEFORE UPDATE OF status ON reports
        FOR EACH ROW EXECUTE FUNCTION enforce_report_status_transition();
    """)


def downgrade() -> None:
    op.execute("DROP TRIGGER reports_status_transition ON reports")
    op.execute("DROP FUNCTION enforce_report_status_transition()")
