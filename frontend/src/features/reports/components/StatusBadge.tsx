import type { ReportStatus } from '../types'

const STATUS: Record<ReportStatus, { label: string; tone: string }> = {
  UPLOADED: { label: 'In queue', tone: 'neutral' },
  EXTRACTED: { label: 'In progress', tone: 'busy' },
  CLASSIFIED: { label: 'In progress', tone: 'busy' },
  DONE: { label: 'Ready', tone: 'positive' },
  REJECTED: { label: 'Rejected', tone: 'warning' },
  FAILED: { label: 'Failed', tone: 'negative' },
}

/** A small dot plus the status in words: colour supports the text, never replaces it. */
export function StatusBadge({ status }: { status: ReportStatus }) {
  const { label, tone } = STATUS[status]
  return (
    <span className={`status status-${tone}`}>
      <span className="status-dot" aria-hidden="true" />
      {label}
    </span>
  )
}
