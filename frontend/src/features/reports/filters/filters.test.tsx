import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Route, Routes } from 'react-router'
import { afterEach, vi } from 'vitest'
import { renderWithProviders } from '../../../shared/test/render'
import { RecordsTable } from '../detail/RecordsTable'
import type { RecordsPage, TableColumn } from '../types'
import { DateRange } from './DateRange'
import { FilterBar } from './FilterBar'
import { FilterEditor } from './FilterEditor'
import { describe as describeFilter } from './model'

afterEach(() => vi.unstubAllGlobals())

const TEXT_OPS = ['contains', 'eq', 'ne', 'in', 'not_in', 'empty', 'not_empty']
const NUMBER_OPS = ['eq', 'ne', 'gt', 'gte', 'lt', 'lte', 'between', 'empty', 'not_empty']

const category: TableColumn = {
  key: 'category',
  label: 'Category',
  type: 'text',
  filterable: true,
  options: ['Rent', 'Travel'],
  source: 'report',
  operators: TEXT_OPS,
}
const amount: TableColumn = {
  key: 'amount',
  label: 'Amount',
  type: 'currency',
  filterable: true,
  options: null,
  source: 'report',
  operators: NUMBER_OPS,
}
const units: TableColumn = { ...amount, key: 'extra:Units', label: 'Units', type: 'number', source: 'file' }

test('chips read as plain sentences', () => {
  expect(describeFilter({ field: 'category', op: 'in', value: ['Rent', 'Travel'] }, category)).toBe(
    'Category is any of Rent, Travel',
  )
  expect(describeFilter({ field: 'amount', op: 'between', value: ['100', '500'] }, amount)).toBe(
    'Amount is between 100 and 500',
  )
  expect(describeFilter({ field: 'amount', op: 'empty' }, amount)).toBe('Amount is empty')
})

test('the editor builds a list filter, then a number filter on the file’s own column', async () => {
  const onApply = vi.fn()
  const { unmount } = renderWithProviders(<FilterEditor fields={[category, amount, units]} onApply={onApply} />)
  const add = screen.getByRole('button', { name: 'Add filter' })
  expect(add).toBeDisabled()
  await userEvent.click(screen.getByRole('checkbox', { name: 'Rent' }))
  await userEvent.click(add)
  expect(onApply).toHaveBeenLastCalledWith({ field: 'category', op: 'in', value: ['Rent'] })
  unmount()

  renderWithProviders(<FilterEditor fields={[category, amount, units]} fieldKey="extra:Units" onApply={onApply} />)
  expect(screen.getByRole('combobox', { name: 'Field' })).toHaveTextContent('Units (your column)')
  expect(screen.getByRole('combobox', { name: 'Condition' })).toHaveTextContent('is at least')
  await userEvent.type(screen.getByRole('textbox', { name: 'Value' }), '1,000')
  await userEvent.click(screen.getByRole('button', { name: 'Add filter' }))
  expect(onApply).toHaveBeenLastCalledWith({ field: 'extra:Units', op: 'gte', value: '1,000' })
})

const page: RecordsPage = {
  items: [
    { row_number: 2, category: 'Rent', amount: 1000, 'extra:Units': 1200 },
    { row_number: 4, category: 'Rent', amount: 1000, 'extra:Units': 50 },
  ],
  total: 2,
  page: 1,
  page_size: 25,
  columns: [category, amount, units],
  sort: 'amount',
  order: 'asc',
  totals: {
    count: 2,
    fields: {
      amount: { sum: 2000, avg: 1000, min: 1000, max: 1000 },
      'extra:Units': { sum: 1250, avg: 625, min: 50, max: 1200 },
    },
  },
}

test('records use the filters in the URL and show totals for every matching record', async () => {
  const fetchMock = vi.fn().mockResolvedValue(Response.json(page))
  vi.stubGlobal('fetch', fetchMock)
  const filters = JSON.stringify([{ field: 'category', op: 'in', value: ['Rent'] }])
  renderWithProviders(
    <Routes>
      <Route path="/reports/:id" element={<RecordsTable reportId="r1" />} />
    </Routes>,
    `/reports/r1?tab=records&filters=${encodeURIComponent(filters)}`,
  )

  const table = await screen.findByRole('table')
  const url = new URL(String(fetchMock.mock.calls[0][0]), 'http://x')
  expect(url.searchParams.get('filters')).toBe(filters)
  const foot = within(table).getAllByRole('row').slice(-4)
  expect(foot[0]).toHaveTextContent('Sum')
  expect(foot[0]).toHaveTextContent('1,250')
  expect(foot[1]).toHaveTextContent('Average')
  expect(foot[3]).toHaveTextContent('1,200')
  expect(screen.getByRole('link', { name: 'Export CSV' })).toHaveAttribute(
    'href',
    expect.stringContaining(`filters=${encodeURIComponent(filters)}`),
  )
  expect(screen.getByRole('button', { name: 'Filter by Units' })).toBeInTheDocument()
})

test('the date range chip shows only where its own control is out of sight', async () => {
  const day: TableColumn = { ...amount, key: 'date', label: 'Date', type: 'date', operators: ['between'] }
  vi.stubGlobal(
    'fetch',
    vi.fn((url: string) =>
      Promise.resolve(
        Response.json(
          String(url).includes('/fields') ? { fields: [category, day], total: 50 } : { ...page, total: 15 },
        ),
      ),
    ),
  )
  const filters = JSON.stringify([
    { field: 'date', op: 'between', value: ['2026-03-04', '2026-03-06'] },
    { field: 'category', op: 'in', value: ['Rent'] },
  ])
  const at = `/?filters=${encodeURIComponent(filters)}`
  const { unmount } = renderWithProviders(<FilterBar reportId="r1" rangeField="date" />, at)
  expect(await screen.findByText('Category is any of Rent')).toBeInTheDocument()
  expect(screen.queryByText(/Date is between/)).not.toBeInTheDocument()
  unmount()
  renderWithProviders(<FilterBar reportId="r1" rangeField="date" showRange />, at)
  expect(await screen.findByText('Date is between 4 Mar 2026 and 6 Mar 2026')).toBeInTheDocument()
})

test('picking From opens To on the same month, so a range is two clicks', async () => {
  renderWithProviders(
    <Routes>
      <Route path="/" element={<DateRange first="2026-03-02" last="2026-04-03" />} />
    </Routes>,
  )
  await userEvent.click(screen.getByRole('button', { name: /From/ }))
  await userEvent.click(within(screen.getByRole('dialog')).getByRole('button', { name: /March 4th/ }))
  const to = await screen.findByRole('dialog', { name: 'To: choose a date' })
  await userEvent.click(within(to).getByRole('button', { name: /March 20th/ }))
  expect(screen.getByRole('button', { name: /From/ })).toHaveTextContent('4 Mar 2026')
  expect(screen.getByRole('button', { name: /To/ })).toHaveTextContent('20 Mar 2026')
})

test('opening To on its own shows the month of To', async () => {
  const range = JSON.stringify([{ field: 'date', op: 'between', value: ['2026-01-08', '2026-04-03'] }])
  renderWithProviders(
    <Routes>
      <Route path="/" element={<DateRange first="2026-01-05" last="2026-04-03" />} />
    </Routes>,
    `/?filters=${encodeURIComponent(range)}`,
  )
  await userEvent.click(screen.getByRole('button', { name: /To/ }))
  expect(await screen.findByRole('dialog', { name: 'To: choose a date' })).toHaveTextContent('April 2026')
})
