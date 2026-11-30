import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { Dashboard } from '../types'
import { DashboardView } from './DashboardView'
import { renderWithProviders } from '../../../shared/test/render'
import { financeDashboard } from '../../../shared/test/finance'
import { Route, Routes, useLocation } from 'react-router'

// The shared parts of every dashboard; the financial overview has its own tests below.
const dashboard: Dashboard = {
  report_type: 'attendance',
  calendar: null,
  deadlines: null,
  projects: null,
  as_of: null,
  filtered: null,
  kpis: [
    {
      key: 'revenue',
      label: 'Revenue',
      value: 45393.88,
      format: 'currency',
      hint: null,
      change: { value: 8.4, format: 'percent', compared: 'Mar 2026 vs Feb 2026', tone: 'positive' },
    },
    {
      key: 'margin',
      label: 'Net margin',
      value: 32.1,
      format: 'percent',
      hint: 'Net result as a percent of revenue.',
      change: { value: -2.5, format: 'points', compared: 'Mar 2026 vs Feb 2026', tone: 'negative' },
    },
  ],
  main_chart: {
    title: 'Revenue, expenses and net result',
    subtitle: 'For each month',
    kind: 'combo',
    x_key: 'period',
    x_label: 'Month',
    y_label: 'Amount',
    value_format: 'currency',
    series: [
      { key: 'revenue', label: 'Revenue', kind: 'bar', emphasis: false, mirror: false },
      { key: 'net', label: 'Net result', kind: 'line', emphasis: true, mirror: false },
    ],
    data: [
      { period: '2026-01-01', revenue: 100, net: 50 },
      { period: '2026-02-01', revenue: 300, net: 75 },
    ],
  },
  breakdown: {
    title: 'Expenses by category',
    subtitle: 'Share of all expenses',
    value_format: 'currency',
    items: [
      { label: 'Rent', value: 600, share: 60 },
      { label: 'Travel', value: 400, share: 40 },
    ],
  },
  table: {
    title: 'Largest transactions',
    subtitle: null,
    columns: [
      { key: 'description', label: 'Description', format: 'text' },
      { key: 'amount', label: 'Amount', format: 'currency' },
    ],
    rows: [{ description: 'Invoice 100', amount: 15673.12 }],
    empty_text: 'This report has no transactions.',
  },
}

test('figures show their change against the previous period, as an arrow read as words', () => {
  render(<DashboardView dashboard={dashboard} />)
  const revenue = screen.getByText('Revenue', { selector: 'dt' }).closest('div')!
  expect(within(revenue).getByText('45,393.88')).toBeInTheDocument()
  const up = revenue.querySelector('.change')!
  expect(up).toHaveClass('tone-positive')
  expect(up).toHaveTextContent('↑ up 8.4%')
  expect(within(revenue).getByText('Mar 2026 vs Feb 2026')).toBeInTheDocument()
  const margin = screen.getByText('Net margin', { selector: 'dt' }).closest('div')!
  expect(margin.querySelector('.change')).toHaveClass('tone-negative')
  expect(margin.querySelector('.change')).toHaveTextContent('↓ down 2.5 pts')
})

test('main chart has a summary and a one-click table view', async () => {
  render(<DashboardView dashboard={dashboard} />)
  const chart = screen.getByRole('figure', { name: 'Revenue, expenses and net result' })
  expect(within(chart).getByRole('img')).toHaveAccessibleName(
    /The highest net result value is 75\.00 \(Feb 2026\)\..*Select Table to see all values/,
  )
  await userEvent.click(within(chart).getByRole('button', { name: 'Table' }))
  const table = within(chart).getByRole('table', { name: 'Revenue, expenses and net result' })
  expect(within(table).getByRole('rowheader', { name: 'Feb 2026' })).toBeInTheDocument()
  expect(within(table).getByText('300.00')).toBeInTheDocument()
})

test('breakdown lists shares and the table lists actionable rows', () => {
  const { rerender } = render(<DashboardView dashboard={dashboard} />)
  const list = screen.getByRole('region', { name: 'Expenses by category' })
  expect(within(list).getAllByRole('listitem')[0]).toHaveTextContent(/Rent\s*600\.00\s*60\.0%/)
  const table = screen.getByRole('table', { name: 'Largest transactions' })
  expect(within(table).getByRole('rowheader', { name: 'Invoice 100' })).toBeInTheDocument()

  rerender(<DashboardView dashboard={{ ...dashboard, table: { ...dashboard.table, rows: [] } }} />)
  expect(screen.getByText('This report has no transactions.')).toBeInTheDocument()
})

function Where() {
  const { search } = useLocation()
  return <output data-testid="where">{decodeURIComponent(search)}</output>
}

function renderFinance(d: Dashboard = financeDashboard) {
  return renderWithProviders(
    <Routes>
      <Route
        path="/"
        element={
          <>
            <DashboardView dashboard={d} />
            <Where />
          </>
        }
      />
    </Routes>,
  )
}

test('financial: plain-language figures, profit coloured by its sign, change as a verdict', () => {
  renderFinance()
  const net = screen.getByText('Profit / loss', { selector: 'dt' }).closest('div')!
  expect(within(net).getByText('-120,905.39')).toHaveClass('tone-negative')
  expect(net.querySelector('.change')).toHaveTextContent('↑ up Improving 46.6%')
  expect(within(net).getByText('Net result')).toHaveClass('kpi-term')
  expect(screen.getByRole('group', { name: 'Date range' })).toBeInTheDocument()
  expect(screen.getByText(/^Data from/)).toHaveTextContent('Data from 5 Jan 2026 to 31 Mar 2026 (86 days)')
})

