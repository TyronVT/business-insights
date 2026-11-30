# Business Insights

Upload spreadsheets of business reports (CSV or XLSX). The system reads each file, works out
whether it is a **financial**, **attendance** or **project status** report, saves the cleaned
records to PostgreSQL, and shows a dashboard with key figures, graphs and a searchable table.

```
Browser ──► nginx (:8080) ──► FastAPI (:8000) ──► S3 (file) + Postgres (report row) + SQS (job)
                                                                    │
                                     SQS trigger ──► Lambda: extract → classify → save ──► Postgres
```

## Run it

Requirements: Docker with Compose v2. Nothing else.

```sh
docker compose up --build
```

First start takes a few minutes (images, Lambda package build). Then:

- App: http://localhost:8080
- API docs (OpenAPI): http://localhost:8000/docs

Try the files in [`samples/`](samples/): clean and messy reports of each type plus every edge
case from the brief. [`samples/realistic/`](samples/realistic/) holds demo reports with
realistic figures and names (a consultancy ledger, a café bank statement, a team's attendance,
a project portfolio), made by `backend/scripts/make_realistic.py`.

For a correctness run over ~330 generated files (every format, size and failure the code
handles), build the corpus, predict each result with an independent re-implementation, then
upload everything to the running app and diff records, rejected rows and dashboards:

```sh
cd backend
uv run python scripts/make_bulk.py                                  # ../samples/bulk (gitignored)
uv run python scripts/bulk_oracle.py ../samples/bulk /tmp/oracle    # --today YYYY-MM-DD
uv run python scripts/bulk_check.py ../samples/bulk /tmp/oracle /tmp/check
```

All credentials are dummy local values written in `docker-compose.yml`; there is nothing to
configure. LocalStack is pinned to Community `4.12`, which needs no auth token.

> If you change backend code while the stack is running, run
> `docker compose up -d --build && docker compose up -d --force-recreate localstack` so the
> Lambda is redeployed with the new package.

## Run the tests

