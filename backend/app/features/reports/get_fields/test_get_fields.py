from app.features.reports.list_records.test_list_records import OWN_COLUMNS
from tests.support import processed


def test_fields_list_report_fields_then_the_files_own(api):
    report = processed(api, "own_columns.csv", OWN_COLUMNS.encode())
    body = api.get(f"/api/reports/{report['id']}/fields").json()
    assert body["total"] == 4
    keys = [f["key"] for f in body["fields"]]
    assert keys[:5] == ["date", "category", "description", "kind", "amount"]
    assert keys[5:] == ["extra:Units", "extra:Booked", "extra:Region", "extra:Ref code"]
    units = body["fields"][5]
    assert units["type"] == "number" and "between" in units["operators"]
