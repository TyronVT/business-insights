"""Generate a large stress/correctness corpus in /samples/bulk, with the intended outcome of
every file in samples/bulk/manifest.json.

The outcome is worked out from how each file is built, never by running app code: this script
does not import `app.*`. The rules it follows are the ones in README ("Extraction", "Saving",
"Assumptions") and in each type's fields.py / build.py. Where a rule looks questionable the
manifest still follows it and the entry carries a "note".

About 100 files per report type (financial, attendance, project_status) and about 30 in
invalid/. Fixed seeds and fixed XLSX zip timestamps: reruns produce byte-identical files.

Run: cd backend && uv run python scripts/make_bulk.py
"""

import csv
import io
import json
import math
import random
import re
import shutil
import unicodedata
import zipfile
from collections import Counter
from datetime import date, datetime, time, timedelta
from decimal import Decimal
from pathlib import Path

import openpyxl
from make_realistic import CITIES, CLIENTS, STAFF
from openpyxl.cell import WriteOnlyCell

OUT = Path(__file__).resolve().parents[2] / "samples" / "bulk"
TODAY = date(2026, 11, 27)
EXCEL_EPOCH = date(1899, 12, 30)
MAX_UPLOAD = 10 * 1024 * 1024  # app/core/config.py MAX_UPLOAD_BYTES
CENT = Decimal("0.01")
MANIFEST: list[dict] = []

# fmt: off
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December"]
# fmt: on
WEEKDAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
# fmt: off
FIRST = ["Aoife", "Daniel", "Priya", "Seán", "Hannah", "Liam", "Mei", "Grace", "Tomás", "Ciarán",
         "Oleksandr", "Niamh", "Patrick", "Andrei", "Kevin", "Joanna", "Darragh", "Rachel",
         "Mohammed", "Emma", "Fionn", "Sophie", "James", "Isabel", "Conor", "Zara", "Luca", "Ravi",
         "Ellen", "Marcus", "Katie", "José", "Zoë", "François", "Søren", "Małgorzata", "Chloé",
         "Björn", "Ana", "Lucía", "Mateo", "Yuki", "Wei", "Fatima", "Olusegun", "Ingrid", "Dmitri",
         "Amélie", "Jürgen", "Nguyễn"]
# fmt: on
# fmt: off
LAST = ["Byrne", "Okafor", "Nair", "Murphy", "Kowalski", "Doherty", "Chen", "Adeyemi", "Ruiz",
        "Walsh", "Bondar", "Kelly", "Nolan", "Popescu", "Brennan", "Wiśniewska", "Quinn",
        "Fitzgerald", "Al-Rashid", "Clarke", "Gallagher", "Martin", "O'Connor", "Ferreira", "Lynch",
        "Ahmed", "Bianchi", "Sharma", "Moriarty", "Johnson", "Duffy", "Müller", "Brontë", "Lefèvre",
        "Ødegaard", "Nowak", "Dubois", "Andersson", "García", "Fernández", "Silva", "Tanaka",
        "Zhang", "Hassan", "Adebayo", "Larsen", "Ivanov", "Rousseau", "Schäfer", "Ní Bhriain"]
# fmt: on
# fmt: off
DEPTS = ["Customer Support", "Warehouse", "Finance", "Sales", "IT", "Operations", "HR", "Marketing",
         "Legal", "Facilities"]
# fmt: on
TRANSLIT = {"Ł": "L", "ł": "l", "–": "-", "—": "-", "’": "'", "‘": "'"}


# --- Writing files ----------------------------------------------------------------------------

CSV_VARIANTS = {
    "utf8": {},
    "utf8-bom": {"encoding": "utf-8-sig"},
    "utf8-crlf": {"newline": "\r\n"},
    "cp1252-semicolon": {"encoding": "cp1252", "delimiter": ";", "newline": "\r\n"},
    "utf8-tab": {"delimiter": "\t"},
    "utf8-pipe": {"delimiter": "|"},
    "latin1": {"encoding": "latin-1"},
    "utf16-tab": {"encoding": "utf-16", "delimiter": "\t", "newline": "\r\n"},
    "utf8-quoteall": {"quoting": csv.QUOTE_ALL},
    "utf8-semicolon-bom": {"encoding": "utf-8-sig", "delimiter": ";"},
    "utf8-cr": {"newline": "\r"},
}
# fmt: off
CONTAINERS = ["utf8", "xlsx-typed", "utf8-bom", "cp1252-semicolon", "utf8-crlf", "utf8-tab",
              "xlsx-text", "utf8-pipe", "latin1", "utf16-tab", "utf8-quoteall", "xlsx-typed",
              "utf8-semicolon-bom"]
# fmt: on
# fmt: off
UNICODE_SAFE = {"utf8", "utf8-bom", "utf8-crlf", "utf8-tab", "utf8-pipe", "utf16-tab",
                "utf8-quoteall", "utf8-semicolon-bom", "utf8-cr", "xlsx-typed", "xlsx-text"}
# fmt: on


def fit(text: str, encoding: str) -> str:
    """Characters the encoding lacks become plain letters. Only names and descriptions ever need
    this; a value that decides an outcome (a status, a currency sign) raises instead."""
    try:
        text.encode(encoding)
        return text
    except UnicodeEncodeError:
        pass
    out = []
    for ch in text:
        try:
            ch.encode(encoding)
        except UnicodeEncodeError:
            ch = TRANSLIT.get(ch) or "".join(
                c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c)
            )
            ch.encode(encoding)
        out.append(ch)
    return "".join(out)


def csv_text(rows: list[list], variant: str = "utf8") -> str:
    opts = {"delimiter": ",", "newline": "\n", "quoting": csv.QUOTE_MINIMAL} | CSV_VARIANTS[variant]
    buf = io.StringIO()
    writer = csv.writer(
        buf, delimiter=opts["delimiter"], lineterminator=opts["newline"], quoting=opts["quoting"]
    )
    writer.writerows(rows)
    return buf.getvalue()


def encode_text(text: str, variant: str = "utf8") -> bytes:
    encoding = CSV_VARIANTS[variant].get("encoding", "utf-8")
    if encoding == "utf-16":
        return b"\xff\xfe" + text.encode("utf-16-le")
    return fit(text, encoding).encode(encoding)


def csv_bytes(rows: list[list], variant: str = "utf8") -> bytes:
    return encode_text(csv_text(rows, variant), variant)


def stable_zip(data: bytes) -> bytes:
    """openpyxl stamps the current time into the zip entries and docProps; pin both."""
    src = zipfile.ZipFile(io.BytesIO(data))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as dst:
        for info in src.infolist():
            body = src.read(info.filename)
            if info.filename == "docProps/core.xml":
                body = re.sub(rb"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", b"2026-11-27T09:00:00Z", body)
            entry = zipfile.ZipInfo(info.filename, date_time=(2026, 11, 27, 9, 0, 0))
            dst.writestr(entry, body, compress_type=zipfile.ZIP_DEFLATED)
    return out.getvalue()


def xlsx_bytes(
    sheets: list[tuple[str, list[list]]], formats: dict[int, str] | None = None
) -> bytes:
    """`formats` maps a column index to an Excel number format for numeric cells."""
    wb = openpyxl.Workbook(write_only=True)
    for title, rows in sheets:
        ws = wb.create_sheet(title)
        for row in rows:
            cells = []
            for i, value in enumerate(row):
                fmt = (formats or {}).get(i)
                if fmt and isinstance(value, int | float) and not isinstance(value, bool):
                    cell = WriteOnlyCell(ws, value=value)
                    cell.number_format = fmt
                    value = cell
                cells.append(value)
            ws.append(cells)
    buf = io.BytesIO()
    wb.save(buf)
    return stable_zip(buf.getvalue())


def encode(container: str, rows: list[list], formats=None, more_sheets=()) -> tuple[bytes, str]:
    if container.startswith("xlsx"):
        return xlsx_bytes([("Sheet1", rows), *more_sheets], formats), ".xlsx"
    return csv_bytes(rows, container), ".csv"


def save(
    path: str,
    data: bytes,
    description: str,
    family: str,
    *,
    status: str | None = "DONE",
    report_type: str | None = None,
    records: int | None = None,
    rejected: int | None = None,
    totals: dict | None = None,
    http: int = 201,
    note: str | None = None,
) -> None:
    if http == 201:
        assert len(data) <= MAX_UPLOAD, f"{path} is {len(data)} bytes, over the upload limit"
    else:
        assert http in (413, 415) and status is None
    if http == 413:
        assert len(data) > MAX_UPLOAD
    if status == "DONE":
        report_type = report_type or path.split("/")[0]
        assert records and records > 0 and rejected is not None, path
    target = OUT / path
    assert not target.exists(), f"duplicate file name {path}"
    target.write_bytes(data)
    entry = {
        "file": path,
        "family": family,
        "description": description,
        "expect": {
            "http_status": http,
            "status": status,
            "report_type": report_type,
            "record_count": records,
            "rejected_count": rejected,
            "totals": totals,
        },
    }
    if note:
        entry["note"] = note
    MANIFEST.append(entry)


def save_done(
    path_stem: str,
    container: str,
    rows: list[list],
    res: dict,
    description: str,
    family: str,
    formats=None,
    more_sheets=(),
    note=None,
) -> None:
    data, ext = encode(container, rows, formats, more_sheets)
    bad = f"; bad rows {dict(sorted(res['bad'].items()))}" if res["bad"] else ""
    save(
        path_stem + ext,
        data,
        f"{description} [{container}, {len(rows)} lines{bad}]",
        family,
        records=res["records"],
        rejected=res["rejected"],
        totals=res["totals"],
        note=note,
    )


def result(records: int, bad: Counter, totals: dict) -> dict:
    return {"records": records, "rejected": sum(bad.values()), "bad": bad, "totals": totals}


def add_rejected(res: dict, reason: str, n: int = 1) -> dict:
    res["bad"][reason] += n
    res["rejected"] += n
    return res


# --- Cell formats -----------------------------------------------------------------------------

# fmt: off
CSV_DATES = ["iso", "dmy", "mdy", "d_mon_y", "mon_d_y", "dmy_dot", "ymd_slash", "serial_text",
             "yyyymmdd", "iso_dt", "d_month_y", "dmy2", "dmy_dash", "iso_tz"]
# fmt: on
XLSX_DATES = ["cell", "cell_dt", "cell_serial", "cell", "iso", "dmy"]
# fmt: off
MIXED_DATES = ["iso", "d_mon_y", "mon_d_y", "serial_text", "yyyymmdd", "iso_dt", "d_month_y",
               "ymd_slash"]
# fmt: on
# fmt: off
CSV_AMOUNTS = ["plain", "thousands", "dollar", "paren", "trailing", "euro", "code", "swiss",
               "space_comma", "nbsp_comma"]
# fmt: on
XLSX_AMOUNTS = ["num_fmt", "num", "num_fmt", "plain"]
NUMERIC = {"num", "num_fmt"}
MIXED_NEGATIVES = ["paren", "trailing", "dollar", "plain", "code", "euro"]
# fmt: off
CURRENCY_FORMATS = ['"$"#,##0.00', '#,##0.00 "€"', "#,##0.00;[Red](#,##0.00)",
                    '_-"£"* #,##0.00_-;-"£"* #,##0.00_-;_-"£"* "-"??_-;_-@_-']
# fmt: on


def fmt_date(d: date, style: str, rng: random.Random):
    mon, month = MONTHS[d.month - 1][:3], MONTHS[d.month - 1]
    match style:
        case "mixed":
            return fmt_date(d, rng.choice(MIXED_DATES), rng)
        case "iso":
            return d.isoformat()
        case "dmy":
            return f"{d:%d/%m/%Y}"
        case "mdy":
            return f"{d:%m/%d/%Y}"
        case "dmy_dot":
            return f"{d:%d.%m.%Y}"
        case "dmy_dash":
            return f"{d:%d-%m-%Y}"
        case "dmy2":
            return f"{d:%d/%m/%y}"
        case "ymd_slash":
            return f"{d:%Y/%m/%d}"
        case "d_mon_y":
            return f"{d.day} {mon} {d.year}"
        case "mon_d_y":
            return f"{mon} {d.day}, {d.year}"
        case "d_month_y":
            return f"{d.day:02d} {month} {d.year}"
        case "serial_text":
            return str((d - EXCEL_EPOCH).days)
        case "yyyymmdd":
            return f"{d:%Y%m%d}"
        case "iso_dt":
            return f"{d.isoformat()} {rng.randint(7, 18):02d}:{rng.randint(0, 59):02d}:00"
        case "iso_tz":
            return f"{d.isoformat()}T{rng.randint(7, 18):02d}:{rng.randint(0, 59):02d}:00Z"
        case "cell":
            return d
        case "cell_dt":
            return datetime(d.year, d.month, d.day, rng.randint(7, 18), rng.randint(0, 59))
        case "cell_serial":
            return (d - EXCEL_EPOCH).days
    raise ValueError(style)


def bad_date(style: str, rng: random.Random) -> str:
    # The impossible date matches the column's day/month order, so the app's per-column
    # day-first detection is not flipped by the bad value itself.
    impossible = {
        "dmy": "30/02/2026",
        "dmy_dot": "30.02.2026",
        "dmy_dash": "30-02-2026",
        "dmy2": "30/02/26",
        "mdy": "02/30/2026",
    }.get(style, "2026-02-30")
    return rng.choice(
        ["N/A", "TBD", "", "2026-13-01", "yesterday", "#REF!", impossible, impossible]
    )


def euro(a: Decimal, thousands: str = ".") -> str:
    return f"{a:,.2f}".replace(",", "X").replace(".", ",").replace("X", thousands)


def fmt_amount(x: Decimal, style: str, rng: random.Random | None = None):
    sign, a = ("-" if x < 0 else ""), abs(x)
    match style:
        case "mixed_negative":
            assert rng
            return fmt_amount(x, rng.choice(MIXED_NEGATIVES))
        case "multi_ccy":
            assert rng
            code = rng.choice(["USD", "GBP", "EUR", "CAD", "AUD", "CHF"])
            return f"{sign}{euro(a)} €" if code == "EUR" else f"{code} {x:,.2f}"
        case "plain":
            return f"{x:.2f}"
        case "thousands":
            return f"{x:,.2f}"
        case "dollar":
            return f"{sign}${a:,.2f}"
        case "paren":
            return f"({a:,.2f})" if x < 0 else f"{a:,.2f}"
        case "trailing":
            return f"{a:.2f}-" if x < 0 else f"{a:.2f}"
        case "euro":
            return f"{sign}{euro(a)} €"
        case "code":
            return f"EUR {x:,.2f}"
        case "swiss":
            return f"{x:,.2f}".replace(",", "'")
        case "space_comma":
            return sign + euro(a, " ")
        case "nbsp_comma":
            return sign + euro(a, "\u00a0")
        case "num" | "num_fmt":
            return float(x)
    raise ValueError(style)


def fmt_hours(h: Decimal, style: str):
    short = f"{h.normalize():f}"
    return {
        "plain": f"{h:.2f}",
        "short": short,
        "comma": short.replace(".", ","),
        "cell": float(h),
    }[style]


def fmt_pct(p: int, style: str, rng: random.Random | None = None):
    if style == "mixed_frac":  # "45%" text next to 0.45 numbers: both mean 45
        assert rng
        style = rng.choice(["sign", "frac_cell"])
    return {
        "sign": f"{p}%",
        "sign_space": f"{p} %",
        "int": str(p),
        "dec": f"{p}.0",
        "frac_text": f"{p / 100:g}",
        "frac_cell": p / 100,
        "int_cell": p,
    }[style]


