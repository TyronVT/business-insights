import type { KpiChange } from '../types'
import { formatChange } from '../../../shared/format'

/** "↓ 1.7%" in the change's tone. With `verdict`, "↑ Improving 46.6%": for figures where the
 * direction itself is good or bad news (profit, margin). The arrow is spoken as up or down. */
export function ChangeText({ change, verdict = false }: { change: KpiChange; verdict?: boolean }) {
  const up = change.value > 0
  const flat = change.value === 0
  const word = verdict && change.tone !== 'neutral' ? (change.tone === 'positive' ? 'Improving ' : 'Worsening ') : ''
  return (
    <span className={`change tone-${change.tone}`}>
      {!flat && <span aria-hidden="true">{up ? '↑' : '↓'} </span>}
      <span className="visually-hidden">{flat ? 'no change' : up ? 'up' : 'down'} </span>
      {word}
      {formatChange(change).replace(/^[+−]/, '')}
    </span>
  )
}
