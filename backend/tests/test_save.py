"""Generic saving rules shared by every report type (per-type rules live with each type)."""

import pytest

from app.features.report_types.registry import PLUGINS
from app.features.reports.models import ReportType
from app.processing.errors import Rejected
from app.processing.save import build_records
from tests.support import table

FIN = ReportType.FINANCIAL


def test_every_type_has_a_complete_plugin():
    for report_type, plugin in PLUGINS.items():
        assert plugin.report_type == report_type
        field_names = {f.name for f in plugin.fields}
        required = {name for r in plugin.requirements for name in r.any_of}
        assert required <= field_names
        assert plugin.evidence.field in field_names
        assert {c.key for c in plugin.table.columns} <= set(plugin.model.__table__.columns.keys())


def test_all_rows_invalid_is_rejected():
    t = table(["Date", "Amount"], ["bad", "1"], ["2026-01-01", "bad"])
    with pytest.raises(Rejected, match="No data row has valid values"):
        build_records(FIN, t, {"date": "Date", "amount": "Amount"})


def test_unmapped_columns_go_to_extra_and_duplicates_are_ignored():
    t = table(["Date", "Amount", "Amount_2", "Ref"], ["2026-01-01", "1", "999", "R-1"])
    (record,) = build_records(FIN, t, {"date": "Date", "amount": "Amount"}).records
    assert record["extra"] == {"Ref": "R-1"}


def test_rejected_rows_keep_reason_and_raw_values():
    t = table(["Date", "Amount"], ["2026-01-01", "1"], ["2026-01-02", "n/a"])
    result = build_records(FIN, t, {"date": "Date", "amount": "Amount"})
    (rejected,) = result.rejected
    assert rejected.row_number == 3
    assert rejected.reason == "Column \"Amount\": 'n/a' is not a number."
    assert rejected.raw == {"Date": "2026-01-02", "Amount": "n/a"}
