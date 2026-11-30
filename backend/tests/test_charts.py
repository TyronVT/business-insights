from datetime import date

from app.features.report_types.charts import (
    all_periods,
    breakdown_items,
    change,
    comparison,
    period_name,
)


def test_all_periods_fill_gaps():
    assert all_periods(date(2026, 1, 15), date(2026, 3, 2), "month") == [
        date(2026, 1, 1),
        date(2026, 2, 1),
        date(2026, 3, 1),
    ]
    weeks = all_periods(date(2026, 1, 7), date(2026, 1, 21), "week")  # Wed to Wed
    assert weeks == [date(2026, 1, 5), date(2026, 1, 12), date(2026, 1, 19)]
    assert len(all_periods(date(2026, 1, 30), date(2026, 2, 2), "day")) == 4


def test_change_tone_and_format():
    up = change(110, 100, "Feb vs Jan")
    assert up is not None and (up.value, up.format, up.tone) == (10.0, "percent", "positive")
    worse = change(110, 100, "Feb vs Jan", higher_is="negative")
    assert worse is not None and worse.tone == "negative"
    points = change(92.5, 95.0, "Feb vs Jan", as_points=True)
    assert points is not None and (points.value, points.format, points.tone) == (
        -2.5,
        "points",
        "negative",
    )
    assert change(5, 0, "x") is None  # no percent change from zero
    fewer = change(0, 1, "x", higher_is="negative", absolute=True)
    assert fewer is not None and (fewer.value, fewer.format, fewer.tone) == (
        -1,
        "number",
        "positive",
    )
    assert change(None, 1, "x") is None


def test_breakdown_drops_empty_rows():
    assert [i.label for i in breakdown_items([("A", 3), ("B", 0)])] == ["A"]


def test_breakdown_shares_and_other():
    items = breakdown_items([("A", 50), ("B", 30), ("C", 15), ("D", 5)], top=2)
    assert [(i.label, i.share) for i in items] == [("A", 50.0), ("B", 30.0), ("Other", 20.0)]


def test_period_names():
    assert period_name(date(2026, 3, 1), "month") == "Mar 2026"
    assert period_name(date(2026, 3, 2), "week") == "week of 2 Mar"


def test_comparison_skips_a_partial_last_period():
    months = all_periods(date(2026, 1, 5), date(2026, 4, 3), "month")  # Jan..Apr
    assert comparison(months, date(2026, 4, 3), "month") == (2, 1)  # Mar vs Feb
    assert comparison(months, date(2026, 4, 30), "month") == (3, 2)  # April is complete
    weeks = all_periods(date(2026, 1, 5), date(2026, 1, 21), "week")  # ends on a Wednesday
    assert comparison(weeks, date(2026, 1, 21), "week") == (1, 0)
    assert comparison(months[:2], date(2026, 2, 3), "month") is None  # one complete month only
    assert comparison(months, date(2026, 4, 30), "day") is None


def test_quarters_and_years():
    assert all_periods(date(2025, 11, 20), date(2026, 4, 2), "quarter") == [
        date(2025, 10, 1),
        date(2026, 1, 1),
        date(2026, 4, 1),
    ]
    assert all_periods(date(2025, 11, 20), date(2026, 4, 2), "year") == [
        date(2025, 1, 1),
        date(2026, 1, 1),
    ]
    assert period_name(date(2026, 4, 1), "quarter") == "Q2 2026"
    assert period_name(date(2026, 1, 1), "year") == "2026"
    # Data to 31 Mar completes Q1; data to 30 Mar does not.
    quarters = [date(2025, 10, 1), date(2026, 1, 1)]
    assert comparison(quarters, date(2026, 3, 31), "quarter") == (1, 0)
    assert comparison(quarters, date(2026, 3, 30), "quarter") is None