test("financial: things to watch open a category's transactions on the Records tab", async () => {
  renderFinance()
  const card = screen.getByRole('region', { name: 'Things to watch' })
  const items = within(card).getAllByRole('listitem')
  // One row each: a sentence led by its figure, then what to do.
  expect(items[0]).toHaveTextContent(
    "Watch: 4× the usual month's spending on Marketing in Mar 2026. Review its transactions to confirm they are expected.",
  )
  expect(within(items[0]).getByText('4×')).toHaveClass('insight-figure')
  expect(items[1]).toHaveTextContent(/^Problem: 1 of 2 complete months spent more than they earned\./)
  expect(items).toHaveLength(2)
  await userEvent.click(within(card).getByRole('button', { name: 'Show Marketing transactions' }))
  expect(screen.getByTestId('where')).toHaveTextContent(
    '?filters=[{"field":"category","op":"in","value":["Marketing"]}]&tab=records',
  )
})

test('financial: the trend shows revenue and expenses first, each figure can be toggled, by period', async () => {
  renderFinance()
  const chart = screen.getByRole('figure', { name: 'Revenue and expenses over time' })
  const figures = within(chart).getByRole('group', { name: 'Figures shown' })
  const profit = within(figures).getByRole('button', { name: 'Profit / loss' })
  expect(within(figures).getByRole('button', { name: 'Revenue' })).toHaveAttribute('aria-pressed', 'true')
  expect(profit).toHaveAttribute('aria-pressed', 'false')
  await userEvent.click(profit)
  expect(profit).toHaveAttribute('aria-pressed', 'true')

  expect(chart).toHaveTextContent('Mar 2026 has data only to 20 Mar 2026, so it is not a full month yet.')
  const table = within(chart).getByRole('table', { name: 'Revenue and expenses over time' })
  expect(within(table).getByRole('rowheader', { name: 'Mar 2026' })).toBeInTheDocument()
  await userEvent.click(within(chart).getByRole('button', { name: 'Quarterly' }))
  expect(within(table).getByRole('rowheader', { name: 'Q1 2026' })).toBeInTheDocument()
  // The other chart keeps its own period.
  const bars = screen.getByRole('figure', { name: 'Revenue vs expenses' })
  expect(within(bars).getByRole('button', { name: 'Monthly' })).toHaveAttribute('aria-pressed', 'true')
})

test('financial: categories show change and flag an unusual month; transactions are signed', async () => {
  renderFinance()
  const card = screen.getByRole('region', { name: 'Spending by category' })
  const [marketing, rent] = within(card).getAllByRole('listitem')
  expect(marketing).toHaveTextContent('Marketing3,000.0050.0%↑ up 300%4× its usual month')
  expect(rent).not.toHaveTextContent('usual month')
  await userEvent.click(within(card).getByRole('button', { name: 'Rent' }))
  expect(screen.getByTestId('where')).toHaveTextContent('"value":["Rent"]')

  const table = screen.getByRole('table', { name: 'Largest transactions' })
  expect(within(table).getByText('+3,000.00')).toHaveClass('tone-positive')
  expect(within(table).getByText('−2,000.00')).toHaveClass('tone-negative')
})

test('financial: categories past the eighth fold into one row that expands', async () => {
  const names = [
    'Rent',
    'Salaries',
    'Software',
    'Travel',
    'Marketing',
    'Utilities',
    'Legal',
    'Insurance',
    'Fees',
    'Repairs',
  ]
  const categories = names.map((category, i) => ({
    category,
    value: 1000 - i * 50,
    share: 10,
    change: null,
    ratio: null,
    unusual: false,
  }))
  renderFinance({ ...financeDashboard, finance: { ...financeDashboard.finance!, categories } })
  const card = screen.getByRole('region', { name: 'Spending by category' })
  const more = within(card).getByRole('button', { name: '2 other categories' })
  expect(more).toHaveAttribute('aria-expanded', 'false')
  expect(within(card).getAllByRole('listitem')).toHaveLength(9)
  expect(within(card).getAllByRole('listitem')[8]).toHaveTextContent('2 other categories1,150.0020.0%')
  expect(within(card).queryByRole('button', { name: 'Repairs' })).not.toBeInTheDocument()

  await userEvent.click(more)
  expect(more).toHaveAttribute('aria-expanded', 'true')
  expect(within(card).getAllByRole('listitem')).toHaveLength(11)
  await userEvent.click(within(card).getByRole('button', { name: 'Repairs' }))
  expect(screen.getByTestId('where')).toHaveTextContent('"value":["Repairs"]')
})

test('project status: the projects card holds tasks by status, with no date range', () => {
  renderWithProviders(
    <DashboardView
      dashboard={{
        ...dashboard,
        report_type: 'project_status',
        as_of: '2026-11-26',
        breakdown: {
          title: 'Tasks by status',
          subtitle: null,
          value_format: 'number',
          items: [{ label: 'Done', value: 1, share: 100 }],
        },
        projects: {
          title: 'Projects',
          subtitle: null,
          rows: [
            {
              name: 'Portal',
              health: 'completed',
              reason: 'Every task is done.',
              lead: 'Jo',
              target_date: '2026-12-15',
              progress: 100,
              done: 1,
              total: 1,
              tasks: [{ task: 'UAT', owner: 'Jo', status: 'done', percent: 100, due_date: '2026-12-15' }],
            },
          ],
        },
      }}
    />,
  )
  const card = screen.getByRole('region', { name: 'Projects' })
  expect(within(card).getByRole('region', { name: 'Tasks by status' })).toBeInTheDocument()
  expect(screen.queryByRole('group', { name: 'Date range' })).not.toBeInTheDocument()
})
