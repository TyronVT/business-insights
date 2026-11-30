import type { Dashboard, Finance } from '../../features/reports/types'

const months = (rows: [string, number, number][]) =>
  rows.map(([period, revenue, expense]) => ({ period, revenue, expense, net: revenue - expense }))

export const finance: Finance = {
  default_view: 'month',
  views: [
    {
      key: 'month',
      label: 'Monthly',
      x_label: 'Month',
      points: months([
        ['2026-01-01', 3000, 1500],
        ['2026-02-01', 3000, 1500],
        ['2026-03-01', 2500, 3000],
      ]),
      partial_to: '2026-03-20',
    },
    { key: 'quarter', label: 'Quarterly', x_label: 'Quarter', points: months([['2026-01-01', 8500, 6000]]) },
  ],
  categories_compared: 'Mar 2026 vs Feb 2026',
  categories: [
    {
      category: 'Marketing',
      value: 3000,
      share: 50,
      change: { value: 300, format: 'percent', compared: 'Mar 2026 vs Feb 2026', tone: 'negative' },
      ratio: 4,
      unusual: true,
    },
    { category: 'Rent', value: 3000, share: 50, change: null, ratio: 1, unusual: false },
  ],
  insights: [
    {
      tone: 'warning',
      figure: '4×',
      title: "the usual month's spending on Marketing in Mar 2026.",
      action: 'Review its transactions to confirm they are expected.',
      category: 'Marketing',
    },
    {
      tone: 'negative',
      figure: '1 of 2',
      title: 'complete months spent more than they earned.',
      action: 'Compare those months in Revenue vs expenses.',
      category: null,
    },
  ],
}

export const financeDashboard: Dashboard = {
  report_type: 'financial',
  calendar: null,
  deadlines: null,
  projects: null,
  as_of: null,
  filtered: null,
  main_chart: null,
  breakdown: null,
  dates: { field: 'date', first: '2026-01-05', last: '2026-03-31' },
  finance,
  kpis: [
    {
      key: 'net',
      label: 'Profit / loss',
      term: 'Net result',
      signed: true,
      value: -120905.39,
      format: 'currency',
      hint: null,
      change: { value: 46.6, format: 'percent', compared: 'Mar 2026 vs Feb 2026', tone: 'positive' },
    },
    {
      key: 'expenses',
      label: 'Money spent',
      term: 'Expenses',
      value: 6000,
      format: 'currency',
      hint: null,
      change: null,
    },
  ],
  table: {
    title: 'Largest transactions',
    subtitle: null,
    columns: [
      { key: 'description', label: 'Description', format: 'text' },
      { key: 'amount', label: 'Amount', format: 'currency', signed: true },
    ],
    rows: [
      { description: 'Invoice 100', amount: 3000 },
      { description: 'Ad campaign', amount: -2000 },
    ],
    empty_text: 'This report has no transactions.',
  },
}
