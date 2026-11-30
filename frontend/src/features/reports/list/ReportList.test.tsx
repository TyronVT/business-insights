import { screen, within } from '@testing-library/react'
import { afterEach, vi } from 'vitest'
import { hasPending } from '../api'
import type { Page, ReportSummary } from '../types'
import { renderWithProviders } from '../../../shared/test/render'
import { useListFilters } from './listFiltersStore'
import { ReportList } from './ReportList'

const report = (over: Partial<ReportSummary>): ReportSummary => ({
  id: crypto.randomUUID(),
  filename: 'q1.csv',
  size_bytes: 2048,
  status: 'DONE',
  report_type: 'financial',
  reason: null,
  record_count: 24,
  rejected_count: 0,
  created_at: '2026-11-26T10:00:00Z',
  updated_at: '2026-11-26T10:00:05Z',
  ...over,
})

function mockList(items: ReportSummary[]) {
  const page: Page<ReportSummary> = { items, total: items.length, page: 1, page_size: 20 }
  const fetchMock = vi.fn().mockImplementation(() => Promise.resolve(Response.json(page)))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

afterEach(() => {
  vi.unstubAllGlobals()
  useListFilters.setState({ type: undefined, status: undefined, page: 1 })
})

test('each report is one link with its type and a text status', async () => {
  mockList([
    report({ filename: 'ledger.csv' }),
    report({ filename: 'stock.csv', status: 'REJECTED', report_type: null, record_count: null }),
    report({ filename: 'new.xlsx', status: 'EXTRACTED', report_type: null, record_count: null }),
  ])
  renderWithProviders(<ReportList />)

  const nav = await screen.findByRole('navigation', { name: /reports/i })
  const links = await within(nav).findAllByRole('link')
  expect(links).toHaveLength(3)
  expect(links[0]).toHaveAttribute('href', expect.stringMatching(/^\/reports\//))
  expect(within(links[0]).getByText('ledger.csv')).toBeInTheDocument()
  expect(within(links[0]).getByText(/Financial/)).toBeInTheDocument()
  expect(within(links[0]).getByText('Ready')).toBeInTheDocument()
  expect(within(links[1]).getByText('Rejected')).toBeInTheDocument()
  expect(within(links[2]).getByText('In progress')).toBeInTheDocument()
})

test('shows an empty state when there are no reports', async () => {
  mockList([])
  renderWithProviders(<ReportList />)
  expect(await screen.findByText('There are no reports.')).toBeInTheDocument()
})

test('shows the server error message with a retry', async () => {
  vi.stubGlobal(
    'fetch',
    vi
      .fn()
      .mockResolvedValue(
        Response.json(
          { error: { code: 'internal_error', message: 'An error occurred on the server.' } },
          { status: 500 },
        ),
      ),
  )
  renderWithProviders(<ReportList />)
  expect(await screen.findByRole('alert')).toHaveTextContent('An error occurred on the server.')
  expect(screen.getByRole('button', { name: 'Load again' })).toBeInTheDocument()
})

test('polling continues only while a report is not final', () => {
  expect(hasPending([{ status: 'DONE' }, { status: 'FAILED' }])).toBe(false)
  expect(hasPending([{ status: 'DONE' }, { status: 'CLASSIFIED' }])).toBe(true)
  expect(hasPending(undefined)).toBe(false)
})
