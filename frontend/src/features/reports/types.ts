export type ReportStatus = 'UPLOADED' | 'EXTRACTED' | 'CLASSIFIED' | 'DONE' | 'REJECTED' | 'FAILED'
export type ReportType = 'financial' | 'attendance' | 'project_status'
export type ValueFormat = 'number' | 'currency' | 'percent'

export const FINAL_STATUSES: readonly ReportStatus[] = ['DONE', 'REJECTED', 'FAILED']
export const isFinal = (status: ReportStatus) => FINAL_STATUSES.includes(status)

export interface Page<T> {
  items: T[]
  total: number
  page: number
  page_size: number
}

export interface ReportSummary {
  id: string
  filename: string
  size_bytes: number
  status: ReportStatus
  report_type: ReportType | null
  reason: string | null
  record_count: number | null
  rejected_count: number | null
  created_at: string
  updated_at: string
}

export interface ReportDetail extends ReportSummary {
  headers: string[] | null
  column_mapping: Record<string, string> | null
  classification_scores: Record<string, number> | null
  row_count: number | null
}

export interface KpiChange {
  value: number
  format: 'number' | 'currency' | 'percent' | 'points'
  compared: string
  tone: 'positive' | 'negative' | 'neutral'
}

export interface Kpi {
  key: string
  /** Plain words: "Money earned". */
  label: string
  value: number | null
  format: ValueFormat
  hint: string | null
  change: KpiChange | null
  /** The business term under the figure: "Revenue". */
  term?: string | null
  /** The sign is the message (profit or loss): the value takes its colour, and its change
   * reads as improving or worsening. */
  signed?: boolean
}

export interface Series {
  key: string
  label: string
  kind: 'bar' | 'line'
  emphasis: boolean
  mirror: boolean
}

export interface Chart {
  title: string
  subtitle: string | null
  kind: 'combo' | 'bar_horizontal'
  x_key: string
  x_label: string
  y_label: string
  value_format: ValueFormat
  series: Series[]
  data: Record<string, string | number | null>[]
}

export interface Breakdown {
  title: string
  subtitle: string | null
  value_format: ValueFormat
  items: { label: string; value: number; share: number }[]
}

export interface DashboardTable {
  title: string
  subtitle: string | null
  columns: {
    key: string
    label: string
    format: 'text' | 'number' | 'currency' | 'percent' | 'date'
    /** Money in (+) and out (−): shown with its sign and colour. */
    signed?: boolean
  }[]
  rows: Record<string, string | number | null>[]
  empty_text: string
}

export type PeriodKey = 'day' | 'week' | 'month' | 'quarter' | 'year'

export interface FinancePoint {
  period: string
  revenue: number
  expense: number
  net: number
}

export interface FinanceView {
  key: PeriodKey
  label: string
  x_label: string
  points: FinancePoint[]
  /** The last date with data, when the last period is only partly covered. */
  partial_to?: string | null
}

export interface CategoryRow {
  category: string
  value: number
  share: number
  /** The latest complete month against the one before. */
  change: KpiChange | null
  /** The latest complete month against its average month before. */
  ratio: number | null
  unusual: boolean
}

export interface Insight {
  tone: 'negative' | 'warning'
  /** The finding's one figure, shown largest ("59.2%"); the title reads on from it. */
  figure: string
  title: string
  action: string | null
  /** The category whose transactions the action points to. */
  category: string | null
}

export interface Finance {
  views: FinanceView[]
  default_view: PeriodKey
  categories: CategoryRow[]
  categories_compared: string | null
  insights: Insight[]
}

export interface CalendarDay {
  date: string
  /** null when every record that day is leave */
  rate: number | null
  present: number
  late: number
  absent: number
  on_leave: number
}

/** The dates the dashboard covers (the date range, or all dates): totals and who was out. */
export interface CalendarSelection {
  first: string
  last: string
  rate: number | null
  present: number
  late: number
  absent: number
  on_leave: number
  /** Most absences first. */
  people: { employee: string; absent: number; late: number; on_leave: number }[]
}

export interface Calendar {
  title: string
  subtitle: string | null
  /** Months with data in the whole file ("2026-03"), whatever the filters. */
  months: string[]
  /** Every date in the other filters, whatever the date range. */
  days: CalendarDay[]
  selection: CalendarSelection
}

export interface Deadlines {
  title: string
  subtitle: string | null
  groups: {
    label: string
    items: { task: string; project: string | null; owner: string | null; due_date: string; status: string }[]
    more: number
  }[]
  empty_text: string
}

export type Health = 'completed' | 'off_track' | 'at_risk' | 'on_track'

export interface ProjectTaskRow {
  task: string
  owner: string | null
  status: string
  percent: number | null
  due_date: string | null
}

export interface ProjectRow {
  name: string
  health: Health
  reason: string
  lead: string | null
  target_date: string | null
  progress: number | null
  done: number
  total: number
  tasks: ProjectTaskRow[]
}

export interface Projects {
  title: string
  subtitle: string | null
  rows: ProjectRow[]
}

export interface Dashboard {
  report_type: ReportType
  kpis: Kpi[]
  main_chart: Chart | null
  breakdown: Breakdown | null
  table: DashboardTable
  finance?: Finance | null
  calendar: Calendar | null
  deadlines: Deadlines | null
  projects: Projects | null
  as_of: string | null
  filtered: { matched: number; total: number } | null
  /** The date field the date range filters, and the dates it can be picked from. */
  dates?: { field: string; first: string; last: string } | null
}

export type FieldType = 'text' | 'date' | 'number' | 'currency' | 'percent' | 'enum'

export interface TableColumn {
  /** "extra:<header>" for the file's own unmapped columns. */
  key: string
  label: string
  type: FieldType
  filterable: boolean
  options: string[] | null
  source: 'report' | 'file'
  operators: string[]
}

export interface ColumnTotals {
  sum: number | null
  avg: number | null
  min: number | null
  max: number | null
}

export interface ReportFields {
  fields: TableColumn[]
  total: number
}

export interface RecordsPage extends Page<Record<string, string | number | null>> {
  columns: TableColumn[]
  sort: string
  order: 'asc' | 'desc'
  /** Over every record that matches the filters, not only this page. */
  totals: { count: number; fields: Record<string, ColumnTotals> }
}

export interface RejectedRow {
  row_number: number
  reason: string
  raw: Record<string, unknown>
}
