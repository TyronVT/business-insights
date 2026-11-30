import { fireEvent, render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { CalendarCard } from './CalendarCard'
import { Route, Routes } from 'react-router'
import { renderWithProviders } from '../../../shared/test/render'
import { DeadlinesCard } from './DeadlinesCard'
import { ProjectsCard } from './ProjectsCard'
import { TimelineCard } from './TimelineCard'
import { ticks } from './timeline'
import { relativeDays } from '../../../shared/format'

test('relative dates read as words from the report date', () => {
  expect(relativeDays('2026-11-26', '2026-11-26')).toEqual({ text: 'today', late: false })
  expect(relativeDays('2026-11-27', '2026-11-26')).toEqual({ text: 'tomorrow', late: false })
  expect(relativeDays('2026-12-06', '2026-11-26')).toEqual({ text: 'in 10 days', late: false })
  expect(relativeDays('2026-11-25', '2026-11-26')).toEqual({ text: '1 day late', late: true })
  expect(relativeDays('2026-10-27', '2026-11-26')).toEqual({ text: '30 days late', late: true })
})

test('timeline ticks: months for long spans, Mondays for short ones', () => {
  const t = (iso: string) => Date.parse(`${iso}T00:00:00Z`)
  expect(ticks(t('2026-10-10'), t('2027-01-20')).map((x) => x.label)).toEqual(['Nov 2026', 'Dec', 'Jan 2027'])
  // 26 Nov 2026 is a Thursday; the next Monday is 30 Nov.
  expect(ticks(t('2026-11-26'), t('2026-12-10')).map((x) => x.label)).toEqual(['30 Nov', '7 Dec'])
  // Two years: quarters. Five years: Januaries.
  expect(ticks(t('2025-08-20'), t('2027-10-15')).map((x) => x.label)).toEqual([
    'Oct 2025',
    'Jan 2026',
    'Apr',
    'Jul',
    'Oct',
    'Jan 2027',
    'Apr',
    'Jul',
    'Oct',
  ])
  expect(ticks(t('2021-03-01'), t('2026-02-01')).map((x) => x.label)).toEqual([
    'Jan 2022',
    'Jan 2023',
    'Jan 2024',
    'Jan 2025',
    'Jan 2026',
  ])
})

test('project rows open to their tasks with dates relative to the report date', () => {
  render(
    <ProjectsCard
      asOf="2026-11-26"
      projects={{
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
            total: 2,
            tasks: [
              { task: 'Build', owner: 'Ben', status: 'blocked', percent: 20, due_date: '2026-11-20' },
              { task: 'Launch', owner: null, status: 'done', percent: 100, due_date: '2026-12-10' },
            ],
          },
        ],
      }}
    />,
  )
  const row = screen.getByRole('row', { name: /Portal/ })
  expect(within(row).getByText('Off track')).toBeInTheDocument()
  expect(within(row).getByText('in 14 days')).toBeInTheDocument()
  expect(within(row).getByText('1/2')).toBeInTheDocument()
  expect(screen.queryByRole('list', { name: 'Tasks in Portal' })).not.toBeInTheDocument()

  fireEvent.click(screen.getByRole('button', { name: 'Portal' }))
  expect(screen.getByRole('button', { name: 'Portal' })).toHaveAttribute('aria-expanded', 'true')
  const tasks = screen.getByRole('list', { name: 'Tasks in Portal' })
  expect(within(tasks).getByText('6 days late')).toBeInTheDocument()
  expect(within(tasks).getByRole('img', { name: 'Blocked' })).toBeInTheDocument()
  // Done tasks show their date, not "late" or "in N days".
  expect(within(tasks).queryByText('in 14 days')).not.toBeInTheDocument()
})

const manyProjects = (n: number) =>
  Array.from({ length: n }, (_, i) => ({
    name: `Project ${String(i + 1).padStart(2, '0')}`,
    health: i === 0 ? ('off_track' as const) : ('on_track' as const),
    reason: 'No task is overdue or blocked.',
    lead: i === n - 1 ? 'Zelda' : 'Ann',
    target_date: '2026-12-10',
    progress: i === 0 ? 99 : 100 - i,
    done: 1,
    total: 2,
    tasks: [{ task: 'Build', owner: null, status: 'in_progress' as const, percent: 50, due_date: '2026-12-10' }],
  }))

test('many projects: 20 per page, searchable by name or lead', async () => {
  render(<ProjectsCard asOf="2026-11-26" projects={{ title: 'Projects', subtitle: null, rows: manyProjects(45) }} />)
  const nav = screen.getByRole('navigation', { name: 'Projects pages' })
  expect(within(nav).getByText('1–20 of 45')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: 'Project 20' })).toBeInTheDocument()
  expect(screen.queryByRole('button', { name: 'Project 21' })).not.toBeInTheDocument()

  await userEvent.click(within(nav).getByRole('button', { name: 'Next page' }))
  expect(screen.getByRole('button', { name: 'Project 21' })).toBeInTheDocument()

  // A search goes back to page 1 and matches the lead too.
  await userEvent.type(screen.getByRole('searchbox'), 'zel')
  expect(screen.getByRole('button', { name: 'Project 45' })).toBeInTheDocument()
  expect(within(nav).getByText('1–1 of 1')).toBeInTheDocument()

  await userEvent.clear(screen.getByRole('searchbox'))
  await userEvent.type(screen.getByRole('searchbox'), 'nothing')
  expect(screen.getByText('No project matches “nothing”.')).toBeInTheDocument()
})

