"""Generate realistic demo reports in /samples/realistic: a consultancy's general ledger, a
café's bank statement, an operations team's attendance and a PMO portfolio status sheet.

The figures follow real patterns (payroll on the 25th, rent on the 1st, quarterly insurance,
weekend trade, leave in blocks, slipping projects) so the dashboards have something to say.
Fixed seed: the same files every run. The demo "today" is 2026-11-27.

Run: uv run python scripts/make_realistic.py
"""

import csv
import random
from datetime import date, timedelta
from pathlib import Path

import openpyxl

OUT = Path(__file__).resolve().parents[2] / "samples" / "realistic"
TODAY = date(2026, 11, 27)
rng = random.Random(2026)


def days(start: date, end: date) -> list[date]:
    return [start + timedelta(n) for n in range((end - start).days + 1)]


def money(low: float, high: float) -> float:
    return round(rng.uniform(low, high), 2)


def write_csv(name: str, header: list[str], rows: list[list[object]]) -> None:
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(header)
        w.writerows(rows)


def write_xlsx(name: str, sheet: str, header: list[str], rows: list[list[object]]) -> None:
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = sheet
    ws.append(header)
    for row in rows:
        ws.append(row)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = max(
            12, min(48, max(len(str(c.value or "")) for c in col) + 2)
        )
    wb.save(OUT / name)


# --- Consultancy general ledger, Jan to 26 Nov 2026 -------------------------------------

CLIENTS = [
    "Meridian Freight Ltd",
    "Calder Health Trust",
    "Northgate Retail Group",
    "Avonmore Capital Partners",
    "Bluewater Utilities",
    "Kestrel Engineering",
    "Ferris & Lane Solicitors",
    "Orchard Hill Academies",
]
RETAINERS = [("Avonmore Capital Partners", 9000.0), ("Bluewater Utilities", 6500.0),
             ("Ferris & Lane Solicitors", 4200.0)]  # fmt: skip
SOFTWARE = [
    ("Microsoft 365 Business Standard", "Microsoft Ireland", 22 * 11.70),
    ("Slack Pro", "Slack Technologies", 22 * 8.25),
    ("Jira and Confluence", "Atlassian", 412.00),
    ("Xero accounting", "Xero", 59.00),
    ("HubSpot Sales Hub", "HubSpot", 450.00),
    ("Zoom Workplace", "Zoom Communications", 139.90),
    ("Adobe Creative Cloud (3 seats)", "Adobe", 3 * 62.99),
]
TRAVEL = [
    ("Return flight to {city}", "Aer Lingus", 140, 520),
    ("Hotel, {n} nights in {city}", "Premier Inn", 180, 640),
    ("Rail fare to {city}", "Irish Rail", 38, 96),
    ("Taxi from airport", "FreeNow", 24, 68),
    ("Car hire, {n} days", "Hertz", 110, 330),
]
CITIES = ["London", "Manchester", "Belfast", "Cork", "Galway", "Edinburgh", "Amsterdam"]
SEASON = {1: 0.92, 2: 0.97, 3: 1.05, 4: 1.0, 5: 1.04, 6: 1.02, 7: 0.9, 8: 0.74, 9: 1.08,
          10: 1.12, 11: 1.15}  # fmt: skip