Backend tests need the Compose Postgres (they create a separate `bi_test` database) and
[uv](https://docs.astral.sh/uv/):

```sh
docker compose up -d postgres
cd backend
uv sync --extra api
uv run pytest            # 200 tests: engine, report types, pipeline, every API slice
uv run ruff check . && uv run ruff format --check . && uv run mypy app
```

Frontend:

```sh
cd frontend
npm ci
npm test                 # 47 tests: Vitest + Testing Library + axe-core accessibility checks
npm run lint && npm run format:check && npm run typecheck
```

## Code structure

The backend is organised as **vertical slices**. Each feature lives in one folder with its
own tests, so adding a feature means adding a folder, not editing files across layers.

```
backend/app/
  core/                    config, database, S3/SQS, error handling (no business logic)
  processing/              shared engine: extract, normalize, classify, save, pipeline
  features/
    reports/               one folder per use case (API route + its test)
      upload_report/       route.py, test_upload_report.py
      list_reports/
      get_report/
      get_dashboard/
      get_fields/
      list_records/
      export_records/
      list_rejected_rows/
      models.py            Report, RejectedRow, status and type enums
      status.py            status model (allowed transitions)
      router.py            mounts every slice under /api/reports
    report_types/          one folder per report type (a plugin)
      base.py              the contract every type implements
      registry.py          the list of known types
      financial/           fields.py, model.py, build.py, dashboard.py, table.py, test_financial.py
      attendance/
      project_status/
  lambda_handler.py        SQS entry point (thin)
  main.py                  FastAPI app
backend/tests/             engine and cross-cutting tests (extraction, samples, pipeline)
backend/scripts/           sample generators and the bulk corpus, oracle and live-app checker

frontend/src/
  shared/                  API client, formatting, generic components (tabs, logo, states),
                           test helpers and the axe accessibility test
  features/reports/
    layout/                app shell: header, report sidebar, main area
    home/  list/  detail/  upload/  tabs/  filters/   one folder per area, tests alongside
    components/            status badges and icons shared by the areas
    reportTypes.ts         the only per-type frontend settings (labels, icons, colours)
```

Backend folders are namespace packages: there are no empty `__init__.py` files. pytest runs with
`--import-mode=importlib` and mypy with `explicit_package_bases` so both resolve them from
`backend/`. The only `__init__.py` files left are the report-type ones, which define each `PLUGIN`.

### Adding a report type (e.g. "inventory")

1. Copy `backend/app/features/report_types/financial/` to `inventory/` and fill in:
   - `fields.py`: header synonyms, required fields, and value words for evidence;
   - `model.py`: the record table;
   - `build.py`: one row to one record;
   - `dashboard.py`: KPIs and charts (SQL);
   - `table.py`: records table columns, filters and search;
   - `__init__.py`: the `PLUGIN`.
2. Add the plugin to `registry.py` and an `INVENTORY` member to `ReportType`.
3. `uv run alembic revision --autogenerate -m "inventory"`, then add
   `op.execute("ALTER TYPE report_type ADD VALUE 'inventory'")` to the migration.
4. Add a label in `frontend/src/features/reports/reportTypes.ts`.

Classification, saving, the records API, the dashboard API and the dashboard UI pick the type
up automatically. `tests/test_save.py::test_every_type_has_a_complete_plugin` checks the
plugin is consistent.

### Adding an endpoint

Create `backend/app/features/reports/<use_case>/route.py` with an `APIRouter`, put its test
next to it, and add one line to `features/reports/router.py`.

**Dependency rule:** `core` depends on nothing; `processing` and `report_types` depend on
`core` and `reports/models`; the route slices sit on top. The Lambda imports only
`processing` and `report_types`, never FastAPI. A test (`tests/test_lambda_imports.py`)
blocks the web packages and imports the handler to enforce this.

## How it works

### Status model

`UPLOADED → EXTRACTED → CLASSIFIED → DONE`, with `REJECTED` from `EXTRACTED`/`CLASSIFIED` and
`FAILED` from any non-final status. Each status records a finished step.

Every change goes through `features/reports/status.py` (`advance`), a compare-and-set
`UPDATE … WHERE status = <expected>` checked against the allowed-transition table. A Postgres
trigger (migration `0002`) enforces the same table, so even a direct SQL update cannot make an
invalid move. The API has no endpoint that sets a status; clients only upload and read.

### Extraction (`processing/extract.py`)

- The format comes from the bytes, not the file name. `PK..` is read as XLSX (openpyxl,
  read-only, first non-empty sheet, cached formula values). Anything else is decoded as text:
  UTF-8 (BOM aware), UTF-16 (BOM), Windows-1252, then Latin-1.
- Known binary signatures (PDF, PNG, JPEG, GIF, legacy .xls), NUL bytes or many control
  characters end in **FAILED** with "This is not a spreadsheet: …".
- The CSV delimiter (`,` `;` tab `|`) is the one that gives the most rows the same width.
- The header is the first row at least half as wide as the widest of the first 20 rows, so title
  rows above the table are skipped. Blank rows are dropped and ragged rows are padded.
  Duplicate or empty headers become `Amount_2` and `column_3`.
- An empty file or a header without rows is readable, so it is marked `EXTRACTED` and then
  **REJECTED** with the reason.

### Classification (`processing/classify.py`, each type's `fields.py`)

Each report type has canonical fields with a weight and a list of header synonyms.

1. Headers are normalized: lowercase; currency codes, symbols and brackets stripped; camelCase
   and underscores split; `%` becomes "percent". `Amount ($)`, ` AMT ` and `amount` all match.
2. Each header is scored against every synonym: an exact match is 1.0, then token overlap
   (Jaccard), then fuzzy similarity for typos (`Emplyee`). Fields are assigned greedily, best
   score first; ties go to the first column that has values.
3. A type's score is the sum of `weight × match` over its assigned fields. Distinctive fields
   (amount, employee, hours, project, task, percent complete) weigh more than shared ones
   (date, status, owner).
4. Values count as evidence too. A column that is mostly attendance words
   (present/absent/late), task words (done/in progress/blocked) or transaction words
   (revenue/expense, debit/credit) adds a bonus to its type. It also maps that column when its
   header wording is unknown.
5. If the best score is under 3.0 the file is **REJECTED** as not matching any type. If the
   runner-up reaches 80% of the best score it is **REJECTED** as ambiguous; the message names
   both types. The scores and the column mapping are stored on the report.

**Why this approach:** it is deterministic, explainable (the stored scores show why a file got
its type), testable offline, fast, and needs no external service or API key. An ML or LLM
classifier would handle more exotic wording but is non-deterministic and harder to explain in
a rejection message. Adding a new header synonym is a one-line change in that type's `fields.py`.

### Saving (`processing/normalize.py`, `processing/save.py`, each type's `build.py`)

| Type | Required (else REJECTED) | Optional |
|---|---|---|
| Financial | date; amount, or separate revenue/expense columns | category (default "Uncategorized"), description, type |
| Attendance | employee, date, and status or hours | hours |
| Project status | project or task; status or percent complete | owner, due date |

- **Numbers:** currency symbols and codes, thousands separators (`1,234.50`, `1.234,56`,
  `1 234`, `1'234`), accounting negatives `(200)`, and a trailing minus.
- **Dates:** ISO, written dates (`Jan 7, 2026`), `20260108`, and Excel serial numbers. Day-first
  or month-first is decided per column: if any value has a first part above 12, the column is
  day-first.
- **Statuses:** mapped through vocabularies (`P`, `✓`, `Sick leave`, `WIP`, `On hold`, …).
  A missing status is derived from hours (attendance) or percent complete (projects), and the
  reverse.
- **Invalid rows:** a row with a missing required value or any invalid value is stored in
  `rejected_rows` with a reason and its original values. The rest of the file is still saved,
  and the count is shown on the report. If every row is invalid, the report is REJECTED.
- **Extra columns:** unmapped columns are kept per record in an `extra` JSONB column, for later
  backfills and migrations.

### Background processing (`processing/pipeline.py`, `lambda_handler.py`)

- **Duplicate messages:** a Postgres advisory lock per report allows one run at a time, and
  final reports are skipped, so duplicate SQS messages are harmless.
- **Half-finished runs:** a run that died part-way resumes from the stored status. The pure
  steps re-run from the S3 file; finished transitions are not repeated.
- **Records are replaced, never appended.** Delete, insert, and the `DONE` transition commit in
  one transaction, so a repeated run cannot duplicate data.
- **Errors:** expected outcomes end in REJECTED or FAILED with a message. Any unexpected error
  ends in FAILED with "Unexpected processing error: …". Only infrastructure errors (the database
  unreachable) are retried.
- **Retry limit:** SQS retries up to 3 receives, then moves the message to the dead-letter
  queue. On the last attempt the handler marks the report FAILED first, so it does not stay in
  a non-final status. Malformed messages are dropped and logged.
- **Lost jobs:** if a job disappears before any attempt finishes (the queue was recreated, or
  the worker died), the report would stay "In queue" forever. Listing or opening reports marks
  any report still unfinished 10 minutes after its last update as FAILED ("Processing stopped
  before it finished. Upload the file again."): longer than 3 attempts of 130 s can take.
- **Testing without AWS:** the processing logic has no AWS imports. The handler only parses
  messages, applies the retry policy and delegates.

### API

| Method | Path | Notes |
|---|---|---|
| POST | `/api/reports` | multipart `file`; 201, or 413 / 415 / 422 / 503 |
| GET | `/api/reports?type=&status=&page=&page_size=` | newest first |
| GET | `/api/reports/{id}` | includes reason, headers, column mapping, scores, counts |
| GET | `/api/reports/{id}/dashboard?filters=` | 409 `report_not_ready` unless DONE; with filters, built from the matching records only (422 `no_matching_records` if none) |
| GET | `/api/reports/{id}/fields` | every field you can filter by, with its type, operators and values |
| GET | `/api/reports/{id}/records?filters=&q=&sort=&order=&page=` | server-side filters, search, sort, pagination, and totals over all matches |
| GET | `/api/reports/{id}/records.csv?filters=&q=&sort=&order=` | CSV export of the matching records, streamed |
| GET | `/api/reports/{id}/rejected-rows` | paginated |

- **Error shape:** every error is `{"error": {"code", "message", "details"}}`, with the right
  HTTP status (404, 409, 413, 415, 422, 500, 503). Sort and filter fields are whitelisted.
- **Filters:** `filters` is a JSON list of `{"field", "op", "value"}`; all must match, and
  `in` matches any of its values. Fields are the report type's columns plus the file's own
  unmapped columns (`extra:<header>`). Operators depend on the type: text (contains, is, is
  not, is any of, is empty), number (=, ≠, >, ≥, <, ≤, between), date (before, after,
  between). Values are parsed like the file's values (`1,000`, `5 Jan 2026`). Fields come
  from a whitelist, values are bound parameters, at most 10 filters.
- **The file's own columns are typed.** When a report is saved, each unmapped column is
  profiled: all numbers, all dates, or text (with its values listed when there are 50 or
  fewer). Typed values go to `extra_values` (migration `0003`), so they can be filtered by
  range, sorted and totalled; `extra` keeps the original text.
- **One filter set for the whole report.** The same filters drive the dashboard (every key
  figure, graph and table is computed from the matching records), the records table (with
  sum, average, lowest and highest of each number column over all matches) and the CSV
  export. Cells that Excel would run as formulas are exported as text.
- **Upload size:** an upload whose declared size is too large is refused before the body is
  read. Otherwise the multipart body is spooled to disk and streamed to S3, never held in
  memory.
- **Dashboards:** aggregation runs in SQL (`date_trunc`, `FILTER`, `GROUP BY`). Every
  dashboard response has the same parts, ready to render:
  - key figures, each with its change against the previous period;
  - one main chart and a ranked breakdown with each item's share of the total (the financial
    overview has its own charts in their place);
  - one actionable table.

  Each report type also gets its own layout and centrepiece:

  | Type | Centrepiece | Then |
  |---|---|---|
  | Financial | **Things to watch**: one row per finding, led by its figure, with what to do next and a link to the category's transactions. Fixed rules, at most 5, most telling first: a category at 1.5× or more of its average earlier month (needs 2 earlier months and 5% of that month's spending); complete months that spent more than they earned (red, naming the largest costs, when the whole file is a loss); one category over 40% of spending; one payment over 25% of spending; one source over 70% of revenue. What the key figures already show (totals, profit, their change) is left out. Above it, the file's date span and the joined **From | To** date range | Revenue and expenses over time (toggle each figure; weekly, monthly, quarterly or yearly when there are at least 2 periods), revenue vs expenses bars, spending by category (donut and ranked list with month-over-month change; past the eighth, categories fold into one row that expands), largest transactions signed + and − |
  | Attendance | **Attendance by day**: a month calendar, one cell per date with its attendance rate and absent/late counts. Days below 95% turn amber, below 85% red; the rate is printed, so colour is never the only cue. Selecting a day narrows the dashboard to it and lists who was absent, late or on leave; selecting it again shows all dates. Arrows and **month and year selects** jump to any month with data. A **date range** is set with the joined **From | To** field beside the calendar. The key figures, graphs, table and the side summary (rate, counts, and everyone not present with their absent, late and leave days) cover the range; the calendar keeps showing the days around it, faded. It is the shared "Date is between" filter, so the Records tab and export follow it too. On the Overview the filter bar is hidden; it comes back only when filters set on the Records tab narrow the overview, so nothing is filtered out of sight. A selected day lists everyone not present, in a scrolling list | Rate over time, days by status, employees with the lowest attendance |
  | Project status | **Projects**: one row per project with health, lead, target date ("in 19 days", "5 days late") and progress; a row opens to its tasks. Over 20 projects, a search box (name or lead) and pages appear. Its side column holds **Tasks by status**; projects have no date range | Progress per project and the timeline show at most 15 projects, those that need attention most (off track first, then least complete), and say how many there are in total. Timeline (task dots on their due dates, target diamonds, a line for today), needs attention (overdue, this week, next week, later) |

  Every centrepiece has a text alternative: things to watch and deadlines are lists, the
  financial charts carry a hidden table of every value, and the calendar and timeline have a
  one-click Table view.

  A period that the data stops part-way through (a month with data only to the 1st) is shaded
  "Partial" on the financial charts, and the key figures and things to watch compare complete
  periods only, so a short last month does not read as a collapse.

  Project health has no history to work from, so it comes from the file alone, checked in
  this order (the row shows why):

  | Health | Rule |
  |---|---|
  | Completed | Every task is done |
  | Off track | A task that is not done is overdue, or the target date is in the past |
  | At risk | A task is blocked, or the target date is within 14 days and progress is under 75% |
  | On track | None of the above |

  The target date is the latest due date of the project's tasks; the lead is the owner with the
  most tasks. Relative dates count from the server's date.

  Every period between the first and last date is present, so charts have no silent gaps.
  Comparisons are made only between weeks or months, because day-over-day changes are noise.
  Small counts change by units ("−1"), not percent.

