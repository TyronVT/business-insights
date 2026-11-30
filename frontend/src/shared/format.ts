import type { KpiChange, ValueFormat } from '../features/reports/types'

const number = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 })
const money = new Intl.NumberFormat(undefined, {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
})
const compact = new Intl.NumberFormat(undefined, { notation: 'compact', maximumFractionDigits: 1 })

export function formatValue(value: unknown, format: ValueFormat | 'text' | 'date' | 'enum'): string {
  if (value === null || value === undefined || value === '') return '—'
  if (typeof value === 'number') {
    if (format === 'currency') return money.format(value)
    if (format === 'percent') return `${number.format(value)}%`
    return number.format(value)
  }
  if (format === 'date' && typeof value === 'string') return formatDate(value)
  if (format === 'enum' && typeof value === 'string') return humanize(value)
  return String(value)
}

export const formatAxis = (value: number, format: ValueFormat) =>
  format === 'percent' ? `${value}%` : compact.format(value)

/** One date style across the product: "5 Jan 2026". */
export function formatDate(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`)
  return Number.isNaN(d.getTime())
    ? iso
    : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric' })
}

/** Days from asOf to iso, as words: "today", "tomorrow", "in 3 days", "1 day late". */
export function relativeDays(iso: string, asOf: string): { text: string; late: boolean } {
  const days = Math.round(
    (Date.parse(`${iso.slice(0, 10)}T00:00:00Z`) - Date.parse(`${asOf.slice(0, 10)}T00:00:00Z`)) / 86_400_000,
  )
  if (days === 0) return { text: 'today', late: false }
  if (days === 1) return { text: 'tomorrow', late: false }
  if (days > 1) return { text: `in ${days} days`, late: false }
  return { text: `${-days} ${days === -1 ? 'day' : 'days'} late`, late: true }
}

/** Axis ticks for days and weeks: "5 Jan". */
export function formatShortDate(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString('en-GB', { day: 'numeric', month: 'short' })
}

export function formatMonth(iso: string): string {
  const d = new Date(`${iso.slice(0, 10)}T00:00:00`)
  return Number.isNaN(d.getTime()) ? iso : d.toLocaleDateString('en-GB', { month: 'short', year: 'numeric' })
}

export const formatDateTime = (iso: string) =>
  new Date(iso).toLocaleString('en-GB', { dateStyle: 'medium', timeStyle: 'short' })

export const humanize = (s: string) => s.charAt(0).toUpperCase() + s.slice(1).replaceAll('_', ' ')

export function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`
}

const relative = new Intl.RelativeTimeFormat('en-GB', { numeric: 'auto', style: 'short' })

/** "3 minutes ago", "yesterday"; falls back to a date after a week. */
export function formatRelative(iso: string, now: Date = new Date()): string {
  const seconds = Math.round((new Date(iso).getTime() - now.getTime()) / 1000)
  const abs = Math.abs(seconds)
  if (abs < 45) return 'just now'
  if (abs < 3600) return relative.format(Math.round(seconds / 60), 'minute')
  if (abs < 86400) return relative.format(Math.round(seconds / 3600), 'hour')
  if (abs < 604800) return relative.format(Math.round(seconds / 86400), 'day')
  return formatDate(iso)
}

/** "+8.4%", "−2.5 pts", "+1,200.00": signed, with a true minus sign. */
export function formatChange(change: KpiChange): string {
  const sign = change.value > 0 ? '+' : change.value < 0 ? '−' : ''
  const abs = Math.abs(change.value)
  if (change.format === 'points') return `${sign}${number.format(abs)} pts`
  if (change.format === 'percent') return `${sign}${number.format(abs)}%`
  return `${sign}${formatValue(abs, change.format)}`
}