def mixed_case(rng: random.Random, label: str) -> str:
    return rng.choice([label.upper(), label.lower(), label.title(), f" {label} ", label])


def spoil(rng: random.Random, rows: list[dict], rate: float, kinds: list[str]) -> None:
    """Mark about `rate` of the rows bad, always leaving at least one good row."""
    n = len(rows)
    k = 0 if not rate else min(n - 1, max(1 if n >= 2 else 0, round(n * rate)))
    for i in rng.sample(range(n), k):
        rows[i]["bad"] = rng.choice(kinds)


def widen(rng: random.Random, header: list, rows: list[list], columns: dict[str, list]) -> None:
    """Append unrelated columns (header -> pool of values) to a table, in place."""
    header += list(columns)
    for row in rows:
        row += [rng.choice(pool) for pool in columns.values()]


def reorder(header: list, rows: list[list], order: list[str]) -> tuple[list, list[list]]:
    idx = [header.index(h) for h in order] + [i for i, h in enumerate(header) if h not in order]
    return [header[i] for i in idx], [[r[i] for i in idx] for r in rows]


def date_range(rng: random.Random, max_days: int = 1100) -> tuple[date, date]:
    span = int(math.exp(rng.uniform(math.log(20), math.log(max_days))))
    end = TODAY - timedelta(rng.randint(1, 400))
    return end - timedelta(span), end


# fmt: off
SIZE_PLAN = ["tiny", "medium", "small", "tiny", "medium", "medium", "tiny", "small", "medium",
             "medium"]
# fmt: on
BAD_RATES = [0, 0.03, 0.08, 0, 0.01, 0.05, 0.15, 0.02]


def matrix_size(rng: random.Random, i: int) -> int:
    kind = SIZE_PLAN[i % len(SIZE_PLAN)]
    if kind == "tiny":
        return rng.randint(1, 5)
    if kind == "small":
        return rng.randint(6, 49)
    return int(math.exp(rng.uniform(math.log(50), math.log(2000))))


def title_rows(*lines: str) -> list[list]:
    return [[line] for line in lines] + [[]]


# --- Financial --------------------------------------------------------------------------------

# (category, weight, median amount, spread, counterparties, descriptions)
EXPENSE_CATS = [
    (
        "Meals and entertainment",
        10,
        48,
        0.6,
        ["Pret A Manger", "The Winding Stair", "Deliveroo", "Starbucks"],
        ["Client lunch", 'Lunch at "Etto", Merrion Row', "Team breakfast", "Working dinner"],
    ),
    (
        "Travel",
        9,
        210,
        0.8,
        ["Aer Lingus", "Ryanair", "Premier Inn", "Uber", "Irish Rail", "Hertz"],
        [
            "Flight to {city}",
            "Hotel, {nights} nights in {city}",
            "Taxi to airport",
            "Rail fare to {city}",
            "Car hire",
        ],
    ),
    (
        "Software",
        9,
        95,
        1.0,
        ["Microsoft", "Atlassian", "Slack", "Adobe", "Zoom", "AWS", "Google Workspace", "Xero"],
        ["{vendor} subscription", "{vendor} annual licence", "{vendor} usage, {month}"],
    ),
    (
        "Office supplies",
        7,
        55,
        0.7,
        ["Viking Direct", "Staples", "Amazon Business"],
        ["Stationery", "Printer toner", "Desk chairs", "Kitchen supplies"],
    ),
    (
        "Bank charges",
        6,
        14,
        0.5,
        ["AIB", "Bank of Ireland", "Stripe"],
        ["Card fees", "Account fee", "FX charge", "Payment processing fees"],
    ),
    (
        "Utilities",
        4,
        380,
        0.4,
        ["Electric Ireland", "Eir Business", "Vodafone", "Uisce Éireann"],
        ["Electricity, {month}", "Broadband", "Mobile phones", "Water rates"],
    ),
    (
        "Marketing",
        4,
        850,
        0.9,
        ["Google Ireland", "LinkedIn Ireland", "Meta Platforms", "Print Bureau"],
        ["Search ads", "Sponsored content", "Social ads", "Brochure print run"],
    ),
    (
        "Professional fees",
        3,
        1400,
        0.7,
        ["Doyle Hart Accountants", "Mason Hayes & Curran", "KPMG"],
        ["Bookkeeping, {month}", "Legal review", "Tax advice", "Audit fee"],
    ),
    (
        "Equipment",
        2,
        1100,
        1.0,
        ["Apple Ireland", "Dell", "Lenovo"],
        ["Laptop", "Monitors", "Docking stations", "Server"],
    ),
    (
        "Cost of goods",
        6,
        620,
        1.1,
        ["Bewley's Wholesale", "Musgrave", "Sysco"],
        ["Stock purchase", "Raw materials", "Packaging"],
    ),
    (
        "Repairs and maintenance",
        2,
        320,
        0.9,
        ["FixIt Services", "Kone Lifts", "BrightClean"],
        ["Boiler service", "Lift maintenance", "Window repair"],
    ),
    (
        "Insurance",
        1,
        2100,
        0.5,
        ["Allianz", "AXA", "Zurich"],
        ["Professional indemnity", "Public liability", "Fleet insurance"],
    ),
    (
        "Rent",
        1,
        6500,
        0.3,
        ["Quayside Properties", "Hibernia REIT"],
        ["Office rent, {month}", "Warehouse lease"],
    ),
    ("Salaries", 1, 48000, 0.5, ["Payroll"], ["Payroll {month}"]),
    (
        "Training",
        2,
        450,
        0.8,
        ["Udemy Business", "Coursera", "IMI"],
        ["Course fees", "Conference ticket", "Certification exam"],
    ),
]
REVENUE_CATS = [
    ("Sales", 12, 380, 1.2, CLIENTS, ["Invoice INV-{n}", "Card settlement", "Online order #{n}"]),
    ("Consulting fees", 4, 7800, 0.6, CLIENTS, ["INV-{n} {phase}"]),
    (
        "Subscriptions",
        6,
        49,
        0.8,
        ["Stripe payout"],
        ["Monthly subscriptions", "Annual plan renewal"],
    ),
    ("Retainers", 2, 4500, 0.4, CLIENTS, ["Monthly advisory retainer, {month}"]),
    ("Interest", 1, 55, 0.7, ["AIB"], ["Deposit interest"]),
    ("Grants", 0.3, 15000, 0.5, ["Enterprise Ireland"], ["Innovation grant tranche"]),
]
# fmt: off
PHASES = ["Discovery phase", "Process review", "Delivery sprint", "Data strategy",
          "Change management"]
# fmt: on
# fmt: off
ACCENTED_MERCHANTS = ["Café Müller", "Crème de la Crème Pâtisserie", "Brasserie Côte", "Señor Taco",
                      "Ålesund Fisk", "Bäckerei Schäfer", "Pâtisserie Valérie"]
# fmt: on

FIN_HEADERS = [
    {
        "date": "Date",
        "kind": "Type",
        "amount": "Amount",
        "category": "Category",
        "description": "Description",
    },
    {
        "date": "Transaction Date",
        "kind": "Transaction Type",
        "amount": "Amount ($)",
        "category": "Account",
        "description": "Memo",
    },
    {
        "date": "Posting Date",
        "kind": "Dr/Cr",
        "amount": "Amt",
        "category": "GL Account",
        "description": "Narrative",
    },
    {
        "date": "Txn Date",
        "kind": "Txn Type",
        "amount": "Transaction Amount",
        "category": "Ledger Account",
        "description": "Details",
    },
    {
        "date": " DATE ",
        "kind": "TYPE",
        "amount": "AMOUNT",
        "category": "CATEGORY",
        "description": "DESCRIPTION",
    },
    {
        "date": "value_date",
        "kind": "entry_type",
        "amount": "net_amount",
        "category": "cost_center",
        "description": "particulars",
    },
    {
        "date": "InvoiceDate",
        "kind": "Direction",
        "amount": "Amount (EUR)",
        "category": "Expense Category",
        "description": "Notes",
    },
    {
        "date": "Payment Date",
        "kind": "Income/Expense",
        "amount": "Amount USD",
        "category": "Cost Centre",
        "description": "Desc",
    },
    {
        "date": "Entry Date",
        "kind": "Kind",
        "amount": "Value",
        "category": "Class",
        "description": "Detail",
    },
]
FIN_SPLIT = [
    ("Credit", "Debit"),
    ("Money In", "Money Out"),
    ("Revenue", "Expense"),
    ("Deposits", "Withdrawals"),
    ("Receipts", "Payments"),
    ("Inflow", "Outflow"),
    ("Income", "Expenses"),
    ("Sales", "Costs"),
    ("Credits", "Debits"),
    ("CR", "DR"),
]
FIN_LABELS = [
    ("Revenue", "Expense"),
    ("Income", "Expense"),
    ("Credit", "Debit"),
    ("CR", "DR"),
    ("Sale", "Purchase"),
    ("Deposit", "Withdrawal"),
    ("Receipt", "Payment"),
    ("income", "expense"),
    ("INCOME", "EXPENSE"),
    ("In", "Out"),
    ("Inflow", "Outflow"),
    ("Money In", "Money Out"),
    ("Sales", "Cost"),
    ("Earnings", "Bill"),
]
FIN_EXTRAS = {
    "reference": "Reference",
    "counterparty": "Counterparty",
    "method": "Payment Method",
    "currency": "Currency",
    "vat": "VAT",
    "department": "Department",
    "balance": "Balance",
    "invoice": "Invoice No",
}
FIN_FIELDS = {
    "typed": ["date", "kind", "amount", "category", "description"],
    "signed": ["date", "amount", "category", "description"],
    "split": ["date", "category", "description", "revenue", "expense"],
}
FIN_BAD = {
    "typed": ["date", "amount", "kind", "too_large"],
    "signed": ["date", "amount", "too_large"],
    "split": ["date", "amount", "both", "neither", "too_large"],
}
BAD_AMOUNTS = ["n/a", "TBC", "12abc", "", "#VALUE!", "1e3", "12.34.56", "USD"]
BAD_KINDS = ["Transfer", "Journal", "Adjustment", "?", "Refund", "Opening balance"]
FIN_TITLE = title_rows(
    "Northwind Trading Ltd – General ledger export",
    "Period: rolling 12 months, generated 27 Nov 2026 by finance.bot",
)
WEIGHTS = {id(c): [x[1] for x in c] for c in (EXPENSE_CATS, REVENUE_CATS)}


def fin_txns(rng: random.Random, n: int, start: date, end: date, refunds: float = 0.0):
    """Lots of small transactions, a few large ones; ~30% revenue; few on weekends."""
    span = max(0, (end - start).days)
    out = []
    for _ in range(n):
        d = start + timedelta(rng.randint(0, span))
        if d.weekday() >= 5 and rng.random() < 0.8:
            d -= timedelta(d.weekday() - 4)
        revenue = rng.random() < 0.3
        cats = REVENUE_CATS if revenue else EXPENSE_CATS
        cat, _, median, sigma, parties, descs = rng.choices(cats, weights=WEIGHTS[id(cats)])[0]
        amount = Decimal(f"{max(0.5, median * math.exp(sigma * rng.gauss(0, 1))):.2f}")
        party = rng.choice(parties)
        desc = rng.choice(descs).format(
            city=rng.choice(CITIES),
            vendor=party,
            n=rng.randint(1000, 9999),
            month=MONTHS[d.month - 1],
            phase=rng.choice(PHASES),
            nights=rng.randint(1, 4),
        )
        if rng.random() < refunds:
            amount = -amount
            desc = ("Refund: " if revenue else "Credit note: ") + desc
        out.append(
            {
                "date": d,
                "kind": "revenue" if revenue else "expense",
                "amount": amount,
                "category": cat,
                "description": desc,
                "party": party,
                "ref": f"TX{rng.randint(100000, 999999)}",
            }
        )
    out.sort(key=lambda t: t["date"])
    return out


def fin_outcome(t: dict, shown: Decimal, mode: str, kind_cell) -> tuple[str, Decimal]:
    """README "Financial direction": a type column decides and the amount is made positive;
    without one the sign decides; split columns decide and keep the sign."""
    if mode == "split":
        return t["kind"], t["amount"]
    if mode == "typed" and kind_cell is not None:
        return t["kind"], abs(shown)
    return ("expense", -shown) if shown < 0 else ("revenue", shown)


def fin_totals(totals: dict) -> dict:
    r, e = totals["revenue"].quantize(CENT), totals["expense"].quantize(CENT)
    return {"revenue": float(r), "expense": float(e), "net": float(r - e)}


def fin_table(
    rng: random.Random,
    txns: list[dict],
    mode: str = "typed",
    headers=0,
    labels: int = 0,
    split: int = 0,
    date_style: str = "iso",
    amount_style: str = "plain",
    extras=(),
    shuffle: bool = False,
    zero_fill: bool = False,
    mixed: bool = False,
    typed_signed: bool = False,
):
    names = (FIN_HEADERS[headers] if isinstance(headers, int) else headers) | FIN_EXTRAS
    names = names | dict(zip(("revenue", "expense"), FIN_SPLIT[split], strict=True))
    fields = FIN_FIELDS[mode] + list(extras)
    if shuffle:
        rng.shuffle(fields)
    rev_label, exp_label = FIN_LABELS[labels]
    totals = {"revenue": Decimal(0), "expense": Decimal(0)}
    bad: Counter = Counter()
    rows, balance = [], Decimal("25000.00")
    for t in txns:
        reason, amount = t.get("bad"), t["amount"]
        signed = amount if t["kind"] == "revenue" else -amount
        shown = signed if mode == "signed" or (mode == "typed" and typed_signed) else amount
        if t.get("unsigned"):
            shown = abs(amount)
        c = {
            "category": None if rng.random() < 0.02 else t["category"],
            "description": None if rng.random() < 0.03 else t["description"],
            "date": bad_date(date_style, rng)
            if reason == "date"
            else fmt_date(t["date"], date_style, rng),
        }
        if reason == "too_large":
            value = 1e15 if amount_style in NUMERIC else "1000000000000000.00"
        elif reason == "amount":
            value = rng.choice([v for v in BAD_AMOUNTS if v or mode != "split"])
        elif reason == "unicode_minus":  # U+2212 is not an ASCII minus
            value = f"\u2212{abs(shown):.2f}"
        elif reason == "narrow_nbsp":  # U+202F thousands separator (French locale)
            value = euro(abs(shown) + 1000, "\u202f")
        elif reason == "unknown_ccy":
            value = f"SEK {abs(shown):,.2f}"
        else:
            value = fmt_amount(shown, amount_style, rng)
        if mode == "split":
            side, other = (
                ("revenue", "expense") if t["kind"] == "revenue" else ("expense", "revenue")
            )
            c[side] = value
            c[other] = fmt_amount(Decimal("0.00"), amount_style, rng) if zero_fill else None
            if reason == "both":
                c[other] = fmt_amount(Decimal(f"{rng.uniform(5, 500):.2f}"), amount_style, rng)
            if reason == "neither":
                c[side] = c[other] = None
        else:
            c["amount"] = value
        if mode == "typed":
            label = rev_label if t["kind"] == "revenue" else exp_label
            c["kind"] = (
                rng.choice(BAD_KINDS)
                if reason == "kind"
                else None
                if t.get("blank_kind")
                else mixed_case(rng, label)
                if mixed
                else label
            )
        balance += signed
        c |= {
            "reference": t["ref"],
            "counterparty": t["party"],
            "method": rng.choice(["Card", "Bank transfer", "Direct debit", "Cash", "Cheque"]),
            "currency": "EUR",
            "vat": f"{abs(amount) * Decimal('0.23'):.2f}",
            "department": rng.choice(DEPTS),
            "balance": fmt_amount(balance, amount_style, rng),
            "invoice": f"INV-{rng.randint(10000, 99999)}" if t["kind"] == "revenue" else None,
        }
        rows.append([c.get(f) for f in fields])
        if reason:
            bad[reason] += 1
            continue
        kind, value = fin_outcome(t, shown, mode, c.get("kind"))
        totals[kind] += value
    header = [names[f] for f in fields]
    return header, rows, result(len(txns) - sum(bad.values()), bad, fin_totals(totals))


