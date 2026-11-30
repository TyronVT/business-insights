from tests.support import processed


def test_lists_rejected_rows_with_reason_and_raw_values(api):
    report = processed(api, "financial_messy.csv")
    body = api.get(f"/api/reports/{report['id']}/rejected-rows").json()
    assert body["total"] == 4
    assert body["items"][0] == {
        "row_number": 17,
        "reason": "Column \"AMT ($)\": 'n/a' is not a number.",
        "raw": {
            "AMT ($)": "n/a",
            "Txn Date": "20/03/2026",
            "Memo": "Unknown charge",
            "Ref No": "R-900",
            "category": "Misc",
            "Type": "Cost",
        },
    }