### Frontend

React + TypeScript (strict), TanStack Query for server data, and Zustand for client-only state
(upload queue with progress, list filters). Styled in Citco's navy (sampled from the logo,
`#012B73`) with IBM Plex Sans and a token-based stylesheet (`src/index.css`).

**Everything is one click away.** The layout is master–detail:
- The report list is a sidebar next to every page; one click opens any report.
- "Upload report" is always in the header. Files can also be dropped anywhere on the page.
  Each uploaded report opens in a tab, and the first one shows.
- Inside a report, tabs switch between Overview, Records and File details. The selected tab is
  in the URL, so links are shareable.
- **Report tabs:** every report you open gets a tab above the content, so several reports
  stay one click apart. Tabs are kept across reloads. A tab can close only after its report
  is processed; until then it shows a spinner. Closing the current tab shows the next one.
- **Start page:** with no report selected, the page asks for one thing: "Upload a file to get
  started".
- **Processing state:** while a report is processing, a step indicator shows how far it got;
  the page updates itself.
- **Rejected or failed reports:** the page shows the reason, what to do next, and the
  columns that were found.
- **File details:** explains how the type was decided (scores) and how each column was mapped.
- **Unused rows** (rows with missing or incorrect values) are kept out of the
  stakeholder view. The report header has only a quiet note, for example "The dashboard uses 12
  of the 16 rows in the file." One link opens them in a collapsed section under File details.
  The rows load only when someone opens that section.

