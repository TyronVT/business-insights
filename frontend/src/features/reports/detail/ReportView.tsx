import { Check, ChevronRight } from '../../../shared/icons/index'
import { useEffect, useState } from 'react'
import { Link, useParams, useSearchParams } from 'react-router'
import { useDashboard, useReport } from '../api'
import { useOpenTabs } from '../tabs/openTabsStore'
import { StatusBadge } from '../components/StatusBadge'
import { TYPE_LABELS } from '../reportTypes'
import { isFinal, type ReportDetail, type ReportStatus } from '../types'
import { StatementRule } from '../../../shared/components/StatementRule'
import { Tabs } from '../../../shared/components/Tabs'
import { ApiError } from '../../../shared/api/client'
import { EmptyState, ErrorState, Skeleton } from '../../../shared/components/States'
import { formatBytes, formatDateTime, formatRelative } from '../../../shared/format'
import { FailedArt, NoResultsArt, ProblemArt, RejectedArt } from '../../../shared/icons/illustrations'
import { FilterBar } from '../filters/FilterBar'
import { useReportFilters } from '../filters/model'
import { UploadButton } from '../upload/UploadButton'
import { DashboardView } from './DashboardView'
import { FileDetails } from './FileDetails'
import { RecordsTable } from './RecordsTable'
import { useJustFinished } from './useJustFinished'
import { Tip } from '../../../shared/components/Tip'

export function ReportView() {
  const { id = '' } = useParams()
  const report = useReport(id)

  const openTab = useOpenTabs((s) => s.open)
  const arrived = useJustFinished(id, report.data?.status)

  useEffect(() => {
    if (!report.data) return
    document.title = `${report.data.filename} · Business Insights · Citco`
    openTab(report.data.id)
  }, [report.data, openTab])

  if (report.isPending) return <Skeleton lines={8} label="Wait while the report loads." />
  if (report.isError) {
    const missing = report.error instanceof ApiError && [404, 422].includes(report.error.status)
    return (
      <div className="page">
        {missing ? (
          <EmptyState title="The report is not available." art={<ProblemArt />}>
            <p className="muted">The link is possibly incorrect, or the report was deleted.</p>
            <Link to="/">Go to the start page</Link>
          </EmptyState>
        ) : (
          <ErrorState error={report.error} onRetry={() => void report.refetch()} />
        )}
      </div>
    )
  }

  const r = report.data
  if (r.status === 'REJECTED' || r.status === 'FAILED') return <ProblemReport report={r} arrived={arrived} />
  return (
    <div className="page">
      <ReportHeader report={r} />
      {!isFinal(r.status) && <ProcessingSteps status={r.status} />}
      {r.status === 'DONE' && <ReadyReport report={r} arrived={arrived} />}
    </div>
  )
}

/** Rejected or failed: one centred message, like the start page. The columns the system found
 * are one click away, for people who want to fix the file. */
function ProblemReport({ report: r, arrived }: { report: ReportDetail; arrived: boolean }) {
  const rejected = r.status === 'REJECTED'
  const [detailsOpen, setDetailsOpen] = useState(false)
  return (
    <div className="page start">
      <section
        className={`start-card problem${arrived ? ' arrive' : ''}`}
        role="alert"
        aria-labelledby="problem-heading"
      >
        {rejected ? <RejectedArt /> : <FailedArt />}
        <p className="problem-file mono">{r.filename}</p>
        <h1 id="problem-heading">
          {rejected ? 'The system did not accept this file' : 'The system could not read this file'}
        </h1>
        <p className="problem-reason">{r.reason}</p>
        <p className="muted">
          {rejected
            ? 'Use a financial, attendance or project status report, with the column names in the first row.'
            : 'Use a valid .csv or .xlsx file.'}
        </p>
        <div className="problem-action">
          <UploadButton label="Upload another file" />
        </div>
      </section>
      {r.headers && r.headers.length > 0 && (
        <details className="problem-details" onToggle={(e) => setDetailsOpen(e.currentTarget.open)}>
          <summary>
            <ChevronRight aria-hidden="true" />
            {detailsOpen ? 'Hide file details' : 'Show file details'}
          </summary>
          <FileDetails report={r} />
        </details>
      )}
    </div>
  )
}

function ReportHeader({ report: r }: { report: ReportDetail }) {
  return (
    <header className="report-header">
      <h1 className="report-title">{r.filename}</h1>
      <p className="report-meta">
        <StatusBadge status={r.status} />
        {r.report_type && <span>{TYPE_LABELS[r.report_type]} report</span>}
        <span>
          Uploaded{' '}
          <Tip text={formatDateTime(r.created_at)} render={<time dateTime={r.created_at} />}>
            {formatRelative(r.created_at)}
          </Tip>
        </span>
        <span className="mono">{formatBytes(r.size_bytes)}</span>
      </p>
      <StatementRule />
      {r.status === 'DONE' && r.row_count !== null && <DataBasis report={r} />}
    </header>
  )
}

