import { useId, useState } from 'react'
import {
  Area,
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ComposedChart,
  Line,
  Pie,
  PieChart,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts'
import type { CategoryRow, Finance, FinanceView, Insight, PeriodKey } from '../types'
import { formatAxis, formatDate, formatMonth, formatShortDate, formatValue } from '../../../shared/format'
import { AlertTriangle, ChevronDown, XCircle } from '../../../shared/icons/index'
import { ChangeText } from '../components/ChangeText'

// Validated with the dataviz palette checker (contrast, colour-blind separation).
const COLOUR = { revenue: '#2f5da8', expense: '#e76624', net: '#6a4ce2' }
// Categorical slots in fixed order. Past the eighth, categories fold into one grey "other
// categories" row; expanded, each is its own grey slice (no generated ninth hue).
const CATEGORY_COLOURS = ['#257de0', '#f47230', '#00b894', '#f2a600', '#ee7fac', '#008a17', '#6a4ce2', '#ec4647']
const REST = '#8a94a6'
const TOP_CATEGORIES = CATEGORY_COLOURS.length
const GRID = '#EEF1F5'
const AXIS = { fontSize: 12, fill: '#636C7E', fontFamily: 'IBM Plex Mono, ui-monospace, monospace' }
const AXIS_TITLE = { fontSize: 12, fill: '#636C7E' }
const TOOLTIP_STYLE = { borderRadius: 8, border: '1px solid rgba(17,24,39,0.08)', fontSize: 13 }

type Metric = 'revenue' | 'expense' | 'net'
const METRICS: { key: Metric; label: string }[] = [
  { key: 'revenue', label: 'Revenue' },
  { key: 'expense', label: 'Expenses' },
  { key: 'net', label: 'Profit / loss' },
]

const money = (v: unknown) => formatValue(v, 'currency')

/** "Q2 2026", "Mar 2026", "Week of 5 Jan 2026"; short forms for axis ticks. */
function periodText(iso: string, key: PeriodKey, short = false): string {
  if (key === 'year') return iso.slice(0, 4)
  if (key === 'quarter') return `Q${Math.floor((Number(iso.slice(5, 7)) - 1) / 3) + 1} ${iso.slice(0, 4)}`
  if (key === 'month') return formatMonth(iso)
  if (short) return formatShortDate(iso)
  return key === 'week' ? `Week of ${formatDate(iso)}` : formatDate(iso)
}

/** The selected granularity. Falls back to the default when new filters remove it. */
function usePeriod(finance: Finance): [FinanceView, (key: PeriodKey) => void] {
  const [key, setKey] = useState<PeriodKey>(finance.default_view)
  const view =
    finance.views.find((v) => v.key === key) ??
    finance.views.find((v) => v.key === finance.default_view) ??
    finance.views[0]
  return [view, setKey]
}

function PeriodToggle({
  views,
  value,
  onChange,
  chart,
}: {
  views: FinanceView[]
  value: PeriodKey
  onChange: (key: PeriodKey) => void
  chart: string
}) {
  if (views.length < 2) return null
  return (
    <div className="segmented" role="group" aria-label={`${chart}: period`}>
      {views.map((v) => (
        <button key={v.key} type="button" aria-pressed={v.key === value} onClick={() => onChange(v.key)}>
          {v.label}
        </button>
      ))}
    </div>
  )
}

/** Every value of the chart for screen readers; sighted readers hover the chart. */
function PeriodTable({ view, caption }: { view: FinanceView; caption: string }) {
  // Hidden on a wrapper: a table ignores height, so a hidden table still stretches the page.
  return (
    <div className="visually-hidden">
      <table>
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{view.x_label}</th>
            {METRICS.map((m) => (
              <th key={m.key} scope="col">
                {m.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {view.points.map((p) => (
            <tr key={p.period}>
              <th scope="row">{periodText(p.period, view.key)}</th>
              {METRICS.map((m) => (
                <td key={m.key}>{money(p[m.key])}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** "May 2026 has data only to 1 May 2026, so it is not a full month yet." (or week, quarter, year) */
function partialNote(view: FinanceView) {
  const last = view.points.at(-1)
  if (!view.partial_to || !last) return null
  return ` ${periodText(last.period, view.key)} has data only to ${formatDate(view.partial_to)}, so it is not a full ${view.x_label.toLowerCase()} yet.`
}

/** Shades the partial last period, so its drop is not read as a real one. Lines put points on
 * the period's tick, so for them the band covers the segment that leads into it. */
function partialBand(view: FinanceView, line = false) {
  const last = view.points.at(-1)
  if (!view.partial_to || !last || view.points.length < 2) return null
  return (
    <ReferenceArea
      x1={line ? view.points.at(-2)!.period : last.period}
      x2={last.period}
      fill="#EEF1F5"
      fillOpacity={0.8}
      label={{ value: 'Partial', position: 'insideTop', style: AXIS_TITLE }}
    />
  )
}

function axes(view: FinanceView) {
  const partialPeriod = view.partial_to ? view.points.at(-1)?.period : undefined
  return [
    <CartesianGrid key="grid" stroke={GRID} vertical={false} />,
    <XAxis
      key="x"
      dataKey="period"
      tickFormatter={(v: string) => periodText(v, view.key, true)}
      tick={AXIS}
      tickLine={false}
      axisLine={{ stroke: GRID }}
      minTickGap={16}
      height={44}
      label={{ value: view.x_label, position: 'insideBottom', offset: 0, style: AXIS_TITLE }}
    />,
    <YAxis
      key="y"
      tickFormatter={(v: number) => formatAxis(v, 'currency')}
      tick={AXIS}
      tickLine={false}
      axisLine={false}
      width={64}
      label={{ value: 'Amount', angle: -90, position: 'insideLeft', style: { ...AXIS_TITLE, textAnchor: 'middle' } }}
    />,
    <Tooltip
      key="tip"
      formatter={(v) => money(v)}
      // Recharts sorts by name by default; keep the series order (revenue, expenses, profit).
      itemSorter={(item) => METRICS.findIndex((m) => m.key === item.dataKey)}
      labelFormatter={(l) =>
        `${periodText(String(l), view.key)}${String(l) === partialPeriod ? ` (data to ${formatDate(view.partial_to!)})` : ''}`
      }
      cursor={{ stroke: '#C5CBD5', fill: '#F5F7FA' }}
      contentStyle={TOOLTIP_STYLE}
    />,
  ]
}

/** Is the business doing better or worse: the trend of each figure, one at a time if wanted. */
export function TrendCard({ finance }: { finance: Finance }) {
  const titleId = useId()
  const [view, setView] = usePeriod(finance)
  const [shown, setShown] = useState<Metric[]>(['revenue', 'expense'])
  const active = METRICS.filter((m) => shown.includes(m.key))
  const toggle = (key: Metric) => setShown((s) => (s.includes(key) ? s.filter((k) => k !== key) : [...s, key]))
  const title = 'Revenue and expenses over time'
  const dots = view.points.length <= 24

  return (
    <figure className="card chart-card" aria-labelledby={titleId}>
      <div className="card-head chart-head">
        <figcaption>
          <h3 id={titleId}>{title}</h3>
          <p className="card-sub">Select the figures to compare. Hover a point to see its values.{partialNote(view)}</p>
        </figcaption>
        <PeriodToggle views={finance.views} value={view.key} onChange={setView} chart={title} />
      </div>
      <div className="metric-toggles" role="group" aria-label="Figures shown">
        {METRICS.map((m) => (
          <button
            key={m.key}
            type="button"
            className="metric-toggle"
            aria-pressed={shown.includes(m.key)}
            onClick={() => toggle(m.key)}
          >
            <span className="swatch swatch-line" style={{ background: COLOUR[m.key] }} aria-hidden="true" />
            {m.label}
          </button>
        ))}
      </div>
      {active.length === 0 ? (
        <p className="muted chart-empty">Select a figure to show it.</p>
      ) : (
        <div className="chart-body" aria-hidden="true">
          <ResponsiveContainer width="100%" height={320}>
            <ComposedChart data={view.points} margin={{ top: 8, right: 24, bottom: 0, left: 4 }}>
              <defs>
                {active.map((m) => (
                  <linearGradient key={m.key} id={`fill-${m.key}`} x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor={COLOUR[m.key]} stopOpacity={0.18} />
                    <stop offset="100%" stopColor={COLOUR[m.key]} stopOpacity={0.02} />
                  </linearGradient>
                ))}
              </defs>
              {partialBand(view, true)}
              {axes(view)}
              {shown.includes('net') && <ReferenceLine y={0} stroke="#8A94A6" />}
              {active.map((m) =>
                m.key === 'net' ? (
                  <Line
                    key={m.key}
                    type="monotone"
                    dataKey={m.key}
                    name={m.label}
                    stroke={COLOUR[m.key]}
                    strokeWidth={2}
                    strokeDasharray="6 4"
                    dot={dots ? { r: 4, fill: COLOUR[m.key], stroke: '#fff', strokeWidth: 2 } : false}
                    activeDot={{ r: 5 }}
                    isAnimationActive={false}
                  />
                ) : (
                  <Area
                    key={m.key}
                    type="monotone"
                    dataKey={m.key}
                    name={m.label}
                    stroke={COLOUR[m.key]}
                    strokeWidth={2}
                    fill={`url(#fill-${m.key})`}
                    dot={dots ? { r: 4, fill: COLOUR[m.key], stroke: '#fff', strokeWidth: 2 } : false}
                    activeDot={{ r: 5 }}
                    isAnimationActive={false}
                  />
                ),
              )}
            </ComposedChart>
          </ResponsiveContainer>
        </div>
      )}
      <PeriodTable view={view} caption={title} />
    </figure>
  )
}

/** Are we earning more than we spend: money in and out side by side for each period. */
export function RevenueExpenseCard({ finance }: { finance: Finance }) {
  const titleId = useId()
  const [view, setView] = usePeriod(finance)
  const title = 'Revenue vs expenses'
  const unit = view.x_label.toLowerCase().replace(' starting', '')

  return (
    <figure className="card chart-card" aria-labelledby={titleId}>
      <div className="card-head chart-head">
        <figcaption>
          <h3 id={titleId}>{title}</h3>
          <p className="card-sub">
            For each {unit}: is the revenue bar taller than the expenses bar?{partialNote(view)}
          </p>
        </figcaption>
        <PeriodToggle views={finance.views} value={view.key} onChange={setView} chart={title} />
      </div>
      <ul className="legend" aria-hidden="true">
        {METRICS.slice(0, 2).map((m) => (
          <li key={m.key}>
            <span className="swatch" style={{ background: COLOUR[m.key] }} />
            {m.label}
          </li>
        ))}
      </ul>
      <div className="chart-body" aria-hidden="true">
        <ResponsiveContainer width="100%" height={300}>
          <BarChart
            data={view.points}
            margin={{ top: 8, right: 24, bottom: 0, left: 4 }}
            barGap={2}
            barCategoryGap="24%"
          >
            {partialBand(view)}
            {axes(view)}
            {METRICS.slice(0, 2).map((m) => (
              <Bar
                key={m.key}
                dataKey={m.key}
                name={m.label}
                fill={COLOUR[m.key]}
                radius={[4, 4, 0, 0]}
                maxBarSize={32}
                isAnimationActive={false}
              />
            ))}
          </BarChart>
        </ResponsiveContainer>
      </div>
      <PeriodTable view={view} caption={title} />
    </figure>
  )
}

/** Where is the money going: a donut for the split, a ranked list for the detail. */
export function CategoriesCard({
  finance,
  total,
  onOpen,
}: {
  finance: Finance
  total: number | null
  onOpen: (category: string) => void
}) {
  const titleId = useId()
  const [expanded, setExpanded] = useState(false)
  const all = finance.categories
  // Fold only when it saves at least two rows: "1 other category" says less than its name.
  const top = all.length > TOP_CATEGORIES + 1 ? all.slice(0, TOP_CATEGORIES) : all
  const rest = all.slice(top.length)
  const restTotal = rest.reduce((sum, c) => sum + c.value, 0)
  const restShare = rest.reduce((sum, c) => sum + c.share, 0)
  const slices: { category: string; value: number }[] =
    expanded || !rest.length ? all : [...top, { category: `${rest.length} other categories`, value: restTotal }]
  const colour = (i: number) => CATEGORY_COLOURS[i] ?? REST
  const row = (c: CategoryRow, i: number, sub = false) => (
    <li
      key={c.category}
      className={[c.unusual && 'category-unusual', sub && 'category-sub'].filter(Boolean).join(' ') || undefined}
    >
      <span className="swatch" style={{ background: colour(i) }} aria-hidden="true" />
      <button type="button" className="category-name link-button" onClick={() => onOpen(c.category)}>
        {c.category}
      </button>
      <span className="category-value">{money(c.value)}</span>
      <span className="category-share">{c.share.toFixed(1)}%</span>
      <span className="category-change">{c.change ? <ChangeText change={c.change} /> : null}</span>
      {c.unusual && (
        <span className="category-flag">
          <AlertTriangle aria-hidden="true" />
          {c.ratio ? `${c.ratio}× its usual month` : 'New this month'}
        </span>
      )}
    </li>
  )
  return (
    <section className="card" aria-labelledby={titleId}>
      <header className="card-head">
        <h3 id={titleId}>Spending by category</h3>
        <p className="card-sub">
          Largest first. {finance.categories_compared && `Changes compare ${finance.categories_compared}. `}
          Select a category to see its transactions.
        </p>
      </header>
      {all.length === 0 ? (
        <p className="muted">There is no spending in these records.</p>
      ) : (
        <div className="categories">
          <div className="donut" aria-hidden="true">
            <ResponsiveContainer width="100%" height={220}>
              <PieChart>
                <Pie
                  data={slices}
                  dataKey="value"
                  nameKey="category"
                  innerRadius="64%"
                  outerRadius="100%"
                  stroke="#fff"
                  strokeWidth={2}
                  isAnimationActive={false}
                >
                  {slices.map((c, i) => (
                    <Cell key={c.category} fill={colour(i)} />
                  ))}
                </Pie>
                <Tooltip formatter={(v) => money(v)} contentStyle={TOOLTIP_STYLE} />
              </PieChart>
            </ResponsiveContainer>
            <div className="donut-centre">
              <span>Total spent</span>
              <strong>{money(total)}</strong>
            </div>
          </div>
          <ol className="category-list">
            {top.map((c, i) => row(c, i))}
            {rest.length > 0 && (
              <li className="category-rest">
                <span className="swatch" style={{ background: REST }} aria-hidden="true" />
                <button
                  type="button"
                  className="category-name category-toggle"
                  aria-expanded={expanded}
                  onClick={() => setExpanded((e) => !e)}
                >
                  {rest.length} other categories
                  <ChevronDown aria-hidden="true" />
                </button>
                <span className="category-value">{money(restTotal)}</span>
                <span className="category-share">{restShare.toFixed(1)}%</span>
              </li>
            )}
            {expanded && rest.map((c, i) => row(c, top.length + i, true))}
          </ol>
        </div>
      )}
    </section>
  )
}

const TONE: Record<Insight['tone'], { word: string; Icon: typeof AlertTriangle }> = {
  negative: { word: 'Problem', Icon: XCircle },
  warning: { word: 'Watch', Icon: AlertTriangle },
}

/** What should I be concerned about, and what should I do next. Worst first. */
export function InsightsCard({ insights, onOpen }: { insights: Insight[]; onOpen: (category: string) => void }) {
  const titleId = useId()
  return (
    <section className="card" aria-labelledby={titleId}>
      <header className="card-head">
        <h3 id={titleId}>Things to watch</h3>
        <p className="card-sub">What stands out in these figures, and what to do next.</p>
      </header>
      {insights.length === 0 ? (
        <p className="muted">Nothing stands out in these figures.</p>
      ) : (
        <ul className="insight-list">
          {insights.map((item) => {
            const { word, Icon } = TONE[item.tone]
            return (
              <li key={item.title} className={`insight insight-${item.tone}`}>
                <Icon className="insight-icon" aria-hidden="true" />
                <p>
                  <span className="visually-hidden">{word}: </span>
                  <strong className="insight-figure">{item.figure}</strong> {item.title}
                  {item.action && <span className="insight-action"> {item.action}</span>}
                </p>
                {item.category && (
                  <button type="button" className="link-button" onClick={() => onOpen(item.category!)}>
                    Show {item.category} transactions
                  </button>
                )}
              </li>
            )
          })}
        </ul>
      )}
    </section>
  )
}