def money_formats(header: list, rng: random.Random, style: str) -> dict | None:
    if style != "num_fmt":
        return None
    money = {
        "Amount",
        "Amt",
        "Amount ($)",
        "Transaction Amount",
        "AMOUNT",
        "net_amount",
        "Amount (EUR)",
        "Amount USD",
        "Value",
        "Balance",
    } | {h for p in FIN_SPLIT for h in p}
    return {i: rng.choice(CURRENCY_FORMATS) for i, h in enumerate(header) if h in money}


def financial_matrix(count: int) -> None:
    """The format matrix: each file a different mix of container, amount mode, header wording,
    date and amount style, labels, extras, column order, size and bad-row rate."""
    for i in range(count):
        rng = random.Random(f"financial-matrix-{i}")
        container = CONTAINERS[i % len(CONTAINERS)]
        typed_cells = container == "xlsx-typed"
        mode = ("typed", "signed", "split")[i % 3]
        dates, amounts = (XLSX_DATES, XLSX_AMOUNTS) if typed_cells else (CSV_DATES, CSV_AMOUNTS)
        date_style, amount_style = dates[(i * 5) % len(dates)], amounts[(i * 7) % len(amounts)]
        if amount_style == "euro" and container == "latin1":
            amount_style = "code"  # latin-1 has no euro sign
        n = matrix_size(rng, i)
        txns = fin_txns(rng, n, *date_range(rng), refunds=0.02 if mode != "typed" else 0)
        spoil(rng, txns, BAD_RATES[i % len(BAD_RATES)], FIN_BAD[mode])
        opts = {
            "mode": mode,
            "headers": (i * 2) % len(FIN_HEADERS),
            "labels": (i * 11) % len(FIN_LABELS),
            "split": i % len(FIN_SPLIT),
            "date_style": date_style,
            "amount_style": amount_style,
            "extras": rng.sample(sorted(FIN_EXTRAS), [0, 0, 1, 2, 4][i % 5]),
            "shuffle": i % 4 == 3,
            "zero_fill": mode == "split" and i % 5 == 0,
            "mixed": i % 6 == 1,
            "typed_signed": mode == "typed" and i % 4 == 1,
        }
        header, rows, res = fin_table(rng, txns, **opts)
        title = n >= 50 and i % 4 == 1
        table = (FIN_TITLE if title else []) + [header, *rows]
        flags = [k for k in ("shuffle", "zero_fill", "mixed", "typed_signed") if opts[k]]
        flags += ["title rows"] if title else []
        desc = (
            f"{mode} amounts ({amount_style}), dates {date_style}, headers "
            f"{[h.strip() for h in header]}, flags {flags}"
        )
        save_done(
            f"financial/m{i:02d}_{container}_{mode}_{n}rows",
            container,
            table,
            res,
            desc,
            "financial/matrix",
            money_formats(header, rng, amount_style),
        )


def fin_base(
    seed: str,
    n: int,
    mode: str = "typed",
    rate: float = 0.0,
    refunds: float = 0.0,
    kinds: list[str] | None = None,
):
    rng = random.Random(f"financial-{seed}")
    txns = fin_txns(rng, n, *date_range(rng), refunds=refunds)
    spoil(rng, txns, rate, kinds or FIN_BAD[mode])
    return rng, txns


def financial_specials() -> None:
    """Structural edges that the matrix cannot express."""
    fam = "financial/special"

    rng, txns = fin_base("title-footer", 240, rate=0.02)
    header, rows, res = fin_table(rng, txns, date_style="cell", amount_style="num_fmt")
    col = "ABCDE"[header.index("Amount")]
    total = [None] * len(header)
    total[header.index("Description")] = "Total"
    total[header.index("Amount")] = f"=SUM({col}6:{col}{5 + len(rows)})"
    table = [
        ["Kestrel Engineering Ltd"],
        ["General ledger – detail report"],
        ["Period: see rows below"],
        [],
        header,
        *rows,
        [],
        total,
        ["Prepared by Finance on 27/11/2026"],
    ]
    save_done(
        "financial/s_title_rows_and_footer_total",
        "xlsx-typed",
        table,
        add_rejected(res, "footer rows (formula total, prepared-by line)", 2),
        "Three title rows above the header; a SUM formula total row (no cached value, so "
        "read as empty) and a 'Prepared by' line below the data, both rejected",
        fam,
        money_formats(header, rng, "num_fmt"),
    )

    rng, txns = fin_base("multi-sheet", 320, rate=0.03)
    header, rows, res = fin_table(rng, txns, headers=1, date_style="cell", amount_style="num")
    notes = [["These figures are unaudited."], ["Contact: finance@northwind.example"]]
    lookup = [["Category", "Budget"], *[[c[0], 1000 * (i + 1)] for i, c in enumerate(EXPENSE_CATS)]]
    save_done(
        "financial/s_multi_sheet_data_first",
        "xlsx-typed",
        [header, *rows],
        res,
        "Data on the first sheet; 'Notes' and 'Lookup' sheets follow and are ignored",
        fam,
        more_sheets=[("Notes", notes), ("Lookup", lookup)],
    )

    rng, txns = fin_base("empty-first-sheet", 150, mode="signed")
    header, rows, res = fin_table(
        rng, txns, mode="signed", date_style="cell_dt", amount_style="num"
    )
    data = xlsx_bytes([("Cover", [[None, None], ["   "], []]), ("Data", [header, *rows])])
    save(
        "financial/s_blank_first_sheet_data_second.xlsx",
        data,
        "First sheet 'Cover' has only blank/whitespace cells; data on the second sheet",
        fam,
        records=res["records"],
        rejected=res["rejected"],
        totals=res["totals"],
    )

    rng, txns = fin_base("offset", 90, mode="split", refunds=0.03)
    header, rows, res = fin_table(
        rng, txns, mode="split", split=0, date_style="cell", amount_style="num"
    )
    table = [[]] * 4 + [[None, None, *r] for r in [header, *rows]]
    save_done(
        "financial/s_table_offset_C5",
        "xlsx-typed",
        table,
        res,
        "Table starts at C5: four blank rows and two blank columns before it",
        fam,
    )

    rng, txns = fin_base("blank-rows-cols", 180, rate=0.03)
    header, rows, res = fin_table(rng, txns, date_style="dmy", amount_style="thousands")
    header.insert(2, "")
    table = [header]
    for r in rows:
        table.append(r[:2] + [None] + r[2:])
        if rng.random() < 0.08:
            table.append(rng.choice([[], [None] * len(header), ["", " ", ""]]))
    save_done(
        "financial/s_blank_rows_and_empty_column",
        "utf8",
        table,
        res,
        "Blank lines and ',,,,' rows between data; an unnamed empty column in the middle",
        fam,
    )

    rng, txns = fin_base("dup-amount", 60, mode="signed")
    header, rows, res = fin_table(rng, txns, mode="signed", amount_style="paren")
    i = header.index("Amount")
    table = [header[:i] + ["Amount"] + header[i:]] + [r[:i] + [None] + r[i:] for r in rows]
    save_done(
        "financial/s_duplicate_amount_first_empty",
        "utf8",
        table,
        res,
        "Two 'Amount' columns; the first is empty, so the second (with values) is used",
        fam,
    )

    rng, txns = fin_base("dup-desc", 45)
    header, rows, res = fin_table(rng, txns, headers=0)
    widen(rng, header, rows, {"Description": ["see attachment", "approved", "per contract"]})
    save_done(
        "financial/s_duplicate_description_columns",
        "utf8-crlf",
        [header, *rows],
        res,
        "Two 'Description' columns, both filled; the first is used, the copy ignored",
        fam,
    )

    rng, txns = fin_base("multiline", 120, rate=0.02)
    for t in txns:
        if rng.random() < 0.15:
            t["description"] += f'\nApproved by {rng.choice(FIRST)} ("ok, pay")'
    header, rows, res = fin_table(rng, txns, headers=3, amount_style="thousands")
    save_done(
        "financial/s_quoted_multiline_fields",
        "utf8-crlf",
        [header, *rows],
        res,
        "Quoted fields with embedded commas, doubled quotes and line breaks",
        fam,
    )

    rng, txns = fin_base("cr-only", 75, mode="signed")
    header, rows, res = fin_table(rng, txns, mode="signed", date_style="mdy")
    save_done(
        "financial/s_cr_only_line_endings",
        "utf8-cr",
        [header, *rows],
        res,
        "Classic Mac line endings (CR only), month-first dates",
        fam,
    )

    rng, txns = fin_base("split-refunds", 400, mode="split", refunds=0.08, rate=0.02)
    header, rows, res = fin_table(
        rng,
        txns,
        mode="split",
        split=2,
        date_style="cell",
        amount_style="num_fmt",
        extras=["balance"],
    )
    save_done(
        "financial/s_split_refunds_negative",
        "xlsx-typed",
        [header, *rows],
        res,
        "Revenue/Expense columns with ~8% negative values (refunds, credit notes); "
        "the sign is kept, so they reduce their side",
        fam,
        money_formats(header, rng, "num_fmt"),
    )

    rng, txns = fin_base("typed-refunds", 300, refunds=0.08)
    header, rows, res = fin_table(rng, txns, labels=1, amount_style="plain")
    save_done(
        "financial/s_type_column_negative_refunds",
        "utf8",
        [header, *rows],
        res,
        "Type column plus negative refund amounts",
        fam,
        note="README rule: with a type column the amount is made positive, so a refund "
        "written as Income -50 counts as +50 income. Totals follow that rule.",
    )

    rng, txns = fin_base(
        "negative-styles", 200, mode="signed", rate=0.04, kinds=["unicode_minus", "narrow_nbsp"]
    )
    header, rows, res = fin_table(rng, txns, mode="signed", amount_style="mixed_negative")
    save_done(
        "financial/s_signed_mixed_negative_styles",
        "utf8",
        [header, *rows],
        res,
        "One signed column mixing (1,234.56), 1234.56-, -$1,234.56, EUR -1,234.56 and "
        "-1.234,56 €; a few rows use U+2212 minus or U+202F thousands separators",
        fam,
        note="U+2212 minus and U+202F narrow no-break space are not handled by "
        "parse_number, so those rows are expected rejected.",
    )

    rng, txns = fin_base("blank-type", 160)
    for t in txns:
        if rng.random() < 0.1:
            t["blank_kind"] = True
            t["unsigned"] = t["kind"] == "expense" and rng.random() < 0.3
    header, rows, res = fin_table(rng, txns, labels=0, typed_signed=True)
    save_done(
        "financial/s_blank_type_falls_back_to_sign",
        "utf8",
        [header, *rows],
        res,
        "Type column with expenses also negative; ~10% of type cells blank, some of those "
        "with an unsigned expense amount",
        fam,
        note="Blank type -> sign decides, so an unsigned expense with a blank type counts "
        "as revenue. Totals follow that rule.",
    )

    rng, txns = fin_base("multi-ccy", 140, mode="signed", rate=0.03, kinds=["unknown_ccy"])
    header, rows, res = fin_table(
        rng, txns, mode="signed", amount_style="multi_ccy", extras=["reference"]
    )
    save_done(
        "financial/s_mixed_currency_codes",
        "utf8-bom",
        [header, *rows],
        res,
        "Each amount carries its own currency (USD, GBP, CAD, AUD, CHF, EUR with €); "
        "a few rows in SEK",
        fam,
        note="Currencies are stripped and summed together; SEK is not in the app's "
        "currency list, so SEK rows are expected rejected.",
    )

    rng = random.Random("financial-monthly")
    rows, rev, exp = [], Decimal(0), Decimal(0)
    for m in range(24):
        y, mo = 2025 + m // 12, m % 12 + 1
        for cat, *_ in REVENUE_CATS[:3]:
            v = Decimal(f"{rng.uniform(8000, 60000):.2f}")
            rows.append([f"{MONTHS[mo - 1][:3]} {y}", cat, float(v), None])
            rev += v
        for cat, *_ in EXPENSE_CATS[:8]:
            v = Decimal(f"{rng.uniform(300, 25000):.2f}")
            rows.append([f"{MONTHS[mo - 1][:3]} {y}", cat, None, float(v)])
            exp += v
    res = result(len(rows), Counter(), fin_totals({"revenue": rev, "expense": exp}))
    save_done(
        "financial/s_monthly_summary_month_text",
        "xlsx-typed",
        [["Month", "Category", "Revenue", "Expenses"], *rows],
        res,
        "Monthly P&L in long format; 'Jan 2025' month text becomes the 1st of the month",
        fam,
    )

    for seed, desc, opts in [
        ("serial-text", "Excel serial day numbers as text in a CSV", {"date_style": "serial_text"}),
        ("two-digit-year", "Two-digit years (15/03/26), day-first", {"date_style": "dmy2"}),
        (
            "mixed-dates",
            "One date column mixing ISO, '15 Mar 2026', 'Mar 15, 2026', serials, "
            "20260315, ISO datetimes and 2026/03/15",
            {"date_style": "mixed"},
        ),
        ("dr-cr", "Dr/Cr column with CR/DR values", {"headers": 2, "labels": 3}),
        (
            "datetimes-currency",
            "Datetime cells with time of day, accounting number formats",
            {"date_style": "cell_dt", "amount_style": "num_fmt"},
        ),
    ]:
        rng, txns = fin_base(seed, rng.randint(40, 400), rate=0.02)
        header, rows, res = fin_table(rng, txns, **opts)
        container = "xlsx-typed" if opts.get("date_style") == "cell_dt" else "utf8"
        save_done(
            f"financial/s_{seed.replace('-', '_')}",
            container,
            [header, *rows],
            res,
            desc,
            fam,
            money_formats(header, rng, opts.get("amount_style", "")),
        )

    rng, txns = fin_base("ambiguous-ddmm", 80)
    for t in txns:
        t["date"] = t["date"].replace(day=min(t["date"].day, 12))
    header, rows, res = fin_table(rng, txns, date_style="dmy")
    save_done(
        "financial/s_ambiguous_ddmm_days_up_to_12",
        "utf8",
        [header, *rows],
        res,
        "Written day-first (dd/mm/yyyy) but no day is above 12",
        fam,
        note="No telling value in the column, so the app reads the dates month-first "
        "(README assumption). Counts and totals are unaffected; dates differ.",
    )

    rng, txns = fin_base("typos", 70)
    typo = {
        "date": "Trnsaction Date",
        "kind": "Tpye",
        "amount": "Ammount",
        "category": "Catgory",
        "description": "Descripton",
    }
    header, rows, res = fin_table(rng, txns, headers=typo)
    save_done(
        "financial/s_header_typos",
        "utf8",
        [header, *rows],
        res,
        "Misspelt headers; 'Tpye' is too far from any synonym, so the type column is "
        "found from its revenue/expense values instead",
        fam,
    )

    rng, txns = fin_base("whitespace-headers", 55)
    odd = {
        "date": "  TRANSACTION   DATE ",
        "kind": "TxnType",
        "amount": "amount\t",
        "category": "Category ",
        "description": "  memo",
    }
    header, rows, res = fin_table(rng, txns, headers=odd, mixed=True)
    save_done(
        "financial/s_header_whitespace_camelcase",
        "utf8",
        [header, *rows],
        res,
        "Headers with odd spacing, a tab, camelCase; type values in mixed case/padding",
        fam,
    )

    rng, txns = fin_base("many-extras", 500, rate=0.02)
    header, rows, res = fin_table(
        rng, txns, headers=1, date_style="cell", amount_style="num", extras=sorted(FIN_EXTRAS)
    )
    widen(
        rng,
        header,
        rows,
        {
            "Approved By": FIRST,
            "Entered By": FIRST,
            "Cheque No": [None, "004512", "004513"],
            "Batch": ["B1", "B2", "B3"],
            "Region": ["EMEA", "APAC", "AMER"],
            "Branch": ["Dublin", "Cork", "Galway"],
            "Tax Code": ["T1", "T0", "EX"],
            "Fiscal Year": [2025, 2026],
            "Quarter": ["Q1", "Q2", "Q3", "Q4"],
            "Vendor ID": ["V-100", "V-200", None],
            "Customer ID": ["C-1", "C-2", None],
            "Cleared": ["Yes", "No"],
        },
    )
    save_done(
        "financial/s_many_extra_columns",
        "xlsx-typed",
        [header, *rows],
        res,
        "Twenty unrelated columns around the five mapped ones",
        fam,
    )

    rng, txns = fin_base("bank-latin1", 260, mode="split", refunds=0.01)
    for t in txns:
        if t["kind"] == "expense" and rng.random() < 0.4:
            t["description"] = f"Card payment {rng.choice(ACCENTED_MERCHANTS)}"
    header, rows, res = fin_table(
        rng, txns, mode="split", split=1, date_style="dmy", extras=["balance"]
    )
    save_done(
        "financial/s_bank_statement_latin1",
        "latin1",
        [header, *rows],
        res,
        "Bank statement: Money In / Money Out / Balance, Latin-1 accented merchants",
        fam,
    )

    rng, txns = fin_base("zero-fill", 130, mode="split", rate=0.03)
    header, rows, res = fin_table(rng, txns, mode="split", split=0, zero_fill=True)
    save_done(
        "financial/s_split_zero_filled",
        "utf8",
        [header, *rows],
        res,
        "Debit/Credit columns where the unused side is 0.00 instead of blank",
        fam,
    )

    rng, txns = fin_base("repeated-header", 210, rate=0.01)
    header, rows, res = fin_table(rng, txns)
    table, inserted = [header], 0
    for k, r in enumerate(rows, start=1):
        table.append(r)
        if k % 50 == 0:
            table += [[f"Page {k // 50} of {len(rows) // 50 + 1}"], header]
            inserted += 2
    save_done(
        "financial/s_repeated_header_and_page_rows",
        "utf8",
        table,
        add_rejected(res, "repeated header / page line", inserted),
        "Print-style export: header repeated and a 'Page n of m' line every 50 rows",
        fam,
    )

    rng, txns = fin_base("unterminated", 40)
    for t in txns:  # no quotes or commas after the break, so nothing closes the open quote
        t["description"] = re.sub(r"[\",]", "", t["description"])
    k = 25
    plain, rows_a, res = fin_table(rng, txns[:k], amount_style="plain")
    _, rows_b, _ = fin_table(rng, txns[k:], amount_style="plain")
    header, rows_a = reorder(plain, rows_a, ["Date", "Category", "Description"])
    _, rows_b = reorder(plain, rows_b, ["Date", "Category", "Description"])
    broken = rows_b[0][:2] + ['"' + (rows_b[0][2] or "")] + rows_b[0][3:]
    text = (
        csv_text([header, *rows_a])
        + ",".join(str(c or "") for c in broken)
        + "\n"
        + csv_text(rows_b[1:])
    )
    save(
        "financial/s_unterminated_quote.csv",
        encode_text(text),
        f"Row {k + 2} opens a quote that is never closed, so the rest of the file is one cell",
        fam,
        records=res["records"],
        rejected=1,
        totals=res["totals"],
        note="Python's csv reader (non-strict) folds everything after the open quote into "
        "that row's description; its Type/Amount are then empty, so one rejected row.",
    )