test('timeline draws only the 15 projects that need attention most', async () => {
  render(<TimelineCard asOf="2026-11-26" projects={{ title: 'Projects', subtitle: null, rows: manyProjects(40) }} />)
  expect(screen.getByText(/The 15 of 40 projects that need attention most/)).toBeInTheDocument()
  await userEvent.click(screen.getByRole('button', { name: 'Table' }))
  const names = screen.getAllByRole('rowheader').map((h) => h.textContent)
  // Off track first, then the least complete (Projects 27 to 40), in the usual order.
  expect(names).toEqual(['Project 01', ...Array.from({ length: 14 }, (_, i) => `Project ${i + 27}`)])
})

const RANGE = `/?filters=${encodeURIComponent('[{"field":"date","op":"between","value":["2026-03-02","2026-03-03"]}]')}`

test('attendance calendar: a click shows one day, the range is marked, months and years jump, and a table', async () => {
  const day = (date: string, rate: number | null, absent: number) => ({
    date,
    rate,
    present: 4 - absent,
    late: 0,
    absent,
    on_leave: rate === null ? 4 : 0,
  })
  renderWithProviders(
    <Routes>
      <Route
        path="/"
        element={
          <CalendarCard
            calendar={{
              title: 'Attendance by day',
              subtitle: null,
              months: ['2025-12', '2026-02', '2026-03'],
              days: [
                day('2025-12-15', 100, 0),
                day('2026-02-27', 100, 0),
                day('2026-03-02', 75, 1),
                day('2026-03-03', 100, 0),
              ],
              selection: {
                first: '2025-12-15',
                last: '2026-03-03',
                rate: 93.3,
                present: 15,
                late: 0,
                absent: 1,
                on_leave: 0,
                people: [{ employee: 'Jo', absent: 1, late: 0, on_leave: 0 }],
              },
            }}
          />
        }
      />
    </Routes>,
    RANGE,
  )
  // The range's last month is shown; its days are marked, the rest faded.
  const month = screen.getByRole('combobox', { name: 'Month' })
  expect(month).toHaveTextContent('March')
  const summary = screen.getByRole('complementary')
  expect(within(summary).getByText('2 Mar 2026 – 3 Mar 2026')).toBeInTheDocument()
  expect(within(summary).getByText('1 absent')).toBeInTheDocument()
  const low = screen.getByRole('button', { name: '2 Mar 2026: 75% attendance, 1 absent, 0 late, 0 on leave' })
  expect(low).toHaveClass('cal-low', 'cal-edge')
  expect(low).toHaveAttribute('aria-pressed', 'false')

  // A click shows that one day, with no range-building; a second click on it shows all dates.
  const next = screen.getByRole('button', { name: /^3 Mar 2026/ })
  await userEvent.click(next)
  expect(next).toHaveAttribute('aria-pressed', 'true')
  expect(within(summary).getByText('Tuesday')).toBeInTheDocument()
  expect(screen.getByRole('button', { name: /From/ })).toHaveTextContent('3 Mar 2026')
  expect(screen.getByRole('button', { name: /To/ })).toHaveTextContent('3 Mar 2026')
  expect(low).toHaveClass('cal-out')
  await userEvent.click(next)
  expect(next).toHaveAttribute('aria-pressed', 'false')
  expect(low).not.toHaveClass('cal-out')
  await userEvent.click(low)

  // Months and years only change the month shown; the arrows skip months without data.
  await userEvent.click(screen.getByRole('button', { name: 'Previous month' }))
  expect(month).toHaveTextContent('February')
  expect(screen.getByRole('button', { name: /^27 Feb 2026/ })).toHaveClass('cal-out')
  await userEvent.click(screen.getByRole('combobox', { name: 'Year' }))
  await userEvent.click(await screen.findByRole('option', { name: '2025' }))
  expect(month).toHaveTextContent('December')
  expect(screen.getByRole('button', { name: 'Previous month' })).toBeDisabled()

  await userEvent.click(screen.getByRole('button', { name: 'Show all dates' }))
  expect(within(summary).getByText('15 Dec 2025 – 3 Mar 2026')).toBeInTheDocument()

  await userEvent.click(screen.getByRole('button', { name: 'Table' }))
  const row = screen.getByRole('row', { name: /2 Mar 2026/ })
  expect(within(row).getByText('75%')).toBeInTheDocument()
  fireEvent.click(screen.getByRole('button', { name: 'Calendar' }))
  expect(screen.getAllByRole('table')).toHaveLength(1)
})

test('deadlines are grouped, with an empty state', () => {
  const { rerender } = render(
    <DeadlinesCard
      deadlines={{
        title: 'Upcoming deadlines',
        subtitle: null,
        empty_text: 'No open task is due in the next 30 days.',
        groups: [
          {
            label: 'This week',
            items: [{ task: 'UAT', project: 'Portal', owner: 'Jo', due_date: '2026-11-27', status: 'blocked' }],
            more: 3,
          },
        ],
      }}
      asOf="2026-11-26"
    />,
  )
  const week = screen.getByRole('region', { name: 'This week' })
  expect(within(week).getByText('tomorrow')).toBeInTheDocument()
  expect(within(week).getByText('3 more are in the Records tab.')).toBeInTheDocument()
  expect(within(week).getByText('UAT')).toBeInTheDocument()
  expect(within(week).getByText('Portal · Jo')).toBeInTheDocument()
  rerender(
    <DeadlinesCard
      deadlines={{
        title: 'Upcoming deadlines',
        subtitle: null,
        empty_text: 'No open task is due in the next 30 days.',
        groups: [],
      }}
      asOf="2026-11-26"
    />,
  )
  expect(screen.getByText('No open task is due in the next 30 days.')).toBeInTheDocument()
})
