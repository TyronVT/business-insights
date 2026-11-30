import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes, useLocation } from 'react-router'
import { afterEach, vi } from 'vitest'
import { renderWithProviders } from '../../../shared/test/render'
import type { ReportDetail } from '../types'
import { useOpenTabs } from './openTabsStore'
import { ReportTabs } from './ReportTabs'

const base: ReportDetail = {
  id: 'a',
  filename: 'ledger.csv',
  size_bytes: 1,
  status: 'DONE',
  report_type: 'financial',
  reason: null,
  record_count: 1,
  rejected_count: 0,
  created_at: '2026-11-26T10:00:00Z',
  updated_at: '2026-11-26T10:00:00Z',
  headers: null,
  column_mapping: null,
  classification_scores: null,
  row_count: 1,
}
const reports: Record<string, ReportDetail> = {
  a: base,
  b: { ...base, id: 'b', filename: 'staff.xlsx', status: 'EXTRACTED', report_type: null },
  c: { ...base, id: 'c', filename: 'tasks.csv', status: 'REJECTED', report_type: null },
}

function Where() {
  return <p data-testid="where">{useLocation().pathname}</p>
}

afterEach(() => {
  vi.unstubAllGlobals()
  useOpenTabs.setState({ ids: [] })
})

test('each open report is a tab; only finished reports can close', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn().mockImplementation((url: string) => Promise.resolve(Response.json(reports[url.split('/').pop() ?? '']))),
  )
  useOpenTabs.setState({ ids: ['a', 'b', 'c'] })
  renderWithProviders(
    <Routes>
      <Route
        path="*"
        element={
          <>
            <ReportTabs />
            <Where />
          </>
        }
      />
    </Routes>,
    '/reports/a',
  )

  const nav = screen.getByRole('navigation', { name: 'Open reports' })
  expect(await within(nav).findByRole('link', { name: 'ledger.csv' })).toHaveAttribute('aria-current', 'page')
  expect(await within(nav).findByRole('link', { name: 'staff.xlsx, in progress' })).toBeInTheDocument()
  expect(await within(nav).findByRole('link', { name: 'tasks.csv' })).toBeInTheDocument()

  // In progress: no close button. Finished (ready or rejected): closable.
  expect(within(nav).queryByRole('button', { name: 'Close staff.xlsx' })).not.toBeInTheDocument()
  expect(within(nav).getByRole('button', { name: 'Close tasks.csv' })).toBeInTheDocument()

  // Closing the active tab opens the next one.
  await userEvent.click(within(nav).getByRole('button', { name: 'Close ledger.csv' }))
  expect(useOpenTabs.getState().ids).toEqual(['b', 'c'])
  expect(screen.getByTestId('where')).toHaveTextContent('/reports/b')
})
