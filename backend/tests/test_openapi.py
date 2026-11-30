def test_openapi_documents_routes_and_error_shape(api):
    spec = api.get("/openapi.json").json()
    responses = spec["paths"]["/api/reports"]["post"]["responses"]
    assert {"201", "413", "415", "422"} <= set(responses)
    assert "ErrorResponse" in spec["components"]["schemas"]
    assert set(spec["paths"]) >= {
        "/api/reports",
        "/api/reports/{report_id}",
        "/api/reports/{report_id}/dashboard",
        "/api/reports/{report_id}/records",
        "/api/reports/{report_id}/rejected-rows",
    }
