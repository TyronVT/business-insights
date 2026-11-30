import { useId, useState } from 'react'
import {
  Bar,
  CartesianGrid,
  ComposedChart,
  Line,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { Chart, Series } from '../types'
import { formatAxis, formatDate, formatMonth, formatShortDate, formatValue } from '../../../shared/format'
import { Tip } from '../../../shared/components/Tip'

// Chrome stays neutral; the brand colour marks the one series that matters.
const BRAND = '#012B73'
const NEUTRALS = ['#4B5565', '#8A94A6']
const GRID = '#EEF1F5'
const AXIS = { fontSize: 12, fill: '#636C7E', fontFamily: 'IBM Plex Mono, ui-monospace, monospace' }

function colours(series: Series[]): Record<string, string> {
  let n = 0
  return Object.fromEntries(series.map((s) => [s.key, s.emphasis ? BRAND : NEUTRALS[n++ % NEUTRALS.length]]))
}

/** The report's main chart, with a one-click switch to the same data as a table. */
export function ChartCard({ chart }: { chart: Chart }) {
  if (chart.kind === 'bar_horizontal') return <ProgressList chart={chart} />
  return <ComboChartCard chart={chart} />
}

/** Ranked rows with full, wrapping names: long labels never collide like axis ticks do. */
function ProgressList({ chart }: { chart: Chart }) {
  const series = chart.series[0]
  const titleId = useId()
  return (
    <section className="card chart-card" aria-labelledby={titleId}>
      <header className="card-head">
        <h3 id={titleId}>{chart.title}</h3>
        {chart.subtitle && <p className="card-sub">{chart.subtitle}</p>}
      </header>
      {chart.data.length === 0 ? (
        <p className="muted chart-empty">This chart has no data.</p>
      ) : (
        <ol className="rank-list progress-list">
          {chart.data.map((row) => {
            const value = Number(row[series.key] ?? 0)
            // Project rows also carry task counts; show them when present.
            const tasks = typeof row.tasks === 'number' ? row.tasks : null
            const overdue = typeof row.overdue === 'number' ? row.overdue : null
            return (
              <li key={String(row[chart.x_key])}>
                <Tip truncated text={String(row[chart.x_key])} className="rank-label rank-label-wrap">
                  {String(row[chart.x_key])}
                </Tip>
                <span className="rank-value">{formatValue(value, chart.value_format)}</span>
                <span className="rank-bar" aria-hidden="true">
                  <span style={{ width: `${Math.min(100, Math.max(value, 0.5))}%` }} />
                </span>
                {tasks !== null && (
                  <span className="rank-note">
                    {tasks} {tasks === 1 ? 'task' : 'tasks'}
                    {!!overdue && <span className="tone-negative"> · {overdue} overdue</span>}
                  </span>
                )}
              </li>
            )
          })}
        </ol>
      )}
    </section>
  )
}

function ComboChartCard({ chart }: { chart: Chart }) {
  const [view, setView] = useState<'chart' | 'table'>('chart')
  const titleId = useId()
  const fmt = (v: unknown) => formatValue(v, chart.value_format)
  const monthly = chart.x_label === 'Month'
  // Full labels for tooltips, the table and screen readers; short ones for axis ticks.
  const xLabel = (v: string) => (chart.x_key !== 'period' ? v : monthly ? formatMonth(v) : formatDate(v))
  const xTick = (v: string) => (chart.x_key !== 'period' ? v : monthly ? formatMonth(v) : formatShortDate(v))
  const colour = colours(chart.series)

  return (
    <figure className="card chart-card" aria-labelledby={titleId}>
      <div className="card-head chart-head">
        <figcaption>
          <h3 id={titleId}>{chart.title}</h3>
          {chart.subtitle && <p className="card-sub">{chart.subtitle}</p>}
        </figcaption>
        <div className="segmented" role="group" aria-label={`${chart.title}: select the view`}>
          <button type="button" aria-pressed={view === 'chart'} onClick={() => setView('chart')}>
            Chart
          </button>
          <button type="button" aria-pressed={view === 'table'} onClick={() => setView('table')}>
            Table
          </button>
        </div>
      </div>
      {chart.data.length === 0 ? (
        <p className="muted chart-empty">This chart has no data.</p>
      ) : view === 'table' ? (
        <ChartTable chart={chart} fmt={fmt} xLabel={xLabel} />
      ) : (
        <>
          {chart.series.length > 1 && (
            <ul className="legend" aria-hidden="true">
              {chart.series.map((s) => (
                <li key={s.key}>
                  <span className={`swatch swatch-${s.kind}`} style={{ background: colour[s.key] }} />
                  {s.label}
                </li>
              ))}
            </ul>
          )}
          <div className="chart-body" role="img" aria-label={describe(chart, fmt, xLabel)}>
            <ResponsiveContainer width="100%" height={320}>
              {combo(chart, fmt, xLabel, xTick, colour)}
            </ResponsiveContainer>
          </div>
        </>
      )}
    </figure>
  )
}

function tooltip(fmt: (v: unknown) => string, xLabel: (v: string) => string, order: string[] = []) {
  return (
    <Tooltip
      // Mirrored series are drawn below zero but are positive amounts.
      formatter={(v) => fmt(typeof v === 'number' ? Math.abs(v) : v)}
      labelFormatter={(l) => xLabel(String(l))}
      itemSorter={(item) => order.indexOf(String(item.name))}
      cursor={{ fill: '#F5F7FA' }}
      contentStyle={{ borderRadius: 8, border: '1px solid rgba(17,24,39,0.08)', fontSize: 13 }}
    />
  )
}

function combo(
  chart: Chart,
  fmt: (v: unknown) => string,
  xLabel: (v: string) => string,
  xTick: (v: string) => string,
  colour: Record<string, string>,
) {
  const percent = chart.value_format === 'percent'
  // With a mirrored series, all bars share one column per period (up and down from zero),
  // so the line's point sits in the middle of the column.
  const stack = chart.series.some((s) => s.mirror) ? 'flow' : undefined
  return (
    <ComposedChart
      data={chart.data}
      margin={{ top: 8, right: 40, bottom: 0, left: 0 }}
      barGap={2}
      barCategoryGap="28%"
      // Positive values stack up from zero and mirrored (negative) ones down from it.
      stackOffset={stack ? 'sign' : undefined}
    >
      <CartesianGrid stroke={GRID} vertical={false} />
      <XAxis
        dataKey={chart.x_key}
        tickFormatter={xTick}
        tick={AXIS}
        tickLine={false}
        axisLine={{ stroke: GRID }}
        minTickGap={16}
      />
      <YAxis
        tickFormatter={(v: number) => formatAxis(v, chart.value_format)}
        // Bars start at zero; the axis goes below zero only when a value does.
        domain={percent ? [0, 100] : [(min: number) => Math.min(0, min), 'auto']}
        tick={AXIS}
        tickLine={false}
        axisLine={false}
        width={52}
      />
      {tooltip(
        fmt,
        xLabel,
        chart.series.map((s) => s.label),
      )}
      {stack && <ReferenceLine y={0} stroke="#8A94A6" />}
      {chart.series.map((s) =>
        s.kind === 'line' ? (
          <Line
            key={s.key}
            dataKey={s.key}
            name={s.label}
            stroke={colour[s.key]}
            strokeWidth={2.5}
            dot={chart.data.length <= 24 ? { r: 3.5, fill: colour[s.key], strokeWidth: 0 } : false}
            activeDot={{ r: 5 }}
            connectNulls
            isAnimationActive={false}
          />
        ) : (
          <Bar
            key={s.key}
            dataKey={s.mirror ? (d: Record<string, number>) => -(d[s.key] ?? 0) : s.key}
            name={s.label}
            stackId={stack}
            fill={colour[s.key]}
            radius={s.mirror ? [0, 0, 3, 3] : [3, 3, 0, 0]}
            maxBarSize={36}
            isAnimationActive={false}
          />
        ),
      )}
    </ComposedChart>
  )
}

function ChartTable({
  chart,
  fmt,
  xLabel,
}: {
  chart: Chart
  fmt: (v: unknown) => string
  xLabel: (v: string) => string
}) {
  return (
    <div className="table-wrap chart-table">
      <table className="table">
        <caption className="visually-hidden">{chart.title}</caption>
        <thead>
          <tr>
            <th scope="col">{chart.x_label}</th>
            {chart.series.map((s) => (
              <th key={s.key} scope="col" className="num">
                {s.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {chart.data.map((row, i) => (
            <tr key={i}>
              <th scope="row">{xLabel(String(row[chart.x_key]))}</th>
              {chart.series.map((s) => (
                <td key={s.key} className="num">
                  {fmt(row[s.key])}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** Screen-reader summary of the chart's key facts; the Table view has every value. */
function describe(chart: Chart, fmt: (v: unknown) => string, xLabel: (v: string) => string) {
  const parts = [`${chart.title}. The chart shows ${chart.data.length} values.`]
  for (const s of chart.series) {
    const points = chart.data.filter((d) => typeof d[s.key] === 'number')
    if (points.length === 0) continue
    const top = points.reduce((a, b) => ((b[s.key] as number) > (a[s.key] as number) ? b : a))
    parts.push(
      `The highest ${s.label.toLowerCase()} value is ${fmt(top[s.key])} (${xLabel(String(top[chart.x_key]))}).`,
    )
  }
  return `${parts.join(' ')} Select Table to see all values.`
}