def financial_large() -> None:
    fam = "financial/large"
    for seed, n, container, opts, rate in [
        ("100k", 100_000, "utf8", {"mode": "signed"}, 0.002),
        (
            "50k-euro",
            50_000,
            "cp1252-semicolon",
            {"date_style": "dmy_dot", "amount_style": "euro", "labels": 1},
            0.005,
        ),
        (
            "25k-split",
            25_000,
            "xlsx-typed",
            {"mode": "split", "date_style": "cell", "amount_style": "num_fmt"},
            0.003,
        ),
        (
            "30k-quoted",
            30_000,
            "utf8-quoteall",
            {"extras": ["reference", "counterparty"], "headers": 3},
            0.01,
        ),
    ]:
        mode = opts.get("mode", "typed")
        rng = random.Random(f"financial-large-{seed}")
        txns = fin_txns(rng, n, date(2023, 1, 1), date(2026, 11, 26), refunds=0.01)
        spoil(rng, txns, rate, FIN_BAD[mode])
        header, rows, res = fin_table(rng, txns, **opts)
        save_done(
            f"financial/l_{seed}_{n}rows",
            container,
            [header, *rows],
            res,
            f"Large file, {mode} amounts, {opts}",
            fam,
            money_formats(header, rng, opts.get("amount_style", "")),
        )


