import json

import pytest

from tests.support import assert_error, processed, upload

# A financial file with three columns no report type knows: a number with thousands
# separators, a date and a short text list. They must become typed, filterable columns.
OWN_COLUMNS = (
    "Date,Category,Type,Amount,Units,Booked,Region,Ref code\n"
    '2026-01-05,Rent,Expense,1000,"1,200",05/01/2026,EMEA,=SUM(A1)\n'
    "2026-01-06,Sales,Revenue,5000,300,06/01/2026,APAC,ok\n"
    "2026-01-20,Rent,Expense,1000,50,20/01/2026,EMEA,\n"
    "2026-02-03,Travel,Expense,250,10,03/02/2026,AMER,late\n"
)


def f(*filters: dict) -> dict:
    return {"filters": json.dumps(list(filters))}


def test_sort_filter_search_paginate(api):
    report = processed(api, "financial_clean.csv")
    url = f"/api/reports/{report['id']}/records"

    body = api.get(url, params={"sort": "amount", "order": "desc", "page_size": 5}).json()
    amounts = [r["amount"] for r in body["items"]]
    assert amounts == sorted(amounts, reverse=True) and body["total"] == 24
    assert [c["key"] for c in body["columns"]] == [
        "date",
        "category",
        "description",
        "kind",
        "amount",
    ]
    kind = next(c for c in body["columns"] if c["key"] == "kind")
    assert kind["options"] == ["revenue", "expense"] and "in" in kind["operators"]

    expenses = api.get(
        url, params=f({"field": "kind", "op": "in", "value": ["expense"]}) | {"page_size": 100}
    ).json()
    assert expenses["total"] == 18 and {r["kind"] for r in expenses["items"]} == {"expense"}
    # Totals cover every matching record, not only the page.
    assert expenses["totals"]["count"] == 18
    assert expenses["totals"]["fields"]["amount"]["sum"] == pytest.approx(
        sum(r["amount"] for r in expenses["items"])
    )

    assert api.get(url, params={"q": "rent"}).json()["total"] == 3
    january = f({"field": "date", "op": "between", "value": ["2026-01-01", "2026-01-31"]})
    assert api.get(url, params=january).json()["total"] == 8
    # Values are read like the file's own: "1,000" is a thousand.
    big = api.get(url, params=f({"field": "amount", "op": "gte", "value": "1,000"})).json()
    assert big["items"] and all(r["amount"] >= 1000 for r in big["items"])


def test_columns_follow_the_report_type(api):
    report = processed(api, "project_status.csv")
    body = api.get(
        f"/api/reports/{report['id']}/records",
        params=f({"field": "status", "op": "in", "value": ["done"]}),
    ).json()
    assert body["sort"] == "due_date"
    assert {r["status"] for r in body["items"]} == {"done"}


def test_file_columns_are_typed_filterable_and_totalled(api):
    report = processed(api, "own_columns.csv", OWN_COLUMNS.encode())
    url = f"/api/reports/{report['id']}/records"
    columns = {c["key"]: c for c in api.get(url).json()["columns"]}
    assert columns["extra:Units"]["type"] == "number"
    assert columns["extra:Booked"]["type"] == "date"
    assert columns["extra:Region"]["type"] == "text"
    assert columns["extra:Region"]["options"] == ["AMER", "APAC", "EMEA"]
    assert columns["extra:Region"]["source"] == "file"

    emea = api.get(url, params=f({"field": "extra:Region", "op": "in", "value": ["EMEA"]}))
    body = emea.json()
    assert body["total"] == 2
    assert body["totals"]["fields"]["extra:Units"]["sum"] == 1250  # "1,200" + 50
    # Day-first dates in the file: 20/01/2026 is 20 Jan.
    late_jan = f({"field": "extra:Booked", "op": "after", "value": "2026-01-10"})
    assert [r["extra:Booked"] for r in api.get(url, params=late_jan).json()["items"]] == [
        "2026-01-20",
        "2026-02-03",
    ]
    by_units = api.get(url, params={"sort": "extra:Units", "order": "desc"}).json()
    assert [r["extra:Units"] for r in by_units["items"]] == [1200, 300, 50, 10]
    # Blank cells stay in "is not" results.
    not_ok = f({"field": "extra:Ref code", "op": "ne", "value": "ok"})
    assert api.get(url, params=not_ok).json()["total"] == 3


@pytest.mark.parametrize(
    ("filters", "message"),
    [
        ("not json", "JSON list"),
        ('[{"field": "nope", "op": "eq", "value": 1}]', "cannot filter by"),
        ('[{"field": "amount", "op": "contains", "value": "1"}]', "does not apply"),
        ('[{"field": "amount", "op": "gt", "value": "lots"}]', "is not a number"),
        ('[{"field": "kind", "op": "in", "value": ["gift"]}]', "is not a valid"),
        ('[{"field": "amount", "op": "between", "value": [1]}]', "exactly 2 values"),
    ],
)
def test_invalid_filters_are_explained(api, filters, message):
    report = processed(api, "financial_clean.csv")
    res = api.get(f"/api/reports/{report['id']}/records", params={"filters": filters})
    assert message in assert_error(res, 422, "invalid_filter")["message"]


def test_invalid_sort(api):
    report = processed(api, "financial_clean.csv")
    url = f"/api/reports/{report['id']}/records"
    assert_error(api.get(url, params={"sort": "id; drop"}), 422, "invalid_sort")


def test_requires_done(api):
    report = upload(api, "financial_clean.csv")
    assert_error(api.get(f"/api/reports/{report['id']}/records"), 409, "report_not_ready")
