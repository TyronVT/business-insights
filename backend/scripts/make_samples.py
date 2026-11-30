"""Generate the sample files in /samples (clean, messy and edge-case reports).

Run: uv run python scripts/make_samples.py
"""

import base64
import random
from datetime import date, datetime, timedelta
from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parents[2] / "samples"
rng = random.Random(42)


def write(name: str, content: str | bytes, encoding: str = "utf-8") -> None:
    data = content.encode(encoding) if isinstance(content, str) else content
    (OUT / name).write_bytes(data)


def xlsx(name: str, rows: list[list[object]]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    for row in rows:
        ws.append(row)
    wb.save(OUT / name)


def financial_rows() -> list[tuple[date, str, str, str, float]]:
    revenue = [("Sales", "Invoice"), ("Consulting", "Retainer")]
    expense = ["Rent", "Salaries", "Software", "Travel", "Marketing", "Utilities"]
    rows = []
    for month in (1, 2, 3):
        for n, (cat, desc) in enumerate(revenue):
            rows.append(
                (
                    date(2026, month, 5 + n),
                    cat,
                    f"{desc} {month}{n:02d}",
                    "Revenue",
                    round(rng.uniform(8000, 20000), 2),
                )
            )
        for n, cat in enumerate(expense):
            rows.append(
                (
                    date(2026, month, 8 + n * 3),
                    cat,
                    f"{cat} payment",
                    "Expense",
                    round(rng.uniform(300, 6000), 2),
                )
            )
    return rows


def main() -> None:
    OUT.mkdir(exist_ok=True)
    fin = financial_rows()

    write(
        "financial_clean.csv",
        "Date,Category,Description,Type,Amount\n"
        + "".join(f"{d.isoformat()},{c},{desc},{t},{a:.2f}\n" for d, c, desc, t, a in fin),
    )

    # Title row, odd header wording/case/spacing, reordered + extra column, currency symbols,
    # thousands separators, accounting negatives, day-first dates, blank and invalid rows.
    messy = ["Q1 2026 Ledger,,,,,", ",,,,,", " AMT ($) ,Txn Date,Memo,Ref No,category ,Type"]
    for i, (d, c, desc, t, a) in enumerate(fin[:12]):
        amount = f'"${a:,.2f}"' if t == "Revenue" else f'"({a:,.2f})"'
        messy.append(
            f"{amount},{d:%d/%m/%Y},{desc},R-{i:03d},{c},{'Income' if t == 'Revenue' else 'Cost'}"
        )
        if i == 4:
            messy.append(",,,,,")
    messy += [
        "n/a,20/03/2026,Unknown charge,R-900,Misc,Cost",
        '"$250.00",,Missing date,R-901,Misc,Income',
        '"$99.00",31/02/2026,Impossible date,R-902,Misc,Income',
        '"$75.00",21/03/2026,Unknown type,R-903,Misc,Transfer',
    ]
    write("financial_messy.csv", "\n".join(messy) + "\n")

    xlsx(
        "financial_debit_credit.xlsx",
        [
            ["Posting Date", "Account", "Description", "Debit", "Credit", "Balance"],
            *[
                [
                    datetime(d.year, d.month, d.day),
                    c,
                    desc,
                    a if t == "Expense" else None,
                    a if t == "Revenue" else None,
                    None,
                ]
                for d, c, desc, t, a in fin
            ],
        ],
    )

    write(
        "numbers_and_dates.csv",
        "\n".join(
            [
                "Date,Amount,Category,Type",
                "2026-01-05,1234.56,Sales,Revenue",
                '"Jan 7, 2026","1.234,56",Sales,Revenue',
                '07-Jan-2026,"1 234.50",Sales,Revenue',
                "20260108,-$50,Travel,Expense",
                "13/01/2026,50-,Travel,Expense",
                '14/01/2026,"€1,000",Rent,Expense',
                "March 2026,USD 300,Software,Expense",
                "05/01,10,Misc,Expense",
                "15/01/2026,1e3,Misc,Expense",
                "16/01/2026,12abc,Misc,Expense",
            ]
        )
        + "\n",
    )

    employees = ["Alice Santos", "Ben Cruz", "Carla Reyes", "Dan Lim", "Eve Tan"]
    statuses = ["Present"] * 7 + ["Absent", "Late", "On Leave"]
    att = []
    day = date(2026, 3, 2)
    while len({a[1] for a in att}) < 10:
        if day.weekday() < 5:
            for e in employees:
                s = rng.choice(statuses)
                hours = {"Present": 8, "Late": 7, "Absent": 0, "On Leave": 0}[s]
                att.append((e, day, s, hours))
        day += timedelta(days=1)
    write(
        "attendance_clean.csv",
        "Employee,Date,Status,Hours Worked\n"
        + "".join(f"{e},{d.isoformat()},{s},{h}\n" for e, d, s, h in att),
    )

    short = {"Present": "P", "Absent": "A", "Late": "Late", "On Leave": "Sick"}
    messy_att: list[list[object]] = [
        ["Emp Name", "Work Date", "Attendance", "Hrs.", "Notes", "Notes", "Department"]
    ]
    for i, (e, d, s, h) in enumerate(att[:30]):
        when: object = datetime(d.year, d.month, d.day) if i % 2 else d.strftime("%m/%d/%Y")
        messy_att.append([e, when, short[s], h, None, "dup", "Ops"])
        if i % 9 == 0:
            messy_att.append([None] * 7)
    messy_att += [
        ["Frank Ong", datetime(2026, 3, 13), "???", 8, None, None, "Ops"],
        ["Frank Ong", datetime(2026, 3, 16), None, "abc", None, None, "Ops"],
        ["Frank Ong", datetime(2026, 3, 17), "P", 25, None, None, "Ops"],
        [None, datetime(2026, 3, 18), "P", 8, None, None, "Ops"],
    ]
    xlsx("attendance_messy.xlsx", messy_att)

    write(
        "attendance_semicolon_cp1252.csv",
        "Name;Day;Presence;Hours\n"
        + "".join(
            f"{n};{d:%d.%m.%Y};{s};{h}\n"
            for n, d, s, h in [
                ("José Müller", date(2026, 3, 2), "present", "7,5"),
                ("José Müller", date(2026, 3, 3), "late", "6,25"),
                ("Zoë Brontë", date(2026, 3, 2), "absent", "0"),
                ("Zoë Brontë", date(2026, 3, 13), "present", "8"),
            ]
        ),
        encoding="cp1252",
    )

    projects = {
        "Website Revamp": ["Design", "Build", "QA", "Launch"],
        "CRM Migration": ["Data audit", "Mapping", "Import", "Training"],
        "Office Move": ["Lease", "Fit-out", "Move day"],
    }
    owners = ["Alice", "Ben", "Carla", "Dan"]
    proj = []
    for p, tasks in projects.items():
        for i, t in enumerate(tasks):
            pct = rng.choice([0, 25, 50, 75, 100])
            status = {0: "Not Started", 100: "Done"}.get(
                pct, rng.choice(["In Progress", "Blocked"])
            )
            proj.append((p, t, owners[i % 4], status, pct, date(2026, 10 + i % 3, 1 + i * 7)))
    write(
        "project_status.csv",
        "Project,Task,Owner,Status,% Complete,Due Date\n"
        + "".join(f"{p},{t},{o},{s},{pc}%,{d.isoformat()}\n" for p, t, o, s, pc, d in proj),
    )

    state = {
        "Not Started": "Not started",
        "Done": "Complete",
        "In Progress": "WIP",
        "Blocked": "On Hold",
    }
    messy_proj: list[list[object]] = [
        ["Milestone", "Assigned To", "State", "Progress", "Deadline", "Workstream", "Budget"]
    ]
    for i, (p, t, o, s, pc, d) in enumerate(proj):
        due: object = datetime(d.year, d.month, d.day) if i % 2 else d.isoformat()
        messy_proj.append([t, o, state[s], pc / 100, due, p, 1000 * (i + 1)])
        if i == 3:
            messy_proj.append([None] * 7)
    messy_proj += [
        ["Signage", "Dan", "WIP", 1.5, "2026-12-01", "Office Move", 500],
        [None, "Ben", None, None, None, None, None],
    ]
    xlsx("project_messy.xlsx", messy_proj)

    # Edge cases from the brief.
    write("empty.csv", b"")
    write("header_only.csv", "Date,Category,Description,Amount\n")
    write(
        "unknown_type.csv",
        "Product,SKU,Warehouse,Quantity,Unit Price\n"
        "Widget,W-1,North,10,2.50\nGadget,G-7,South,4,9.99\n",
    )
    write(
        "ambiguous.csv",
        "Employee,Hours,Amount,Category,Date\n"
        "Alice,8,120.00,Overtime,2026-03-02\nBen,6,90.00,Overtime,2026-03-02\n",
    )
    write(
        "duplicate_columns.csv",
        "Date,Amount,Amount,Category,Description\n"
        "2026-01-05,100.00,999,Sales,First amount wins\n"
        "2026-01-06,-40.00,999,Travel,Taxi\n",
    )
    write(
        "missing_required.csv",
        "Date,Category,Description,Type\n"
        "2026-01-05,Sales,Invoice,Revenue\n2026-01-06,Rent,January rent,Expense\n",
    )
    write(
        "blank_and_invalid.csv",
        "\n".join(
            [
                "Employee,Date,Status,Hours",
                "Alice,2026-03-02,Present,8",
                ",,,",
                "Ben,2026-03-02,,",
                "Carla,not a date,Present,8",
                "Dan,2026-03-02,Holidaying,8",
                "Eve,2026-03-02,Present,abc",
                "Alice,2026-03-03,,7.5",
                "",
                "Ben,2026-03-03,Absent,0",
            ]
        )
        + "\n",
    )
    write(
        "not_a_spreadsheet.png",
        base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNkYPhfDwAChwGA60e6kgAAAABJRU5ErkJggg=="
        ),
    )
    write("corrupt.xlsx", b"PK\x03\x04" + bytes(rng.randrange(256) for _ in range(512)))