**Visual direction** (from an "unslop" design pass, unslop by @heydamir, CC BY 4.0): exact,
composed, ledger-like.
- **Colour:** neutral ink-grey surfaces, with Citco navy used only for the primary action, the
  selected item and the one series that matters in each chart. Everything else is grey steps.
- **Type:** figures are set like a statement in IBM Plex Mono with tabular numbers, at weights
  400 and 500, in sentence case.
- **Status:** shown as a small dot plus words, never as coloured pills.
- **Layout:** one main chart (two thirds of the width) next to a ranked list, then one table.
- **Signature:** the notched rule from the Citco wordmark, once under each report title.

**Motion and touch** (chosen with a "find where motion helps, reject the rest" pass): a few
animations only, all on transform/opacity/colour with one ease-out curve, and all at or under
300 ms:
- **Report ready:** when a report finishes while you watch it, the result rises in. Switching to
  a report that is already done stays instant.
- **Upload messages:** they enter and leave from the same edge.
- **Drag overlay:** it fades in; dropping a file removes it at once.
- **Tooltips:** one tooltip for the whole app (Base UI). The first opens after 500 ms; after
  that, moving to the next item opens its tooltip at once, with no animation. Truncated text
  (file names, employee and project names, owners) shows a tooltip only when it is cut off.
