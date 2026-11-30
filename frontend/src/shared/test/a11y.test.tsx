import { screen } from '@testing-library/react'
import axe from 'axe-core'
import { afterEach, vi } from 'vitest'
import { Route, Routes } from 'react-router'
import { DashboardView } from '../../features/reports/detail/DashboardView'
import { ReportView } from '../../features/reports/detail/ReportView'
import { StartPanel } from '../../features/reports/home/StartPanel'
import { ReportList } from '../../features/reports/list/ReportList'
import type { Dashboard, ReportDetail } from '../../features/reports/types'
import { renderWithProviders } from './render'
import { financeDashboard } from './finance'

/** Fails on any WCAG 2.x A/AA violation axe can detect. Contrast needs real rendering, so it is
 * checked separately (the palette was verified with a contrast script). */
async function expectNoViolations(container: HTMLElement) {
  const result = await axe.run(container, {
    runOnly: { type: 'tag', values: ['wcag2a', 'wcag2aa', 'wcag21a', 'wcag21aa', 'wcag22aa'] },
    rules: { 'color-contrast': { enabled: false } },
  })
  const problems = result.violations.map(
    (v) => `${v.id}: ${v.help} (${v.nodes.map((n) => n.target.join(' ')).join(', ')})`,
  )
  expect(problems).toEqual([])
}

const report: ReportDetail = {
  id: 'r1',
  filename: 'ledger.csv',
  size_bytes: 2048,
  status: 'DONE',
  report_type: 'financial',
  reason: null,
  record_count: 12,
  rejected_count: 4,
  created_at: '2026-11-26T10:00:00Z',
  updated_at: '2026-11-26T10:00:05Z',
  headers: ['Date', 'Amount', 'Ref'],
  column_mapping: { date: 'Date', amount: 'Amount' },
  classification_scores: { financial: 9, attendance: 1, project_status: 0.5 },
  row_count: 16,
}

const dashboard: Dashboard = {
  report_type: 'financial',
  calendar: null,
  deadlines: null,
  projects: null,
  as_of: null,
  filtered: null,
  kpis: [
    {
      key: 'net',
      label: 'Net result',
      value: -5,
      format: 'currency',
      hint: 'Revenue minus expenses.',
      change: { value: -4, format: 'percent', compared: 'Feb 2026 vs Jan 2026', tone: 'negative' },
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
    series: [{ key: 'net', label: 'Net result', kind: 'line', emphasis: true, mirror: false }],
    data: [{ period: '2026-01-01', net: 10 }],
  },
  breakdown: {
    title: 'Expenses by category',
    subtitle: null,
    value_format: 'currency',
    items: [{ label: 'Rent', value: 10, share: 100 }],
  },
  table: {
    title: 'Largest transactions',
    subtitle: null,
    columns: [
      { key: 'description', label: 'Description', format: 'text' },
      { key: 'amount', label: 'Amount', format: 'currency' },
    ],
    rows: [{ description: 'Rent', amount: 10 }],
    empty_text: 'None.',
  },
}

function mockApi() {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation((url: string) => {
      if (url.includes('/dashboard')) return Promise.resolve(Response.json(dashboard))
      if (url.startsWith('/api/reports/r1')) return Promise.resolve(Response.json(report))
      return Promise.resolve(Response.json({ items: [report], total: 1, page: 1, page_size: 20 }))
    }),
  )
}

afterEach(() => vi.unstubAllGlobals())

test('report list has no detectable WCAG violations', async () => {
  mockApi()
  const { container } = renderWithProviders(<ReportList />)
  await screen.findByText('ledger.csv')
  await expectNoViolations(container)
})

test('start page has no detectable WCAG violations', async () => {
  mockApi()
  const { container } = renderWithProviders(<StartPanel />)
  await screen.findByRole('heading', { name: 'Upload a file to get started' })
  await expectNoViolations(container)
})

