"""Read CSV/XLSX bytes into a raw table: headers plus rows of cell values."""

import csv
import io
import math
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from datetime import date, datetime

import openpyxl

from app.processing.errors import ExtractionFailed, Rejected

Cell = str | int | float | date | datetime | None

_DELIMITERS = (",", ";", "\t", "|")
_SNIFF_LINES = 50
_HEADER_SCAN_ROWS = 20
_NOT_A_SPREADSHEET = "The file is not a spreadsheet."
_BINARY_SIGNATURES = {
    b"%PDF": f"{_NOT_A_SPREADSHEET} It is a PDF document.",
    b"\x89PNG": f"{_NOT_A_SPREADSHEET} It is a PNG image.",
    b"\xff\xd8\xff": f"{_NOT_A_SPREADSHEET} It is a JPEG image.",
    b"GIF8": f"{_NOT_A_SPREADSHEET} It is a GIF image.",
    b"\xd0\xcf\x11\xe0": (
        "The system cannot read this old Microsoft Office format (.xls or .doc). "
        "Save the file as .xlsx or .csv."
    ),
}


@dataclass
class RawTable:
    headers: list[str]
    # (source row number, 1-based as a user sees it in the file; cells aligned to headers)
    rows: list[tuple[int, list[Cell]]]


def extract(data: bytes) -> RawTable:
    if not data.strip():
        raise Rejected("The file is empty.")
    for signature, message in _BINARY_SIGNATURES.items():
        if data.startswith(signature):
            raise ExtractionFailed(message)
    if data.startswith(b"PK\x03\x04"):
        return _build_table(_read_xlsx(data))
    return _build_table(_read_csv(_decode(data)))


def _decode(data: bytes) -> str:
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        text = data.decode("utf-16")
    elif b"\x00" in data[:4096]:
        raise ExtractionFailed(f"{_NOT_A_SPREADSHEET} It contains binary data.")
    else:
        for encoding in ("utf-8-sig", "cp1252"):
            try:
                text = data.decode(encoding)
                break
            except UnicodeDecodeError:
                continue
        else:
            text = data.decode("latin-1")  # never fails; last resort
    control = sum(
        1 for ch in text[:10000] if unicodedata.category(ch) == "Cc" and ch not in "\t\r\n"
    )
    if control > max(3, len(text[:10000]) // 100):
        raise ExtractionFailed(f"{_NOT_A_SPREADSHEET} It contains binary data.")
    return text


def _pick_delimiter(text: str) -> str:
    lines = [line for line in text.splitlines()[: _SNIFF_LINES * 2] if line.strip()][:_SNIFF_LINES]

    def score(delimiter: str) -> tuple[int, int]:
        counts = [len(r) for r in csv.reader(lines, delimiter=delimiter)]
        width, consistent = Counter(counts).most_common(1)[0] if counts else (1, 0)
        return (consistent if width > 1 else 0, width)

    return max(_DELIMITERS, key=score)


def _read_csv(text: str) -> Iterator[Sequence[object]]:
    delimiter = _pick_delimiter(text)
    try:
        yield from csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    except csv.Error as exc:
        raise ExtractionFailed(f"The CSV file has an incorrect format: {exc}.") from exc


def _read_xlsx(data: bytes) -> Iterator[Sequence[object]]:
    try:
        workbook = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ExtractionFailed(
            "The file is not a valid .xlsx file, or the file is damaged."
        ) from exc
    try:
        # First sheet that has any value; later sheets are ignored (README assumption).
        for sheet in workbook.worksheets:
            rows = sheet.iter_rows(values_only=True)
            for row in rows:
                if any(_clean(v) is not None for v in row):
                    yield row
                    yield from rows
                    return
    except ExtractionFailed:
        raise
    except Exception as exc:
        raise ExtractionFailed(
            "The system cannot read the workbook. The file is possibly damaged."
        ) from exc
    finally:
        workbook.close()


def _clean(value: object) -> Cell:
    if value is None:
        return None
    if isinstance(value, str):
        value = value.strip()
        return value or None
    if isinstance(value, bool):
        return str(value)
    if isinstance(value, float) and not math.isfinite(value):
        return None
    if isinstance(value, int | float | date):
        return value
    return str(value).strip() or None  # time, timedelta and other exotic cell types


def _build_table(source: Iterable[Sequence[object]]) -> RawTable:
    rows: list[tuple[int, list[Cell]]] = []
    for number, raw in enumerate(source, start=1):
        cells = [_clean(v) for v in raw]
        while cells and cells[-1] is None:
            cells.pop()
        if cells:
            rows.append((number, cells))
    if not rows:
        raise Rejected("The file is empty.")

    # Header = first row that is at least half as wide as the widest early row; skips titles.
    widest = max(_filled(cells) for _, cells in rows[:_HEADER_SCAN_ROWS])
    header_idx = next(
        i for i, (_, cells) in enumerate(rows) if _filled(cells) >= math.ceil(widest / 2)
    )
    header_cells = rows[header_idx][1]
    data_rows = rows[header_idx + 1 :]
    if not data_rows:
        raise Rejected("The file has a header row but no data rows.")

    width = max(len(header_cells), *(len(cells) for _, cells in data_rows))
    headers = _unique_headers(header_cells + [None] * (width - len(header_cells)))
    return RawTable(
        headers=headers,
        rows=[(n, cells + [None] * (width - len(cells))) for n, cells in data_rows],
    )


def _filled(cells: list[Cell]) -> int:
    return sum(c is not None for c in cells)


def _unique_headers(cells: list[Cell]) -> list[str]:
    headers: list[str] = []
    seen: set[str] = set()
    for i, cell in enumerate(cells, start=1):
        base = re.sub(r"\s+", " ", str(cell)).strip() if cell is not None else ""
        base = base or f"column_{i}"
        name, n = base, 1
        while name.casefold() in seen:
            n += 1
            name = f"{base}_{n}"
        seen.add(name.casefold())
        headers.append(name)
    return headers
