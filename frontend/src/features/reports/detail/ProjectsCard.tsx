import { Fragment, useId, useState, type ReactNode } from 'react'
import type { ProjectRow, Projects } from '../types'
import { formatDate, formatValue, relativeDays } from '../../../shared/format'
import { ChevronRight, Search } from '../../../shared/icons/index'
import { Pagination } from '../../../shared/components/Pagination'
import { healthLabel } from '../components/status'
import { HealthBadge, ProgressRing, StatusIcon } from '../components/StatusIcon'
import { Tip } from '../../../shared/components/Tip'

const PAGE_SIZE = 20

/** One row per project: health, lead, target date, progress. A row opens to its tasks.
 * side: a column beside the table (the breakdown), like the other types.
 * Over PAGE_SIZE projects, a search box and pages keep the card short. */
export function ProjectsCard({ projects, asOf, side }: { projects: Projects; asOf: string; side?: ReactNode }) {
  const titleId = useId()
  const [open, setOpen] = useState<Set<string>>(() => new Set())
  const [q, setQ] = useState('')
  const [page, setPage] = useState(1)
  const many = projects.rows.length > PAGE_SIZE
  const needle = q.trim().toLowerCase()
  const matches = needle
    ? projects.rows.filter((p) => `${p.name} ${p.lead ?? ''}`.toLowerCase().includes(needle))
    : projects.rows
  const shown = many ? matches.slice((page - 1) * PAGE_SIZE, page * PAGE_SIZE) : matches
  const toggle = (name: string) =>
    setOpen((s) => {
      const next = new Set(s)
      if (next.has(name)) next.delete(name)
      else next.add(name)
      return next
    })

  return (
    <section className="card projects" aria-labelledby={titleId}>
      <header className="card-head">
        <h3 id={titleId}>{projects.title}</h3>
        {projects.subtitle && <p className="card-sub">{projects.subtitle}</p>}
      </header>
      <div className="split-body">
        <div className="split-main">
          {many && (
            <div className="toolbar" role="search" aria-label="Search projects">
              <label className="field field-search">
                <span>Search</span>
                <span className="input-icon">
                  <Search aria-hidden="true" />
                  <input
                    type="search"
                    value={q}
                    placeholder="Project or lead"
                    onChange={(e) => {
                      setQ(e.target.value)
                      setPage(1)
                    }}
                  />
                </span>
              </label>
            </div>
          )}
          <div className="table-wrap">
            <table className="table projects-table">
              <caption className="visually-hidden">{projects.title}. Select a project to show its tasks.</caption>
              <thead>
                <tr>
                  <th scope="col">Project</th>
                  <th scope="col">Health</th>
                  <th scope="col" className="col-lead">
                    Lead
                  </th>
                  <th scope="col">Target date</th>
                  <th scope="col">Progress</th>
                  <th scope="col" className="num">
                    Tasks done
                  </th>
                </tr>
              </thead>
              <tbody>
                {shown.map((p) => (
                  <ProjectRows
                    key={p.name}
                    project={p}
                    asOf={asOf}
                    open={open.has(p.name)}
                    onToggle={() => toggle(p.name)}
                  />
                ))}
              </tbody>
            </table>
          </div>
          {many && matches.length === 0 && <p className="muted">No project matches “{q.trim()}”.</p>}
          {many && matches.length > 0 && (
            <Pagination
              page={page}
              pageSize={PAGE_SIZE}
              total={matches.length}
              onPage={setPage}
              label="Projects pages"
            />
          )}
        </div>
        {side && <div className="split-side">{side}</div>}
      </div>
    </section>
  )
}

function ProjectRows({
  project: p,
  asOf,
  open,
  onToggle,
}: {
  project: ProjectRow
  asOf: string
  open: boolean
  onToggle: () => void
}) {
  const panelId = useId()
  const target = p.target_date ? relativeDays(p.target_date, asOf) : null
  return (
    <Fragment>
      <tr className={open ? 'project-row project-open' : 'project-row'}>
        <th scope="row">
          <button
            type="button"
            className="project-toggle"
            aria-expanded={open}
            aria-controls={panelId}
            onClick={onToggle}
          >
            <ChevronRight aria-hidden="true" className="project-chevron" />
            <span className="project-name">{p.name}</span>
          </button>
        </th>
        <td>
          <HealthBadge health={p.health} reason={p.reason} />
        </td>
        <td className="col-lead">
          {p.lead ? (
            <Tip truncated text={p.lead} className="lead-name">
              {p.lead}
            </Tip>
          ) : (
            <span className="muted">None</span>
          )}
        </td>
        <td className="project-target">
          {p.target_date ? (
            <>
              <time dateTime={p.target_date}>{formatDate(p.target_date)}</time>
              {target && p.health !== 'completed' && (
                <span className={target.late ? 'relative relative-late' : 'relative'}>{target.text}</span>
              )}
            </>
          ) : (
            <span className="muted">No due dates</span>
          )}
        </td>
        <td>
          <span className="project-progress">
            <ProgressRing value={p.progress} />
            <span className="mono">{formatValue(p.progress, 'percent')}</span>
          </span>
        </td>
        <td className="num mono">
          {p.done}/{p.total}
        </td>
      </tr>
      <tr id={panelId} className="project-panel" hidden={!open}>
        <td colSpan={6}>
          <p className="project-reason">
            <strong>{healthLabel(p.health)}.</strong> {p.reason}
          </p>
          <ul className="project-tasks" aria-label={`Tasks in ${p.name}`}>
            {p.tasks.map((t, i) => {
              const due = t.due_date ? relativeDays(t.due_date, asOf) : null
              return (
                <li key={`${t.task}-${i}`}>
                  <StatusIcon status={t.status} percent={t.percent} />
                  <span className="task-name">{t.task}</span>
                  <Tip truncated text={t.owner ?? ''} className="task-owner">
                    {t.owner ?? ''}
                  </Tip>
                  <span className="task-due">
                    {t.due_date ? (
                      <>
                        <time dateTime={t.due_date}>{formatDate(t.due_date)}</time>
                        {due && t.status !== 'done' && (
                          <span className={due.late ? 'relative relative-late' : 'relative'}>{due.text}</span>
                        )}
                      </>
                    ) : (
                      <span className="muted">No due date</span>
                    )}
                  </span>
                  <span className="task-percent mono">
                    {t.percent === null ? '' : formatValue(t.percent, 'percent')}
                  </span>
                </li>
              )
            })}
          </ul>
        </td>
      </tr>
    </Fragment>
  )
}
