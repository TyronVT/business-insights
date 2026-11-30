"""Independent oracle: predict what the app produces for any CSV/XLSX file.

    cd backend && uv run python scripts/bulk_oracle.py <input_dir> <output_dir> [--today YYYY-MM-DD]

Re-implements the upload rules, extraction, classification, record building, storage
rounding (Postgres NUMERIC/JSONB), the records API shape and the three dashboards from the
rules in README/PLAN and the app code, without importing `app.*` or calling the API. Writes
<output_dir>/<relative path>.json per input file (manifest.json is skipped).

`--today` is the server's CURRENT_DATE (Postgres session time zone is UTC); only the project
status dashboard depends on it. Default: today in UTC.

Per-file "suspected_bugs" lists places where the app's behaviour looks wrong or where this
oracle's prediction is approximate ("[approx] ..."); bulk_check.py ignores that key.
"""

import argparse
import csv
import io
import json
import math
import re
import sys
import traceback
import unicodedata
import warnings
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from difflib import SequenceMatcher
from fractions import Fraction
from pathlib import Path, PurePath
from typing import Any

import openpyxl
from dateutil import parser as date_parser

warnings.filterwarnings("ignore")

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
UNEXPECTED = "The system stopped because of an unexpected error: "


class Rejected(Exception):  # noqa: N818
    pass


class ExtractionFailed(Exception):
    pass


class RowError(Exception):
    pass


class DbError(Exception):
    """Postgres/psycopg would refuse the write; the real message also carries SQL text."""


# ------------------------------------------------------------------------------- vocabulary
# (field, weight, synonyms) per type, in the app's declaration order (it matters for ties).
FIELDS: dict[str, list[tuple[str, float, tuple[str, ...]]]] = {
    "financial": [
        (
            "date",
            1.0,
            (
                "date",
                "transaction date",
                "txn date",
                "trans date",
                "posting date",
                "posted date",
                "value date",
                "entry date",
                "period",
                "month",
                "invoice date",
                "payment date",
            ),
        ),
        (
            "amount",
            3.0,
            (
                "amount",
                "amt",
                "value",
                "total",
                "sum",
                "net",
                "net amount",
                "total amount",
                "transaction amount",
                "txn amount",
            ),
        ),
        (
            "revenue",
            3.0,
            (
                "revenue",
                "revenues",
                "income",
                "sales",
                "credit",
                "credits",
                "cr",
                "inflow",
                "money in",
                "receipts",
                "deposits",
                "earnings",
            ),
        ),
        (
            "expense",
            3.0,
            (
                "expense",
                "expenses",
                "cost",
                "costs",
                "debit",
                "debits",
                "dr",
                "outflow",
                "money out",
                "spend",
                "spending",
                "payments",
                "withdrawals",
                "expenditure",
            ),
        ),
        (
            "kind",
            1.5,
            (
                "type",
                "transaction type",
                "txn type",
                "entry type",
                "kind",
                "flow",
                "direction",
                "revenue expense",
                "income expense",
                "debit credit",
                "dr cr",
                "in out",
            ),
        ),
        (
            "category",
            1.5,
            (
                "category",
                "account",
                "account name",
                "gl account",
                "ledger",
                "ledger account",
                "cost center",
                "cost centre",
                "expense category",
                "class",
            ),
        ),
        (
            "description",
            1.0,
            (
                "description",
                "desc",
                "memo",
                "details",
                "detail",
                "narrative",
                "note",
                "notes",
                "particulars",
            ),
        ),
    ],
    "attendance": [
        (
            "employee",
            3.0,
            (
                "employee",
                "employee name",
                "employee id",
                "emp",
                "emp name",
                "emp id",
                "emp no",
                "staff",
                "staff name",
                "staff member",
                "worker",
                "name",
                "full name",
                "person",
                "team member",
            ),
        ),
        (
            "date",
            1.0,
            ("date", "day", "work date", "attendance date", "shift date", "working date"),
        ),
        (
            "status",
            1.0,
            ("status", "attendance", "attendance status", "presence", "present absent"),
        ),
        (
            "hours",
            2.5,
            (
                "hours",
                "hours worked",
                "hrs",
                "hrs worked",
                "worked hours",
                "time worked",
                "total hours",
                "working hours",
                "duration",
            ),
        ),
    ],
    "project_status": [
        (
            "project",
            2.5,
            (
                "project",
                "project name",
                "project title",
                "programme",
                "program",
                "initiative",
                "workstream",
            ),
        ),
        (
            "task",
            2.5,
            (
                "task",
                "task name",
                "task description",
                "milestone",
                "deliverable",
                "work item",
                "activity",
                "item",
                "ticket",
                "story",
            ),
        ),
        (
            "owner",
            1.0,
            (
                "owner",
                "assignee",
                "assigned to",
                "responsible",
                "lead",
                "project manager",
                "pm",
                "resource",
            ),
        ),
        ("status", 1.0, ("status", "state", "stage", "task status", "project status")),
        (
            "percent_complete",
            2.5,
            (
                "percent complete",
                "percent",
                "percentage complete",
                "complete percent",
                "completion",
                "completion percent",
                "progress",
                "percent done",
                "done percent",
                "pct complete",
                "complete",
            ),
        ),
        (
            "due_date",
            2.0,
            (
                "due date",
                "due",
                "deadline",
                "target date",
                "end date",
                "finish date",
                "due by",
                "completion date",
                "planned end",
            ),
        ),
    ],
}
VOCAB: dict[str, dict[str, tuple[str, ...]]] = {
    "financial": {
        "revenue": (
            "revenue",
            "income",
            "sales",
            "sale",
            "credit",
            "cr",
            "inflow",
            "in",
            "deposit",
            "receipt",
            "money in",
            "earning",
            "earnings",
        ),
        "expense": (
            "expense",
            "expenses",
            "cost",
            "debit",
            "dr",
            "outflow",
            "out",
            "payment",
            "spend",
            "spending",
            "withdrawal",
            "purchase",
            "bill",
            "money out",
        ),
    },
    "attendance": {
        "present": (
            "present",
            "p",
            "yes",
            "y",
            "attended",
            "on time",
            "in",
            "checked in",
            "remote",
            "wfh",
            "work from home",
            "✓",
            "✔",
            "x",
        ),
        "absent": ("absent", "a", "no", "n", "absence", "no show", "missing", "awol", "unexcused"),
        "late": ("late", "l", "tardy", "late arrival", "delayed"),
        "on_leave": (
            "leave",
            "on leave",
            "vacation",
            "holiday",
            "sick",
            "sick leave",
            "pto",
            "annual leave",
            "day off",
            "off",
            "ooo",
            "out of office",
            "maternity leave",
            "paternity leave",
            "bereavement",
            "personal leave",
        ),
    },
    "project_status": {
        "not_started": (
            "not started",
            "todo",
            "to do",
            "open",
            "new",
            "planned",
            "pending",
            "backlog",
            "not yet started",
            "queued",
        ),
        "in_progress": (
            "in progress",
            "wip",
            "ongoing",
            "started",
            "active",
            "doing",
            "in review",
            "review",
            "testing",
            "underway",
            "on track",
            "at risk",
            "delayed",
            "behind",
        ),
        "blocked": ("blocked", "on hold", "hold", "stuck", "waiting", "paused"),
        "done": (
            "done",
            "complete",
            "completed",
            "closed",
            "finished",
            "resolved",
            "delivered",
            "shipped",
        ),
    },
}
EVIDENCE_FIELD = {"financial": "kind", "attendance": "status", "project_status": "status"}
LABEL = {
    "financial": "a financial report",
    "attendance": "an attendance report",
    "project_status": "a project status report",
}
REQUIRED = {
    "financial": [
        (("date",), "a date column (for example, Date or Transaction Date)"),
        (
            ("amount", "revenue", "expense"),
            "an amount column (for example, Amount or Amt), "
            "or a Revenue column and an Expense column",
        ),
    ],
    "attendance": [
        (("employee",), "an employee column (for example, Employee or Name)"),
        (("date",), "a date column (for example, Date or Work Date)"),
        (("status", "hours"), "a status column or an hours column"),
    ],
    "project_status": [
        (("project", "task"), "a project column or a task column"),
        (("status", "percent_complete"), "a status column or a percent-complete column"),
    ],
}
# Records API columns per type (the table spec order), and NUMERIC scale of stored numbers.
COLUMNS = {
    "financial": ["date", "category", "description", "kind", "amount"],
    "attendance": ["employee", "date", "status", "hours"],
    "project_status": ["project", "task", "owner", "status", "percent_complete", "due_date"],
}
TYPES = ("financial", "attendance", "project_status")
CURRENCY_TOKENS = {"usd", "eur", "gbp", "php", "jpy", "aud", "cad", "chf", "inr", "sgd"}
CURRENCY = re.compile(r"(?i)\b(usd|eur|gbp|php|jpy|aud|cad|chf|inr|sgd)\b|[$€£¥₱₹]")
SIGNATURES = [
    (b"%PDF", "The file is not a spreadsheet. It is a PDF document."),
    (b"\x89PNG", "The file is not a spreadsheet. It is a PNG image."),
    (b"\xff\xd8\xff", "The file is not a spreadsheet. It is a JPEG image."),
    (b"GIF8", "The file is not a spreadsheet. It is a GIF image."),
    (
        b"\xd0\xcf\x11\xe0",
        "The system cannot read this old Microsoft Office format (.xls or "
        ".doc). Save the file as .xlsx or .csv.",
    ),
]
BINARY = "The file is not a spreadsheet. It contains binary data."


