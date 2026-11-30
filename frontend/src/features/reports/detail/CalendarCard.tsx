import { useId, useState } from 'react'
import type { Calendar, CalendarDay, CalendarSelection } from '../types'
import { formatDate, formatValue } from '../../../shared/format'
import { ChevronLeft, ChevronRight } from '../../../shared/icons/index'
import { Select } from '../../../shared/components/Select'
import { DateRange } from '../filters/DateRange'
import { useDateRange } from '../filters/model'

const WEEKDAYS = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
const pad = (n: number) => String(n).padStart(2, '0')
const monthKey = (iso: string) => iso.slice(0, 7)

/** Quiet when attendance is good; amber and red only for days that need a look. The rate is
 * printed in every cell, so colour is never the only cue. */
function tone(day: CalendarDay | undefined): string {
  if (!day) return 'none'
  if (day.rate === null) return 'leave'
  return day.rate >= 95 ? 'good' : day.rate >= 85 ? 'watch' : 'low'
}

/** Monday-first weeks of a month; null pads the days outside it. */
function weeksOf(month: string): (string | null)[][] {
  const [y, m] = month.split('-').map(Number)
  const offset = (new Date(y, m - 1, 1).getDay() + 6) % 7
  const length = new Date(y, m, 0).getDate()
  const cells = [...Array<null>(offset).fill(null), ...Array.from({ length }, (_, i) => `${month}-${pad(i + 1)}`)]
  while (cells.length % 7) cells.push(null)
  return Array.from({ length: cells.length / 7 }, (_, w) => cells.slice(w * 7, w * 7 + 7))
}

const monthName = (month: string, style: { year?: 'numeric' } = { year: 'numeric' }) =>
  new Date(`${month}-01T00:00:00`).toLocaleDateString('en-GB', {
    month: 'long',
    ...style,
  })

function describeDay(day: CalendarDay): string {
  const rate = day.rate === null ? 'everyone on leave' : `${formatValue(day.rate, 'percent')} attendance`
  return `${rate}, ${day.absent} absent, ${day.late} late, ${day.on_leave} on leave`
}

/** Attendance is about dates: a month calendar where each day shows its rate. Selecting a day
 * narrows the dashboard to it; selecting it again shows all dates. Ranges are set with the dates
 * beside it, and the calendar marks the days in the range. The Table view lists every day. */
