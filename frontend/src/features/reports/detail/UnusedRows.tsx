import { useState } from 'react'
import { useRejectedRows } from '../api'
import { Pagination } from '../../../shared/components/Pagination'
import { ErrorState, Skeleton } from '../../../shared/components/States'

/** Unused rows: rows the dashboard does not use. Closed by default: this is detail, not the main story. */
export function UnusedRows({
  reportId,
  count,
  initiallyOpen = false,
}: {
  reportId: string
  count: number
  initiallyOpen?: boolean
}) {
  const [open, setOpen] = useState(initiallyOpen)
  const [page, setPage] = useState(1)
  const rows = useRejectedRows(reportId, page, open)

  return (
    <section className="unused-rows" aria-labelledby="rows-not-used-heading">
      <details open={open} onToggle={(e) => setOpen(e.currentTarget.open)}>
        <summary className="disclosure">
          <h2 id="rows-not-used-heading" className="card-title">
            Unused rows ({count})
          </h2>
        </summary>
        <p className="muted disclosure-text">
          These rows have missing or incorrect values. The dashboard uses all other rows.
        </p>
        {rows.isPending && open && <Skeleton lines={4} label="Wait while the rows load." />}
        {rows.isError && <ErrorState error={rows.error} onRetry={() => void rows.refetch()} />}
        {rows.data && (
          <>
            <div className="table-wrap">
              <table className="table">
                <caption className="visually-hidden">Unused rows</caption>
                <thead>
                  <tr>
                    <th scope="col" className="num">
                      Row number in the file
                    </th>
                    <th scope="col">Reason</th>
                    <th scope="col">Original values</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.data.items.map((r) => (
                    <tr key={r.row_number}>
                      <td className="num">{r.row_number}</td>
                      <td>{r.reason}</td>
                      <td>
                        <ul className="raw-list">
                          {Object.entries(r.raw).map(([k, v]) => (
                            <li key={k}>
                              <span className="muted">{k}:</span> {String(v)}
                            </li>
                          ))}
                        </ul>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <Pagination
              page={page}
              pageSize={rows.data.page_size}
              total={rows.data.total}
              onPage={setPage}
              label="Unused rows pages"
            />
          </>
        )}
      </details>
    </section>
  )
}
