import { useId, useState } from 'react'
import type { Projects } from '../types'
import { formatDate, relativeDays } from '../../../shared/format'
import { healthLabel, statusLabel } from '../components/status'
import { DAY, ticks, time } from './timeline'
import { Tip } from '../../../shared/components/Tip'

const MAX_LANES = 15
const HEALTH_ORDER = { off_track: 0, at_risk: 1, on_track: 2, completed: 3 }

/** Projects on one date axis: each task is a dot on its due date, the target is a diamond,
 * and a line marks today, so late work sits visibly to the left of it.
 * Over MAX_LANES projects, only those that need attention most (worst health, then least
 * complete) are drawn, in the usual order; the Projects card lists them all. */
export function TimelineCard({ projects, asOf }: { projects: Projects; asOf: string }) {
  const [view, setView] = useState<'chart' | 'table'>('chart')
  const titleId = useId()
  const dated = projects.rows.filter((p) => p.target_date)
  if (dated.length === 0) return null
  const keep = new Set(
    [...dated]
      .sort((a, b) => HEALTH_ORDER[a.health] - HEALTH_ORDER[b.health] || (a.progress ?? 0) - (b.progress ?? 0))
      .slice(0, MAX_LANES),
  )
  const rows = dated.filter((p) => keep.has(p))
  const capped = rows.length < dated.length

  const dates = rows.flatMap((p) => p.tasks.flatMap((t) => (t.due_date ? [time(t.due_date)] : [])))
  const today = time(asOf)
  const lo = Math.min(today, ...dates)
  const hi = Math.max(today, ...dates)
  const pad = Math.max((hi - lo) * 0.04, 2 * DAY)
  const from = lo - pad
  const to = hi + pad
  const x = (t: number) => `${(((t - from) / (to - from)) * 100).toFixed(2)}%`
  const late = rows.filter((p) => p.health === 'off_track').length

  return (
    <section className="card timeline" aria-labelledby={titleId}>
      <div className="card-head chart-head">
        <div>
          <h3 id={titleId}>Timeline</h3>
          <p className="card-sub">
            Each dot is a task on its due date. The diamond is the target date.
            {capped &&
              ` The ${rows.length} of ${dated.length.toLocaleString('en-US')} projects that need attention most: off track first, then the least complete.`}
          </p>
        </div>
        <div className="segmented" role="group" aria-label="Timeline: select the view">
          <button type="button" aria-pressed={view === 'chart'} onClick={() => setView('chart')}>
            Chart
          </button>
          <button type="button" aria-pressed={view === 'table'} onClick={() => setView('table')}>
            Table
          </button>
        </div>
      </div>

      {view === 'chart' ? (
        <div
          className="timeline-scroll"
          role="img"
          aria-label={`Timeline of ${rows.length} projects from ${formatDate(new Date(from).toISOString())} to ${formatDate(
            new Date(to).toISOString(),
          )}. ${late} off track. Select Table to read the dates.`}
        >
          <div className="timeline-grid" aria-hidden="true">
            <span />
            <div className="timeline-axis">
              {ticks(from, to).map((t) => (
                <span key={t.at} className="timeline-tick" style={{ left: x(t.at) }}>
                  {t.label}
                </span>
              ))}
              <span className="timeline-today-label" style={{ left: x(today) }}>
                Today
              </span>
            </div>
            {rows.map((p) => {
              const own = p.tasks.flatMap((t) => (t.due_date ? [time(t.due_date)] : []))
              const start = Math.min(...own)
              const end = time(p.target_date!)
              return (
                <div key={p.name} className="timeline-row" style={{ display: 'contents' }}>
                  <span className="timeline-name">
                    <span className={`health-dot health-${p.health}`} />
                    <Tip truncated text={p.name} className="timeline-label">
                      {p.name}
                    </Tip>
                  </span>
                  <div className="timeline-track">
                    <span className="timeline-today" style={{ left: x(today) }} />
                    <span
                      className={`timeline-span health-${p.health}`}
                      style={{ left: x(start), width: `calc(${x(end)} - ${x(start)})` }}
                    />
                    {p.tasks.map((t, i) =>
                      t.due_date ? (
                        <Tip
                          key={`${t.task}-${i}`}
                          className={`timeline-dot status-${t.status}`}
                          render={<span style={{ left: x(time(t.due_date)) }} />}
                          text={`${t.task} · ${statusLabel(t.status)} · ${formatDate(t.due_date)}`}
                        >
                          {null}
                        </Tip>
                      ) : null,
                    )}
                    <Tip
                      className={`timeline-target health-${p.health}`}
                      render={<span style={{ left: x(end) }} />}
                      text={`${p.name} · target date ${formatDate(p.target_date!)}`}
                    >
                      {null}
                    </Tip>
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      ) : (
        <div className="table-wrap chart-table">
          <table className="table">
            <caption className="visually-hidden">Timeline</caption>
            <thead>
              <tr>
                <th scope="col">Project</th>
                <th scope="col">Health</th>
                <th scope="col">First due date</th>
                <th scope="col">Target date</th>
                <th scope="col">From today</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((p) => {
                const first = p.tasks
                  .map((t) => t.due_date)
                  .filter((d): d is string => Boolean(d))
                  .sort()[0]
                return (
                  <tr key={p.name}>
                    <th scope="row">{p.name}</th>
                    <td>{healthLabel(p.health)}</td>
                    <td>{formatDate(first)}</td>
                    <td>{formatDate(p.target_date!)}</td>
                    <td>{p.health === 'completed' ? 'Completed' : relativeDays(p.target_date!, asOf).text}</td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
