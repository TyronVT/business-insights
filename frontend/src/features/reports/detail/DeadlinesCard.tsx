import type { Deadlines } from '../types'
import { formatShortDate, relativeDays } from '../../../shared/format'
import { StatusIcon } from '../components/StatusIcon'

export function DeadlinesCard({ deadlines, asOf }: { deadlines: Deadlines; asOf: string | null }) {
  return (
    <section className="card deadlines" aria-labelledby="deadlines-heading">
      <header className="card-head">
        <h3 id="deadlines-heading">{deadlines.title}</h3>
        {deadlines.subtitle && <p className="card-sub">{deadlines.subtitle}</p>}
      </header>
      {deadlines.groups.length === 0 ? (
        <p className="muted">{deadlines.empty_text}</p>
      ) : (
        deadlines.groups.map((g) => (
          <section
            key={g.label}
            className={`deadline-group deadline-${g.label.toLowerCase().replace(' ', '-')}`}
            aria-label={g.label}
          >
            <h4>
              {g.label} <span className="mono muted">{g.items.length + g.more}</span>
            </h4>
            <ol className="deadline-list">
              {g.items.map((item, i) => {
                const rel = asOf ? relativeDays(item.due_date, asOf) : null
                return (
                  <li key={`${item.task}-${item.due_date}-${i}`}>
                    <StatusIcon status={item.status} />
                    <span className="deadline-task">{item.task}</span>
                    <span className="deadline-meta">{[item.project, item.owner].filter(Boolean).join(' · ')}</span>
                    <span className="deadline-when">
                      <time className="mono" dateTime={item.due_date}>
                        {formatShortDate(item.due_date)}
                      </time>
                      {rel && <span className={rel.late ? 'relative relative-late' : 'relative'}>{rel.text}</span>}
                    </span>
                  </li>
                )
              })}
            </ol>
            {g.more > 0 && <p className="deadline-more muted">{g.more} more are in the Records tab.</p>}
          </section>
        ))
      )}
    </section>
  )
}