# ------------------------------------------------------------------------------- extraction
def clean(v: Any) -> Any:
    if v is None:
        return None
    if isinstance(v, str):
        return v.strip() or None
    if isinstance(v, bool):
        return str(v)
    if isinstance(v, float) and not math.isfinite(v):
        return None
    if isinstance(v, int | float | date):
        return v
    return str(v).strip() or None


def decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        s = data.decode("utf-16")  # an odd byte count raises: the app crashes the same way
    elif b"\x00" in data[:4096]:
        raise ExtractionFailed(BINARY)
    else:
        try:
            s = data.decode("utf-8-sig")
        except UnicodeDecodeError:
            try:
                s = data.decode("cp1252")
            except UnicodeDecodeError:
                s = data.decode("latin-1")
    head = s[:10000]
    controls = sum(unicodedata.category(c) == "Cc" and c not in "\t\r\n" for c in head)
    if controls > max(3, len(head) // 100):
        raise ExtractionFailed(BINARY)
    return s


def csv_rows(s: str, notes: list[str]) -> list[list[str]]:
    sample = [ln for ln in s.splitlines()[:100] if ln.strip()][:50]
    best, best_key = ",", None
    for d in (",", ";", "\t", "|"):
        # A csv.Error here (e.g. a field over 131072 chars) is not caught by the app.
        widths = Counter(len(r) for r in csv.reader(sample, delimiter=d))
        width, n = widths.most_common(1)[0] if widths else (1, 0)
        key = (n if width > 1 else 0, width)
        if best_key is None or key > best_key:
            best, best_key = d, key
    try:
        rows = list(csv.reader(io.StringIO(s, newline=""), delimiter=best))
    except csv.Error as exc:
        raise ExtractionFailed(f"The CSV file has an incorrect format: {exc}.") from exc
    if any("\n" in c or "\r" in c for r in rows for c in r):
        notes.append(
            "CSV has quoted line breaks: row_number counts records, not file lines "
            "(extract.py says 'as a user sees it in the file')."
        )
    return rows


def xlsx_rows(data: bytes, notes: list[str]) -> list[tuple[Any, ...]]:
    try:
        wb = openpyxl.load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:
        raise ExtractionFailed(
            "The file is not a valid .xlsx file, or the file is damaged."
        ) from exc
    out: list[tuple[Any, ...]] = []
    try:
        for ws in wb.worksheets:
            skipped = 0
            for row in ws.iter_rows(values_only=True):
                if out or any(clean(v) is not None for v in row):
                    out.append(row)
                else:
                    skipped += 1
            if out:
                if skipped:
                    notes.append(
                        f"XLSX sheet starts with {skipped} blank row(s): every "
                        "row_number is that many lower than the sheet row a user sees."
                    )
                break
    except Exception as exc:
        raise ExtractionFailed(
            "The system cannot read the workbook. The file is possibly damaged."
        ) from exc
    finally:
        wb.close()
    return out


def unique_headers(cells: list[Any]) -> list[str]:
    out, seen = [], set()
    for i, c in enumerate(cells, 1):
        base = (re.sub(r"\s+", " ", str(c)).strip() if c is not None else "") or f"column_{i}"
        name, n = base, 1
        while name.casefold() in seen:
            n += 1
            name = f"{base}_{n}"
        seen.add(name.casefold())
        out.append(name)
    return out


def extract(data: bytes, notes: list[str]) -> tuple[list[str], list[tuple[int, list[Any]]]]:
    if not data.strip():
        raise Rejected("The file is empty.")
    for sig, msg in SIGNATURES:
        if data.startswith(sig):
            raise ExtractionFailed(msg)
    raw = (
        xlsx_rows(data, notes) if data.startswith(b"PK\x03\x04") else csv_rows(decode(data), notes)
    )
    rows = []
    for n, r in enumerate(raw, 1):
        cells = [clean(v) for v in r]
        while cells and cells[-1] is None:
            cells.pop()
        if cells:
            rows.append((n, cells))
    if not rows:
        raise Rejected("The file is empty.")

    def filled(cells: list[Any]) -> int:
        return sum(c is not None for c in cells)

    widest = max(filled(c) for _, c in rows[:20])
    h = next(i for i, (_, c) in enumerate(rows) if filled(c) >= math.ceil(widest / 2))
    header, body = rows[h][1], rows[h + 1 :]
    if not body:
        raise Rejected("The file has a header row but no data rows.")
    width = max(len(header), *(len(c) for _, c in body))
    return (
        unique_headers(header + [None] * (width - len(header))),
        [(n, c + [None] * (width - len(c))) for n, c in body],
    )


# ---------------------------------------------------------------------------- normalization
def text(v: Any) -> str | None:
    if v is None:
        return None
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    if isinstance(v, datetime):
        return v.isoformat(sep=" ")
    return str(v).strip() or None


def label_key(s: str) -> str:
    if s.strip() in ("✓", "✔"):
        return s.strip()
    return " ".join(re.sub(r"[^0-9a-z]+", " ", s.lower()).split())


def parse_label(v: Any, vocab: dict[str, tuple[str, ...]], what: str) -> str | None:
    raw = text(v)
    if raw is None:
        return None
    key = label_key(raw)
    for canonical, labels in vocab.items():
        if key in labels:
            return canonical
    raise ValueError(f"'{raw}' is not a known {what}")


def parse_number(v: Any) -> Decimal | None:
    if v is None:
        return None
    if isinstance(v, date):
        raise ValueError(f"'{v}' is not a number")
    if isinstance(v, int | float):
        return Decimal(str(v))
    raw = v.strip()
    s = CURRENCY.sub("", raw)
    for ch in (" ", " ", "'"):
        s = s.replace(ch, "")
    neg = False
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1]
    if s.endswith("-"):
        neg, s = True, s[:-1]
    if s.startswith("-"):
        neg, s = not neg, s[1:]
    elif s.startswith("+"):
        s = s[1:]
    s = CURRENCY.sub("", s)
    bad = ValueError(f"'{raw}' is not a number")
    if not re.fullmatch(r"\d[\d.,]*|[.,]\d+", s):
        raise bad
    if "," in s and "." in s:
        dec = "," if s.rfind(",") > s.rfind(".") else "."
        s = s.replace("." if dec == "," else ",", "").replace(dec, ".")
    elif "," in s:
        s = s.replace(",", "") if re.fullmatch(r"\d{1,3}(,\d{3})+", s) else s.replace(",", ".")
    elif s.count(".") > 1:
        if not re.fullmatch(r"\d{1,3}(\.\d{3})+", s):
            raise bad
        s = s.replace(".", "")
    if s.count(".") > 1:
        raise bad
    try:
        n = Decimal(s)
    except InvalidOperation:
        raise bad from None
    return -n if neg else n


NUMERIC_DATE = re.compile(r"^(\d{1,2})[/.\-](\d{1,2})[/.\-](\d{2,4})$")


def dayfirst_of(values: list[Any]) -> bool:
    for v in values:
        if isinstance(v, str) and (m := NUMERIC_DATE.match(v.strip())):
            a, b = int(m.group(1)), int(m.group(2))
            if a > 12 >= b:
                return True
            if b > 12 >= a:
                return False
    return False


