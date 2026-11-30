import uuid

from tests.support import assert_error, processed


def test_detail_includes_mapping_scores_and_counts(api):
    report = processed(api, "financial_messy.csv")
    assert report["status"] == "DONE"
    assert report["column_mapping"]["amount"] == "AMT ($)"
    assert (
        report["classification_scores"]["financial"] > report["classification_scores"]["attendance"]
    )
    assert (report["row_count"], report["record_count"], report["rejected_count"]) == (16, 12, 4)


def test_unknown_and_malformed_ids(api):
    assert_error(api.get(f"/api/reports/{uuid.uuid4()}"), 404, "not_found")
    assert_error(api.get("/api/reports/not-a-uuid"), 422, "validation_error")
