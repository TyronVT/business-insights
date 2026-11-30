import {
  ArrowDown,
  ArrowUp,
  ArrowUpDown,
  Columns,
  Download,
  Filter as FilterIcon,
  Search,
} from '../../../shared/icons/index'
import { useEffect, useState, type ReactNode } from 'react'
import { exportUrl, useRecords, type RecordParams } from '../api'
import type { RecordsPage, TableColumn } from '../types'
import { Pagination } from '../../../shared/components/Pagination'
import { ErrorState, Skeleton } from '../../../shared/components/States'
import { formatValue } from '../../../shared/format'
import { NoResultsArt } from '../../../shared/icons/illustrations'
import { FilterEditor } from '../filters/FilterEditor'
import { FilterPopover } from '../filters/FilterPopover'
import { formatTotal, useReportFilters } from '../filters/model'

const PAGE_SIZE = 25
const TOTAL_ROWS = [
  ['sum', 'Sum'],
  ['avg', 'Average'],
  ['min', 'Lowest'],
  ['max', 'Highest'],
] as const

function useDebounced<T>(value: T, ms: number): T {
  const [debounced, setDebounced] = useState(value)
  useEffect(() => {
    const t = setTimeout(() => setDebounced(value), ms)
    return () => clearTimeout(t)
  }, [value, ms])
  return debounced
}

const isNumeric = (c: TableColumn) => ['number', 'currency', 'percent'].includes(c.type)

/** filters: the report's filter bar, shown inside the card above the search. */
export function RecordsTable({ reportId, filters: filterBar }: { reportId: string; filters?: ReactNode }) {
  const { filters, setFilters, raw } = useReportFilters()
  const [sort, setSort] = useState<string>()
  const [order, setOrder] = useState<'asc' | 'desc'>('asc')
  const [q, setQ] = useState('')
  const [hidden, setHidden] = useState<Set<string>>(() => new Set())
  const [columnFilter, setColumnFilter] = useState<string | null>(null)
  const [picking, setPicking] = useState(false)
  const search = useDebounced(q.trim(), 300)

  // New filters or search start again at page 1: the page belongs to one query.
  const query = `${raw ?? ''}|${search}`
  const [paging, setPaging] = useState({ query, page: 1 })
  const page = paging.query === query ? paging.page : 1
  const setPage = (p: number) => setPaging({ query, page: p })

  const params: RecordParams = { sort, order, page, page_size: PAGE_SIZE, q: search || undefined, filters: raw }
  const records = useRecords(reportId, params)
  const data = records.data
  const active = Boolean(search || filters.length)
  const columns = data?.columns.filter((c) => !hidden.has(c.key)) ?? []

  function toggleSort(column: TableColumn) {
    if ((sort ?? data?.sort) === column.key) setOrder(order === 'asc' ? 'desc' : 'asc')
    else {
      setSort(column.key)
      setOrder('asc')
    }
    setPage(1)
  }

  function clear() {
    setQ('')
    setFilters([])
  }

  return (
    <section className="card" aria-labelledby="records-heading">
      <h2 id="records-heading" className="card-title">
        Records
      </h2>
      {filterBar}
      <div className="toolbar" role="search" aria-label="Search records">
        <label className="field field-search">
          <span>Search</span>
          <span className="input-icon">
            <Search aria-hidden="true" />
            <input
              type="search"
              value={q}
              placeholder="Type a word or a number"
              onChange={(e) => setQ(e.target.value)}
            />
          </span>
        </label>
        {data && (
          <FilterPopover
            open={picking}
            onOpenChange={setPicking}
            label="Columns to show"
            trigger={
              <button type="button" className="btn btn-secondary">
                <Columns aria-hidden="true" />
                Columns
                {hidden.size > 0 && (
                  <span className="mono muted">
                    {data.columns.length - hidden.size}/{data.columns.length}
                  </span>
                )}
              </button>
            }
          >
            <ColumnPicker columns={data.columns} hidden={hidden} onChange={setHidden} />
          </FilterPopover>
        )}
        <a
          className="btn btn-secondary"
          href={exportUrl(reportId, { sort, order, q: search || undefined, filters: raw })}
          download
        >
          <Download aria-hidden="true" />
          Export CSV
        </a>
      </div>

      <p className="result-count" role="status">
        {data
          ? `${data.total.toLocaleString('en-GB')} ${data.total === 1 ? 'record' : 'records'}${active ? ' match' : ''}`
          : ''}
      </p>

      {records.isPending && <Skeleton lines={8} label="Wait while the records load." />}
      {records.isError && <ErrorState error={records.error} onRetry={() => void records.refetch()} />}
      {data && (
        <>
          <div className="table-wrap table-scroll">
            <table className="table table-sticky" aria-busy={records.isFetching}>
              <caption className="visually-hidden">
                Records sorted by {data.columns.find((c) => c.key === data.sort)?.label ?? data.sort}, in{' '}
                {data.order === 'asc' ? 'ascending' : 'descending'} order. The last rows give totals for all{' '}
                {data.total} matching records.
              </caption>
              <thead>
                <tr>
                  {columns.map((c) => {
                    const sorted = data.sort === c.key
                    const Icon = !sorted ? ArrowUpDown : data.order === 'asc' ? ArrowUp : ArrowDown
                    const filtered = filters.some((f) => f.field === c.key)
                    return (
                      <th
                        key={c.key}
                        scope="col"
                        aria-sort={sorted ? (data.order === 'asc' ? 'ascending' : 'descending') : 'none'}
                        className={isNumeric(c) ? 'num' : undefined}
                      >
                        <span className="th-inner">
                          <button type="button" className="sort" onClick={() => toggleSort(c)}>
                            {c.label}
                            <Icon aria-hidden="true" className={sorted ? 'sort-active' : undefined} />
                          </button>
                          <FilterPopover
                            open={columnFilter === c.key}
                            onOpenChange={(o) => setColumnFilter(o ? c.key : null)}
                            label={`Filter by ${c.label}`}
                            trigger={
                              <button
                                type="button"
                                className={filtered ? 'th-filter th-filter-on' : 'th-filter'}
                                aria-label={`Filter by ${c.label}`}
                              >
                                <FilterIcon aria-hidden="true" />
                              </button>
                            }
                          >
                            <FilterEditor
                              fields={data.columns}
                              fieldKey={c.key}
                              onApply={(n) => {
                                setFilters([...filters, n])
                                setColumnFilter(null)
                              }}
                            />
                          </FilterPopover>
                        </span>
                      </th>
                    )
                  })}
                </tr>
              </thead>
              <tbody>
                {data.items.map((row) => (
                  <tr key={String(row.row_number)}>
                    {columns.map((c) => (
                      <td key={c.key} className={isNumeric(c) ? 'num' : c.type === 'date' ? 'nowrap' : undefined}>
                        {c.type === 'enum' && row[c.key] ? (
                          <span className={`tag tag-${String(row[c.key])}`}>{formatValue(row[c.key], 'enum')}</span>
                        ) : (
                          formatValue(row[c.key], c.type)
                        )}
                      </td>
                    ))}
                  </tr>
                ))}
              </tbody>
              {data.total > 0 && <TotalsRows data={data} columns={columns} />}
            </table>
          </div>
          {data.items.length === 0 && (
            <div className="state">
              <NoResultsArt />
              <p className="state-title">No record matches these filters.</p>
              <button type="button" className="btn btn-secondary" onClick={clear}>
                Remove filters and search
              </button>
            </div>
          )}
          <Pagination
            page={data.page}
            pageSize={data.page_size}
            total={data.total}
            onPage={setPage}
            label="Records pages"
          />
        </>
      )}
    </section>
  )
}

