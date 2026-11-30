import { AlertTriangle } from '../icons/index'
import type { ReactNode } from 'react'

export function Loading({ label = 'Wait while the data loads.' }: { label?: string }) {
  return (
    <div className="state" role="status">
      <span className="spinner" aria-hidden="true" />
      <span>{label}</span>
    </div>
  )
}

/** Placeholder blocks that hold the layout while data loads (no layout shift). */
export function Skeleton({ lines = 3, label = 'Wait while the data loads.' }: { lines?: number; label?: string }) {
  return (
    <div className="skeleton" role="status" aria-label={label}>
      {Array.from({ length: lines }, (_, i) => (
        <span key={i} className="skeleton-line" />
      ))}
    </div>
  )
}

export function ErrorState({ error, onRetry }: { error: Error; onRetry?: () => void }) {
  return (
    <div className="state state-error" role="alert">
      <AlertTriangle aria-hidden="true" className="state-icon" />
      <p>{error.message}</p>
      {onRetry && (
        <button type="button" className="btn btn-secondary" onClick={onRetry}>
          Load again
        </button>
      )}
    </div>
  )
}

export function EmptyState({ title, art, children }: { title: string; art?: ReactNode; children?: ReactNode }) {
  return (
    <div className="state">
      {art}
      <p className="state-title">{title}</p>
      {children}
    </div>
  )
}