def conflicting_dayfirst(values: list[Any]) -> bool:
    seen = set()
    for v in values:
        if isinstance(v, str) and (m := NUMERIC_DATE.match(v.strip())):
            a, b = int(m.group(1)), int(m.group(2))
            if a > 12 >= b:
                seen.add(True)
            elif b > 12 >= a:
                seen.add(False)
    return len(seen) == 2


def from_number(x: float, raw: str) -> date:
    if 20000 <= x <= 80000:
        return date(1899, 12, 30) + timedelta(days=int(x))
    digits = str(int(x))  # OverflowError for inf: the app does not catch it in rows
    if len(digits) == 8:
        try:
            return datetime.strptime(digits, "%Y%m%d").date()
        except ValueError:
            pass
    raise ValueError(f"'{raw}' is not a date")


def parse_date(v: Any, dayfirst: bool = False) -> date | None:
    if v is None:
        return None
    if isinstance(v, datetime):
        d = v.date()
    elif isinstance(v, date):
        d = v
    elif isinstance(v, int | float):
        d = from_number(v, str(v))
    else:
        raw = v.strip()
        if re.fullmatch(r"\d+(\.0)?", raw):
            d = from_number(float(raw), raw)
        else:
            if not re.search(r"\d{4}|\d{1,2}[/.\-]\d{1,2}[/.\-]\d{2}\b", raw):
                raise ValueError(f"'{raw}' is not a date with a year")
            try:
                if re.match(r"\d{4}-\d{2}-\d{2}", raw):
                    d = date.fromisoformat(raw[:10])
                else:
                    d = date_parser.parse(
                        raw, dayfirst=dayfirst, default=datetime(2000, 1, 1)
                    ).date()
            except (ValueError, OverflowError):
                raise ValueError(f"'{raw}' is not a date") from None
    if not 1900 <= d.year <= 2100:
        raise ValueError(f"'{v}' is not a possible date")
    return d


def fraction_of(values: list[Any]) -> bool:
    nums = [float(v) for v in values if isinstance(v, int | float)]
    for v in values:
        if isinstance(v, str) and "%" not in v:
            try:
                p = parse_number(v)
            except ValueError:
                continue
            if p is not None:
                nums.append(float(p))
    if not any(0 < n < 1 for n in nums):
        return False
    return sum(0 <= n <= 1 for n in nums) >= 0.9 * len(nums)


def parse_percent(v: Any, fraction: bool) -> Decimal | None:
    if v is None:
        return None
    sign = isinstance(v, str) and "%" in v
    n = parse_number(v.replace("%", "") if isinstance(v, str) else v)
    if n is None:
        return None
    if fraction and not sign:
        n *= 100
    if not 0 <= n <= 100:
        raise ValueError(f"'{v}' is not a percentage between 0 and 100")
    return n


def to_json(v: Any) -> Any:
    return v.isoformat() if isinstance(v, date) else v


def jsonb(v: Any) -> Any:
    """A value after a JSONB round trip: json.dumps writes repr(float), Postgres keeps the
    exact decimal and prints it without an exponent, json.loads reads a dot-less number
    back as int."""
    if isinstance(v, float) and math.isfinite(v):
        r = repr(v)
        if "e+" in r or ("e" not in r and "." not in r):
            return int(Decimal(r))
    return v


def api_json(v: Any) -> Any:
    """filters._json: whole floats as int, Decimal as float, dates as ISO."""
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, date):
        return v.isoformat()
    return v


def store(d: Decimal | None) -> Decimal | None:
    """NUMERIC(p, 2): round half away from zero; Postgres has no negative zero."""
    if d is None:
        return None
    q = d.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    return abs(q) if q == 0 else q


# ---------------------------------------------------------------------------- classification
def normalize_header(h: str) -> str:
    h = re.sub(r"_\d+$", "", h)
    h = re.sub(r"([a-z])([A-Z])", r"\1 \2", h).lower()
    h = h.replace("%", " percent ").replace("&", " and ").replace("#", " number ")
    return " ".join(t for t in re.sub(r"[^0-9a-z]+", " ", h).split() if t not in CURRENCY_TOKENS)


def similarity(h: str, toks: frozenset[str], syn: str) -> float:
    if h == syn:
        return 1.0
    stoks = frozenset(syn.split())
    jac = len(toks & stoks) / len(toks | stoks) if toks else 0.0
    fz = SequenceMatcher(None, h, syn).ratio()
    return max(jac, fz * 0.9 if fz >= 0.85 else 0.0)


def match(
    t: str, headers: list[str], rows: list[tuple[int, list[Any]]]
) -> tuple[dict[str, str], float]:
    cols = list(zip(*(c for _, c in rows), strict=True))
    weights = {f: w for f, w, _ in FIELDS[t]}
    cands = []
    for i, h in enumerate(headers):
        norm = normalize_header(h)
        toks = frozenset(norm.split())
        best: dict[str, float] = {}
        for f, _, syns in FIELDS[t]:
            for syn in syns:
                s = similarity(norm, toks, syn)
                if s >= 0.5 and s > best.get(f, 0.0):
                    best[f] = s
        has_values = any(c is not None for c in cols[i])
        cands += [(s, has_values, -i, f, h) for f, s in best.items()]
    cands.sort(reverse=True)
    mapping: dict[str, str] = {}
    total = 0.0
    for s, _, _, f, h in cands:
        if f not in mapping and h not in mapping.values():
            mapping[f] = h
            total += weights[f] * s
    words = {w for labels in VOCAB[t].values() for w in labels if len(w) > 1}
    for i, h in enumerate(headers):
        keys = [label_key(x) for c in cols[i][:200] if (x := text(c)) is not None]
        if keys and sum(k in words for k in keys) / len(keys) >= 0.6:
            total += 2.0
            if EVIDENCE_FIELD[t] not in mapping and h not in mapping.values():
                mapping[EVIDENCE_FIELD[t]] = h
            break
    return mapping, round(total, 2)


def classify(
    headers: list[str], rows: list[tuple[int, list[Any]]]
) -> tuple[str, dict[str, str], dict[str, float]]:
    res = {t: match(t, headers, rows) for t in TYPES}
    ranked = sorted(TYPES, key=lambda t: res[t][1], reverse=True)
    best, second = ranked[0], ranked[1]
    bs, ss = res[best][1], res[second][1]
    if bs < 3.0:
        raise Rejected(
            "The columns do not match a financial report, an attendance report or a project "
            f"status report. Columns in the file: {', '.join(headers)}."
        )
    if ss >= bs * 0.8:
        raise Rejected(
            f"The columns match two report types almost equally: {LABEL[best]} (score {bs:g}) "
            f"and {LABEL[second]} (score {ss:g}). The system does not guess the type."
        )
    return best, res[best][0], {t: res[t][1] for t in TYPES}


# --------------------------------------------------------------------------------- records
class Row:
    def __init__(
        self,
        cells: list[Any],
        mapping: dict[str, str],
        index: dict[str, int],
        col_facts: dict[tuple[str, str], bool],
        all_rows: list[tuple[int, list[Any]]],
    ):
        self.cells, self.mapping, self.index = cells, mapping, index
        self.facts, self.all_rows = col_facts, all_rows

    def raw(self, f: str) -> Any:
        h = self.mapping.get(f)
        return self.cells[self.index[h]] if h else None

    def column(self, f: str) -> list[Any]:
        h = self.mapping.get(f)
        return [] if h is None else [c[self.index[h]] for _, c in self.all_rows]

    def fact(self, kind: str, f: str) -> bool:
        if (kind, f) not in self.facts:
            fn = dayfirst_of if kind == "dayfirst" else fraction_of
            self.facts[(kind, f)] = fn(self.column(f))
        return self.facts[(kind, f)]

    def get(self, f: str, parse: Any, required: bool = False) -> Any:
        try:
            v = parse(self.raw(f))
        except ValueError as exc:
            raise RowError(f'Column "{self.mapping[f]}": {exc}.') from exc
        if v is None and required:
            raise RowError(f'Column "{self.mapping.get(f, f)}" is empty.')
        return v

    def date(self, f: str, required: bool = False) -> date | None:
        df = self.fact("dayfirst", f)
        return self.get(f, lambda v: parse_date(v, df), required)