def ledger() -> list[list[object]]:
    rows: list[tuple[date, str, str, str, str, float]] = []
    inv = 1140

    def add(d: date, kind: str, cat: str, desc: str, who: str, amount: float) -> None:
        if d <= date(2026, 11, 26):
            rows.append((d, kind, cat, desc, who, round(amount, 2)))

    for month in range(1, 12):
        first = date(2026, month, 1)
        month_name = first.strftime("%B")
        workdays = [d for d in days(first, (first + timedelta(32)).replace(day=1) - timedelta(1))
                    if d.weekday() < 5]  # fmt: skip
        s = SEASON[month]

        # Revenue: project invoices, monthly retainers, workshops, bank interest.
        for _ in range(rng.randint(5, 7)):
            inv += 1
            client = rng.choice(CLIENTS)
            add(rng.choice(workdays), "Income", "Consulting fees",
                f"INV-{inv} {rng.choice(['Discovery phase', 'Process review', 'Delivery sprint', 'Data strategy', 'Change management', 'Operating model'])}",  # noqa: E501
                client, money(6500, 21500) * s)  # fmt: skip
        for client, fee in RETAINERS:
            inv += 1
            add(workdays[1], "Income", "Retainers", f"INV-{inv} Monthly advisory retainer",
                client, fee)  # fmt: skip
        if rng.random() < 0.6:
            inv += 1
            add(rng.choice(workdays), "Income", "Training", f"INV-{inv} Leadership workshop",
                rng.choice(CLIENTS), money(2400, 7800))  # fmt: skip
        add(workdays[-1], "Income", "Interest", "Deposit account interest", "AIB",
            money(38, 124))  # fmt: skip

        # Expenses that arrive on the same day every month.
        salaries = 54800 * (1.04 if month >= 4 else 1) * (1 + 0.012 * (month >= 9))
        payday = date(2026, month, 25)
        while payday.weekday() >= 5:
            payday -= timedelta(1)
        add(payday, "Expense", "Salaries", f"Payroll {month_name} 2026 (22 staff)",
            "Payroll", salaries + money(-600, 600))  # fmt: skip
        add(payday, "Expense", "Payroll taxes", f"PAYE, PRSI and USC {month_name}",
            "Revenue Commissioners", salaries * 0.112)  # fmt: skip
        add(workdays[0], "Expense", "Rent", "Office lease, 3rd floor, 21 Quay Street",
            "Quayside Properties", 8750.00)  # fmt: skip
        add(workdays[0], "Expense", "Office costs", "Office cleaning (monthly contract)",
            "BrightClean Services", 640.00)  # fmt: skip
        for desc, vendor, amount in SOFTWARE:
            add(first + timedelta(rng.randint(0, 6)), "Expense", "Software", desc, vendor,
                amount)  # fmt: skip
        add(first + timedelta(rng.randint(2, 5)), "Expense", "Software", "AWS hosting",
            "Amazon Web Services", money(610, 1380))  # fmt: skip
        add(workdays[3], "Expense", "Professional fees", "Monthly bookkeeping and payroll",
            "Doyle Hart Accountants", 1150.00)  # fmt: skip
        add(workdays[-1], "Expense", "Bank charges", "Account and card fees", "AIB",
            money(34, 61))  # fmt: skip

        # Utilities: electricity follows the weather.
        winter = month in (1, 2, 3, 11, 12)
        add(workdays[9], "Expense", "Utilities", "Electricity", "Electric Ireland",
            money(610, 790) if winter else money(380, 520))  # fmt: skip
        add(workdays[4], "Expense", "Utilities", "Fibre broadband 1 Gb", "Eir Business", 189.00)
        add(workdays[4], "Expense", "Utilities", "Mobile phones (22 lines)", "Vodafone",
            money(318, 372))  # fmt: skip

        # Marketing: steady ads, plus the September conference.
        add(workdays[2], "Expense", "Marketing", "Search ads", "Google Ireland",
            money(950, 1450))  # fmt: skip
        add(workdays[2], "Expense", "Marketing", "Sponsored content", "LinkedIn Ireland",
            money(600, 1100))  # fmt: skip
        if month == 9:
            add(
                date(2026, 9, 14),
                "Expense",
                "Marketing",
                "Gold sponsorship, Future of Work Summit",
                "Summit Events Ltd",
                12500.00,
            )
            add(date(2026, 9, 16), "Expense", "Marketing", "Exhibition stand build and print",
                "StandOut Displays", 3860.00)  # fmt: skip

        # Travel and client meals, busier when trade is.
        for _ in range(round(rng.randint(4, 9) * s)):
            desc, vendor, low, high = rng.choice(TRAVEL)
            add(rng.choice(workdays), "Expense", "Travel",
                desc.format(city=rng.choice(CITIES), n=rng.randint(1, 3)), vendor,
                money(low, high))  # fmt: skip
        for _ in range(rng.randint(2, 5)):
            add(rng.choice(workdays), "Expense", "Meals and entertainment",
                f"Client lunch, {rng.choice(CLIENTS)}",
                rng.choice(["The Winding Stair", "Fade Street Social", "Etto", "Pichet"]),
                money(64, 310))  # fmt: skip
        add(rng.choice(workdays), "Expense", "Office costs", "Stationery and printer toner",
            "Viking Direct", money(48, 236))  # fmt: skip

        # Quarterly and one-off costs.
        if month in (1, 4, 7, 10):
            add(workdays[5], "Expense", "Insurance", "Professional indemnity (quarterly)",
                "Allianz", 3240.00)  # fmt: skip
        if month == 3:
            add(date(2026, 3, 18), "Expense", "Equipment", "8 x MacBook Pro 14 (laptop refresh)",
                "Apple Ireland", 8 * 2149.00)  # fmt: skip
            add(date(2026, 3, 27), "Expense", "Professional fees", "Statutory audit FY2025",
                "Doyle Hart Accountants", 9800.00)  # fmt: skip
        if month in (5, 10):
            add(rng.choice(workdays), "Expense", "Equipment", "27-inch monitors (x4)", "Dell",
                4 * 289.00)  # fmt: skip
        if month == 6:
            add(date(2026, 6, 11), "Expense", "Professional fees",
                "Contract review, Northgate framework agreement", "Mason Hayes & Curran",
                2750.00)  # fmt: skip

    rows.sort(key=lambda r: r[0])
    return [[d.isoformat(), f"GL-{n:05d}", kind, cat, desc, who, f"{amount:.2f}"]
            for n, (d, kind, cat, desc, who, amount) in enumerate(rows, start=20412)]  # fmt: skip