/** A quiet note on how much of the file the dashboard uses; details stay in File details. */
function DataBasis({ report: r }: { report: ReportDetail }) {
  const used = r.record_count ?? 0
  const total = r.row_count ?? 0
  return (
    <p className="data-basis">
      The dashboard uses {used} of the {total} rows in the file.
      {used < total && (
        <>
          {' '}
          <Link to="?tab=details&rows=open">Show unused rows</Link>
        </>
      )}
    </p>
  )
}

const STEPS: { status: ReportStatus; label: string }[] = [
  { status: 'UPLOADED', label: 'File received' },
  { status: 'EXTRACTED', label: 'File read' },
  { status: 'CLASSIFIED', label: 'Report type identified' },
  { status: 'DONE', label: 'Data saved' },
]

/** Where processing is now; the page refreshes itself until the report is final. */
function ProcessingSteps({ status }: { status: ReportStatus }) {
  const done = STEPS.findIndex((s) => s.status === status)
  return (
    <section className="card" aria-labelledby="progress-heading">
      <h2 id="progress-heading" className="card-title">
        Progress
      </h2>
      <ol className="steps">
        {STEPS.map((s, i) => {
          const state = i <= done ? 'done' : i === done + 1 ? 'current' : 'todo'
          return (
            <li key={s.status} className={`step step-${state}`} aria-current={state === 'current' ? 'step' : undefined}>
              <span className="step-marker" aria-hidden="true">
                {state === 'done' ? <Check /> : i + 1}
              </span>
              <span>
                {s.label}
                <span className="visually-hidden">
                  {state === 'done' ? ', complete' : state === 'current' ? ', in progress' : ''}
                </span>
              </span>
            </li>
          )
        })}
      </ol>
      <p className="muted" role="status">
        This page updates automatically. You can open other reports at the same time.
      </p>
    </section>
  )
}

const TABS = ['overview', 'records', 'details'] as const

function ReadyReport({ report: r, arrived }: { report: ReportDetail; arrived: boolean }) {
  const [params, setParams] = useSearchParams()
  const tab = TABS.find((t) => t === params.get('tab')) ?? 'overview'
  const { raw: filters, filters: active, setFilters } = useReportFilters()
  const dashboard = useDashboard(r.id, true, filters)
  const noMatch = dashboard.error instanceof ApiError && dashboard.error.code === 'no_matching_records'
  // The overview's date range sits in the centrepiece card and is its only control, so the
  // filter bar is hidden. It comes back when other filters (set on the Records tab) narrow the
  // overview, so they are never applied out of sight.
  const rangeField = dashboard.data?.dates?.field
  const rangeInCard = Boolean(rangeField) && tab === 'overview' && !noMatch
  const otherFilters = active.some((f) => !(f.field === rangeField && f.op === 'between'))
  // The Records tab shows the bar inside its card.
  const showBar = tab === 'overview' && (!rangeInCard || otherFilters)
  const filterBar = <FilterBar reportId={r.id} rangeField={rangeField} showRange={!rangeInCard} />

  return (
    <>
      {showBar && filterBar}
      <Tabs
        className={arrived ? 'arrive' : undefined}
        label="Report sections"
        active={tab}
        onChange={(key) =>
          setParams(
            (p) => {
              // Switching tabs keeps the filters.
              const copy = new URLSearchParams(p)
              if (key === 'overview') copy.delete('tab')
              else copy.set('tab', key)
              return copy
            },
            { replace: true },
          )
        }
        tabs={[
          {
            key: 'overview',
            label: 'Overview',
            content: (
              <>
                {dashboard.isPending && <Skeleton lines={6} label="Wait while the dashboard loads." />}
                {noMatch && (
                  <EmptyState title="No records match these filters." art={<NoResultsArt />}>
                    <button type="button" className="btn btn-secondary" onClick={() => setFilters([])}>
                      Remove all filters
                    </button>
                  </EmptyState>
                )}
                {dashboard.isError && !noMatch && (
                  <ErrorState error={dashboard.error} onRetry={() => void dashboard.refetch()} />
                )}
                {dashboard.data && !noMatch && <DashboardView dashboard={dashboard.data} />}
              </>
            ),
          },
          {
            key: 'records',
            label: (
              <>
                Records <span className="tab-count">{r.record_count ?? 0}</span>
              </>
            ),
            content: <RecordsTable reportId={r.id} filters={filterBar} />,
          },
          { key: 'details', label: 'File details', content: <FileDetails report={r} /> },
        ]}
      />
    </>
  )
}
