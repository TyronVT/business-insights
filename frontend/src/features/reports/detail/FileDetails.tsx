import { useSearchParams } from 'react-router'
import { TYPE_LABELS } from '../reportTypes'
import { UnusedRows } from './UnusedRows'
import type { ReportDetail, ReportType } from '../types'
import { humanize } from '../../../shared/format'

// Field names as a business reader knows them (internal names otherwise read as-is).
const FIELD_LABELS: Record<string, string> = { kind: 'Type (revenue or expense)' }

/** How the file was understood: type scores, column mapping, and columns kept as extra data. */
export function FileDetails({ report: r }: { report: ReportDetail }) {
  const scores = Object.entries(r.classification_scores ?? {}).sort((a, b) => b[1] - a[1])
  const top = Math.max(1, ...scores.map(([, s]) => s))
  const mapping = Object.entries(r.column_mapping ?? {})
  const mapped = new Set(Object.values(r.column_mapping ?? {}))
  const unmapped = (r.headers ?? []).filter((h) => !mapped.has(h))
  const [params] = useSearchParams()

  return (
    <div className="details-grid">
      {scores.length > 0 && (
        <section className="card" aria-labelledby="scores-heading">
          <h2 id="scores-heading" className="card-title">
            How the system identified the report type
          </h2>
          <p className="muted">
            Each report type gets points for matching column names and values. The system uses the type with the highest
            score only if its lead is clear.
          </p>
          <ul className="score-list">
            {scores.map(([type, score]) => (
              <li key={type}>
                <span className="score-label">{TYPE_LABELS[type as ReportType] ?? humanize(type)}</span>
                <span className="score-bar" aria-hidden="true">
                  <span style={{ width: `${(score / top) * 100}%` }} />
                </span>
                <span className="score-value">{score}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
      {mapping.length > 0 && (
        <section className="card" aria-labelledby="mapping-heading">
          <h2 id="mapping-heading" className="card-title">
            Column mapping
          </h2>
          <div className="table-wrap">
            <table className="table">
              <caption className="visually-hidden">Report fields and the file columns they came from</caption>
              <thead>
                <tr>
                  <th scope="col">Field</th>
                  <th scope="col">Column in your file</th>
                </tr>
              </thead>
              <tbody>
                {mapping.map(([field, header]) => (
                  <tr key={field}>
                    <td>{FIELD_LABELS[field] ?? humanize(field)}</td>
                    <td>
                      <code>{header}</code>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
      <section className="card" aria-labelledby="columns-heading">
        <h2 id="columns-heading" className="card-title">
          {mapping.length > 0 ? 'Other columns' : 'Columns in the file'}
        </h2>
        <p className="muted">
          {mapping.length > 0
            ? 'The system keeps these columns with each record. The dashboard does not use them.'
            : 'These are the column names in the first row of the file.'}
        </p>
        {unmapped.length > 0 ? (
          <ul className="chip-list">
            {unmapped.map((h) => (
              <li key={h} className="chip">
                {h}
              </li>
            ))}
          </ul>
        ) : (
          <p>None.</p>
        )}
      </section>
      {!!r.rejected_count && (
        <div className="details-full">
          <UnusedRows
            key={params.get('rows') ?? 'closed'}
            reportId={r.id}
            count={r.rejected_count}
            initiallyOpen={params.get('rows') === 'open'}
          />
        </div>
      )}
    </div>
  )
}
