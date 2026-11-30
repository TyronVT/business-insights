import { ChevronLeft, ChevronRight } from '../icons/index'

interface Props {
  page: number
  pageSize: number
  total: number
  onPage: (page: number) => void
  label?: string
  compact?: boolean
}

export function Pagination({ page, pageSize, total, onPage, label = 'Pagination', compact }: Props) {
  const pages = Math.max(1, Math.ceil(total / pageSize))
  const from = total === 0 ? 0 : (page - 1) * pageSize + 1
  const to = Math.min(total, page * pageSize)
  return (
    <nav className={`pagination${compact ? ' pagination-compact' : ''}`} aria-label={label}>
      <span className="pagination-range">
        {from}–{to} of {total}
      </span>
      <button
        type="button"
        className="btn btn-icon"
        disabled={page <= 1}
        onClick={() => onPage(page - 1)}
        aria-label="Previous page"
      >
        <ChevronLeft aria-hidden="true" />
      </button>
      <span aria-current="page">
        {page} / {pages}
      </span>
      <button
        type="button"
        className="btn btn-icon"
        disabled={page >= pages}
        onClick={() => onPage(page + 1)}
        aria-label="Next page"
      >
        <ChevronRight aria-hidden="true" />
      </button>
    </nav>
  )
}
