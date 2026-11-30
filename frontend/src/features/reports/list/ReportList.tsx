import { FileError, FileQuestion, FileWarning } from '../../../shared/icons/index'
import { NavLink } from 'react-router'
import { useReports } from '../api'
import { StatusBadge } from '../components/StatusBadge'
import { TYPE_ICONS, TYPE_LABELS } from '../reportTypes'
import type { ReportStatus, ReportType } from '../types'
import { Pagination } from '../../../shared/components/Pagination'
import { Select } from '../../../shared/components/Select'
import { EmptyState, ErrorState, Skeleton } from '../../../shared/components/States'
import { formatDateTime, formatRelative } from '../../../shared/format'
import { EmptyReportsArt, NoResultsArt } from '../../../shared/icons/illustrations'
import { useListFilters } from './listFiltersStore'
import { Tip } from '../../../shared/components/Tip'

export const PAGE_SIZE = 20
const STATUSES: { value: ReportStatus; label: string }[] = [
  { value: 'DONE', label: 'Ready' },
  { value: 'REJECTED', label: 'Rejected' },
  { value: 'FAILED', label: 'Failed' },
  { value: 'UPLOADED', label: 'In queue' },
  { value: 'EXTRACTED', label: 'In progress: file read' },
  { value: 'CLASSIFIED', label: 'In progress: type identified' },
]

/** Sidebar: every report one click away, filtered by type and status. */
export function ReportList() {
  const { type, status, page, setType, setStatus, setPage } = useListFilters()
  const reports = useReports({ type, status, page, pageSize: PAGE_SIZE })
  const filtered = Boolean(type || status)

  return (
    <nav className="sidebar" aria-labelledby="reports-heading">
      <div className="sidebar-head">
        <h2 id="reports-heading">
          Reports
          {reports.data && <span className="count">{reports.data.total}</span>}
        </h2>
        <div className="sidebar-filters">
          <Select
            label="Type"
            value={type ?? ''}
            onChange={(v) => setType((v || undefined) as ReportType | undefined)}
            options={[
              { value: '', label: 'All' },
              ...Object.entries(TYPE_LABELS).map(([value, label]) => ({ value, label })),
            ]}
          />
          <Select
            label="Status"
            value={status ?? ''}
            onChange={(v) => setStatus((v || undefined) as ReportStatus | undefined)}
            options={[{ value: '', label: 'All' }, ...STATUSES]}
          />
        </div>
      </div>

      <div className="sidebar-body">
        {reports.isPending && <Skeleton lines={6} label="Wait while the reports load." />}
        {reports.isError && <ErrorState error={reports.error} onRetry={() => void reports.refetch()} />}
        {reports.data?.total === 0 && (
          <EmptyState
            title={filtered ? 'No report matches these filters.' : 'There are no reports.'}
            art={filtered ? <NoResultsArt /> : <EmptyReportsArt />}
          >
            <p className="muted">
              {filtered ? 'Select a different type or status.' : 'Upload a CSV or Excel file to start.'}
            </p>
          </EmptyState>
        )}
        {!!reports.data?.items.length && (
          <ul className="report-list">
            {reports.data.items.map((r) => {
              const [Icon, tone] =
                r.status === 'FAILED'
                  ? [FileError, ' text-danger']
                  : r.status === 'REJECTED'
                    ? [FileWarning, ' text-warning']
                    : [r.report_type ? TYPE_ICONS[r.report_type] : FileQuestion, '']
              return (
                <li key={r.id}>
                  <NavLink to={`/reports/${r.id}`} className="report-link">
                    <Icon aria-hidden="true" className={`report-link-icon${tone}`} />
                    <span className="report-link-body">
                      <Tip truncated text={r.filename} className="report-link-name">
                        {r.filename}
                      </Tip>
                      <span className="report-link-meta">
                        <StatusBadge status={r.status} />
                        <span>{r.report_type ? TYPE_LABELS[r.report_type] : 'Unknown type'}</span>
                        <Tip text={formatDateTime(r.created_at)} render={<time dateTime={r.created_at} />}>
                          {formatRelative(r.created_at)}
                        </Tip>
                      </span>
                    </span>
                  </NavLink>
                </li>
              )
            })}
          </ul>
        )}
      </div>
      {reports.data && reports.data.total > PAGE_SIZE && (
        <Pagination
          page={page}
          pageSize={PAGE_SIZE}
          total={reports.data.total}
          onPage={setPage}
          label="Report list pages"
          compact
        />
      )}
    </nav>
  )
}
