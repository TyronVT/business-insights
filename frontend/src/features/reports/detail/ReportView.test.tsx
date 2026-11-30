import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { afterEach, vi } from 'vitest'
import { renderWithProviders } from '../../../shared/test/render'
import type { Dashboard, ReportDetail } from '../types'
import { ReportView } from './ReportView'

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
  headers: ['Date', 'Amount'],
  column_mapping: { date: 'Date', amount: 'Amount' },
  classification_scores: { financial: 9 },
  row_count: 16,
}
const dashboard: Dashboard = {
  report_type: 'financial',
  calendar: null,
  deadlines: null,
  projects: null,
  as_of: null,
  filtered: null,
  kpis: [],
  main_chart: {
    title: 'Main',
    subtitle: null,
    kind: 'combo',
    x_key: 'period',
    x_label: 'Month',
    y_label: 'Amount',
    value_format: 'currency',
    series: [],
    data: [],
  },
  breakdown: { title: 'Breakdown', subtitle: null, value_format: 'currency', items: [] },
  table: { title: 'Table', subtitle: null, columns: [], rows: [], empty_text: 'No rows.' },
}

afterEach(() => vi.unstubAllGlobals())

test('unused rows stay out of the way, one click from the header', async () => {
  const fetchMock = vi.fn().mockImplementation((url: string) => {
    if (url.includes('/rejected-rows'))
      return Promise.resolve(
        Response.json({
          items: [{ row_number: 17, reason: 'Column "Amount": \'n/a\' is not a number.', raw: { Amount: 'n/a' } }],
          total: 1,
          page: 1,
          page_size: 10,
        }),
      )
    if (url.includes('/dashboard')) return Promise.resolve(Response.json(dashboard))
    return Promise.resolve(Response.json(report))
  })
  vi.stubGlobal('fetch', fetchMock)
  renderWithProviders(
    <Routes>
      <Route path="/reports/:id" element={<ReportView />} />
    </Routes>,
    '/reports/r1',
  )

  const tabs = await screen.findAllByRole('tab')
  expect(tabs.map((t) => t.textContent)).toEqual(['Overview', 'Records 12', 'File details'])
  expect(screen.getByText(/The dashboard uses 12 of the 16 rows in the file\./)).toBeInTheDocument()
  expect(fetchMock).not.toHaveBeenCalledWith(expect.stringContaining('/rejected-rows'))

  await userEvent.click(screen.getByRole('link', { name: 'Show unused rows' }))
  expect(screen.getByRole('tab', { name: 'File details' })).toHaveAttribute('aria-selected', 'true')
  const section = screen.getByRole('region', { name: /Unused rows \(4\)/ })
  expect(within(section).getByText('Column "Amount": \'n/a\' is not a number.')).toBeInTheDocument()
})

test('a rejected file is one centred message with one action; details are one click away', async () => {
  const rejected = { ...report, status: 'REJECTED' as const, reason: 'The file is empty.', record_count: 0 }
  vi.stubGlobal('fetch', vi.fn().mockResolvedValue(Response.json(rejected)))
  renderWithProviders(
    <Routes>
      <Route path="/reports/:id" element={<ReportView />} />
    </Routes>,
    '/reports/r1',
  )

  const alert = await screen.findByRole('alert')
  expect(
    within(alert).getByRole('heading', { level: 1, name: 'The system did not accept this file' }),
  ).toBeInTheDocument()
  expect(within(alert).getByText('The file is empty.')).toBeInTheDocument()
  expect(within(alert).getByRole('button', { name: 'Upload another file' })).toBeInTheDocument()
  expect(screen.queryByRole('tab')).not.toBeInTheDocument()

  const details = screen.getByText('Show file details')
  expect(screen.getByText('How the system identified the report type')).not.toBeVisible()
  await userEvent.click(details)
  expect(screen.getByText('How the system identified the report type')).toBeVisible()
  expect(screen.getByText('Hide file details')).toBeInTheDocument()
})
