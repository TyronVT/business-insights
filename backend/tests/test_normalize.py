from datetime import date, datetime
from decimal import Decimal

import pytest

from app.processing.normalize import (
    detect_dayfirst,
    detect_fraction,
    parse_date,
    parse_label,
    parse_number,
    parse_percent,
    text,
)


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1234.56", "1234.56"),
        ("1,234.56", "1234.56"),
        ("1.234,56", "1234.56"),
        ("1 234.50", "1234.50"),
        ("1'234.50", "1234.50"),
        ("$1,234", "1234"),
        ("€1.000.000", "1000000"),
        ("USD 300", "300"),
        ("12,5", "12.5"),
        ("(200.00)", "-200.00"),
        ("50-", "-50"),
        ("-$50", "-50"),
        ("+7", "7"),
        (".5", ".5"),
        (12, "12"),
        (12.5, "12.5"),
        (None, None),
    ],
)
def test_parse_number(raw, expected):
    assert parse_number(raw) == (Decimal(expected) if expected else None)


@pytest.mark.parametrize("raw", ["n/a", "12abc", "1e3", "1.2.3", "--5", "$", "1,2,3.4.5"])
def test_parse_number_rejects_garbage(raw):
    with pytest.raises(ValueError, match="not a number"):
        parse_number(raw)


@pytest.mark.parametrize(
    ("raw", "dayfirst", "expected"),
    [
        ("2026-01-05", False, date(2026, 1, 5)),
        ("2026-01-05T10:30:00", False, date(2026, 1, 5)),
        ("01/05/2026", False, date(2026, 1, 5)),
        ("05/01/2026", True, date(2026, 1, 5)),
        ("05.01.2026", True, date(2026, 1, 5)),
        ("Jan 7, 2026", False, date(2026, 1, 7)),
        ("07-Jan-2026", False, date(2026, 1, 7)),
        ("March 2026", False, date(2026, 3, 1)),
        ("20260108", False, date(2026, 1, 8)),
        ("46027", False, date(2026, 1, 5)),
        (46027, False, date(2026, 1, 5)),
        (datetime(2026, 1, 5, 9, 0), False, date(2026, 1, 5)),
        (date(2026, 1, 5), False, date(2026, 1, 5)),
        (None, False, None),
    ],
)
def test_parse_date(raw, dayfirst, expected):
    assert parse_date(raw, dayfirst) == expected


@pytest.mark.parametrize("raw", ["not a date", "05/01", "31/02/2026", "1850-01-01", 12, "March 3"])
def test_parse_date_rejects(raw):
    with pytest.raises(ValueError):
        parse_date(raw, dayfirst=True)


def test_detect_dayfirst():
    assert detect_dayfirst(["01/02/2026", "25/02/2026"]) is True
    assert detect_dayfirst(["02/25/2026"]) is False
    assert detect_dayfirst(["01/02/2026"]) is False  # undecidable: month-first default


def test_percent_and_fraction():
    assert detect_fraction([0.25, 0.5, 1, 0]) is True
    assert detect_fraction([25, 50, 100]) is False
    assert detect_fraction([0, 1]) is False  # no strict fraction: treat as 0-100
    assert parse_percent("45%") == Decimal(45)
    assert parse_percent(0.45, fraction=True) == Decimal("45.00")
    assert parse_percent("45%", fraction=True) == Decimal(45)
    with pytest.raises(ValueError, match="between 0 and 100"):
        parse_percent("150%")


def test_labels():
    vocabulary = {"done": ("done", "complete"), "in_progress": ("in progress", "wip")}
    assert parse_label("In-Progress", vocabulary, "status") == "in_progress"
    assert parse_label(" Complete ", vocabulary, "status") == "done"
    assert parse_label(None, vocabulary, "status") is None
    with pytest.raises(ValueError, match="not a known status"):
        parse_label("maybe", vocabulary, "status")


def test_text():
    assert text(1001.0) == "1001"
    assert text("  x ") == "x"
    assert text("") is None