# --- Café bank statement, Aug to Oct 2026 (Debit / Credit columns) -----------------------


def cafe() -> list[list[object]]:
    rows: list[list[object]] = []
    balance = 18420.55

    def add(d: date, desc: str, cat: str, debit: float = 0.0, credit: float = 0.0) -> None:
        nonlocal balance
        balance = round(balance + credit - debit, 2)
        rows.append([d, desc, cat, round(debit, 2) or None, round(credit, 2) or None, balance])

    for d in days(date(2026, 8, 1), date(2026, 10, 31)):
        busy = {5: 1.45, 6: 1.25}.get(d.weekday(), 1.0) * (0.9 if d.month == 8 else 1.0)
        add(d, f"Card settlement {d:%d/%m} SumUp", "Sales", credit=money(980, 1480) * busy)
        if d.weekday() == 0:
            add(d, "Cash lodgement, Main Street branch", "Sales", credit=money(640, 1120))
            add(d, "Roasted coffee beans 24 kg", "Cost of goods",
                debit=money(410, 470))  # fmt: skip
        if d.weekday() in (1, 4):
            add(d, "Dairy order, milk and oat milk", "Cost of goods", debit=money(180, 260))
        if d.weekday() in (0, 3):
            add(d, "Bakery order, pastries and bread", "Cost of goods", debit=money(240, 350))
        if d.weekday() == 4 and d.isocalendar().week % 2 == 0:
            add(d, "Staff wages, fortnight (6 staff)", "Wages", debit=money(6900, 7350))
        if d.day == 1:
            add(d, "Shop rent, 14 Main Street", "Rent", debit=3150.00)
            add(d, "SumUp card fees, previous month", "Fees", debit=money(260, 330))
        if d.day == 12:
            add(d, "Electricity and gas", "Utilities", debit=money(520, 690))
            add(d, "Waste collection", "Utilities", debit=86.50)
        if d.day == 20:
            add(d, "Packaging, cups and lids", "Supplies", debit=money(290, 380))
    add(date(2026, 9, 23), "Espresso machine repair, group head and pump", "Repairs",
        debit=1840.00)  # fmt: skip
    return rows


# --- Operations team attendance, 1 Sep to 26 Nov 2026 -------------------------------------

STAFF = {
    "Customer Support": ["Aoife Byrne", "Daniel Okafor", "Priya Nair", "Seán Murphy",
                         "Hannah Kowalski", "Liam Doherty", "Mei Lin Chen", "Grace Adeyemi"],
    "Warehouse": ["Tomás Ruiz", "Ciarán Walsh", "Oleksandr Bondar", "Niamh Kelly",
                  "Patrick Nolan", "Andrei Popescu", "Kevin Brennan", "Joanna Wiśniewska",
                  "Darragh Quinn"],
    "Finance": ["Rachel Fitzgerald", "Mohammed Al-Rashid", "Emma Clarke", "Fionn Gallagher"],
    "Sales": ["Sophie Martin", "James O'Connor", "Isabel Ferreira", "Conor Lynch",
              "Zara Ahmed", "Luca Bianchi"],
    "IT": ["Ravi Sharma", "Ellen Moriarty", "Marcus Johnson", "Katie Duffy"],
}  # fmt: skip