def stress() -> None:
    """Worst realistic data (break-ui fixtures): long names, huge amounts, many groups,
    and counts of exactly 1."""
    out = OUT / "stress"
    out.mkdir(exist_ok=True)
    categories = [
        "Professional Services – Legal & Regulatory Compliance (External Counsel)",
        "Information Technology – Cloud Infrastructure & SaaS Subscriptions",
        "Travel",
        "Rent",
        "R&D",
        "Salaries & Wages – Fund Administration Operations (EMEA)",
        "Marketing",
        "Insurance",
        "Depreciation",
        "Bank Charges & FX Revaluation Losses",
        "Utilities",
        "Training",
        "Recruitment",
        "Office Supplies",
    ]
    rows = ["Date,Category,Description,Type,Amount"]
    for m in range(30):  # 2.5 years of monthly data
        y, mo = 2024 + (m // 12), m % 12 + 1
        fee = f"{rng.uniform(4e8, 9.9e8):.2f}"
        memo = (
            "Quarterly fee invoice for Northwind Industries Holdings Master Fund SPC – "
            f"Segregated Portfolio {m}"
        )
        rows.append(f'{y}-{mo:02d}-03,Fund Administration Fees,"{memo}",Revenue,"{fee}"')
        for i, cat in enumerate(categories):
            amount = rng.uniform(1e7, 9e8) if i < 3 else rng.uniform(1e3, 5e6)
            memo = (
                "Payment to Bartholomew Fitzgerald-Montgomery & Partners LLP "
                f"(ref. INV-2024-{m:03d}-{i:02d})"
            )
            rows.append(f'{y}-{mo:02d}-{5 + i:02d},"{cat}","{memo}",Expense,"{amount:.2f}"')
    rows.append(
        '2026-06-28,Fund Administration Fees,Largest possible amount,Revenue,"999999999999999.99"'
    )
    write("stress/financial_worst_case.csv", "\n".join(rows) + "\n")

    people = [
        "Aleksandra Wiśniewska-Kowalczyk",
        "Jo",
        "Bartholomew Fitzgerald-Montgomery III",
        "Nguyễn Thị Minh Khai",
        "Zoë Brontë",
        "Siobhán Ní Bhriain-O'Sullivan",
    ] + [f"Employee {i:03d} (Contractor – Luxembourg Office)" for i in range(30)]
    states = ["Present"] * 6 + ["Late", "Absent", "On leave"]
    att = ["Employee,Date,Status,Hours Worked"]
    d = date(2026, 1, 5)
    for _ in range(90):  # ~3 months, weekly buckets
        if d.weekday() < 5:
            for person in people:
                s_ = rng.choice(states)
                att.append(
                    f'"{person}",{d.isoformat()},{s_},{0 if s_ in ("Absent", "On leave") else 8}'
                )
        d += timedelta(days=1)
    write("stress/attendance_worst_case.csv", "\n".join(att) + "\n")

    projects = (
        [
            f"Enterprise Resource Planning Migration – Phase {i} (Finance, Procurement & HR)"
            for i in range(1, 8)
        ]
        + [
            "AML/KYC Remediation Programme – Cayman Islands & British Virgin Islands Entities",
            "Q4",
            "Office Move",
            "Client Portal v2",
        ]
        + [f"Regulatory Reporting – AIFMD Annex IV Workstream {i}" for i in range(11)]
    )
    tasks = [
        "Requirements sign-off with stakeholders across Finance, Operations and Compliance",
        "Build",
        "UAT",
        "Data migration dry run #3 (production-like volumes, 14M rows)",
        "Go-live",
    ]
    owners = ["Aleksandra Wiśniewska-Kowalczyk", "Jo", "", "Bartholomew Fitzgerald-Montgomery III"]
    proj = ["Project,Task,Owner,Status,% Complete,Due Date"]
    for i, pr in enumerate(projects):
        for j, t in enumerate(tasks):
            pct = rng.choice([0, 10, 45, 80, 100])
            st = {0: "Not Started", 100: "Done"}.get(pct, rng.choice(["In Progress", "Blocked"]))
            due = date(2026, 6 + (i + j) % 7, 1 + j * 5)
            proj.append(f'"{pr}","{t}","{owners[(i + j) % 4]}",{st},{pct}%,{due.isoformat()}')
    write("stress/project_worst_case.csv", "\n".join(proj) + "\n")

    # Counts of exactly one (pluralisation).
    write("stress/financial_one.csv", "Date,Category,Amount\n2026-01-05,Rent,-1200.00\n")
    write("stress/attendance_one.csv", "Employee,Date,Status\nJo,2026-01-05,Absent\n")
    write("stress/project_one.csv", "Task,Status,Due Date\nGo-live,Blocked,2026-01-05\n")


if __name__ == "__main__":
    main()
    stress()