test('report view with tabs has no detectable WCAG violations', async () => {
  mockApi()
  const { container } = renderWithProviders(
    <Routes>
      <Route path="/reports/:id" element={<ReportView />} />
    </Routes>,
    '/reports/r1',
  )
  await screen.findByRole('tab', { name: /Overview/ })
  await screen.findAllByText('Net result')
  await expectNoViolations(container)
})

test('dashboard has no detectable WCAG violations', async () => {
  const { container } = renderWithProviders(<DashboardView dashboard={dashboard} />)
  await expectNoViolations(container)
})

test('financial overview has no detectable WCAG violations', async () => {
  const { container } = renderWithProviders(<DashboardView dashboard={financeDashboard} />)
  await expectNoViolations(container)
})

const projectDashboard: Dashboard = {
  ...dashboard,
  report_type: 'project_status',
  main_chart: {
    title: 'Progress per project',
    subtitle: 'Average percent complete',
    kind: 'bar_horizontal',
    x_key: 'project',
    x_label: 'Project',
    y_label: 'Percent complete',
    value_format: 'percent',
    series: [{ key: 'progress', label: 'Complete', kind: 'bar', emphasis: true, mirror: false }],
    data: [
      { project: 'Payroll', progress: 55 },
      { project: 'Portal', progress: 40 },
    ],
  },
  breakdown: {
    title: 'Tasks by status',
    subtitle: 'Share of all tasks',
    value_format: 'number',
    items: [
      { label: 'Blocked', value: 1, share: 25 },
      { label: 'Done', value: 1, share: 25 },
      { label: 'In progress', value: 1, share: 25 },
      { label: 'Not started', value: 1, share: 25 },
    ],
  },
  as_of: '2026-11-26',
  deadlines: {
    title: 'Needs attention',
    subtitle: null,
    empty_text: 'Nothing.',
    groups: [
      {
        label: 'Overdue',
        items: [{ task: 'Build', project: 'Portal', owner: 'Ben', due_date: '2026-11-20', status: 'blocked' }],
        more: 2,
      },
    ],
  },
  projects: {
    title: 'Projects',
    subtitle: null,
    rows: [
      {
        name: 'Portal',
        health: 'off_track',
        reason: '1 task is overdue.',
        lead: 'Ben',
        target_date: '2026-12-10',
        progress: 40,
        done: 1,
        total: 3,
        tasks: [
          { task: 'Design', owner: 'Ann', status: 'done', percent: 100, due_date: '2026-11-01' },
          { task: 'Build', owner: 'Ben', status: 'blocked', percent: 20, due_date: '2026-11-20' },
          { task: 'Launch', owner: null, status: 'not_started', percent: null, due_date: '2026-12-10' },
        ],
      },
      {
        name: 'Payroll',
        health: 'on_track',
        reason: 'No task is overdue or blocked.',
        lead: null,
        target_date: '2027-01-15',
        progress: 55,
        done: 0,
        total: 1,
        tasks: [{ task: 'Migrate', owner: 'Jo', status: 'in_progress', percent: 55, due_date: '2027-01-15' }],
      },
    ],
  },
}

test('project dashboard has no detectable WCAG violations, open or closed', async () => {
  const { container } = renderWithProviders(<DashboardView dashboard={projectDashboard} />)
  // The brief's minimum graphs for project reports.
  expect(screen.getByRole('heading', { name: 'Progress per project' })).toBeInTheDocument()
  expect(screen.getByRole('heading', { name: 'Tasks by status' })).toBeInTheDocument()
  await expectNoViolations(container)
  screen.getByRole('button', { name: 'Portal' }).click()
  await screen.findByRole('list', { name: 'Tasks in Portal' })
  await expectNoViolations(container)
})

test('rejected report has no detectable WCAG violations', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockResolvedValue(Response.json({ ...report, status: 'REJECTED', reason: 'The file is empty.' })),
  )
  const { container } = renderWithProviders(
    <Routes>
      <Route path="/reports/:id" element={<ReportView />} />
    </Routes>,
    '/reports/r1',
  )
  await screen.findByRole('alert')
  await expectNoViolations(container)
})
