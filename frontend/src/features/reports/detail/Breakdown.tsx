import type { Breakdown as BreakdownData } from '../types'
import { formatValue } from '../../../shared/format'
import { Tip } from '../../../shared/components/Tip'

/** A ranked list with thin share bars; the top item carries the brand colour.
 * panel: shown in a card's side column instead of as a card of its own. */
export function Breakdown({ breakdown, panel = false }: { breakdown: BreakdownData; panel?: boolean }) {
  return (
    <section className={`${panel ? 'side-panel' : 'card'} breakdown`} aria-labelledby="breakdown-heading">
      <header className="card-head">
        <h3 id="breakdown-heading">{breakdown.title}</h3>
        {breakdown.subtitle && <p className="card-sub">{breakdown.subtitle}</p>}
      </header>
      {breakdown.items.length === 0 ? (
        <p className="muted">There is no data for this list.</p>
      ) : (
        <ol className="rank-list">
          {breakdown.items.map((item, i) => (
            <li key={item.label} className={i === 0 ? 'rank-top' : undefined}>
              <Tip truncated text={item.label} className="rank-label rank-label-wrap">
                {item.label}
              </Tip>
              <span className="rank-value">{formatValue(item.value, breakdown.value_format)}</span>
              <span className="rank-share">{item.share.toFixed(1)}%</span>
              <span className="rank-bar" aria-hidden="true">
                <span style={{ width: `${Math.max(item.share, 0.5)}%` }} />
              </span>
            </li>
          ))}
        </ol>
      )}
    </section>
  )
}
