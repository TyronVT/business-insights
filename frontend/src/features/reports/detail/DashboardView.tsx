import type { ReactNode } from 'react'
import { useSearchParams } from 'react-router'
import type { Dashboard, Finance, Kpi } from '../types'
import { formatDate, formatValue } from '../../../shared/format'
import { ChangeText } from '../components/ChangeText'
import { useReportFilters } from '../filters/model'
import { Breakdown } from './Breakdown'
import { CalendarCard } from './CalendarCard'
import { ChartCard } from './ChartCard'
import { DashboardTableCard } from './DashboardTableCard'
import { DeadlinesCard } from './DeadlinesCard'
import { DateRange } from '../filters/DateRange'
import { ProjectsCard } from './ProjectsCard'
import { CategoriesCard, InsightsCard, RevenueExpenseCard, TrendCard } from './FinanceCards'
import { TimelineCard } from './TimelineCard'
import { Tip } from '../../../shared/components/Tip'

/** Key figures, then a layout built for each report type. */
export function DashboardView({ dashboard: d }: { dashboard: Dashboard }) {
  return (
    <div className={`dashboard dashboard-${d.report_type}`}>
      {d.finance && d.dates && (
        <div className="dashboard-toolbar">
          <DataSpan {...d.dates} />
          <DateRange {...d.dates} />
        </div>
      )}
      <section aria-labelledby="kpi-heading">
        <h2 id="kpi-heading" className="visually-hidden">
          Key figures
        </h2>
        <dl className="kpi-grid">
          {d.kpis.map((k) => (
            <KpiCard key={k.key} kpi={k} />
          ))}
        </dl>
      </section>
      {layout(d)}
    </div>
  )
}

/** The dates the file covers, so the figures below have a time frame. */
function DataSpan({ first, last }: { first: string; last: string }) {
  const days = Math.round((Date.parse(last) - Date.parse(first)) / 86_400_000) + 1
  return (
    <p className="data-span">
      Data from <strong>{formatDate(first)}</strong> to <strong>{formatDate(last)}</strong>{' '}
      <span className="muted">
        ({days} {days === 1 ? 'day' : 'days'})
      </span>
    </p>
  )
}

function layout(d: Dashboard): ReactNode {
  const table = <DashboardTableCard table={d.table} />
  if (d.finance) {
    const spent = d.kpis.find((k) => k.key === 'expenses')?.value ?? null
    return <FinanceLayout finance={d.finance} spent={spent} table={table} />
  }
  if (d.report_type === 'attendance') {
    return (
      <>
        {d.calendar && <CalendarCard calendar={d.calendar} />}
        <div className="dashboard-main">
          {d.main_chart && <ChartCard chart={d.main_chart} />}
          {d.breakdown && <Breakdown breakdown={d.breakdown} />}
        </div>
        {table}
      </>
    )
  }
  const asOf = d.as_of ?? new Date().toISOString().slice(0, 10)
  return (
    <>
      {d.projects && (
        <ProjectsCard
          projects={d.projects}
          asOf={asOf}
          side={d.breakdown && <Breakdown breakdown={d.breakdown} panel />}
        />
      )}
      {!d.projects && d.breakdown && <Breakdown breakdown={d.breakdown} />}
      {d.main_chart && <ChartCard chart={d.main_chart} />}
      {d.projects && <TimelineCard projects={d.projects} asOf={asOf} />}
      {d.deadlines && <DeadlinesCard deadlines={d.deadlines} asOf={asOf} />}
    </>
  )
}

/** Am I making money, where is it going, better or worse, and what to do about it. */
function FinanceLayout({ finance, spent, table }: { finance: Finance; spent: number | null; table: ReactNode }) {
  const openCategory = useOpenCategory()
  return (
    <>
      <InsightsCard insights={finance.insights} onOpen={openCategory} />
      <TrendCard finance={finance} />
      <RevenueExpenseCard finance={finance} />
      <CategoriesCard finance={finance} total={spent} onOpen={openCategory} />
      {table}
    </>
  )
}

/** Opens the Records tab on one category's transactions, keeping the other filters. */
function useOpenCategory() {
  const [, setParams] = useSearchParams()
  const { filters } = useReportFilters()
  return (category: string) =>
    // One update: the tab and the filters change together.
    setParams((p) => {
      const copy = new URLSearchParams(p)
      const next = [
        ...filters.filter((f) => f.field !== 'category'),
        { field: 'category', op: 'in', value: [category] },
      ]
      copy.set('filters', JSON.stringify(next))
      copy.set('tab', 'records')
      return copy
    })
}

function KpiCard({ kpi }: { kpi: Kpi }) {
  const value = formatValue(kpi.value, kpi.format)
  const sign = kpi.signed && kpi.value ? (kpi.value < 0 ? ' tone-negative' : ' tone-positive') : ''
  return (
    <div className="kpi">
      <dt>{kpi.label}</dt>
      <Tip
        truncated
        text={value}
        className={`kpi-value${sign}`}
        render={<dd style={{ '--chars': value.length } as React.CSSProperties} />}
      >
        {value}
      </Tip>
      {kpi.change && (
        <dd className="kpi-change">
          <ChangeText change={kpi.change} verdict={kpi.signed} /> <span className="muted">{kpi.change.compared}</span>
        </dd>
      )}
      {kpi.term && <dd className="kpi-term">{kpi.term}</dd>}
      {kpi.hint && <dd className="kpi-hint">{kpi.hint}</dd>}
    </div>
  )
}