def attendance() -> list[list[object]]:
    workdays = [d for d in days(date(2026, 9, 1), date(2026, 11, 26)) if d.weekday() < 5]
    rows: list[list[object]] = []
    for dept, people in STAFF.items():
        for name in people:
            # Each person has their own habits; a few run late or call in sick more often.
            late_rate = rng.choice([0.01, 0.02, 0.03, 0.03, 0.06, 0.11])
            sick_rate = rng.choice([0.005, 0.01, 0.01, 0.02, 0.035])
            absent_rate = rng.choice([0.005, 0.01, 0.015, 0.02, 0.03, 0.05])
            leave: set[date] = set()
            for _ in range(rng.choice([0, 1, 1, 2])):
                start = rng.randrange(len(workdays) - 5)
                leave.update(workdays[start : start + rng.randint(2, 5)])
            sick_run = 0
            for d in workdays:
                if d in leave:
                    rows.append([name, dept, d, "Annual Leave", None, 0])
                    continue
                if sick_run or rng.random() < sick_rate:
                    sick_run = sick_run - 1 if sick_run else rng.choice([0, 0, 1, 2])
                    rows.append([name, dept, d, "Sick Leave", None, 0])
                    continue
                if rng.random() < absent_rate:
                    rows.append([name, dept, d, "Absent", None, 0])
                    continue
                start_hour = 7 if dept == "Warehouse" else 9
                if rng.random() < late_rate:
                    mins = rng.randint(12, 75)
                    hours = round(rng.uniform(7.5, 8.5) - mins / 60, 2)
                    rows.append([name, dept, d, "Late", f"{start_hour + mins // 60:02d}:"
                                 f"{mins % 60:02d}", hours])  # fmt: skip
                    continue
                remote = dept in ("Finance", "IT", "Sales") and d.weekday() in (0, 4)
                early = rng.randint(0, 14)
                base = 9.0 if dept == "Warehouse" else 8.0
                rows.append([name, dept, d, "Remote" if remote and rng.random() < 0.7 else
                             "Present", f"{start_hour - 1:02d}:{60 - early:02d}" if early
                             else f"{start_hour:02d}:00", round(base + rng.uniform(-0.4, 0.9),
                                                               2)])  # fmt: skip
    rows.sort(key=lambda r: (r[2], r[1], r[0]))
    return [[r[0], r[1], r[2].isoformat(), *r[3:]] for r in rows]


# --- PMO portfolio status, as of 27 Nov 2026 ----------------------------------------------

