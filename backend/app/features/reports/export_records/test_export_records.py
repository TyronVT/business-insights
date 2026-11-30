import csv
import io
import json

from app.features.reports.list_records.test_list_records import OWN_COLUMNS
from tests.support import processed


def test_export_is_the_filtered_records_as_csv(api):
    report = processed(api, "own_columns.csv", OWN_COLUMNS.encode())
    filters = json.dumps([{"field": "category", "op": "in", "value": ["Rent"]}])
    res = api.get(f"/api/reports/{report['id']}/records.csv", params={"filters": filters})
    assert res.status_code == 200 and res.headers["content-type"].startswith("text/csv")
    assert 'filename="own_columns-records.csv"' in res.headers["content-disposition"]
    rows = list(csv.reader(io.StringIO(res.text)))
    assert rows[0][:3] == ["Row", "Date", "Category"] and "Region" in rows[0]
    assert len(rows) == 3 and {r[2] for r in rows[1:]} == {"Rent"}
    # A cell that Excel would run as a formula is written as text.
    assert "'=SUM(A1)" in rows[1]