- **Upload area:** the whole area is one button. Click anywhere, press Enter, or drop files.
  On hover the document lifts. While files are dragged over it, the document rises and its
  arrow bobs. It enters once on the first view.
- **Status changes:** status dots and step markers change colour smoothly.
- **Unused rows:** the section fades in when it opens.

Navigation, tabs, charts, numbers and tables do not animate: people use them many times a day,
or read data from them. Reduced motion keeps the fades and colour changes, removes movement and
slows spinners.

On touch screens:
- hover styles apply only to devices with a real pointer, so no highlight stays stuck after a
  tap;
- pressable controls scale down slightly when pressed;
- form fields are 16 px, so iOS does not zoom in;
- the layout uses `dvh`, and the upload messages clear the iPhone home indicator.

**Custom icons and illustrations** (`src/shared/icons/`): an icon set drawn for this product
on a 24 px grid (1.75 px stroke, round joins), with two-tone marks for the three report types:
- **Financial:** a banknote;
- **Attendance:** a calendar day with a check mark;
- **Project status:** timeline bars with a milestone.

Four spot illustrations (no reports, upload, no match, problem) stand on the notched rule
from the Citco wordmark. All assets are inline SVG using the theme's colour tokens: no icon
library, no image requests.

**Writing style: ASD-STE100 (Simplified Technical English).** All text that a business reader
sees follows STE rules. That covers the UI and the messages that come from the backend
(rejection reasons, row errors, dashboard summaries and KPI hints):
- **Voice and form:** active voice, and instructions as commands ("Upload the file again").
  Present tense in summaries. No "-ing" verb forms and no contractions.