D = date.fromisoformat
PROJECTS: list[tuple[str, list[tuple[str, str, str, int, str, str, str]]]] = [
    ("Customer Portal Rebuild", [
        ("Discovery and user interviews", "Sophie Martin", "Done", 100, "2026-08-03", "2026-08-28", "High"),  # noqa: E501
        ("Information architecture", "Ellen Moriarty", "Done", 100, "2026-08-24", "2026-09-18", "Medium"),  # noqa: E501
        ("Design system and UI kit", "Ellen Moriarty", "Done", 100, "2026-09-07", "2026-10-16", "High"),  # noqa: E501
        ("Account and billing pages", "Ravi Sharma", "In Progress", 70, "2026-10-12", "2026-12-11", "High"),  # noqa: E501
        ("Single sign-on integration", "Marcus Johnson", "In Review", 90, "2026-10-19", "2026-12-04", "High"),  # noqa: E501
        ("Support ticket history view", "Katie Duffy", "In Progress", 45, "2026-11-02", "2026-12-18", "Medium"),  # noqa: E501
        ("Accessibility audit (WCAG 2.2 AA)", "Ellen Moriarty", "Not Started", 0, "2026-12-14", "2027-01-15", "High"),  # noqa: E501
        ("User acceptance testing", "Aoife Byrne", "Not Started", 0, "2027-01-11", "2027-01-22", "High"),  # noqa: E501
        ("Go-live and hypercare", "Ravi Sharma", "Not Started", 0, "2027-01-25", "2027-02-05", "High"),  # noqa: E501
    ]),
    ("ERP Migration to Dynamics 365", [
        ("Chart of accounts mapping", "Rachel Fitzgerald", "Done", 100, "2026-06-01", "2026-07-10", "High"),  # noqa: E501
        ("Vendor master data cleanse", "Emma Clarke", "Done", 100, "2026-07-06", "2026-08-21", "Medium"),  # noqa: E501
        ("Customer master data cleanse", "Mohammed Al-Rashid", "In Progress", 60, "2026-08-17", "2026-10-30", "High"),  # noqa: E501
        ("Inventory integration with WMS", "Marcus Johnson", "Blocked", 35, "2026-09-14", "2026-11-13", "High"),  # noqa: E501
        ("Payroll interface", "Fionn Gallagher", "On Hold", 20, "2026-10-05", "2026-11-20", "Medium"),  # noqa: E501
        ("Parallel run (October close)", "Rachel Fitzgerald", "In Progress", 40, "2026-11-02", "2026-12-04", "High"),  # noqa: E501
        ("Finance team training", "Emma Clarke", "Not Started", 0, "2026-12-01", "2026-12-11", "Medium"),  # noqa: E501
        ("Cutover", "Rachel Fitzgerald", "Not Started", 0, "2026-12-14", "2026-12-18", "High"),  # noqa: E501
    ]),
    ("Warehouse Barcode Rollout", [
        ("Scanner hardware procurement", "Ciarán Walsh", "Done", 100, "2026-04-06", "2026-05-01", "High"),  # noqa: E501
        ("Bin location labelling", "Tomás Ruiz", "Done", 100, "2026-05-04", "2026-06-12", "Medium"),  # noqa: E501
        ("Goods-in scanning workflow", "Oleksandr Bondar", "Done", 100, "2026-06-01", "2026-07-17", "High"),  # noqa: E501
        ("Pick and pack scanning", "Niamh Kelly", "Done", 100, "2026-07-06", "2026-08-28", "High"),  # noqa: E501
        ("Staff training, all shifts", "Patrick Nolan", "Done", 100, "2026-08-24", "2026-09-25", "Medium"),  # noqa: E501
        ("Post-implementation review", "Ciarán Walsh", "Done", 100, "2026-10-05", "2026-10-16", "Low"),  # noqa: E501
    ]),
    ("GDPR Data Retention Review", [
        ("Record of processing activities", "Isabel Ferreira", "Done", 100, "2026-09-01", "2026-09-30", "High"),  # noqa: E501
        ("Retention schedule draft", "Isabel Ferreira", "Done", 100, "2026-10-01", "2026-10-23", "High"),  # noqa: E501
        ("CRM deletion rules", "Conor Lynch", "In Progress", 55, "2026-10-19", "2026-12-02", "High"),  # noqa: E501
        ("Email archive purge", "Katie Duffy", "In Progress", 30, "2026-11-02", "2026-12-04", "Medium"),  # noqa: E501
        ("Staff awareness session", "Isabel Ferreira", "Not Started", 0, "2026-12-01", "2026-12-08", "Low"),  # noqa: E501
        ("DPO sign-off", "Mohammed Al-Rashid", "Not Started", 0, "2026-12-08", "2026-12-10", "High"),  # noqa: E501
    ]),
    ("Sales Kickoff 2027", [
        ("Venue booking", "Zara Ahmed", "Done", 100, "2026-10-05", "2026-10-30", "Medium"),
        ("Agenda and speakers", "Sophie Martin", "In Progress", 50, "2026-11-02", "2026-12-18", "Medium"),  # noqa: E501
        ("FY2027 territory plans", "James O'Connor", "Not Started", 0, "2026-12-07", "2027-01-15", "High"),  # noqa: E501
        ("Product training content", "Luca Bianchi", "Not Started", 0, "2027-01-04", "2027-01-29", "Medium"),  # noqa: E501
        ("Awards and recognition", "Zara Ahmed", "Not Started", 0, "2027-01-11", "2027-02-05", "Low"),  # noqa: E501
    ]),
    ("Office Network Upgrade", [
        ("Site survey", "Marcus Johnson", "Done", 100, "2026-09-07", "2026-09-18", "Medium"),
        ("Switch and firewall order", "Ravi Sharma", "Done", 100, "2026-09-21", "2026-10-09", "High"),  # noqa: E501
        ("Wi-Fi 6E access points", "Katie Duffy", "In Progress", 80, "2026-10-12", "2026-11-20", "Medium"),  # noqa: E501
        ("Weekend cutover", "Marcus Johnson", "Not Started", 0, "2026-11-28", "2026-11-29", "High"),  # noqa: E501
        ("Decommission old switches", "Ravi Sharma", "Not Started", 0, "2026-11-30", "2026-12-11", "Low"),  # noqa: E501
    ]),
]  # fmt: skip


def portfolio() -> list[list[object]]:
    return [[project, task, owner, status, f"{pct}%", D(start), D(due), priority]
            for project, tasks in PROJECTS
            for task, owner, status, pct, start, due, priority in tasks]  # fmt: skip


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    write_csv("consulting_ledger_2026.csv",
              ["Date", "Reference", "Type", "Category", "Description", "Counterparty", "Amount"],
              ledger())  # fmt: skip
    write_xlsx("cafe_bank_statement_q3_2026.xlsx", "Statement",
               ["Date", "Description", "Category", "Debit", "Credit", "Balance"],
               cafe())  # fmt: skip
    write_csv("operations_attendance_sep_nov_2026.csv",
              ["Employee", "Department", "Date", "Status", "Clock In", "Hours Worked"],
              attendance())  # fmt: skip
    write_xlsx("pmo_portfolio_status_nov_2026.xlsx", "Portfolio",
               ["Project", "Task", "Owner", "Status", "% Complete", "Start Date", "Due Date",
                "Priority"], portfolio())  # fmt: skip
    for f in sorted(OUT.iterdir()):
        print(f.name, f.stat().st_size)


if __name__ == "__main__":
    main()
