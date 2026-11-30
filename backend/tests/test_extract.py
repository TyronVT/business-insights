import io

import openpyxl
import pytest

from app.processing.errors import ExtractionFailed, Rejected
from app.processing.extract import extract


def xlsx_bytes(*sheets: list[list[object]]) -> bytes:
    wb = openpyxl.Workbook()
    wb.remove(wb.active)
    for i, rows in enumerate(sheets):
        ws = wb.create_sheet(f"S{i}")
        for row in rows:
            ws.append(row)
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()


def test_csv_basic_with_blank_rows_and_row_numbers():
    table = extract(b"a,b\n1,2\n\n,\n3,4\n")
    assert table.headers == ["a", "b"]
    assert table.rows == [(2, ["1", "2"]), (5, ["3", "4"])]


def test_skips_title_rows_above_header():
    table = extract(b"Quarterly report,,\n,,\nDate,Amount,Category\n2026-01-01,5,x\n")
    assert table.headers == ["Date", "Amount", "Category"]
    assert table.rows[0][0] == 4


def test_duplicate_and_blank_headers_are_made_unique():
    table = extract(b"Amount,amount,,Amount\n1,2,3,4\n")
    assert table.headers == ["Amount", "amount_2", "column_3", "Amount_3"]


def test_ragged_rows_are_padded_and_extended():
    table = extract(b"a,b,c\n1\n1,2,3,4\n")
    assert table.headers == ["a", "b", "c", "column_4"]
    assert table.rows[0][1] == ["1", None, None, None]


@pytest.mark.parametrize(
    ("data", "delimiter_cells"),
    [
        (b"a;b\n1;2\n", ["1", "2"]),
        (b"a\tb\n1\t2\n", ["1", "2"]),
        (b"a|b\n1|2\n", ["1", "2"]),
        (b'a,b\n"1,5",2\n', ["1,5", "2"]),
    ],
)
def test_delimiters(data, delimiter_cells):
    assert extract(data).rows[0][1] == delimiter_cells


@pytest.mark.parametrize(
    "data",
    [
        "Name,City\nJosé,Zürich\n".encode("utf-8-sig"),
        "Name,City\nJosé,Zürich\n".encode("utf-16"),
        "Name,City\nJosé,Zürich\n".encode("cp1252"),
    ],
)
def test_encodings(data):
    assert extract(data).rows[0][1] == ["José", "Zürich"]


def test_empty_and_whitespace_files_are_rejected():
    for data in (b"", b"   \n\n", b",,,\n,,\n"):
        with pytest.raises(Rejected, match="empty"):
            extract(data)


def test_header_only_is_rejected():
    with pytest.raises(Rejected, match="no data rows"):
        extract(b"Date,Amount\n\n")


@pytest.mark.parametrize(
    "data",
    [b"%PDF-1.4 ...", b"\x89PNG\r\n\x1a\n...", b"\x00\x01\x02\x03binary", b"PK\x03\x04garbage"],
)
def test_unreadable_files_fail(data):
    with pytest.raises(ExtractionFailed):
        extract(data)


def test_control_character_noise_fails():
    with pytest.raises(ExtractionFailed, match="binary"):
        extract(bytes(range(1, 32)) * 20)


def test_xlsx_uses_first_non_empty_sheet_and_native_types():
    from datetime import datetime

    data = xlsx_bytes([], [["Date", "Amount"], [datetime(2026, 1, 5), 12.5], [None, None]])
    table = extract(data)
    assert table.headers == ["Date", "Amount"]
    assert table.rows == [(2, [datetime(2026, 1, 5), 12.5])]