- **Sentence length:** one topic per sentence; 20 words or fewer for instructions, 25 or
  fewer for descriptions.
- **One term per concept:** for example, always "expenses" (never "spending"). Status names
  use plain words ("In progress", "Ready").
- **Row errors:** each names the column, then the problem, for example
  `Column "AMT ($)": 'n/a' is not a number.`
- **Vocabulary:** approved STE words, plus technical names such as report, row, column,
  upload, CSV and dashboard. The text was written to these rules by hand; it was not checked
  with a licensed STE checker.

**Accessibility (WCAG 2.2 AA):**
- **Contrast:** every text and colour pair was checked: body text ≥ 4.5:1, input borders and
  chart marks ≥ 3:1. Status is always icon plus text, never colour alone. Net result shows
  "Profit" or "Loss" in words.
- **Keyboard:** skip link; landmarks (banner, report navigation, main); one `h1` per page and
  ordered headings; visible 3 px focus rings (amber on the navy header). Tabs follow the
  WAI-ARIA pattern (arrow keys, Home/End). Sortable columns expose `aria-sort`.
- **Charts:** each has a title, a screen-reader summary of its key facts, and a one-click
  **Table** view with every value.
- **Live regions:** upload progress and results, and the record count after filtering, are
  announced politely.
- **Layout:** reflows down to 320 px wide without page-level horizontal scrolling. Wide tables
  scroll inside their own box. Targets are at least 24 px (most 36–44 px).
- **Motion and modes:** respects `prefers-reduced-motion`; chart animation is off. Forced-colours
  (Windows high contrast) keeps badges and selected states outlined.
- **Automated check:** `src/shared/test/a11y.test.tsx` runs axe-core over the report list,
  start page, report view and dashboard, and fails on any WCAG A/AA rule. jsdom can't compute
  colour contrast, so that rule is covered by the palette check instead.

### Libraries added beyond the required stack

| Library | Why |
|---|---|
| openpyxl | Reads XLSX in streaming read-only mode; pure Python, so it fits in the Lambda zip |
| python-dateutil | Parses written-out dates (`Jan 7, 2026`) |
| alembic | Schema migrations |
| pydantic | Dashboard and API schemas; comes with FastAPI, listed as a core dependency because report-type code shared with the Lambda imports the schemas |
| boto3 | S3 and SQS (comes with the Lambda runtime, so it is not packaged) |
| react-router | Two pages: the list and a report |
| recharts | Charts |
| @base-ui/react | Accessible, unstyled select (keyboard, screen reader, collision-aware positioning); styled with our CSS and animated from its trigger |
| react-day-picker | Calendar grid for the date filters (keyboard, screen reader labels), shown in a Base UI popover and themed with our tokens |
| vitest + Testing Library | Frontend tests |
| axe-core (dev) | Automated WCAG checks in the frontend tests |
| oxlint + Prettier (dev) | Frontend lint and formatting |

