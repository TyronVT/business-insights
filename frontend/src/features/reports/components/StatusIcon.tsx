import type { Health } from '../types'
import { healthLabel, statusLabel } from './status'
import { Tip } from '../../../shared/components/Tip'

/** Task status as a shape, so colour is never the only cue: dashed ring (not started), ring
 * filled to its percent (in progress), barred disc (blocked), checked disc (done). */
export function StatusIcon({ status, percent }: { status: string; percent?: number | null }) {
  const label = statusLabel(status)
  const common = { className: `status-icon status-${status}`, viewBox: '0 0 16 16', role: 'img', 'aria-label': label }
  if (status === 'done') {
    return (
      <svg {...common}>
        <circle cx="8" cy="8" r="7" fill="currentColor" />
        <path
          d="m5 8.2 2 2 4-4.2"
          fill="none"
          stroke="var(--surface)"
          strokeWidth="1.6"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
      </svg>
    )
  }
  if (status === 'blocked') {
    return (
      <svg {...common}>
        <circle cx="8" cy="8" r="7" fill="currentColor" />
        <path d="M4.8 8h6.4" stroke="var(--surface)" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
    )
  }
  if (status === 'in_progress') {
    // Pie drawn as a thick stroke on a half-radius circle; 2πr = 2π·1.75 ≈ 11.
    const share = Math.min(Math.max((percent ?? 50) / 100, 0.08), 1)
    return (
      <svg {...common}>
        <circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" strokeWidth="1.5" />
        <circle
          cx="8"
          cy="8"
          r="1.75"
          fill="none"
          stroke="currentColor"
          strokeWidth="3.5"
          strokeDasharray={`${share * 11} 11`}
          transform="rotate(-90 8 8)"
        />
      </svg>
    )
  }
  return (
    <svg {...common}>
      <circle cx="8" cy="8" r="6.25" fill="none" stroke="currentColor" strokeWidth="1.5" strokeDasharray="2.2 2.2" />
    </svg>
  )
}

/** Project progress: a thin ring filled clockwise from the top. Decorative; the percent is in text. */
export function ProgressRing({ value }: { value: number | null }) {
  const c = 2 * Math.PI * 6.25
  const share = Math.min(Math.max((value ?? 0) / 100, 0), 1)
  return (
    <svg className="progress-ring" viewBox="0 0 16 16" aria-hidden="true">
      <circle cx="8" cy="8" r="6.25" fill="none" strokeWidth="2" className="progress-ring-track" />
      <circle
        cx="8"
        cy="8"
        r="6.25"
        fill="none"
        strokeWidth="2"
        strokeLinecap={share > 0 && share < 1 ? 'round' : 'butt'}
        strokeDasharray={`${share * c} ${c}`}
        transform="rotate(-90 8 8)"
        className="progress-ring-value"
      />
    </svg>
  )
}

export function HealthBadge({ health, reason }: { health: Health; reason: string }) {
  return (
    <Tip text={reason} className={`health health-${health}`}>
      {healthLabel(health)}
    </Tip>
  )
}