def build_financial(r: Row) -> dict[str, Any]:
    kind = r.get("kind", lambda v: parse_label(v, VOCAB["financial"], "transaction type"))
    if "amount" in r.mapping:
        amount = r.get("amount", parse_number, True)
        if kind is None:
            kind = "expense" if amount < 0 else "revenue"
        amount = abs(amount)
    else:
        rev, exp = r.get("revenue", parse_number), r.get("expense", parse_number)
        if rev and exp:
            raise RowError("Revenue and expense both have a value. Use only one value in each row.")
        if rev is None and exp is None:
            raise RowError("Revenue and expense are both empty.")
        if rev:
            kind, amount = "revenue", rev
        elif exp:
            kind, amount = "expense", exp
        elif rev is not None:
            kind, amount = "revenue", rev
        else:
            kind, amount = "expense", exp
    if abs(amount) >= Decimal("1e15"):
        raise RowError(f"The amount {amount} is too large.")
    return {
        "date": r.date("date", True),
        "category": r.get("category", text) or "Uncategorized",
        "description": r.get("description", text),
        "kind": kind,
        "amount": store(amount),
    }


def build_attendance(r: Row) -> dict[str, Any]:
    employee = r.get("employee", text, True)
    day = r.date("date", True)
    status = r.get("status", lambda v: parse_label(v, VOCAB["attendance"], "attendance status"))
    hours = r.get("hours", parse_number)
    if hours is not None and not 0 <= hours <= 24:
        raise RowError(f"The hours value {hours} is not between 0 and 24.")
    if status is None:
        if hours is None:
            raise RowError("Status and hours are both empty.")
        status = "present" if hours > 0 else "absent"
    return {"employee": employee, "date": day, "status": status, "hours": store(hours)}


def build_project(r: Row) -> dict[str, Any]:
    project, task = r.get("project", text), r.get("task", text)
    if project is None and task is None:
        raise RowError("Project and task are both empty.")
    status = r.get("status", lambda v: parse_label(v, VOCAB["project_status"], "task status"))
    frac = r.fact("fraction", "percent_complete")
    pct = r.get("percent_complete", lambda v: parse_percent(v, frac))
    if status is None:
        if pct is None:
            raise RowError("Status and percent complete are both empty.")
        status = "not_started" if pct == 0 else "done" if pct == 100 else "in_progress"
    if pct is None:
        pct = {"done": Decimal(100), "not_started": Decimal(0)}.get(status)
    return {
        "project": project,
        "task": task,
        "owner": r.get("owner", text),
        "status": status,
        "percent_complete": store(pct),
        "due_date": r.date("due_date"),
    }


BUILD = {
    "financial": build_financial,
    "attendance": build_attendance,
    "project_status": build_project,
}


def infer_extra(values: list[Any]) -> tuple[str, list[Any]]:
    try:
        return "number", [float(n) for n in map(parse_number, values) if n is not None]
    except ValueError:
        pass
    df = dayfirst_of(values)
    try:
        return "date", [d.isoformat() for v in values if (d := parse_date(v, df)) is not None]
    except (ValueError, OverflowError):
        return "text", []