export function CalendarCard({ calendar }: { calendar: Calendar }) {
  const titleId = useId()
  const [view, setView] = useState<'calendar' | 'table'>('calendar')
  const byDate = new Map(calendar.days.map((d) => [d.date, d]))
  const { months } = calendar
  const { from, to, setRange } = useDateRange()
  // The month shown: the one browsed to, until the range moves; then the range's last month.
  const [viewed, setViewed] = useState<{ month: string; to: string }>()
  const valid = (m: string | undefined) => (m && months.includes(m) ? m : undefined)
  const month =
    (viewed?.to === to ? valid(viewed.month) : undefined) ?? valid(monthKey(to)) ?? months[months.length - 1]
  const at = months.indexOf(month)
  const years = [...new Set(months.map((m) => m.slice(0, 4)))]
  const first = calendar.days[0]?.date ?? ''
  const last = calendar.days[calendar.days.length - 1]?.date ?? ''

  const go = (next: string) => setViewed({ month: next, to })
  const inRange = (iso: string) => Boolean(from) && from <= iso && iso <= to
  const only = (iso: string) => from === iso && to === iso
  // A new year keeps the month of the year when it has data, else its nearest month.
  function goYear(year: string) {
    const options = months.filter((m) => m.startsWith(year))
    const same = options.find((m) => m.slice(5) === month.slice(5))
    go(same ?? (year < month ? options[options.length - 1] : options[0]))
  }

  return (
    <section className="card calendar" aria-labelledby={titleId}>
      <div className="card-head chart-head">
        <div>
          <h3 id={titleId}>{calendar.title}</h3>
          {calendar.subtitle && <p className="card-sub">{calendar.subtitle}</p>}
        </div>
        <div className="segmented" role="group" aria-label={`${calendar.title}: select the view`}>
          <button type="button" aria-pressed={view === 'calendar'} onClick={() => setView('calendar')}>
            Calendar
          </button>
          <button type="button" aria-pressed={view === 'table'} onClick={() => setView('table')}>
            Table
          </button>
        </div>
      </div>

      <div className="split-body">
        <div className={view === 'table' ? 'split-main split-fill' : 'split-main'}>
          {view === 'calendar' && month ? (
            <>
              <div className="cal-toolbar">
                <div className="cal-nav" role="group" aria-label="Month shown">
                  <button
                    type="button"
                    className="btn btn-icon"
                    aria-label="Previous month"
                    disabled={at <= 0}
                    onClick={() => go(months[at - 1])}
                  >
                    <ChevronLeft aria-hidden="true" />
                  </button>
                  <Select
                    className="cal-select cal-month"
                    label="Month"
                    value={month}
                    options={months
                      .filter((m) => m.startsWith(month.slice(0, 4)))
                      .map((m) => ({ value: m, label: monthName(m, {}) }))}
                    onChange={go}
                  />
                  <Select
                    className="cal-select"
                    label="Year"
                    value={month.slice(0, 4)}
                    options={years.map((y) => ({ value: y, label: y }))}
                    onChange={goYear}
                  />
                  <button
                    type="button"
                    className="btn btn-icon"
                    aria-label="Next month"
                    disabled={at >= months.length - 1}
                    onClick={() => go(months[at + 1])}
                  >
                    <ChevronRight aria-hidden="true" />
                  </button>
                </div>
                <ul className="cal-legend" aria-label="Colour key">
                  <li>
                    <span className="cal-swatch cal-good" aria-hidden="true" />
                    95% or more
                  </li>
                  <li>
                    <span className="cal-swatch cal-watch" aria-hidden="true" />
                    85% to 95%
                  </li>
                  <li>
                    <span className="cal-swatch cal-low" aria-hidden="true" />
                    Below 85%
                  </li>
                  <li>
                    <span className="cal-swatch cal-none" aria-hidden="true" />
                    No records
                  </li>
                </ul>
              </div>
              <table className="cal-grid">
                <caption className="visually-hidden">
                  {calendar.title}, {monthName(month)}
                </caption>
                <thead>
                  <tr>
                    {WEEKDAYS.map((w) => (
                      <th key={w} scope="col" abbr={w}>
                        {w.slice(0, 3)}
                      </th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {weeksOf(month).map((week) => (
                    <tr key={week.find(Boolean)}>
                      {week.map((iso, i) => {
                        if (!iso) return <td key={`pad-${i}`} />
                        const d = byDate.get(iso)
                        const date = Number(iso.slice(8))
                        return (
                          <td key={iso}>
                            {d ? (
                              <button
                                type="button"
                                className={`cal-day cal-${tone(d)}${
                                  !from
                                    ? ''
                                    : inRange(iso)
                                      ? iso === from || iso === to
                                        ? ' cal-edge'
                                        : ' cal-in'
                                      : ' cal-out'
                                }`}
                                aria-pressed={only(iso)}
                                aria-label={`${formatDate(iso)}: ${describeDay(d)}`}
                                onClick={() => (only(iso) ? setRange('', '') : setRange(iso, iso))}
                              >
                                <span className="cal-date">{date}</span>
                                <span className="cal-rate">
                                  {d.rate === null ? 'Leave' : formatValue(d.rate, 'percent')}
                                </span>
                                <span className="cal-counts">
                                  {[d.absent && `${d.absent} absent`, d.late && `${d.late} late`]
                                    .filter(Boolean)
                                    .join(' · ')}
                                </span>
                              </button>
                            ) : (
                              <span className="cal-day cal-none">
                                <span className="cal-date">{date}</span>
                                <span className="visually-hidden">, no records</span>
                              </span>
                            )}
                          </td>
                        )
                      })}
                    </tr>
                  ))}
                </tbody>
              </table>
            </>
          ) : (
            <div className="table-wrap chart-table">
              <table className="table">
                <caption className="visually-hidden">{calendar.title}</caption>
                <thead>
                  <tr>
                    <th scope="col">Date</th>
                    <th scope="col">Attendance rate</th>
                    <th scope="col">Present</th>
                    <th scope="col">Late</th>
                    <th scope="col">Absent</th>
                    <th scope="col">On leave</th>
                  </tr>
                </thead>
                <tbody>
                  {calendar.days.map((d) => (
                    <tr key={d.date}>
                      <th scope="row">{formatDate(d.date)}</th>
                      <td className="num">{formatValue(d.rate, 'percent')}</td>
                      <td className="num">{d.present}</td>
                      <td className="num">{d.late}</td>
                      <td className="num">{d.absent}</td>
                      <td className="num">{d.on_leave}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        {/* Booking-style side column: the dates first, then what they hold. */}
        <div className="split-side">
          {first && <DateRange first={first} last={last} />}
          <Summary selection={calendar.selection} from={from} to={to} />
        </div>
      </div>
    </section>
  )
}

const plural = (n: number, word: string) => `${n} ${word}`

/** Totals for the dates the dashboard covers, and everyone who was not present in them. */
function Summary({ selection: s, from, to }: { selection: CalendarSelection; from: string; to: string }) {
  const oneDay = Boolean(from) && from === to
  const weekday = (iso: string) =>
    new Date(`${iso}T00:00:00`).toLocaleDateString('en-GB', {
      weekday: 'long',
    })
  // No range: the span of the data. One day: its weekday, then the date. Else the range.
  const dates = !from
    ? `${formatDate(s.first)} – ${formatDate(s.last)}`
    : oneDay
      ? weekday(from)
      : `${formatDate(from)} – ${formatDate(to)}`
  const note = oneDay ? formatDate(from) : ''
  return (
    <aside className="side-panel" aria-live="polite" aria-label={`Summary for ${note ? `${dates} ${note}` : dates}`}>
      <p className="cal-detail-date">
        {dates} {note && <span className="muted">{note}</span>}
      </p>
      <p className="cal-detail-rate">
        {s.rate === null ? 'Everyone on leave' : `${formatValue(s.rate, 'percent')} attendance`}
      </p>
      <dl className="cal-detail-counts">
        {(
          [
            ['Present', s.present],
            ['Late', s.late],
            ['Absent', s.absent],
            ['On leave', s.on_leave],
          ] as const
        ).map(([label, n]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd className="mono">{n.toLocaleString('en-GB')}</dd>
          </div>
        ))}
      </dl>
      {s.people.length > 0 ? (
        // Everyone is listed; a long list scrolls inside the panel.
        <ul className="cal-people" tabIndex={0} aria-label="People not present">
          {s.people.map((p, i) => {
            const mark = p.absent ? 'absent' : p.late ? 'late' : 'on_leave'
            const days = [
              p.absent && plural(p.absent, 'absent'),
              p.late && plural(p.late, 'late'),
              p.on_leave && plural(p.on_leave, 'on leave'),
            ].filter(Boolean)
            return (
              <li key={`${p.employee}-${i}`}>
                <span className={`cal-mark cal-mark-${mark}`} aria-hidden="true" />
                <span className="cal-person">
                  {p.employee}
                  <span className="muted cal-person-days">
                    {oneDay
                      ? {
                          absent: 'Absent',
                          late: 'Late',
                          on_leave: 'On leave',
                        }[mark]
                      : days.join(' · ')}
                  </span>
                </span>
              </li>
            )
          })}
        </ul>
      ) : (
        <p className="muted">Everyone was present.</p>
      )}
    </aside>
  )
}