Pandas was left out on purpose: it is heavy for a Lambda package, and the stdlib `csv` module
plus openpyxl cover the need.

## Design decisions and trade-offs

- **Vertical slices plus report-type plugins**, instead of one module per technical layer. The
  most likely change is a new report type, and it should touch one folder. The cost is a small
  plugin contract (`report_types/base.py`) and a registry. Migrations stay in one Alembic
  history, which is easier to follow than per-feature migrations.

- **Typed table per report type** (`financial_records`, `attendance_records`, `project_tasks`),
  rather than one generic JSONB table. Real columns, indexes and plain `SUM`/`GROUP BY`. The
  cost is one table and one builder per type; unmapped data still survives in `extra`.
- **Rules, not ML, for classification:** explainable and deterministic. The cost is that
  unusual wording needs a synonym added.
- **The Lambda re-reads the file from S3** at each run instead of storing the raw table. This
  keeps the database clean and makes resuming simple. It costs a second parse on a retry.
- **Duplicate-safe in two ways:** advisory lock plus replace-on-save, instead of a
  message-dedup table. Simpler, and correct even when SQS redelivers after a crash.
- **The API proxies uploads** instead of presigned S3 URLs. Simpler and easy to validate. The
  cost is that the upload goes through the API container.
- **Upload validation by extension; content sniffing during processing.** A PNG renamed to
  `.csv` becomes a FAILED report with a clear message instead of a 415, matching the edge-case
  requirement.

## Assumptions

- An empty file, a whitespace-only file and a header-only file are readable but have no data:
  REJECTED, not FAILED.
- Only the first non-empty sheet of a workbook is read.
- **Financial direction:** with a type column, the type decides and the amount is made
  positive. Without one, a negative amount is an expense and a positive one is revenue. With
  separate revenue and expense columns, the column decides and the sign is kept (a negative
  revenue is a refund). A row with both filled is rejected.
- **Ambiguous dates:** `01/02/2026` with no telling value in its column is read month-first.
  Dates without a year are rejected. `March 2026` becomes the 1st of the month.
- `1,234` is one thousand two hundred thirty-four; `12,5` is twelve and a half.
- **Percent columns:** values that are mostly 0–1 fractions (Excel percent format) are scaled
  to 0–100. Values outside 0–100 are rejected.
- **Attendance rate** = (present + late) ÷ (present + late + absent). Leave days are not
  counted against it.
- **Overdue** = due date before today and status not done.
- **Duplicate headers:** the first column with values is used; the other copies are ignored.
- Amounts are shown without a currency symbol, because files may use any currency and it is
  stripped while parsing.
- The 10 MB upload limit is a choice; it is set by `MAX_UPLOAD_BYTES`.

## Stretch items

Done: a dead-letter queue (after 3 receives) and CSV export of a report's records, streamed
and following the current filters. The rest are listed below.

## With more time

- Stream large files end to end (S3 range reads and a row-by-row parser) and raise the size
  limit.
- Upload directly to S3 with presigned URLs.
- A "reprocess" action for FAILED reports. It needs a new transition (`FAILED → UPLOADED`)
  that the brief's diagram doesn't have, so I left it out.
- A combined dashboard across all reports of one type, and PDF export of a dashboard.
- Move the stuck-report check to a scheduled job. Today it runs when reports are listed or
  opened, so a stuck report is marked FAILED only when someone looks.
- An end-to-end browser test of the happy path (`bulk_check.py` covers it at the API level),
  and CI running both test suites.
- Let users fix a wrong column mapping in the UI and save it as a new synonym.

## AI usage

This project was built with Claude Code (Anthropic's coding agent) as a pair programmer. I set
the scope and made the design calls: stack choices, keeping unmapped columns in `extra`,
ignoring duplicate columns, pinning LocalStack. The agent drafted the plan, most of the code,
the sample files and the tests. Each step was verified by running the test suites, lint and
type checks, and an end-to-end run against the full Docker stack (upload → S3 → SQS → Lambda →
Postgres → dashboard). I have reviewed the code and can explain every part of it.