def build_records(
    t: str,
    headers: list[str],
    rows: list[tuple[int, list[Any]]],
    mapping: dict[str, str],
    notes: list[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    missing = [d for any_of, d in REQUIRED[t] if not any(n in mapping for n in any_of)]
    if missing:
        raise Rejected(
            f"The columns match {LABEL[t]}, but necessary columns are missing. "
            f"Add {' and '.join(missing)}. Columns in the file: {', '.join(headers)}."
        )
    index = {h: i for i, h in enumerate(headers)}
    norms = {normalize_header(h) for h in mapping.values()}
    extra_headers = [
        h for h in headers if h not in mapping.values() and normalize_header(h) not in norms
    ]
    facts: dict[tuple[str, str], bool] = {}
    records, rejected = [], []
    for n, cells in rows:
        try:
            rec = BUILD[t](Row(cells, mapping, index, facts, rows))
        except RowError as exc:
            rejected.append(
                {
                    "row_number": n,
                    "reason": str(exc),
                    "raw": {
                        h: jsonb(to_json(c))
                        for h, c in zip(headers, cells, strict=True)
                        if c is not None
                    },
                }
            )
            continue
        rec["row_number"] = n
        rec["extra"] = {
            h: to_json(cells[index[h]]) for h in extra_headers if cells[index[h]] is not None
        }
        rec["extra_values"] = {}
        records.append(rec)
    for f in ("date", "due_date"):
        if f in mapping and conflicting_dayfirst([c[index[mapping[f]]] for _, c in rows]):
            notes.append(
                f'Column "{mapping[f]}" has both day-first and month-first values: the '
                "first decisive value wins (README: 'if any value has a first part "
                "above 12, the column is day-first')."
            )
    profiled = []
    for h in extra_headers:
        values = [r["extra"][h] for r in records if h in r["extra"]]
        if not values:
            continue
        kind, parsed = infer_extra(values)
        if kind != "text":
            it = iter(parsed)
            for r in records:
                if h in r["extra"]:
                    r["extra_values"][h] = next(it)
        profiled.append(h)
    if not records:
        ex = " ".join(f"Row {r['row_number']}: {r['reason']}" for r in rejected[:3])
        raise Rejected(f"No data row has valid values. Examples: {ex}")
    return records, rejected, profiled


def has_nul(v: Any) -> bool:
    if isinstance(v, str):
        return "\x00" in v
    if isinstance(v, dict):
        return any(has_nul(k) or has_nul(x) for k, x in v.items())
    if isinstance(v, list | tuple):
        return any(has_nul(x) for x in v)
    return False


def check_db_write(records: list[dict[str, Any]], rejected: list[dict[str, Any]]) -> None:
    for r in records:
        for k, v in r.items():
            if isinstance(v, str) and "\x00" in v:
                raise DbError(
                    "(psycopg.DataError) PostgreSQL text fields cannot contain NUL (0x00) bytes"
                )
            if k in ("extra", "extra_values") and has_nul(v):
                raise DbError(
                    "(psycopg.errors.UntranslatableCharacter) unsupported Unicode escape sequence"
                )
        if any(isinstance(x, float) and not math.isfinite(x) for x in r["extra_values"].values()):
            raise DbError(
                "(psycopg.errors.InvalidTextRepresentation) invalid input syntax for type json"
            )
    if any(has_nul(r) for r in rejected):
        raise DbError("(psycopg.DataError) PostgreSQL text fields cannot contain NUL (0x00) bytes")


def record_json(t: str, rec: dict[str, Any], profiled: list[str]) -> dict[str, Any]:
    out: dict[str, Any] = {"row_number": rec["row_number"]}
    for k in COLUMNS[t]:
        out[k] = api_json(rec[k])
    for h in profiled:
        v = rec["extra_values"][h] if h in rec["extra_values"] else rec["extra"].get(h)
        out["extra:" + h] = api_json(jsonb(v))
    return out


# ------------------------------------------------------------------------------ dashboards
def num(v: Any, digits: int = 2) -> float | None:
    return None if v is None else round(float(v), digits)


def plural(n: int, noun: str) -> str:
    return f"{n} {noun}{'' if n == 1 else 's'}"


def next_month(d: date) -> date:
    return (d.replace(day=28) + timedelta(days=4)).replace(day=1)


def trunc(d: date, b: str) -> date:
    if b == "year":
        return d.replace(month=1, day=1)
    if b == "quarter":
        return d.replace(month=(d.month - 1) // 3 * 3 + 1, day=1)
    if b == "month":
        return d.replace(day=1)
    if b == "week":
        return d - timedelta(days=d.weekday())
    return d


def periods(first: date, last: date, b: str) -> list[date]:
    cur, end, out = trunc(first, b), trunc(last, b), []
    while cur <= end:
        out.append(cur)
        if b == "year":
            cur = cur.replace(year=cur.year + 1)
        elif b == "quarter":
            cur = next_month(next_month(next_month(cur)))
        elif b == "month":
            cur = next_month(cur)
        else:
            cur += timedelta(days=7 if b == "week" else 1)
    return out


def bucket_for(first: date, last: date) -> str:
    span = (last - first).days
    return "month" if span > 62 else "week" if span > 14 else "day"


def period_end(s: date, b: str) -> date:
    return {
        "year": lambda: s.replace(month=12, day=31),
        "quarter": lambda: next_month(next_month(next_month(s))) - timedelta(days=1),
        "month": lambda: next_month(s) - timedelta(days=1),
        "week": lambda: s + timedelta(days=4),
        "day": lambda: s,
    }[b]()


def is_partial(s: date, last: date, b: str) -> bool:
    return b != "day" and last < period_end(s, b)


def compare_pair(ps: list[date], last: date, b: str) -> tuple[int, int] | None:
    if b == "day" or not ps:
        return None
    complete = len(ps) - (1 if is_partial(ps[-1], last, b) else 0)
    return (complete - 1, complete - 2) if complete >= 2 else None


def pname(d: date, b: str) -> str:
    if b == "year":
        return str(d.year)
    if b == "quarter":
        return f"Q{(d.month - 1) // 3 + 1} {d.year}"
    if b == "month":
        return f"{d:%b %Y}"
    if b == "week":
        return f"week of {d.day} {d:%b}"
    return f"{d.day} {d:%b}"


PLABEL = {
    "year": "Year",
    "quarter": "Quarter",
    "month": "Month",
    "week": "Week starting",
    "day": "Date",
}


def kchange(
    cur: float | None,
    prev: float | None,
    compared: str,
    higher: str = "positive",
    points: bool = False,
    absolute: bool = False,
) -> dict[str, Any] | None:
    if cur is None or prev is None:
        return None
    if points or absolute:
        value, fmt = round(cur - prev, 1), "points" if points else "number"
    else:
        if prev == 0:
            return None
        value, fmt = round((cur - prev) / abs(prev) * 100, 1), "percent"
    tone = "neutral"
    if value != 0:
        tone = "positive" if (value > 0) == (higher == "positive") else "negative"
    return {"value": float(value), "format": fmt, "compared": compared, "tone": tone}


def kpi(
    key: str,
    label: str,
    value: Any,
    fmt: str,
    hint: str | None = None,
    change: dict[str, Any] | None = None,
    term: str | None = None,
    signed: bool = False,
) -> dict[str, Any]:
    return {
        "key": key,
        "label": label,
        "value": None if value is None else float(value),
        "format": fmt,
        "hint": hint,
        "change": change,
        "term": term,
        "signed": signed,
    }


def col(key: str, label: str, fmt: str, signed: bool = False) -> dict[str, Any]:
    return {"key": key, "label": label, "format": fmt, "signed": signed}


def breakdown(pairs: list[tuple[str, float]]) -> list[dict[str, Any]]:
    pairs = [(lbl, float(v)) for lbl, v in pairs if v]
    total = sum(v for _, v in pairs) or 1.0
    return [
        {"label": lbl, "value": round(v, 2), "share": round(v / total * 100, 1)} for lbl, v in pairs
    ]


def dashboard_shell(t: str) -> dict[str, Any]:
    return {
        "report_type": t,
        "kpis": [],
        "table": None,
        "main_chart": None,
        "breakdown": None,
        "finance": None,
        "calendar": None,
        "deadlines": None,
        "projects": None,
        "filtered": None,
        "dates": None,
        "as_of": None,
    }


def financial_dashboard(recs: list[dict[str, Any]], notes: list[str]) -> dict[str, Any]:
    zero = Decimal(0)
    rev_total = sum((r["amount"] for r in recs if r["kind"] == "revenue"), zero)
    exp_total = sum((r["amount"] for r in recs if r["kind"] == "expense"), zero)
    first, last = min(r["date"] for r in recs), max(r["date"] for r in recs)
    rev, exp = num(rev_total) or 0.0, num(exp_total) or 0.0
    net = round(rev - exp, 2)
    margin = round(net / rev * 100, 1) if rev else None

    def view(b: str, label: str) -> dict[str, Any]:
        found: dict[date, list[Decimal]] = defaultdict(lambda: [zero, zero])
        for r in recs:
            found[trunc(r["date"], b)][r["kind"] == "expense"] += r["amount"]
        ps = periods(first, last, b)
        points = []
        for s in ps:
            rr, ee = found.get(s, [zero, zero])
            fr, fe = num(rr) or 0.0, num(ee) or 0.0
            points.append(
                {"period": s.isoformat(), "revenue": fr, "expense": fe, "net": round(fr - fe, 2)}
            )
        return {
            "key": b,
            "label": label,
            "x_label": PLABEL[b],
            "points": points,
            "partial_to": last.isoformat() if is_partial(ps[-1], last, b) else None,
        }

    span = (last - first).days
    views = []
    for b, label in (
        ("day", "Daily"),
        ("week", "Weekly"),
        ("month", "Monthly"),
        ("quarter", "Quarterly"),
        ("year", "Yearly"),
    ):
        if span > {"day": 31, "week": 182}.get(b, span) or len(periods(first, last, b)) < 2:
            continue
        views.append(view(b, label))
    views = views or [view("day", "Daily")]
    default = bucket_for(first, last)
    if default not in {v["key"] for v in views}:
        default = views[0]["key"]
    dv = next(v for v in views if v["key"] == default)

    changes: dict[str, Any] = {}
    pair = compare_pair([date.fromisoformat(p["period"]) for p in dv["points"]], last, default)
    if pair:
        cur, prev = dv["points"][pair[0]], dv["points"][pair[1]]
        cmp_ = (
            f"{pname(date.fromisoformat(cur['period']), default)} vs "
            f"{pname(date.fromisoformat(prev['period']), default)}"
        )
        changes = {
            "revenue": kchange(cur["revenue"], prev["revenue"], cmp_),
            "expenses": kchange(cur["expense"], prev["expense"], cmp_, "negative"),
            "net": kchange(cur["net"], prev["net"], cmp_),
            "margin": kchange(
                cur["net"] / cur["revenue"] * 100 if cur["revenue"] else None,
                prev["net"] / prev["revenue"] * 100 if prev["revenue"] else None,
                cmp_,
                points=True,
            ),
        }

    # Spending per category and month. Group order (hence the float sum order of month totals)
    # is whatever Postgres' GROUP BY returns; first appearance is used here.
    months = periods(first, last, "month")
    at = {s: i for i, s in enumerate(months)}
    sums: dict[tuple[str, int], Decimal] = {}
    for r in recs:
        if r["kind"] == "expense":
            k = (r["category"], at[trunc(r["date"], "month")])
            sums[k] = sums.get(k, zero) + r["amount"]
    by_month: dict[str, list[float]] = {}
    for (name, i), v in sums.items():
        by_month.setdefault(name, [0.0] * len(months))[i] = float(v)
    ranked = sorted(by_month.items(), key=lambda kv: (-sum(kv[1]), kv[0]))
    month_totals = [sum(c) for c in zip(*by_month.values(), strict=True)] if by_month else []
    mpair = compare_pair(months, last, "month")
    compared = (
        f"{pname(months[mpair[0]], 'month')} vs {pname(months[mpair[1]], 'month')}"
        if mpair
        else None
    )
    categories = []
    for name, series in ranked:
        value = round(sum(series), 2)
        row = {
            "category": name,
            "value": value,
            "share": round(value / exp * 100, 1) if exp else 0.0,
            "change": None,
            "ratio": None,
            "unusual": False,
        }
        if mpair:
            c, p = mpair
            row["change"] = kchange(series[c], series[p], compared or "", "negative")
            if c >= 2:
                usual = sum(series[:c]) / c
                spent = series[c]
                big = spent >= 0.05 * month_totals[c]
                row["ratio"] = round(spent / usual, 1) if usual else None
                row["unusual"] = big and spent > 0 and spent >= 1.5 * usual
        categories.append(row)

    # ORDER BY amount DESC, date: rows tied on both come back in an order Postgres does not
    # define; row order is assumed.
    order = sorted(recs, key=lambda r: (-r["amount"], r["date"], r["row_number"]))
    largest = order[:5]
    if len(order) > 5 and (order[4]["amount"], order[4]["date"]) == (
        order[5]["amount"],
        order[5]["date"],
    ):
        notes.append(
            "[approx] Largest transactions: rows tied on amount and date at the cut-off; "
            "which one Postgres returns is undefined (row order assumed)."
        )
    expenses = sorted(
        (r for r in recs if r["kind"] == "expense"),
        key=lambda r: (-r["amount"], r["date"], r["row_number"]),
    )
    biggest = expenses[0] if len(expenses) >= 3 else None
    if (
        biggest
        and len(expenses) > 1
        and (expenses[0]["amount"], expenses[0]["date"])
        == (expenses[1]["amount"], expenses[1]["date"])
        and (
            expenses[0]["description"] != expenses[1]["description"]
            or expenses[0]["category"] != expenses[1]["category"]
        )
    ):
        notes.append(
            "[approx] Largest payment insight: two payments tie on amount and date; "
            "Postgres may name either."
        )
    src: dict[str, Decimal] = {}
    for r in recs:
        if r["kind"] == "revenue":
            src[r["category"]] = src.get(r["category"], zero) + r["amount"]
    sources = sorted(((k, float(v)) for k, v in src.items()), key=lambda kv: -kv[1])

    # Insights
    insights: list[dict[str, Any]] = []
    month = compared.split(" vs ")[0] if compared else ""
    for c in sorted((c for c in categories if c["unusual"]), key=lambda c: -(c["ratio"] or 0))[:2]:
        insights.append(
            {
                "tone": "warning",
                "figure": f"{c['ratio']:g}×" if c["ratio"] else "New",
                "title": (
                    f"the usual month's spending on {c['category']} in {month}."
                    if c["ratio"]
                    else f"spending on {c['category']} in {month}, the first in this file."
                ),
                "action": "Review its transactions to confirm they are expected.",
                "category": c["category"],
            }
        )
    iv = next((v for v in views if v["key"] == "month"), dv)
    unit = iv["key"]
    complete = iv["points"][:-1] if iv["partial_to"] else iv["points"]
    losing = [p for p in complete if p["expense"] > p["revenue"]]
    if len(complete) >= 2 and losing:
        top = categories[:2] if net < 0 else []
        insights.append(
            {
                "tone": "negative" if net < 0 else "warning",
                "figure": f"{len(losing)} of {len(complete)}",
                "title": f"complete {unit}s spent more than they earned.",
                "action": (
                    f"Start with the largest costs: {' and '.join(c['category'] for c in top)}."
                    if top
                    else f"Compare those {unit}s in Revenue vs expenses."
                ),
                "category": top[0]["category"] if top else None,
            }
        )
    if len(categories) >= 2 and categories[0]["share"] >= 40.0:
        insights.append(
            {
                "tone": "warning",
                "figure": f"{categories[0]['share']:g}%",
                "title": f"of all spending goes to {categories[0]['category']}.",
                "action": "Check whether this cost can be reduced or renegotiated.",
                "category": categories[0]["category"],
            }
        )
    if biggest and exp:
        amount = float(biggest["amount"])
        share = round(amount / exp * 100, 1)
        if share >= 25.0:
            insights.append(
                {
                    "tone": "warning",
                    "figure": f"{share:g}%",
                    "title": (
                        f"of all spending was one payment: "
                        f"{biggest['description'] or biggest['category']} ({amount:,.2f})."
                    ),
                    "action": "Confirm it is correct and expected.",
                    "category": biggest["category"],
                }
            )
    if len(sources) >= 2 and rev:
        name, amount = sources[0]
        share = round(amount / rev * 100, 1)
        if share >= 70.0:
            insights.append(
                {
                    "tone": "warning",
                    "figure": f"{share:g}%",
                    "title": f"of revenue comes from {name}.",
                    "action": "Losing it would hit results hard: look for other sources.",
                    "category": name,
                }
            )

    d = dashboard_shell("financial")
    d["dates"] = {"field": "date", "first": first.isoformat(), "last": last.isoformat()}
    d["kpis"] = [
        kpi(
            "revenue",
            "Money earned",
            rev,
            "currency",
            change=changes.get("revenue"),
            term="Revenue",
        ),
        kpi(
            "expenses",
            "Money spent",
            exp,
            "currency",
            change=changes.get("expenses"),
            term="Expenses",
        ),
        kpi(
            "net",
            "Profit / loss",
            net,
            "currency",
            change=changes.get("net"),
            term="Net result",
            signed=True,
        ),
        kpi(
            "margin",
            "Profit per 100 earned",
            margin,
            "percent",
            change=changes.get("margin"),
            term="Net margin",
            signed=True,
        ),
    ]
    d["finance"] = {
        "views": views,
        "default_view": default,
        "categories": categories,
        "categories_compared": compared,
        "insights": insights[:5],
    }
    d["table"] = {
        "title": "Largest transactions",
        "subtitle": (
            "The largest amount in the file"
            if len(largest) == 1
            else f"The {len(largest)} largest amounts in the file"
        ),
        "columns": [
            col("date", "Date", "date"),
            col("description", "Description", "text"),
            col("category", "Category", "text"),
            col("kind", "Type", "text"),
            col("amount", "Amount", "currency", True),
        ],
        "rows": [
            {
                "date": r["date"].isoformat(),
                "description": r["description"] or "—",
                "category": r["category"],
                "kind": "Money in" if r["kind"] == "revenue" else "Money out",
                "amount": (num(r["amount"]) or 0.0) * (1 if r["kind"] == "revenue" else -1),
            }
            for r in largest
        ],
        "empty_text": "This report has no transactions.",
    }
    return d


def rate(attended: int, expected: int) -> float | None:
    return round(100 * attended / expected, 1) if expected else None


def attendance_dashboard(recs: list[dict[str, Any]], notes: list[str]) -> dict[str, Any]:
    counts = Counter(r["status"] for r in recs)
    present, late, absent, leave = (counts[s] for s in ("present", "late", "absent", "on_leave"))
    overall = rate(present + late, present + late + absent)
    employees = len({r["employee"] for r in recs})
    first, last = min(r["date"] for r in recs), max(r["date"] for r in recs)
    hours_vals = [r["hours"] for r in recs if r["hours"] is not None]
    hours = sum(hours_vals, Decimal(0)) if hours_vals else None

    b = bucket_for(first, last)
    found: dict[date, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for r in recs:
        f = found[trunc(r["date"], b)]
        f[0] += r["status"] in ("present", "late")
        f[1] += r["status"] != "on_leave"
        f[2] += r["status"] == "absent"
        f[3] += r["status"] == "late"
    ps = periods(first, last, b)
    per = [found.get(s, [0, 0, 0, 0]) for s in ps]
    over_time = [
        {"period": s.isoformat(), "rate": rate(a, e), "absent": ab}
        for s, (a, e, ab, _) in zip(ps, per, strict=True)
    ]
    changes: dict[str, Any] = {}
    pair = compare_pair(ps, last, b)
    if pair:
        (a1, e1, ab1, lt1), (a0, e0, ab0, lt0) = per[pair[0]], per[pair[1]]
        cmp_ = f"{pname(ps[pair[0]], b)} vs {pname(ps[pair[1]], b)}"
        changes = {
            "rate": kchange(rate(a1, e1), rate(a0, e0), cmp_, points=True),
            "absences": kchange(ab1, ab0, cmp_, "negative", absolute=True),
            "late": kchange(lt1, lt0, cmp_, "negative", absolute=True),
        }

    per_emp: dict[str, Counter[str]] = defaultdict(Counter)
    for r in recs:
        per_emp[r["employee"]][r["status"]] += 1
    rows = [
        (
            name,
            c["present"],
            c["late"],
            c["absent"],
            c["on_leave"],
            c["present"] + c["late"],
            c["present"] + c["late"] + c["absent"],
        )
        for name, c in per_emp.items()
    ]
    # Only employees with an absence, lowest exact ratio first.
    ranked = sorted((r for r in rows if r[3] > 0), key=lambda r: (r[5] / r[6], -r[3], r[0]))[:10]
    people = [
        {
            "employee": n,
            "present": pr,
            "late": lt,
            "absent": ab,
            "on_leave": lv,
            "rate": rate(at, ex),
        }
        for n, pr, lt, ab, lv, at, ex in ranked
    ]

    per_day: dict[date, list[int]] = defaultdict(lambda: [0, 0, 0, 0])
    for r in recs:
        per_day[r["date"]][("present", "late", "absent", "on_leave").index(r["status"])] += 1
    days = sorted(per_day.items())
    months = sorted({r["date"].replace(day=1) for r in recs})

    d = dashboard_shell("attendance")
    d["dates"] = {"field": "date", "first": days[0][0].isoformat(), "last": days[-1][0].isoformat()}
    d["calendar"] = {
        "title": "Attendance by day",
        "subtitle": "Each day's attendance rate. Select a day to see who was not present.",
        "months": [m.strftime("%Y-%m") for m in months],
        "days": [
            {
                "date": k.isoformat(),
                "rate": rate(pr + lt, pr + lt + ab),
                "present": pr,
                "late": lt,
                "absent": ab,
                "on_leave": lv,
            }
            for k, (pr, lt, ab, lv) in days
        ],
        "selection": {
            "first": first.isoformat(),
            "last": last.isoformat(),
            "rate": overall,
            "present": present,
            "late": late,
            "absent": absent,
            "on_leave": leave,
            "people": [
                {"employee": n, "absent": ab, "late": lt, "on_leave": lv}
                for n, _, lt, ab, lv, _, _ in sorted(
                    rows, key=lambda r: (-r[3], -r[2], -r[4], r[0])
                )
                if ab or lt or lv
            ],
        },
    }
    d["kpis"] = [
        kpi(
            "attendance_rate",
            "Attendance rate",
            overall,
            "percent",
            hint="Days present or late, divided by the scheduled days. Leave days are not "
            "included.",
            change=changes.get("rate"),
        ),
        kpi("absences", "Absences", absent, "number", change=changes.get("absences")),
        kpi("late", "Late arrivals", late, "number", change=changes.get("late")),
        kpi("hours", "Hours worked", num(hours, 1), "number")
        if hours is not None
        else kpi("employees", "Employees", employees, "number"),
    ]
    d["main_chart"] = {
        "title": "Attendance rate over time",
        "subtitle": f"For each {PLABEL[b].lower().replace(' starting', '')}",
        "kind": "combo",
        "x_key": "period",
        "x_label": PLABEL[b],
        "y_label": "Attendance rate",
        "value_format": "percent",
        "series": [
            {
                "key": "rate",
                "label": "Attendance rate",
                "kind": "line",
                "emphasis": True,
                "mirror": False,
            }
        ],
        "data": over_time,
    }
    labels = {"present": "Present", "absent": "Absent", "late": "Late", "on_leave": "On leave"}
    d["breakdown"] = {
        "title": "Days by status",
        "subtitle": "Share of all recorded days",
        "value_format": "number",
        "items": breakdown(sorted(((labels[s], counts[s]) for s in labels), key=lambda i: -i[1])),
    }
    d["table"] = {
        "title": "Employees with the lowest attendance",
        "subtitle": "Employees who missed a scheduled day, lowest rate first",
        "columns": [
            col("employee", "Employee", "text"),
            col("present", "Present", "number"),
            col("late", "Late", "number"),
            col("absent", "Absent", "number"),
            col("on_leave", "On leave", "number"),
            col("rate", "Attendance rate", "percent"),
        ],
        "rows": people,
        "empty_text": "Every employee attended all their scheduled days.",
    }
    return d


def tasks_are(n: int) -> str:
    return f"{plural(n, 'task')} {'is' if n == 1 else 'are'}"


def health(
    items: list[dict[str, Any]], target: date | None, progress: float | None, today: date
) -> tuple[str, str]:
    open_ = [t for t in items if t["status"] != "done"]
    if not open_:
        return "completed", "All tasks are done."
    late = [t for t in open_ if t["due"] is not None and t["due"] < today]
    if late:
        return "off_track", f"{tasks_are(len(late))} overdue."
    if target is not None and target < today:
        return "off_track", "The target date is in the past and tasks are not done."
    blocked = sum(t["status"] == "blocked" for t in open_)
    if blocked:
        return "at_risk", f"{tasks_are(blocked)} blocked."
    if (
        target is not None
        and (target - today).days <= 14
        and progress is not None
        and progress < 75
    ):
        days = (target - today).days
        when = "today" if days == 0 else f"in {plural(days, 'day')}"
        return "at_risk", f"The target date is {when} and the project is {progress}% complete."
    return "on_track", "No task is overdue or blocked."


def project_dashboard(recs: list[dict[str, Any]], today: date, notes: list[str]) -> dict[str, Any]:
    counts = Counter(r["status"] for r in recs)
    total = len(recs)
    pcts = [r["percent_complete"] for r in recs if r["percent_complete"] is not None]
    avg = Fraction(sum(pcts, Decimal(0))) / len(pcts) if pcts else None
    overdue_recs = [
        r
        for r in recs
        if r["due_date"] is not None and r["due_date"] < today and r["status"] != "done"
    ]
    overdue_rows_set = {r["row_number"] for r in overdue_recs}
    completion = num(avg, 1)
    blocked, done = counts["blocked"], counts["done"]
    if completion is None and total:
        completion = round(100 * done / total, 1)

    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in recs:
        groups[r["project"] if r["project"] is not None else "(No project)"].append(r)
    per_project = []
    sql_progress: dict[str, float | None] = {}
    for name, items in groups.items():
        ps = [r["percent_complete"] for r in items if r["percent_complete"] is not None]
        exact = (
            Fraction(sum(ps, Decimal(0))) / len(ps)
            if ps
            else Fraction(100 * sum(r["status"] == "done" for r in items), len(items))
        )
        sql_progress[name] = num(exact, 1)
        per_project.append(
            (exact, name, len(items), sum(r["row_number"] in overdue_rows_set for r in items))
        )
    per_project.sort(key=lambda x: x[1])  # musl en_US.utf8 collation == code point order
    per_project.sort(key=lambda x: x[0], reverse=True)
    chart = [
        {"project": n, "progress": num(e, 1), "tasks": c, "overdue": od}
        for e, n, c, od in per_project
    ]

    overdue_rows = [
        {
            "task": r["task"] or r["project"] or "—",
            "project": r["project"] or "—",
            "owner": r["owner"] or "—",
            "due_date": r["due_date"].isoformat(),
            "days_overdue": (today - r["due_date"]).days,
        }
        for r in sorted(overdue_recs, key=lambda r: (r["due_date"], r["row_number"]))
    ][:10]

    tasks = [
        {
            "project": r["project"],
            "task": r["task"],
            "owner": r["owner"],
            "status": r["status"],
            "percent": num(r["percent_complete"], 1),
            "due": r["due_date"],
            "row": r["row_number"],
        }
        for r in sorted(recs, key=lambda r: r["row_number"])
    ]
    by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for t in tasks:
        by_project[t["project"] or "(No project)"].append(t)
    projects = []
    for name, items in by_project.items():
        dues = [t["due"] for t in items if t["due"] is not None]
        target = max(dues) if dues else None
        percents = [t["percent"] for t in items if t["percent"] is not None]
        n_done = sum(t["status"] == "done" for t in items)
        progress = (
            round(sum(percents) / len(percents), 1)
            if percents
            else round(100 * n_done / len(items), 1)
        )
        if name in sql_progress and sql_progress[name] != progress:
            notes.append(
                f'Project "{name}": progress is {sql_progress[name]} in "Progress per '
                f'project" (SQL avg of 2-decimal values) but {progress} in the Projects '
                "row (avg of values already rounded to 1 decimal)."
            )
        owners = Counter(t["owner"] for t in items if t["owner"])
        lead = min(owners, key=lambda o: (-owners[o], o)) if owners else None
        h, why = health(items, target, progress, today)
        ordered = sorted(items, key=lambda t: (t["due"] is None, t["due"] or today, t["row"]))
        projects.append(
            {
                "name": name,
                "health": h,
                "reason": why,
                "lead": lead,
                "target_date": target.isoformat() if target else None,
                "progress": progress,
                "done": n_done,
                "total": len(items),
                "tasks": [
                    {
                        "task": t["task"] or name,
                        "owner": t["owner"],
                        "status": t["status"],
                        "percent": t["percent"],
                        "due_date": t["due"].isoformat() if t["due"] else None,
                    }
                    for t in ordered
                ],
            }
        )
    projects.sort(key=lambda r: (r["target_date"] is None, r["target_date"] or "", r["name"]))
    chart_note = "Average percent complete"
    if len(chart) > 15:  # app keeps the 15 worst (health, then rounded progress), stable order
        order = {"off_track": 0, "at_risk": 1, "on_track": 2, "completed": 3}
        hp = {p["name"]: order[p["health"]] for p in projects}
        keep = {
            c["project"]
            for c in sorted(chart, key=lambda c: (hp[c["project"]], c["progress"]))[:15]
        }
        chart = [c for c in chart if c["project"] in keep]
        chart_note += (
            f". The 15 of {len(projects):,} projects that need attention most:"
            " off track first, then the least complete."
        )

    week_end = today + timedelta(days=6 - today.weekday())
    dl: dict[str, list[dict[str, Any]]] = {
        "Overdue": [],
        "This week": [],
        "Next week": [],
        "Later": [],
    }
    for t in sorted(
        (t for t in tasks if t["status"] != "done" and t["due"] is not None),
        key=lambda t: (t["due"], t["row"]),
    ):
        due = t["due"]
        if due > today + timedelta(days=30):
            break
        g = (
            "Overdue"
            if due < today
            else "This week"
            if due <= week_end
            else "Next week"
            if due <= week_end + timedelta(days=7)
            else "Later"
        )
        dl[g].append(
            {
                "task": t["task"] or t["project"] or "—",
                "project": t["project"],
                "owner": t["owner"],
                "due_date": due.isoformat(),
                "status": t["status"],
            }
        )

    labels = {
        "not_started": "Not started",
        "in_progress": "In progress",
        "blocked": "Blocked",
        "done": "Done",
    }
    d = dashboard_shell("project_status")
    d["deadlines"] = {
        "title": "Needs attention",
        "subtitle": "Tasks that are not done: overdue, or due in the next 30 days",
        "groups": [
            {"label": k, "items": v[:10], "more": max(0, len(v) - 10)} for k, v in dl.items() if v
        ],
        "empty_text": "No open task is overdue or due in the next 30 days.",
    }
    d["projects"] = {
        "title": "Projects",
        "subtitle": "Sorted by target date. The target date is the latest due date of its tasks.",
        "rows": projects,
    }
    d["as_of"] = today.isoformat()
    d["kpis"] = [
        kpi(
            "completion",
            "Overall completion",
            completion,
            "percent",
            hint="The average percent complete of the tasks that have a value. If no task has "
            "a value: the share of tasks that are done.",
        ),
        kpi(
            "done",
            "Tasks done",
            done,
            "number",
            hint=f"Of {plural(total, 'task')}: "
            + ", ".join(
                f"{counts[s]} {labels[s].lower()}"
                for s in ("in_progress", "blocked", "not_started")
            )
            + ".",
        ),
        kpi(
            "overdue",
            "Overdue tasks",
            len(overdue_recs),
            "number",
            hint="The due date is in the past and the task is not done.",
        ),
        kpi("blocked", "Blocked tasks", blocked, "number"),
    ]
    d["main_chart"] = {
        "title": "Progress per project",
        "subtitle": chart_note,
        "kind": "bar_horizontal",
        "x_key": "project",
        "x_label": "Project",
        "y_label": "Percent complete",
        "value_format": "percent",
        "series": [
            {
                "key": "progress",
                "label": "Complete",
                "kind": "bar",
                "emphasis": True,
                "mirror": False,
            }
        ],
        "data": chart,
    }
    d["breakdown"] = {
        "title": "Tasks by status",
        "subtitle": "Share of all tasks",
        "value_format": "number",
        "items": breakdown(sorted(((labels[s], counts[s]) for s in labels), key=lambda i: -i[1])),
    }
    d["table"] = {
        "title": "Overdue tasks",
        "subtitle": f"Sorted from the oldest due date, on {today.day} {today:%b %Y}",
        "columns": [
            col("task", "Task", "text"),
            col("project", "Project", "text"),
            col("owner", "Owner", "text"),
            col("due_date", "Due date", "date"),
            col("days_overdue", "Days overdue", "number"),
        ],
        "rows": overdue_rows,
        "empty_text": "No task is overdue.",
    }
    return d


# -------------------------------------------------------------------------------- pipeline
# Exceptions the app's code lets escape, so the file ends FAILED "unexpected error" instead of
# with a readable message.
KNOWN_CRASHES: dict[type, str] = {
    UnicodeDecodeError: "a UTF-16 BOM with an odd byte count (extract._decode does not catch "
    "the decode error).",
    csv.Error: "a CSV field over 131072 chars in the first 50 lines (extract._pick_delimiter "
    "is outside the try that turns csv.Error into 'The CSV file has an incorrect format').",
    OverflowError: "a date cell of 309+ digits becomes float inf and int(inf) raises in "
    "normalize._from_number; rows.Row.get only catches ValueError.",
}


def predict(name: str, data: bytes, today: date) -> dict[str, Any]:
    out: dict[str, Any] = {
        "http_status": 201,
        "status": None,
        "reason": None,
        "report_type": None,
        "headers": None,
        "column_mapping": None,
        "row_count": None,
        "record_count": None,
        "rejected_count": None,
        "records": [],
        "rejected_rows": [],
        "dashboard": None,
    }
    filename = PurePath(name).name[:255]
    if PurePath(filename).suffix.lower() not in (".csv", ".xlsx"):
        return out | {"http_status": 415}
    if len(data) > MAX_UPLOAD_BYTES:
        return out | {"http_status": 413}
    notes: list[str] = []

    def finish(status: str, reason: str | None) -> dict[str, Any]:
        if reason is not None and "\x00" in reason:
            status, reason = (
                "FAILED",
                UNEXPECTED + "(psycopg.DataError) PostgreSQL text "
                "fields cannot contain NUL (0x00) bytes",
            )
            notes.append("[approx] crash reason: the real message continues with SQL text.")
        out.update(status=status, reason=reason)
        if notes:
            out["suspected_bugs"] = notes
        return out

    try:
        try:
            headers, rows = extract(data, notes)
        except ExtractionFailed as exc:
            return finish("FAILED", str(exc))
        except Rejected as exc:
            out.update(headers=[], row_count=0)
            return finish("REJECTED", str(exc))
        if has_nul(headers):
            raise DbError(
                "(psycopg.errors.UntranslatableCharacter) unsupported Unicode escape sequence"
            )
        out.update(headers=headers, row_count=len(rows))
        try:
            t, mapping, _ = classify(headers, rows)
        except Rejected as exc:
            return finish("REJECTED", str(exc))
        out.update(report_type=t, column_mapping=mapping)
        try:
            recs, rejected, profiled = build_records(t, headers, rows, mapping, notes)
        except Rejected as exc:
            return finish("REJECTED", str(exc))
        check_db_write(recs, rejected)
    except DbError as exc:
        notes.append(
            "App crash at a database write: NUL characters or an infinite number are "
            "not checked before Postgres sees them. [approx] the real reason continues "
            "with the SQL text."
        )
        return finish("FAILED", UNEXPECTED + str(exc))
    except Exception as exc:  # the app's catch-all: FAILED with the exception text
        known = KNOWN_CRASHES.get(type(exc))
        notes.append(
            f"App crash, unhandled {type(exc).__name__}: {known}"
            if known
            else f"[oracle] unexpected {type(exc).__name__} predicted as an app crash: "
            + "".join(traceback.format_exception_only(exc)).strip()
        )
        return finish("FAILED", UNEXPECTED + str(exc))

    out.update(
        record_count=len(recs),
        rejected_count=len(rejected),
        records=[record_json(t, r, profiled) for r in recs],
        rejected_rows=rejected,
    )
    out["dashboard"] = (
        financial_dashboard(recs, notes)
        if t == "financial"
        else attendance_dashboard(recs, notes)
        if t == "attendance"
        else project_dashboard(recs, today, notes)
    )
    return finish("DONE", None)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("input_dir", type=Path)
    ap.add_argument("output_dir", type=Path)
    ap.add_argument("--today", type=date.fromisoformat, default=datetime.now(UTC).date())
    args = ap.parse_args()
    csv.field_size_limit(131072)  # the app runs with the default limit
    files = sorted(
        p for p in args.input_dir.rglob("*") if p.is_file() and p.name != "manifest.json"
    )
    outcomes: Counter[str] = Counter()
    for p in files:
        rel = str(p.relative_to(args.input_dir))
        result = {"file": rel} | predict(p.name, p.read_bytes(), args.today)
        dest = args.output_dir / f"{rel}.json"
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_text(json.dumps(result, indent=1, ensure_ascii=False))
        outcomes[result["status"] or f"HTTP {result['http_status']}"] += 1
        if any(n.startswith("[oracle]") for n in result.get("suspected_bugs", [])):
            print(f"warning: {rel}: oracle predicted a crash, check it", file=sys.stderr)
    print(
        json.dumps(
            {"files": len(files), "today": args.today.isoformat(), "outcomes": dict(outcomes)},
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