/** Sum, average, lowest and highest of each number column, over every matching record. */
function TotalsRows({ data, columns }: { data: RecordsPage; columns: TableColumn[] }) {
  if (!columns.some((c) => isNumeric(c) && data.totals.fields[c.key])) return null
  return (
    <tfoot>
      {TOTAL_ROWS.map(([key, name]) => (
        <tr key={key} className={key === 'sum' ? 'totals-first' : undefined}>
          {columns.map((c, i) => {
            const t = data.totals.fields[c.key]
            // A sum of percentages means nothing; the other figures do.
            const value = isNumeric(c) && t && !(key === 'sum' && c.type === 'percent') ? formatTotal(t[key], c) : ''
            if (i === 0) {
              return (
                <th key={c.key} scope="row" className={isNumeric(c) ? 'num' : undefined}>
                  {value ? `${name}: ${value}` : name}
                </th>
              )
            }
            return (
              <td key={c.key} className={isNumeric(c) ? 'num' : undefined}>
                {value}
              </td>
            )
          })}
        </tr>
      ))}
    </tfoot>
  )
}

function ColumnPicker({
  columns,
  hidden,
  onChange,
}: {
  columns: TableColumn[]
  hidden: Set<string>
  onChange: (next: Set<string>) => void
}) {
  const groups: [string, TableColumn[]][] = [
    ['Report fields', columns.filter((c) => c.source === 'report')],
    ['Your columns', columns.filter((c) => c.source === 'file')],
  ]
  return (
    <div className="column-picker">
      {groups
        .filter(([, cols]) => cols.length > 0)
        .map(([title, cols]) => (
          <fieldset key={title} className="filter-checklist">
            <legend className="field-label">{title}</legend>
            {cols.map((c) => (
              <label key={c.key} className="check">
                <input
                  type="checkbox"
                  checked={!hidden.has(c.key)}
                  // Keep at least one column on screen.
                  disabled={!hidden.has(c.key) && hidden.size === columns.length - 1}
                  onChange={(e) => {
                    const next = new Set(hidden)
                    if (e.target.checked) next.delete(c.key)
                    else next.add(c.key)
                    onChange(next)
                  }}
                />
                <span>{c.label}</span>
              </label>
            ))}
          </fieldset>
        ))}
    </div>
  )
}
