import type { DashboardTable } from '../types'
import { formatValue } from '../../../shared/format'

const NUMERIC = new Set(['number', 'currency', 'percent'])

type Column = DashboardTable['columns'][number]

/** Signed columns read "+1,200.00" in green for money in and "−80.00" in red for money out. */
function cell(value: string | number | null | undefined, c: Column) {
  if (!c.signed || typeof value !== 'number' || value === 0) return formatValue(value, c.format)
  return (
    <span className={value > 0 ? 'tone-positive' : 'tone-negative'}>
      {value > 0 ? '+' : '−'}
      {formatValue(Math.abs(value), c.format)}
    </span>
  )
}

export function DashboardTableCard({ table }: { table: DashboardTable }) {
  return (
    <section className="card" aria-labelledby="dashboard-table-heading">
      <header className="card-head">
        <h3 id="dashboard-table-heading">{table.title}</h3>
        {table.subtitle && <p className="card-sub">{table.subtitle}</p>}
      </header>
      {table.rows.length === 0 ? (
        <p className="muted">{table.empty_text}</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <caption className="visually-hidden">{table.title}</caption>
            <thead>
              <tr>
                {table.columns.map((c) => (
                  <th key={c.key} scope="col" className={NUMERIC.has(c.format) ? 'num' : undefined}>
                    {c.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {table.rows.map((row, i) => (
                <tr key={i}>
                  {table.columns.map((c, j) =>
                    j === 0 ? (
                      <th key={c.key} scope="row">
                        {formatValue(row[c.key], c.format)}
                      </th>
                    ) : (
                      <td
                        key={c.key}
                        className={NUMERIC.has(c.format) ? 'num' : c.format === 'date' ? 'nowrap' : undefined}
                      >
                        {cell(row[c.key], c)}
                      </td>
                    ),
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  )
}