def financial_rejected() -> None:
    fam = "financial/rejected"
    rng = random.Random("financial-rejected")
    txns = fin_txns(rng, 30, date(2026, 1, 1), date(2026, 6, 30))

    def table(**opts):
        return fin_table(rng, [dict(t) for t in txns], **opts)

    header, rows, _ = table()
    save(
        "financial/r_header_only.csv",
        csv_bytes([header]),
        "Header row, no data rows",
        fam,
        status="REJECTED",
    )
    save(
        "financial/r_header_only_with_titles.xlsx",
        xlsx_bytes([("Sheet1", FIN_TITLE + [header] + [[], []])]),
        "Two title rows and a header, then nothing",
        fam,
        status="REJECTED",
    )
    save(
        "financial/r_blank_lines_after_header.csv",
        csv_bytes([header, [], [None] * 5, ["", " ", "", "", ""], []]),
        "Header followed only by blank and whitespace rows",
        fam,
        status="REJECTED",
    )

    no_amount = [[r[0], r[1], r[3], r[4]] for r in rows]
    save(
        "financial/r_missing_amount_column.csv",
        csv_bytes([["Date", "Type", "Category", "Description"], *no_amount]),
        "Date/Type/Category/Description but no amount or revenue/expense columns",
        fam,
        status="REJECTED",
        report_type="financial",
    )
    save(
        "financial/r_missing_date_column.xlsx",
        xlsx_bytes([("Sheet1", [header[1:], *[r[1:] for r in rows]])]),
        "Type/Amount/Category/Description but no date column",
        fam,
        status="REJECTED",
        report_type="financial",
    )

    for name, desc, kinds, opts in [
        (
            "all_dates_invalid",
            "Every date is unusable (N/A, TBD, 2026-02-30, blank…)",
            ["date"],
            {},
        ),
        (
            "all_amounts_invalid",
            "Every amount is unusable (n/a, TBC, #VALUE!, 12abc…)",
            ["amount"],
            {},
        ),
        ("all_types_unknown", "Every type is Transfer/Journal/Adjustment/Refund", ["kind"], {}),
        (
            "all_amounts_too_large",
            "Every amount is 1e15 (over the app's maximum)",
            ["too_large"],
            {},
        ),
        (
            "split_both_sides_filled",
            "Debit and Credit both filled on every row",
            ["both"],
            {"mode": "split"},
        ),
        (
            "split_both_sides_blank",
            "Debit and Credit both blank on every row",
            ["neither"],
            {"mode": "split"},
        ),
    ]:
        bad = [dict(t, bad=rng.choice(kinds)) for t in txns]
        header, rows, _ = fin_table(rng, bad, **opts)
        save(
            f"financial/r_{name}.csv",
            csv_bytes([header, *rows]),
            desc,
            fam,
            status="REJECTED",
            report_type="financial",
        )

    summary = [
        ["Metric", "Value"],
        ["Total revenue", 182340.5],
        ["Total expenses", 140220.1],
        ["Net", 42120.4],
    ]
    header, rows, _ = table(date_style="cell", amount_style="num")
    save(
        "financial/r_summary_sheet_first.xlsx",
        xlsx_bytes([("Summary", summary), ("Transactions", [header, *rows])]),
        "A 'Summary' sheet (Metric/Value) comes before the transactions sheet",
        fam,
        status="REJECTED",
        report_type="financial",
        note="Only the first non-empty sheet is read (README). 'Value' alone scores exactly "
        "3.0 for financial, then the date column is missing.",
    )

    german = [["Datum", "Buchungstext", "Kategorie", "Betrag"]] + [
        [f"{t['date']:%d.%m.%Y}", t["description"], t["category"], euro(t["amount"])] for t in txns
    ]
    save(
        "financial/r_german_headers.csv",
        csv_bytes(german, "utf8-semicolon-bom"),
        "German bank export (Datum/Buchungstext/Kategorie/Betrag); headers not recognised",
        fam,
        status="REJECTED",
    )

    wide = [["Category", *[f"{MONTHS[m][:3]} 2026" for m in range(6)]]] + [
        [c[0], *[round(rng.uniform(100, 9000), 2) for _ in range(6)]] for c in EXPENSE_CATS
    ]
    save(
        "financial/r_wide_pnl_months_as_columns.xlsx",
        xlsx_bytes([("P&L", wide)]),
        "Wide P&L: one row per category, one column per month; no date/amount column",
        fam,
        status="REJECTED",
    )

    dash = [["Date", "Description", "Money Out", "Money In"]] + [
        [
            t["date"].isoformat(),
            t["description"],
            f"{t['amount']:.2f}" if t["kind"] == "expense" else "-",
            f"{t['amount']:.2f}" if t["kind"] == "revenue" else "-",
        ]
        for t in txns
    ]
    save(
        "financial/r_split_dash_for_zero.csv",
        csv_bytes(dash),
        "Accounting export that writes '-' in the unused Money In/Out cell on every row",
        fam,
        status="REJECTED",
        report_type="financial",
        note="parse_number rejects a lone '-', so every row fails. Arguably '-' means 0.",
    )

    period = [["Period", "Account", "Description", "Amount"]] + [
        [f"FY26 P{t['date'].month:02d}", t["category"], t["description"], f"{t['amount']:.2f}"]
        for t in txns
    ]
    save(
        "financial/r_period_codes_not_dates.csv",
        csv_bytes(period),
        "ERP export with fiscal period codes ('FY26 P03') as its only date-like column",
        fam,
        status="REJECTED",
        report_type="financial",
        note="'Period' is a date synonym; 'FY26 P03' has no 4-digit year, so every row fails.",
    )

    header, rows, _ = table(date_style="cell", amount_style="num")
    whole = xlsx_bytes([("Sheet1", [header, *rows])])
    save(
        "financial/r_truncated_workbook.xlsx",
        whole[: len(whole) * 6 // 10],
        "A valid workbook cut off at 60% of its bytes",
        fam,
        status="FAILED",
    )
    header, rows, _ = table()
    save(
        "financial/r_utf16_without_bom.csv",
        csv_text([header, *rows]).encode("utf-16-le"),
        "UTF-16 text with no byte-order mark",
        fam,
        status="FAILED",
        note="NUL bytes without a BOM are treated as binary (README).",
    )


# --- Attendance -------------------------------------------------------------------------------

ATT_HEADERS = [
    {"employee": "Employee", "date": "Date", "status": "Status", "hours": "Hours Worked"},
    {"employee": "Employee Name", "date": "Work Date", "status": "Attendance", "hours": "Hours"},
    {"employee": "Name", "date": "Day", "status": "Presence", "hours": "Hrs"},
    {
        "employee": "Staff Name",
        "date": "Shift Date",
        "status": "Attendance Status",
        "hours": "Total Hours",
    },
    {"employee": "EMP NAME", "date": "ATTENDANCE DATE", "status": "STATUS", "hours": "HRS WORKED"},
    {
        "employee": "full_name",
        "date": "working_date",
        "status": "attendance_status",
        "hours": "worked_hours",
    },
    {"employee": "Worker", "date": "Date", "status": "Status", "hours": "Duration"},
    {"employee": "TeamMember", "date": "WorkDate", "status": "Status", "hours": "TimeWorked"},
    {"employee": "Staff Member", "date": "Date", "status": "Attendance", "hours": "Working Hours"},
]
ATT_LABELS = [
    {
        "present": ["Present"],
        "absent": ["Absent"],
        "late": ["Late"],
        "on_leave": ["On Leave", "Sick Leave", "Annual Leave", "Vacation"],
    },
    {"present": ["P"], "absent": ["A"], "late": ["L"], "on_leave": ["Leave", "Sick"]},
    {
        "present": ["present", "remote", "WFH"],
        "absent": ["absent", "no show"],
        "late": ["late", "tardy"],
        "on_leave": ["pto", "holiday", "sick"],
    },
    {
        "present": ["PRESENT", "IN"],
        "absent": ["ABSENT", "AWOL"],
        "late": ["LATE"],
        "on_leave": ["OOO", "OUT OF OFFICE"],
    },
    {"present": ["Yes", "Y"], "absent": ["No", "N"], "late": ["Late"], "on_leave": ["Day Off"]},
    {
        "present": ["✓", "✔"],
        "absent": ["Absent"],
        "late": ["Late arrival"],
        "on_leave": ["Annual leave"],
    },
    {
        "present": ["On time", "Checked in"],
        "absent": ["Unexcused", "Missing"],
        "late": ["Delayed"],
        "on_leave": ["Maternity Leave", "Bereavement", "Personal Leave"],
    },
    {
        "present": ["Present"],
        "absent": ["Absent"],
        "late": ["Late"],
        "on_leave": ["On-Leave", "on_leave", "ON LEAVE"],
    },
]
CHECKMARK_LABELS = 5
ATT_EXTRAS = {
    "emp_id": "Employee ID",
    "dept": "Department",
    "clock_in": "Clock In",
    "clock_out": "Clock Out",
    "weekday": "Weekday",
    "notes": "Notes",
    "location": "Location",
    "manager": "Manager",
    "shift": "Shift",
}
ATT_FIELDS = {
    "status_hours": ["employee", "date", "status", "hours"],
    "status": ["employee", "date", "status"],
    "hours": ["employee", "date", "hours"],
    "some_blank": ["employee", "date", "status", "hours"],
}
ATT_BAD = {
    "status_hours": ["status", "date", "employee", "hours", "both_blank"],
    "status": ["status", "date", "employee", "status_blank"],
    "hours": ["date", "employee", "hours", "hours_blank"],
    "some_blank": ["status", "date", "employee", "hours", "both_blank"],
}
# fmt: off
BAD_ATT_STATUS = ["Half Day", "Excused", "Training", "TBC", "??", "Comp Off", "Suspended",
                  "Jury Duty"]
# fmt: on
BAD_HOURS = ["25", "-2", "8:30", "abc", "8h", "7.5 hrs", "26.5"]
ATT_TITLE = title_rows(
    "Operations – daily attendance register", "Source: badge system export, 27 Nov 2026"
)
# fmt: off
NOTES = ["Doctor's appointment", "Left early, approved", "Badge not working", "Covering front desk",
         "Training day offsite"]
# fmt: on


def quarter(x: float) -> Decimal:
    return Decimal(round(x * 4) / 4).quantize(CENT)


def att_people(rng: random.Random, n: int) -> list[dict]:
    pool = [(name, dept) for dept, names in STAFF.items() for name in names]
    rng.shuffle(pool)
    people, seen = [], set()
    while len(people) < n:
        name, dept = (
            pool.pop()
            if pool and rng.random() < 0.5
            else (f"{rng.choice(FIRST)} {rng.choice(LAST)}", rng.choice(DEPTS))
        )
        if name in seen:
            continue
        seen.add(name)
        people.append(
            {
                "name": name,
                "id": f"E{1001 + len(people)}",
                "dept": dept,
                "late": rng.choice([0.01, 0.02, 0.03, 0.06, 0.11]),
                "sick": rng.choice([0.005, 0.01, 0.02, 0.035]),
                "absent": rng.choice([0.005, 0.01, 0.02, 0.04]),
                "leave": set(),
            }
        )
    return people


def att_rows(rng: random.Random, n: int, weekend_rate: float = 0.15) -> list[dict]:
    """Person-days: mostly present, some late, a little absence, leave in blocks; warehouse staff
    sometimes work Saturdays and Sundays."""
    people = att_people(rng, max(1, min(400, round(math.sqrt(n) / 1.6))))
    days = math.ceil(n / len(people) * 7 / 5) + 10
    start = TODAY - timedelta(days + rng.randint(0, 300))
    calendar = [start + timedelta(k) for k in range(days)]
    workdays = [d for d in calendar if d.weekday() < 5]
    for p in people:
        for _ in range(rng.choice([0, 1, 1, 2])):
            s = rng.randrange(max(1, len(workdays) - 5))
            p["leave"].update(workdays[s : s + rng.randint(1, 5)])
    recs: list[dict] = []
    for d in calendar:
        for p in people:
            if d.weekday() >= 5 and not (p["dept"] == "Warehouse" and rng.random() < weekend_rate):
                continue
            recs.append(att_day(rng, p, d))
        if len(recs) >= n:
            break
    assert len(recs) >= n
    return recs[:n]


def att_day(rng: random.Random, p: dict, d: date) -> dict:
    start = 7 if p["dept"] == "Warehouse" else 9
    if d in p["leave"] or rng.random() < p["sick"]:
        status, hours = "on_leave", Decimal("0.00")
    elif rng.random() < p["absent"]:
        status, hours = "absent", Decimal("0.00")
    elif rng.random() < p["late"]:
        status, hours = "late", quarter(rng.uniform(6.0, 7.75))
    else:
        status, hours = "present", quarter(rng.uniform(7.25, 9.5))
    mins = rng.randint(12, 75) if status == "late" else -rng.randint(0, 14)
    clock_in = None
    if hours:
        t_in = datetime(2000, 1, 1, start) + timedelta(minutes=mins)
        clock_in = t_in.strftime("%H:%M")
        clock_out = (t_in + timedelta(hours=float(hours) + 0.5)).strftime("%H:%M")
    return {
        "employee": p["name"],
        "id": p["id"],
        "dept": p["dept"],
        "date": d,
        "status": status,
        "hours": hours,
        "clock_in": clock_in,
        "clock_out": clock_out if hours else None,
    }


def att_table(
    rng: random.Random,
    recs: list[dict],
    mode: str = "status_hours",
    headers=0,
    labels: int = 0,
    date_style: str = "iso",
    hours_style: str = "short",
    extras=(),
    shuffle: bool = False,
    fields=None,
):
    names = (ATT_HEADERS[headers] if isinstance(headers, int) else headers) | ATT_EXTRAS
    fields = list(fields or ATT_FIELDS[mode] + list(extras))
    if shuffle:
        rng.shuffle(fields)
    counts = Counter({"present": 0, "absent": 0, "late": 0, "on_leave": 0})
    hours_total, bad, rows = Decimal(0), Counter(), []
    for r in recs:
        reason, status, hours = r.get("bad"), r["status"], r["hours"]
        c = {
            "employee": None if reason == "employee" else r["employee"],
            "date": bad_date(date_style, rng)
            if reason == "date"
            else fmt_date(r["date"], date_style, rng),
        }
        blank_status = (
            mode == "some_blank" and status in ("present", "absent") and rng.random() < 0.15
        )
        if "status" in fields:
            c["status"] = (
                rng.choice(BAD_ATT_STATUS)
                if reason == "status"
                else None
                if reason in ("status_blank", "both_blank") or blank_status
                else rng.choice(ATT_LABELS[labels][status])
            )
        if "hours" in fields:
            leave_blank = status == "on_leave" and mode != "hours" and rng.random() < 0.5
            c["hours"] = (
                rng.choice(BAD_HOURS)
                if reason == "hours"
                else None
                if reason in ("hours_blank", "both_blank") or leave_blank
                else fmt_hours(hours, hours_style)
            )
        c |= {
            "emp_id": None if reason == "employee" else r["id"],
            "dept": r["dept"],
            "clock_in": r["clock_in"],
            "clock_out": r["clock_out"],
            "weekday": WEEKDAYS[r["date"].weekday()],
            "notes": rng.choice(NOTES) if rng.random() < 0.05 else None,
            "location": rng.choice(["Dublin HQ", "Cork DC", "Remote", "Galway"]),
            "manager": rng.choice(["Rachel Fitzgerald", "Marcus Johnson", "Niamh Kelly"]),
            "shift": rng.choice(["Day", "Night", "Early", "Swing"]),
        }
        rows.append([c.get(f) for f in fields])
        if reason:
            bad[reason] += 1
            continue
        if c.get("status") is None:  # build.py: no status -> hours > 0 present, else absent
            status = "present" if hours > 0 else "absent"
        counts[status] += 1
        if c.get("hours") is not None:
            hours_total += hours
    totals = dict(counts) | {"hours": float(hours_total) if "hours" in fields else None}
    header = [names[f] for f in fields]
    return header, rows, result(len(recs) - sum(bad.values()), bad, totals)


def attendance_matrix(count: int) -> None:
    for i in range(count):
        rng = random.Random(f"attendance-matrix-{i}")
        container = CONTAINERS[i % len(CONTAINERS)]
        typed_cells = container == "xlsx-typed"
        mode = ("status_hours", "status", "hours", "some_blank")[i % 4]
        dates = XLSX_DATES if typed_cells else CSV_DATES
        date_style = dates[(i * 5) % len(dates)]
        hours_style = "cell" if typed_cells else ("short", "plain", "comma")[i % 3]
        labels = (i * 3) % len(ATT_LABELS)
        if labels == CHECKMARK_LABELS and container not in UNICODE_SAFE:
            labels += 1
        n = matrix_size(rng, i)
        recs = att_rows(rng, n)
        spoil(rng, recs, BAD_RATES[i % len(BAD_RATES)], ATT_BAD[mode])
        opts = {
            "mode": mode,
            "headers": (i * 2) % len(ATT_HEADERS),
            "labels": labels,
            "date_style": date_style,
            "hours_style": hours_style,
            "extras": rng.sample(sorted(ATT_EXTRAS), [0, 1, 0, 2, 3][i % 5]),
            "shuffle": i % 4 == 3,
        }
        if ATT_HEADERS[opts["headers"]]["date"] == "Day" and "weekday" in opts["extras"]:
            opts["extras"].remove("weekday")
        header, rows, res = att_table(rng, recs, **opts)
        title = n >= 50 and i % 4 == 1
        table = (ATT_TITLE if title else []) + [header, *rows]
        desc = (
            f"{mode}, labels set {labels}, dates {date_style}, hours {hours_style}, headers "
            f"{header}, shuffled={opts['shuffle']}, title rows={title}"
        )
        save_done(
            f"attendance/m{i:02d}_{container}_{mode}_{n}rows",
            container,
            table,
            res,
            desc,
            "attendance/matrix",
        )


def att_base(
    seed: str,
    n: int,
    mode: str = "status_hours",
    rate: float = 0.0,
    kinds: list[str] | None = None,
    weekend_rate: float = 0.15,
):
    rng = random.Random(f"attendance-{seed}")
    recs = att_rows(rng, n, weekend_rate)
    spoil(rng, recs, rate, kinds or ATT_BAD[mode])
    return rng, recs


def attendance_specials() -> None:
    fam = "attendance/special"

    rng, recs = att_base("dept-groups", 400, rate=0.02)
    recs.sort(key=lambda r: (r["dept"], r["date"], r["employee"]))
    header, rows, res = att_table(rng, recs, date_style="cell", hours_style="cell")
    table, groups, last = ATT_TITLE + [header], 0, None
    for r, row in zip(recs, rows, strict=True):
        if r["dept"] != last:
            table.append([f"Department: {r['dept']}"])
            groups, last = groups + 1, r["dept"]
        table.append(row)
    save_done(
        "attendance/s_title_and_department_group_rows",
        "xlsx-typed",
        table,
        add_rejected(res, "department group row", groups),
        "Title rows, then a one-cell 'Department: X' row before each group (rejected: no date)",
        fam,
    )

    rng, recs = att_base("id-and-name", 300, rate=0.02)
    header, rows, res = att_table(
        rng, recs, fields=["emp_id", "employee", "date", "status", "hours", "dept"]
    )
    save_done(
        "attendance/s_employee_id_before_name",
        "utf8",
        [header, *rows],
        res,
        "Employee ID column before Employee (both match the employee field)",
        fam,
        note="Ties go to the first column with values, so the ID is used as the employee. "
        "Counts are unaffected.",
    )

    rng, recs = att_base("date-then-weekday", 150)
    header, rows, res = att_table(
        rng, recs, fields=["employee", "date", "weekday", "status", "hours"]
    )
    save_done(
        "attendance/s_date_then_weekday_column",
        "utf8",
        [header, *rows],
        res,
        "Date column followed by a Weekday column (Mon, Tue…)",
        fam,
    )

    rng, recs = att_base("european", 220, rate=0.03)
    for r in recs:
        r["employee"] = f"{rng.choice(FIRST[31:])} {rng.choice(LAST[31:])}"
    header, rows, res = att_table(rng, recs, headers=1, date_style="dmy_dot", hours_style="comma")
    save_done(
        "attendance/s_european_semicolon_cp1252",
        "cp1252-semicolon",
        [header, *rows],
        res,
        "Semicolon CSV in Windows-1252: accented names, 31.12.2026 dates, 7,5 hours",
        fam,
    )

    rng, recs = att_base("checkmarks", 120, mode="status")
    header, rows, res = att_table(rng, recs, mode="status", labels=CHECKMARK_LABELS)
    save_done(
        "attendance/s_checkmark_register",
        "utf8",
        [header, *rows],
        res,
        "Register with ✓ / ✔ for present",
        fam,
    )

    rng, recs = att_base("yes-no", 160, mode="status")
    yes_no = ATT_HEADERS[0] | {"status": "Present?"}
    header, rows, res = att_table(
        rng, recs, mode="status", labels=4, headers=yes_no, date_style="cell"
    )
    save_done(
        "attendance/s_yes_no_register",
        "xlsx-typed",
        [header, *rows],
        res,
        "'Present?' column with Yes/No/Y/N, plus Late and Day Off",
        fam,
    )

    rng, recs = att_base("clock-times", 260, rate=0.02)
    header, rows, res = att_table(
        rng, recs, date_style="cell", hours_style="cell", extras=["clock_in", "clock_out"]
    )
    for row in rows:
        for j in (4, 5):
            if isinstance(row[j], str) and ":" in row[j]:
                row[j] = time(*map(int, row[j].split(":")))
    save_done(
        "attendance/s_clock_time_cells",
        "xlsx-typed",
        [header, *rows],
        res,
        "Clock In/Clock Out as Excel time cells next to numeric hours",
        fam,
    )

    rng, recs = att_base("hours-only", 300, mode="hours", rate=0.03)
    header, rows, res = att_table(rng, recs, mode="hours", headers=3, extras=["dept"])
    save_done(
        "attendance/s_hours_only_timesheet",
        "utf8",
        [header, *rows],
        res,
        "Timesheet with hours but no status column; leave days are 0 hours",
        fam,
        note="Status is derived: hours > 0 present, 0 absent, so leave days count as absent.",
    )

    rng, recs = att_base("status-blank", 240, mode="some_blank", rate=0.03)
    header, rows, res = att_table(rng, recs, mode="some_blank")
    save_done(
        "attendance/s_some_status_blank_hours_given",
        "utf8-crlf",
        [header, *rows],
        res,
        "~15% of present/absent rows leave Status blank; hours decide",
        fam,
    )

    rng, recs = att_base("weekends", 500, weekend_rate=0.9)
    header, rows, res = att_table(rng, recs, extras=["weekday", "dept"])
    save_done(
        "attendance/s_weekend_shifts",
        "utf8",
        [header, *rows],
        res,
        "Warehouse staff working most Saturdays and Sundays",
        fam,
    )

    rng, recs = att_base("duplicates", 200)
    recs += [dict(r) for r in rng.sample(recs, 8)]
    header, rows, res = att_table(rng, recs)
    save_done(
        "attendance/s_duplicate_person_days",
        "utf8",
        [header, *rows],
        res,
        "Eight person-days appear twice (double badge scan); all rows are kept",
        fam,
    )

    rng, recs = att_base("last-first", 90)
    for r in recs:
        first, _, last = r["employee"].partition(" ")
        r["employee"] = f"{last}, {first}"
    header, rows, res = att_table(rng, recs, mode="status_hours", headers=1)
    save_done(
        "attendance/s_quoted_last_first_names",
        "utf8",
        [header, *rows],
        res,
        "Names written 'Murphy, Seán', so every name cell is quoted",
        fam,
    )

    rng, recs = att_base("repeated-header", 160, rate=0.02)
    header, rows, res = att_table(rng, recs)
    table, inserted = [header], 0
    for k, row in enumerate(rows, start=1):
        table.append(row)
        if k % 50 == 0:
            table.append(header)
            inserted += 1
    save_done(
        "attendance/s_repeated_header_rows",
        "utf8",
        table,
        add_rejected(res, "repeated header", inserted),
        "Header repeated every 50 rows (page breaks); each copy is rejected",
        fam,
    )

    sheets = []
    for m, month in enumerate(["September", "October", "November"]):
        rng, recs = att_base(f"month-{m}", 180, rate=0.02)
        header, rows, res_m = att_table(rng, recs, date_style="cell")
        sheets.append((month, [header, *rows]))
        res = res_m if m == 0 else res
    save(
        "attendance/s_one_sheet_per_month.xlsx",
        xlsx_bytes(sheets),
        "Three monthly sheets; only the first (September) is read",
        fam,
        records=res["records"],
        rejected=res["rejected"],
        totals=res["totals"],
        note="README: only the first non-empty sheet is read; October and November are ignored.",
    )

    rng, recs = att_base("evidence-header", 110, mode="status")
    header, rows, res = att_table(
        rng, recs, mode="status", headers=ATT_HEADERS[0] | {"status": "Mark"}
    )
    save_done(
        "attendance/s_unknown_status_header_values_prove_it",
        "utf8",
        [header, *rows],
        res,
        "Status column headed 'Mark' (unknown); its Present/Absent/... values map it",
        fam,
    )

    rng, recs = att_base("typos", 100, rate=0.02)
    typo = {
        "employee": "Emplyee",
        "date": "Attendence Date",
        "status": "Stauts",
        "hours": "Hours Workd",
    }
    header, rows, res = att_table(rng, recs, headers=typo)
    save_done(
        "attendance/s_header_typos",
        "utf8",
        [header, *rows],
        res,
        "Misspelt headers (Emplyee, Attendence Date, Stauts, Hours Workd)",
        fam,
    )


def attendance_large() -> None:
    fam = "attendance/large"
    for seed, n, container, opts, rate in [
        ("100k", 100_000, "utf8", {}, 0.003),
        ("60k-status-tab", 60_000, "utf8-tab", {"mode": "status", "labels": 2}, 0.005),
        (
            "30k-xlsx",
            30_000,
            "xlsx-typed",
            {"date_style": "cell", "hours_style": "cell", "extras": ["dept"]},
            0.002,
        ),
        ("20k-utf16", 20_000, "utf16-tab", {"headers": 1, "date_style": "dmy"}, 0.01),
    ]:
        rng, recs = att_base(f"large-{seed}", n, opts.get("mode", "status_hours"), rate)
        header, rows, res = att_table(rng, recs, **opts)
        save_done(
            f"attendance/l_{seed}_{n}rows",
            container,
            [header, *rows],
            res,
            f"Large attendance file, {opts}",
            fam,
        )


def attendance_rejected() -> None:
    fam = "attendance/rejected"
    rng, recs = att_base("rejected", 40)
    header, rows, _ = att_table(rng, recs, extras=["dept"])
    save(
        "attendance/r_header_only.csv",
        csv_bytes([header]),
        "Header row only",
        fam,
        status="REJECTED",
    )
    save(
        "attendance/r_header_only_with_titles.xlsx",
        xlsx_bytes([("Sheet1", ATT_TITLE + [header])]),
        "Title rows and a header, no data",
        fam,
        status="REJECTED",
    )
    save(
        "attendance/r_blank_lines_after_header.csv",
        csv_bytes([header, [], [None] * 5, []]),
        "Header followed only by blank rows",
        fam,
        status="REJECTED",
    )

    def cut(cols: list[int], hdr=header, src=rows) -> list[list]:
        return [[r[c] for c in cols] for r in [hdr, *src]]

    for name, cols, desc in [
        ("missing_employee_column", [1, 2, 3, 4], "Date/Status/Hours/Department, no employee"),
        ("missing_date_column", [0, 2, 3, 4], "Employee/Status/Hours/Department, no date"),
        ("missing_status_and_hours", [0, 1, 4], "Employee/Date/Department only"),
    ]:
        save(
            f"attendance/r_{name}.csv",
            csv_bytes(cut(cols)),
            desc,
            fam,
            status="REJECTED",
            report_type="attendance",
        )

    for name, kinds, mode, desc in [
        ("all_statuses_unknown", ["status"], "status", "Every status is Half Day/Training/TBC…"),
        ("all_employees_blank", ["employee"], "status_hours", "Employee column present but empty"),
        ("all_dates_invalid", ["date"], "status_hours", "Every date is N/A/TBD/2026-02-30…"),
    ]:
        bad = [dict(r, bad=kinds[0]) for r in recs]
        h, rs, _ = att_table(rng, bad, mode=mode)
        save(
            f"attendance/r_{name}.csv",
            csv_bytes([h, *rs]),
            desc,
            fam,
            status="REJECTED",
            report_type="attendance",
        )

    minutes = [["Employee", "Date", "Hours"]] + [
        [r["employee"], r["date"].isoformat(), str(rng.randint(420, 560))] for r in recs
    ]
    save(
        "attendance/r_minutes_in_hours_column.csv",
        csv_bytes(minutes),
        "'Hours' column actually holds minutes (420-560), all over 24",
        fam,
        status="REJECTED",
        report_type="attendance",
    )

    hhmm = [["Employee", "Date", "Status", "Hours"]] + [
        [
            r["employee"],
            r["date"].isoformat(),
            "Present",
            f"{rng.randint(7, 9)}:{rng.choice(['00', '15', '30', '45'])}",
        ]
        for r in recs
    ]
    save(
        "attendance/r_hours_as_hh_mm.csv",
        csv_bytes(hhmm),
        "Hours written as durations (8:30) on every row",
        fam,
        status="REJECTED",
        report_type="attendance",
        note="parse_number does not read h:mm, so every row fails although the status is "
        "fine. Arguably 8:30 means 8.5 hours.",
    )

    weekday_first = [["Employee", "Day", "Date", "Status", "Hours"]] + [
        [r["employee"], WEEKDAYS[r["date"].weekday()], r["date"].isoformat(), "Present", "8"]
        for r in recs
    ]
    save(
        "attendance/r_weekday_column_before_date.csv",
        csv_bytes(weekday_first),
        "A 'Day' column of weekday names comes before 'Date'",
        fam,
        status="REJECTED",
        report_type="attendance",
        note="'Day' and 'Date' both match the date field exactly; the first column with "
        "values wins, so dates are read from 'Mon', 'Tue'… and every row fails.",
    )

    bools = [["Employee", "Date", "Present"]] + [
        [r["employee"], r["date"], r["status"] != "absent"] for r in recs
    ]
    save(
        "attendance/r_true_false_present_column.xlsx",
        xlsx_bytes([("Sheet1", bools)]),
        "'Present' column of TRUE/FALSE boolean cells",
        fam,
        status="REJECTED",
        report_type="attendance",
        note="Booleans become 'True'/'False', which are not attendance words.",
    )

    days = sorted({r["date"] for r in recs})[:10]
    wide = [["Employee", *days]] + [
        [p, *[rng.choice(["P", "P", "P", "A", "L", "S"]) for _ in days]]
        for p in sorted({r["employee"] for r in recs})
    ]
    save(
        "attendance/r_wide_dates_as_columns.xlsx",
        xlsx_bytes([("Register", wide)]),
        "Wide register: one row per employee, one column per day",
        fam,
        status="REJECTED",
        report_type="attendance",
    )

    no_year = [["Employee", "Date", "Status"]] + [
        [
            r["employee"],
            f"{WEEKDAYS[r['date'].weekday()]} {r['date'].day} {MONTHS[r['date'].month - 1][:3]}",
            "Present",
        ]
        for r in recs
    ]
    save(
        "attendance/r_dates_without_year.csv",
        csv_bytes(no_year),
        "Dates written 'Mon 3 Nov' with no year",
        fam,
        status="REJECTED",
        report_type="attendance",
    )

    roster = [["Employee", "Department", "Manager", "Email"]] + [
        [r["employee"], r["dept"], "Rachel Fitzgerald", f"user{k}@example.com"]
        for k, r in enumerate(recs)
    ]
    save(
        "attendance/r_staff_roster_no_dates.csv",
        csv_bytes(roster),
        "A staff roster: names and departments, nothing about attendance",
        fam,
        status="REJECTED",
        report_type="attendance",
    )

    h, rs, _ = att_table(rng, recs, date_style="cell")
    whole = xlsx_bytes([("Sheet1", [h, *rs])])
    save(
        "attendance/r_truncated_workbook.xlsx",
        whole[: len(whole) // 2],
        "Valid workbook cut in half",
        fam,
        status="FAILED",
    )
    save(
        "attendance/r_utf16_without_bom.csv",
        csv_text([h, *rs]).encode("utf-16-le"),
        "UTF-16 text with no byte-order mark",
        fam,
        status="FAILED",
    )


# --- Project status ---------------------------------------------------------------------------

# fmt: off
PROJECT_BASE = ["Customer Portal Rebuild", "ERP Migration to Dynamics 365",
                "Warehouse Barcode Rollout", "GDPR Data Retention Review", "Sales Kickoff 2027",
                "Office Network Upgrade", "CRM Consolidation", "Data Warehouse Modernisation",
                "Office Move – Dublin Docklands", "SOC 2 Type II Audit", "Payroll Outsourcing",
                "Mobile App v3", "Website Accessibility Remediation", "Fleet Telematics Pilot",
                "Contact Centre Replatform", "Treasury Management System", "Brand Refresh",
                "Supplier Portal", "Cyber Essentials Plus", "Laptop Refresh FY27",
                "Finance Close Automation", "AML/KYC Remediation Programme",
                "Customer Data Platform", "Returns Process Redesign", "E-invoicing (Peppol)",
                "Graduate Programme 2027", "Cloud Cost Optimisation", "Intranet Relaunch",
                "Pricing Engine", "Disaster Recovery Test", "Warehouse Racking Expansion",
                "HR Self-Service Portal", "Product Information Management", "Board Reporting Pack",
                "Energy Efficiency Retrofit", "Søren's Analytics POC"]
# fmt: on
REGIONS = ["EMEA", "APAC", "Americas", "Ireland", "UK", "Nordics", "DACH", "Iberia"]
# fmt: off
TASKS = ["Kick-off and stakeholder map", "Requirements workshop", "Vendor shortlist",
         "Vendor selection", "Contract signature", "Solution design", "Architecture review",
         "Data mapping", "Data cleanse", "Build sprint 1", "Build sprint 2", "Build sprint 3",
         "Integration with SSO", "Integration with ERP", "Reporting and dashboards",
         "Security review", "Penetration test", "Performance testing", "Data migration dry run",
         "User acceptance testing", "Training materials", "Train the trainers",
         "Staff training, all shifts", "Communications plan", "Go/no-go decision", "Cutover",
         "Go-live", "Hypercare", "Post-implementation review", "Decommission legacy system",
         "Budget approval", "Business case", "Procurement", "Site survey", "Install hardware",
         "Configure environments", "Backup and restore test", "Policy update", "DPO sign-off",
         "Board approval"]
# fmt: on
PROJ_HEADERS = [
    {
        "project": "Project",
        "task": "Task",
        "owner": "Owner",
        "status": "Status",
        "pct": "% Complete",
        "due": "Due Date",
    },
    {
        "project": "Project Name",
        "task": "Task Name",
        "owner": "Assignee",
        "status": "State",
        "pct": "Progress",
        "due": "Deadline",
    },
    {
        "project": "Programme",
        "task": "Milestone",
        "owner": "Responsible",
        "status": "Stage",
        "pct": "Completion",
        "due": "Target Date",
    },
    {
        "project": "Initiative",
        "task": "Deliverable",
        "owner": "Lead",
        "status": "Task Status",
        "pct": "Percent Complete",
        "due": "End Date",
    },
    {
        "project": "Workstream",
        "task": "Work Item",
        "owner": "Assigned To",
        "status": "Status",
        "pct": "% Done",
        "due": "Finish Date",
    },
    {
        "project": "PROJECT",
        "task": "ACTIVITY",
        "owner": "PM",
        "status": "STATUS",
        "pct": "PCT COMPLETE",
        "due": "DUE",
    },
    {
        "project": "project_title",
        "task": "task_description",
        "owner": "resource",
        "status": "project_status",
        "pct": "percent_done",
        "due": "due_by",
    },
    {
        "project": "Program",
        "task": "Ticket",
        "owner": "Owner",
        "status": "Status",
        "pct": "Complete %",
        "due": "Planned End",
    },
]
PROJ_LABELS = [
    {
        "not_started": ["Not Started"],
        "in_progress": ["In Progress"],
        "blocked": ["Blocked"],
        "done": ["Done"],
    },
    {
        "not_started": ["To Do", "Backlog"],
        "in_progress": ["In Progress", "In Review"],
        "blocked": ["Blocked"],
        "done": ["Done"],
    },
    {
        "not_started": ["not started"],
        "in_progress": ["WIP"],
        "blocked": ["On Hold"],
        "done": ["Complete"],
    },
    {
        "not_started": ["Open", "New"],
        "in_progress": ["Active", "Ongoing"],
        "blocked": ["Paused", "Waiting"],
        "done": ["Closed", "Resolved"],
    },
    {
        "not_started": ["Planned", "Pending"],
        "in_progress": ["On Track", "At Risk", "Delayed"],
        "blocked": ["Stuck"],
        "done": ["Delivered", "Shipped"],
    },
    {
        "not_started": ["NOT STARTED"],
        "in_progress": ["IN-PROGRESS", "in_progress"],
        "blocked": ["BLOCKED"],
        "done": ["COMPLETED", "Finished"],
    },
    {
        "not_started": ["Queued", "Not yet started"],
        "in_progress": ["Doing", "Testing", "Underway"],
        "blocked": ["Hold"],
        "done": ["done"],
    },
]
PROJ_EXTRAS = {
    "start": "Start Date",
    "priority": "Priority",
    "budget": "Budget",
    "phase": "Phase",
    "notes": "Notes",
    "dept": "Department",
    "effort": "Est. Effort (days)",
    "risk": "Risk",
    "sponsor": "Sponsor",
    "wbs": "WBS",
    "updated": "Last Updated",
}
PROJ_FIELDS = {
    "both": ["project", "task", "owner", "status", "pct", "due"],
    "status": ["project", "task", "owner", "status", "due"],
    "pct": ["project", "task", "owner", "pct", "due"],
    "task_only": ["task", "owner", "status", "pct", "due"],
    "project_only": ["project", "owner", "status", "pct", "due"],
    "some_blank": ["project", "task", "owner", "status", "pct", "due"],
}
PROJ_BAD = {
    "both": ["status", "pct", "names", "both_blank", "due"],
    "status": ["status", "names", "status_blank", "due"],
    "pct": ["pct", "names", "pct_blank", "due"],
    "task_only": ["status", "pct", "names", "due"],
    "project_only": ["status", "pct", "names", "due"],
    "some_blank": ["status", "pct", "names", "both_blank", "due"],
}
# fmt: off
BAD_TASK_STATUS = ["Cancelled", "Deferred", "TBD", "?", "Dropped", "N/A", "Green", "Red",
                   "Won't do"]
# fmt: on
BAD_PCT = ["150%", "-5%", "abc", "3/5", "101%"]  # sign-bearing or unparseable: no fraction flip
BAD_DUE = ["TBD", "Q3", "next week", "ASAP"]
CSV_PCTS = ["sign", "int", "dec", "sign_space", "frac_text"]
XLSX_PCTS = ["frac_cell", "int_cell", "sign"]
FRACTION = {"frac_text", "frac_cell", "mixed_frac"}
PROJ_TITLE = title_rows("PMO portfolio status report", "As of 27 November 2026 – confidential")


def project_names(rng: random.Random, n: int) -> list[str]:
    if n <= len(PROJECT_BASE):
        return rng.sample(PROJECT_BASE, n)
    return [
        f"{PROJECT_BASE[i % len(PROJECT_BASE)]} – {REGIONS[(i // len(PROJECT_BASE)) % 8]} "
        f"{i // (len(PROJECT_BASE) * 8) + 1}"
        for i in range(n)
    ]


def task_status(rng: random.Random, due: date) -> str:
    """Status follows the calendar: old tasks mostly done, near ones in flight, future ones not
    started, with a share blocked."""
    if due < TODAY - timedelta(30):
        weights = {"done": 85, "blocked": 5, "in_progress": 10, "not_started": 0}
    elif due < TODAY + timedelta(30):
        weights = {"done": 20, "blocked": 12, "in_progress": 55, "not_started": 13}
    else:
        weights = {"done": 2, "blocked": 5, "in_progress": 28, "not_started": 65}
    return rng.choices(list(weights), weights=list(weights.values()))[0]


def proj_rows(rng: random.Random, n: int) -> list[dict]:
    per = rng.randint(4, 14)
    names = project_names(rng, math.ceil(n / per))
    owners = [f"{rng.choice(FIRST)} {rng.choice(LAST)}" for _ in range(max(3, min(80, n // 6)))]
    recs = []
    for k in range(n):
        start = TODAY + timedelta(rng.randint(-500, 200))
        due = start + timedelta(rng.randint(5, 120))
        status = task_status(rng, due)
        pct = {
            "done": 100,
            "not_started": 0,
            "in_progress": rng.randint(1, 19) * 5,
            "blocked": rng.randint(1, 16) * 5,
        }[status]
        recs.append(
            {
                "project": names[k // per],
                "task": TASKS[(k * 7 + k // per) % len(TASKS)],
                "owner": rng.choice(owners),
                "status": status,
                "pct": pct,
                "due": due,
                "start": start,
            }
        )
    return recs


def derived_status(pct: int) -> str:
    return "not_started" if pct == 0 else "done" if pct == 100 else "in_progress"


def proj_table(
    rng: random.Random,
    recs: list[dict],
    mode: str = "both",
    headers=0,
    labels: int = 0,
    date_style: str = "iso",
    pct_style: str = "sign",
    extras=(),
    shuffle: bool = False,
    fields=None,
):
    names = (PROJ_HEADERS[headers] if isinstance(headers, int) else headers) | PROJ_EXTRAS
    fields = list(fields or PROJ_FIELDS[mode] + list(extras))
    if shuffle:
        rng.shuffle(fields)
    if pct_style in FRACTION and not any(0 < r["pct"] < 100 for r in recs if not r.get("bad")):
        pct_style = "int_cell" if pct_style == "frac_cell" else "int"  # 0/1 alone is not a fraction
    counts = Counter({"not_started": 0, "in_progress": 0, "blocked": 0, "done": 0})
    bad, rows = Counter(), []
    for r in recs:
        reason, status = r.get("bad"), r["status"]
        blank_status = mode == "some_blank" and not reason and rng.random() < 0.1
        blank_pct = mode == "some_blank" and not reason and not blank_status and rng.random() < 0.1
        c = {
            "project": None if reason == "names" else r["project"],
            "task": None if reason == "names" else r["task"],
            "owner": None if rng.random() < 0.05 else r["owner"],
            # A blank due date is valid (optional field), so a blank bad_date() becomes "Q4".
            "due": rng.choice(BAD_DUE + [bad_date(date_style, rng) or "Q4"])
            if reason == "due"
            else None
            if rng.random() < 0.05
            else fmt_date(r["due"], date_style, rng),
        }
        if "status" in fields:
            c["status"] = (
                rng.choice(BAD_TASK_STATUS)
                if reason == "status"
                else None
                if reason in ("status_blank", "both_blank") or blank_status
                else rng.choice(PROJ_LABELS[labels][status])
            )
        if "pct" in fields:
            c["pct"] = (
                rng.choice(BAD_PCT)
                if reason == "pct"
                else None
                if reason in ("pct_blank", "both_blank") or blank_pct
                else fmt_pct(r["pct"], pct_style, rng)
            )
        c |= {
            "start": fmt_date(r["start"], date_style, rng),
            "priority": rng.choice(["High", "Medium", "Low"]),
            "budget": rng.choice([5000, 12000, 25000, 40000, 75000, 150000]),
            "phase": rng.choice(["Initiation", "Planning", "Execution", "Closure"]),
            "notes": rng.choice([None, None, None, "Waiting on vendor", "Scope agreed"]),
            "dept": rng.choice(DEPTS),
            "effort": rng.randint(1, 40),
            "risk": rng.choice(["Low", "Medium", "High"]),
            "sponsor": rng.choice(["CFO", "COO", "CIO", "Head of HR"]),
            "wbs": f"{rng.randint(1, 9)}.{rng.randint(1, 20)}",
            "updated": fmt_date(TODAY - timedelta(rng.randint(0, 40)), date_style, rng),
        }
        rows.append([c.get(f) for f in fields])
        if reason:
            bad[reason] += 1
            continue
        if c.get("status") is None:  # build.py: no status -> from percent complete
            status = derived_status(r["pct"])
        counts[status] += 1
    header = [names[f] for f in fields]
    return header, rows, result(len(recs) - sum(bad.values()), bad, dict(counts))


def project_matrix(count: int) -> None:
    for i in range(count):
        rng = random.Random(f"project-matrix-{i}")
        container = CONTAINERS[i % len(CONTAINERS)]
        typed_cells = container == "xlsx-typed"
        mode = ("both", "status", "pct", "task_only", "project_only", "some_blank")[i % 6]
        dates, pcts = (XLSX_DATES, XLSX_PCTS) if typed_cells else (CSV_DATES, CSV_PCTS)
        n = matrix_size(rng, i)
        recs = proj_rows(rng, n)
        spoil(rng, recs, BAD_RATES[i % len(BAD_RATES)], PROJ_BAD[mode])
        opts = {
            "mode": mode,
            "headers": (i * 3) % len(PROJ_HEADERS),
            "labels": (i * 2) % len(PROJ_LABELS),
            "date_style": dates[(i * 5) % len(dates)],
            "pct_style": pcts[(i * 3) % len(pcts)],
            "extras": rng.sample(sorted(PROJ_EXTRAS), [0, 2, 0, 1, 4][i % 5]),
            "shuffle": i % 4 == 3,
        }
        header, rows, res = proj_table(rng, recs, **opts)
        title = n >= 50 and i % 4 == 1
        table = (PROJ_TITLE if title else []) + [header, *rows]
        formats = (
            {header.index(PROJ_HEADERS[opts["headers"]]["pct"]): "0%"}
            if (opts["pct_style"] == "frac_cell" and "pct" in PROJ_FIELDS[mode])
            else None
        )
        desc = (
            f"{mode}, labels set {opts['labels']}, dates {opts['date_style']}, percent "
            f"{opts['pct_style']}, headers {header}, shuffled={opts['shuffle']}, "
            f"title rows={title}"
        )
        save_done(
            f"project_status/m{i:02d}_{container}_{mode}_{n}rows",
            container,
            table,
            res,
            desc,
            "project_status/matrix",
            formats,
        )


def proj_base(
    seed: str, n: int, mode: str = "both", rate: float = 0.0, kinds: list[str] | None = None
):
    rng = random.Random(f"project-{seed}")
    recs = proj_rows(rng, n)
    spoil(rng, recs, rate, kinds or PROJ_BAD[mode])
    return rng, recs


def project_specials() -> None:
    fam = "project_status/special"

    rng, recs = proj_base("fraction-cells", 180, rate=0.03)
    header, rows, res = proj_table(rng, recs, date_style="cell", pct_style="frac_cell")
    save_done(
        "project_status/s_fraction_percent_cells",
        "xlsx-typed",
        [header, *rows],
        res,
        "% Complete as 0-1 numbers formatted 0% (Excel percent cells)",
        fam,
        {header.index("% Complete"): "0%"},
    )

    rng, recs = proj_base("wbs", 120)
    table = [["Project", "Task", "Owner", "Status", "% Complete", "Due Date"]]
    counts = Counter({"not_started": 0, "in_progress": 0, "blocked": 0, "done": 0})
    for project in dict.fromkeys(r["project"] for r in recs):
        tasks = [r for r in recs if r["project"] == project]
        roll = (
            "done"
            if all(t["status"] == "done" for t in tasks)
            else "blocked"
            if any(t["status"] == "blocked" for t in tasks)
            else "not_started"
            if all(t["status"] == "not_started" for t in tasks)
            else "in_progress"
        )
        avg = round(sum(t["pct"] for t in tasks) / len(tasks))
        table.append(
            [
                project,
                None,
                tasks[0]["owner"],
                PROJ_LABELS[0][roll][0],
                avg / 100,
                max(t["due"] for t in tasks),
            ]
        )
        counts[roll] += 1
        for t in tasks:
            table.append(
                [
                    None,
                    f"    {t['task']}",
                    t["owner"],
                    PROJ_LABELS[0][t["status"]][0],
                    t["pct"] / 100,
                    t["due"],
                ]
            )
            counts[t["status"]] += 1
    if not any(0 < row[4] < 1 for row in table[1:]):
        raise AssertionError("WBS sample needs a fractional percent")
    save_done(
        "project_status/s_wbs_summary_and_indented_tasks",
        "xlsx-typed",
        table,
        result(len(table) - 1, Counter(), dict(counts)),
        "MS Project style: a summary row per project (task blank), then indented task "
        "rows (project blank)",
        fam,
        {4: "0%"},
    )

    rng, recs = proj_base("rag-extra", 140, rate=0.02)
    header, rows, res = proj_table(rng, recs, labels=2)
    widen(rng, header, rows, {"RAG": ["Green", "Green", "Amber", "Red"]})
    save_done(
        "project_status/s_rag_extra_column",
        "utf8",
        [header, *rows],
        res,
        "Status column plus a separate RAG (Green/Amber/Red) column",
        fam,
    )

    rng, recs = proj_base("jira", 200)
    jira_label = {
        "not_started": "To Do",
        "in_progress": "In Progress",
        "blocked": "Blocked",
        "done": "Done",
    }
    table = [
        [
            "Issue key",
            "Summary",
            "Issue Type",
            "Status",
            "Priority",
            "Assignee",
            "Reporter",
            "Created",
            "Due date",
            "Story Points",
            "Sprint",
        ]
    ]
    counts = Counter({"not_started": 0, "in_progress": 0, "blocked": 0, "done": 0})
    no_points = 0
    for k, r in enumerate(recs):
        points = None if rng.random() < 0.15 else rng.choice([1, 2, 3, 5, 8, 13])
        table.append(
            [
                f"OPS-{1200 + k}",
                r["task"],
                rng.choice(["Story", "Bug", "Task"]),
                jira_label[r["status"]],
                rng.choice(["Medium", "High", "Low"]),
                r["owner"],
                "Ellen Moriarty",
                f"{min(r['start'], TODAY - timedelta(1)):%d/%b/%y} 9:{k % 60:02d} AM",
                r["due"].isoformat(),
                points,
                f"Sprint {k % 9 + 30}",
            ]
        )
        if points is None:
            no_points += 1
        else:
            counts[r["status"]] += 1
    save_done(
        "project_status/s_jira_export",
        "utf8",
        table,
        result(len(recs) - no_points, Counter({"no story points": no_points}), dict(counts)),
        "Jira CSV export (Issue key, Summary, Status, Assignee, Due date, Story Points…)",
        fam,
        note="'Summary' is not a task synonym, but 'Story Points' half-matches 'story', "
        "so story points become the task; rows with no story points have neither project "
        "nor task and are rejected.",
    )

    rng, recs = proj_base("mixed-frac", 90, rate=0.02)
    header, rows, res = proj_table(rng, recs, date_style="cell", pct_style="mixed_frac")
    save_done(
        "project_status/s_percent_text_and_fraction_mixed",
        "xlsx-typed",
        [header, *rows],
        res,
        "One % column mixing '45%' text and 0.45 number cells",
        fam,
        {header.index("% Complete"): "0%"},
    )

    rng, recs = proj_base("due-tbd", 160, rate=0.08, kinds=["due"])
    header, rows, res = proj_table(rng, recs, headers=1, date_style="d_mon_y")
    save_done(
        "project_status/s_due_dates_tbd",
        "utf8",
        [header, *rows],
        res,
        "~8% of deadlines are TBD / Q3 / ASAP / impossible dates",
        fam,
        note="Due date is optional, but an invalid non-empty value rejects the row.",
    )

    sheets = []
    for m, project in enumerate(PROJECT_BASE[:3]):
        rng, recs = proj_base(f"sheet-{m}", 40 + 10 * m, rate=0.02)
        for r in recs:
            r["project"] = project
        header, rows, res_m = proj_table(rng, recs, date_style="cell", pct_style="int_cell")
        sheets.append((project[:31].replace("/", "-"), [header, *rows]))
        res = res_m if m == 0 else res
    save(
        "project_status/s_one_sheet_per_project.xlsx",
        xlsx_bytes(sheets),
        "One sheet per project; only the first is read",
        fam,
        records=res["records"],
        rejected=res["rejected"],
        totals=res["totals"],
        note="README: only the first non-empty sheet is read.",
    )

    rng, recs = proj_base("no-due", 75, rate=0.03, kinds=["status", "pct", "names"])
    header, rows, res = proj_table(rng, recs, fields=["project", "task", "owner", "status", "pct"])
    save_done(
        "project_status/s_no_due_date_column",
        "utf8",
        [header, *rows],
        res,
        "No due date column at all (optional field)",
        fam,
    )

    rng, recs = proj_base("multiline", 110, rate=0.02)
    for r in recs:
        if rng.random() < 0.12:
            r["task"] += "\n(see RAID log, item 14)"
    header, rows, res = proj_table(rng, recs, headers=3, labels=3)
    save_done(
        "project_status/s_multiline_task_names",
        "utf8-quoteall",
        [header, *rows],
        res,
        "Every field quoted; some task names contain a line break",
        fam,
    )

    rng, recs = proj_base("typos", 80, rate=0.02)
    typo = {
        "project": "Projet",
        "task": "Task Nmae",
        "owner": "Owner",
        "status": "Stauts",
        "pct": "% Compelte",
        "due": "Due Date",
    }
    header, rows, res = proj_table(rng, recs, headers=typo)
    save_done(
        "project_status/s_header_typos",
        "utf8",
        [header, *rows],
        res,
        "Misspelt headers (Projet, Task Nmae, Stauts, % Compelte)",
        fam,
    )

    rng, recs = proj_base("pct-only-blocked", 130)
    header, rows, res = proj_table(rng, recs, mode="pct", pct_style="sign")
    save_done(
        "project_status/s_percent_only_blocked_become_in_progress",
        "utf8",
        [header, *rows],
        res,
        "Percent only, no status column; blocked tasks at 10-80% exist in the data",
        fam,
        note="Derived status: 0 not started, 100 done, else in progress, so blocked work "
        "shows as in progress.",
    )


def project_large() -> None:
    fam = "project_status/large"
    for seed, n, container, opts, rate in [
        ("80k", 80_000, "utf8", {"fields": ["project", "task", "status", "pct", "due"]}, 0.003),
        ("40k-xlsx", 40_000, "xlsx-typed", {"date_style": "cell", "pct_style": "frac_cell"}, 0.004),
        ("25k-pipe", 25_000, "utf8-pipe", {"mode": "status", "labels": 4}, 0.01),
        (
            "20k-cp1252",
            20_000,
            "cp1252-semicolon",
            {"mode": "pct", "pct_style": "int", "date_style": "dmy"},
            0.005,
        ),
    ]:
        mode = opts.get("mode", "both")
        rng, recs = proj_base(
            f"large-{seed}",
            n,
            mode,
            rate,
            kinds=["status", "pct", "names", "due"] if "fields" in opts else None,
        )
        header, rows, res = proj_table(rng, recs, **opts)
        formats = (
            {header.index("% Complete"): "0%"} if opts.get("pct_style") == "frac_cell" else None
        )
        save_done(
            f"project_status/l_{seed}_{n}rows",
            container,
            [header, *rows],
            res,
            f"Large project file, {opts}",
            fam,
            formats,
        )


def project_rejected() -> None:
    fam = "project_status/rejected"
    rng, recs = proj_base("rejected", 36)
    header, rows, _ = proj_table(rng, recs)
    save(
        "project_status/r_header_only.csv",
        csv_bytes([header]),
        "Header row only",
        fam,
        status="REJECTED",
    )
    save(
        "project_status/r_header_only_with_titles.xlsx",
        xlsx_bytes([("Sheet1", PROJ_TITLE + [header])]),
        "Title rows and a header, no data",
        fam,
        status="REJECTED",
    )
    save(
        "project_status/r_blank_lines_after_header.csv",
        csv_bytes([header, [], [None] * 6]),
        "Header followed only by blank rows",
        fam,
        status="REJECTED",
    )

    def cut(cols: list[int]) -> list[list]:
        return [[r[c] for c in cols] for r in [header, *rows]]

    save(
        "project_status/r_missing_project_and_task.csv",
        csv_bytes(cut([2, 3, 4, 5])),
        "Owner/Status/% Complete/Due Date, no project or task column",
        fam,
        status="REJECTED",
        report_type="project_status",
    )
    save(
        "project_status/r_missing_status_and_percent.csv",
        csv_bytes(cut([0, 1, 2, 5])),
        "Project/Task/Owner/Due Date, no status or percent column",
        fam,
        status="REJECTED",
        report_type="project_status",
    )

    for name, kind, mode, desc, note in [
        (
            "all_statuses_unknown",
            "status",
            "status",
            "Every status is Cancelled/Deferred/TBD…",
            None,
        ),
        ("all_percent_invalid", "pct", "pct", "Every percent is 150%/3/5/abc…", None),
        (
            "all_rows_without_project_or_task",
            "names",
            "both",
            "Project and Task columns exist but are empty",
            None,
        ),
        (
            "all_due_dates_invalid",
            "due",
            "both",
            "Every due date is TBD/Q3/ASAP",
            "Due date is optional, but an invalid value rejects the row.",
        ),
    ]:
        bad = [dict(r, bad=kind) for r in recs]
        h, rs, _ = proj_table(rng, bad, mode=mode)
        save(
            f"project_status/r_{name}.csv",
            csv_bytes([h, *rs]),
            desc,
            fam,
            status="REJECTED",
            report_type="project_status",
            note=note,
        )

    rag = [["Project", "Task", "Owner", "Status", "% Complete"]] + [
        [r["project"], r["task"], r["owner"], rng.choice(["Green", "Amber", "Red"]), r["pct"] / 100]
        for r in recs
    ]
    save(
        "project_status/r_rag_as_status.xlsx",
        xlsx_bytes([("Sheet1", rag)], {4: "0%"}),
        "Status column holds RAG colours (Green/Amber/Red) only",
        fam,
        status="REJECTED",
        report_type="project_status",
        note="RAG colours are not task statuses; an unknown status rejects the row even when "
        "percent complete is filled.",
    )

    checkbox = [["Task", "Done"]] + [[r["task"], r["status"] == "done"] for r in recs]
    save(
        "project_status/r_task_list_done_checkbox.xlsx",
        xlsx_bytes([("Tasks", checkbox)]),
        "To-do list: Task plus a TRUE/FALSE 'Done' checkbox column",
        fam,
        status="REJECTED",
        report_type="project_status",
        note="'Done' half-matches 'percent done'; 'True'/'False' are not numbers.",
    )

    spanish = {
        "not_started": "Pendiente",
        "in_progress": "En curso",
        "blocked": "Bloqueado",
        "done": "Completado",
    }
    save(
        "project_status/r_statuses_in_spanish.csv",
        csv_bytes(
            [
                ["Project", "Task", "Status"],
                *[[r["project"], r["task"], spanish[r["status"]]] for r in recs],
            ]
        ),
        "Status words in Spanish (Pendiente, En curso, Completado)",
        fam,
        status="REJECTED",
        report_type="project_status",
    )
    save(
        "project_status/r_status_and_percent_all_blank.csv",
        csv_bytes(
            [
                ["Project", "Task", "Owner", "Status", "% Complete"],
                *[[r["project"], r["task"], r["owner"], None, None] for r in recs],
            ]
        ),
        "Status and % Complete columns exist but every cell is blank",
        fam,
        status="REJECTED",
        report_type="project_status",
    )
    save(
        "project_status/r_resource_calendar.csv",
        csv_bytes(
            [
                ["Owner", "Start Date", "Due Date"],
                *[[r["owner"], r["start"].isoformat(), r["due"].isoformat()] for r in recs],
            ]
        ),
        "Resource calendar: owner and dates only",
        fam,
        status="REJECTED",
        report_type="project_status",
        note="Owner + Due Date score exactly 3.0 for project status, so it is classified, "
        "then project/task and status/percent are missing.",
    )

    save(
        "project_status/r_single_task_column.csv",
        csv_bytes([["Task"], *[[r["task"]] for r in recs]]),
        "A plain list of task names",
        fam,
        status="REJECTED",
        note="Task alone scores 2.5, under the 3.0 minimum, so the type is unknown.",
    )

    h, rs, _ = proj_table(rng, recs, date_style="cell", pct_style="int_cell")
    whole = xlsx_bytes([("Sheet1", [h, *rs])])
    save(
        "project_status/r_truncated_workbook.xlsx",
        whole[: len(whole) * 4 // 10],
        "Valid workbook cut at 40%",
        fam,
        status="FAILED",
    )
    save(
        "project_status/r_utf16_without_bom.csv",
        csv_text([h, *rs]).encode("utf-16-le"),
        "UTF-16 text with no byte-order mark",
        fam,
        status="FAILED",
    )


# --- Type-agnostic breakage -------------------------------------------------------------------

PNG_1PX = bytes.fromhex(
    "89504e470d0a1a0a0000000d4948445200000001000000010806000000"
    "1f15c4890000000d49444154789c6360f8cf00000301010018dd8db00000000049454e44ae426082"
)


def sized_ledger(target: int, seed: str) -> tuple[bytes, dict]:
    """A valid financial CSV of exactly `target` bytes (the last description pads it)."""
    rng = random.Random(seed)
    header = "Date,Type,Category,Description,Amount\n"
    lines, rev, exp = [header], Decimal(0), Decimal(0)
    size = len(header)
    day = date(2020, 1, 1)
    while size < target - 400:
        kind = "Income" if rng.random() < 0.3 else "Expense"
        amount = Decimal(f"{rng.uniform(5, 5000):.2f}")
        line = f"{day + timedelta(rng.randint(0, 2400))},{kind},Sales,Batch item {size},{amount}\n"
        lines.append(line)
        size += len(line)
        if kind == "Income":
            rev += amount
        else:
            exp += amount
    fixed = "2026-11-26,Expense,Bank charges,,0.50\n"
    pad = target - size - len(fixed)
    lines.append(fixed.replace(",,", f",Padding {'x' * (pad - 8)},"))
    exp += Decimal("0.50")
    data = "".join(lines).encode()
    assert len(data) == target, (len(data), target)
    totals = fin_totals({"revenue": rev, "expense": exp})
    return data, {"records": len(lines) - 1, "totals": totals}


def invalid() -> None:
    fam = "invalid"
    tiny = csv_bytes(
        [
            ["Date", "Type", "Category", "Amount"],
            ["2026-11-02", "Income", "Sales", "1250.00"],
            ["2026-11-03", "Expense", "Rent", "3150.00"],
        ]
    )
    tiny_totals = {"revenue": 1250.0, "expense": 3150.0, "net": -1900.0}

    for name, data, desc in [
        ("empty_zero_bytes.csv", b"", "Zero-byte file"),
        ("whitespace_only.csv", b"   \n\t\n  \r\n", "Only spaces, tabs and line breaks"),
        ("only_blank_lines.csv", b"\n\n\r\n\n\n", "Only empty lines"),
        ("only_delimiters.csv", b",,,,\n,,,,\n\n,,,,\n", "Rows of commas and nothing else"),
        ("single_cell.csv", b"hello\n", "One cell: read as a header with no data"),
        ("header_only_generic.csv", b"Name,Value,Notes\n", "A generic header, no rows"),
        ("empty_workbook.xlsx", xlsx_bytes([("Sheet1", [])]), "Workbook with one empty sheet"),
    ]:
        save(f"invalid/{name}", data, desc, fam, status="REJECTED")

    for name, rows, desc in [
        (
            "unknown_type_inventory.csv",
            [
                ["Product", "SKU", "Warehouse", "Quantity", "Unit Price"],
                ["Widget", "W-1", "North", 10, 2.5],
                ["Gadget", "G-7", "South", 4, 9.99],
            ],
            "Inventory list: matches no report type",
        ),
        (
            "unknown_type_contacts.csv",
            [
                ["Company", "Contact", "Email", "Phone", "City"],
                [
                    "Meridian Freight Ltd",
                    "Ana Silva",
                    "ana@meridian.example",
                    "+353 1 555 0101",
                    "Dublin",
                ],
            ],
            "Contact list: matches no report type",
        ),
        (
            "ambiguous_payroll_hours.csv",
            [
                ["Employee", "Date", "Hours", "Amount", "Category"],
                ["Aoife Byrne", "2026-11-02", 8, 184.0, "Overtime"],
                ["Liam Doherty", "2026-11-02", 6, 138.0, "Overtime"],
            ],
            "Payroll lines: attendance 6.5 vs financial 5.5, within 80%",
        ),
        (
            "ambiguous_project_costs.csv",
            [
                ["Project", "Date", "Amount", "Category", "Owner"],
                ["CRM Consolidation", "2026-10-02", 12500.0, "Licences", "Ravi Sharma"],
                ["Brand Refresh", "2026-10-09", 4800.0, "Agency fees", "Sophie Martin"],
            ],
            "Project cost lines: financial 5.5 vs project status 4.5, within 80%",
        ),
    ]:
        save(f"invalid/{name}", csv_bytes(rows), desc, fam, status="REJECTED")

    html = (
        "<html><body><table>\n<tr><th>Date</th><th>Amount</th></tr>\n"
        "<tr><td>2026-11-02</td><td>1250.00</td></tr>\n</table></body></html>\n"
    )
    save(
        "invalid/html_table_saved_as.csv",
        html.encode(),
        "An HTML table saved with a .csv name (one cell per line)",
        fam,
        status="REJECTED",
    )

    rng = random.Random("invalid-binary")
    garbage = bytearray(rng.randbytes(4096))
    garbage[0:2], garbage[50] = b"\x07\x13", 0
    whole = xlsx_bytes([("Sheet1", [["Date", "Amount"], [date(2026, 11, 2), 10.0]])])
    zip_buf = io.BytesIO()
    with zipfile.ZipFile(zip_buf, "w") as z:
        z.writestr(
            zipfile.ZipInfo("readme.txt", date_time=(2026, 11, 27, 9, 0, 0)), "not a workbook"
        )
    controls = "".join(rng.choice("abc,\x01\x02\x03\x04\x05\x06\x0e\x0f\n") for _ in range(3000))
    for name, data, desc in [
        ("png_renamed.csv", PNG_1PX, "A PNG image renamed to .csv"),
        (
            "pdf_renamed.csv",
            b"%PDF-1.7\n1 0 obj\n<< /Type /Catalog >>\nendobj\n%%EOF\n",
            "A PDF renamed to .csv",
        ),
        (
            "jpeg_renamed.xlsx",
            b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + rng.randbytes(200),
            "A JPEG renamed to .xlsx",
        ),
        (
            "legacy_xls_renamed.xlsx",
            b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1" + rng.randbytes(1000),
            "An old .xls (OLE2) file renamed to .xlsx",
        ),
        ("binary_garbage.csv", bytes(garbage), "Random bytes including NUL, named .csv"),
        ("control_characters.csv", controls.encode(), "Text full of control characters"),
        ("corrupt_zip_header.xlsx", b"PK\x03\x04" + rng.randbytes(512), "PK header then garbage"),
        ("truncated_zip.xlsx", whole[: len(whole) // 3], "Valid workbook cut to a third"),
        ("zip_not_a_workbook.xlsx", zip_buf.getvalue(), "A valid zip holding only readme.txt"),
    ]:
        save(f"invalid/{name}", data, desc, fam, status="FAILED")

    for name, data, desc in [
        ("report.txt", tiny, "Valid CSV content with a .txt extension"),
        ("report.xls", tiny, "Valid CSV content with a .xls extension"),
        ("report.json", b'[{"Date": "2026-11-02", "Amount": 1250}]\n', "JSON file"),
        ("image.png", PNG_1PX, "A real PNG"),
        ("report_without_extension", tiny, "No file extension"),
        ("report.csv.txt", tiny, "Double extension ending in .txt"),
    ]:
        save(f"invalid/{name}", data, desc, fam, status=None, http=415)

    for name, desc in [
        ("REPORT.CSV", "Upper-case extension (allowed: the suffix is lowercased)"),
        ("report.txt.csv", "Double extension ending in .csv"),
    ]:
        save(
            f"invalid/{name}",
            tiny,
            desc,
            fam,
            report_type="financial",
            records=2,
            rejected=0,
            totals=tiny_totals,
        )

    data, info = sized_ledger(MAX_UPLOAD, "exact-limit")
    save(
        "invalid/exactly_10MiB_limit.csv",
        data,
        "Valid ledger of exactly 10,485,760 bytes (the limit itself is allowed)",
        fam,
        report_type="financial",
        records=info["records"],
        rejected=0,
        totals=info["totals"],
    )
    data, _ = sized_ledger(MAX_UPLOAD + 300_000, "over-limit")
    save(
        "invalid/over_limit_10_3MiB.csv",
        data,
        "Valid ledger slightly over 10 MiB",
        fam,
        status=None,
        http=413,
    )


def main() -> None:
    if OUT.exists():
        shutil.rmtree(OUT)
    for sub in ("financial", "attendance", "project_status", "invalid"):
        (OUT / sub).mkdir(parents=True)
    financial_specials()
    financial_large()
    financial_rejected()
    financial_matrix(100 - sum(e["file"].startswith("financial/") for e in MANIFEST))
    attendance_specials()
    attendance_large()
    attendance_rejected()
    attendance_matrix(100 - sum(e["file"].startswith("attendance/") for e in MANIFEST))
    project_specials()
    project_large()
    project_rejected()
    project_matrix(100 - sum(e["file"].startswith("project_status/") for e in MANIFEST))
    invalid()
    MANIFEST.sort(key=lambda e: e["file"])
    (OUT / "manifest.json").write_text(json.dumps(MANIFEST, indent=1, ensure_ascii=False) + "\n")

    by_folder = Counter(e["file"].split("/")[0] for e in MANIFEST)
    by_status = Counter(
        (e["file"].split("/")[0], e["expect"]["status"] or e["expect"]["http_status"])
        for e in MANIFEST
    )
    total = sum(p.stat().st_size for p in OUT.rglob("*") if p.is_file())
    for folder, n in sorted(by_folder.items()):
        detail = {str(s): c for (f, s), c in sorted(by_status.items(), key=str) if f == folder}
        print(f"{folder:15} {n:4} files  {detail}")
    print(f"total {len(MANIFEST)} files, {total / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
