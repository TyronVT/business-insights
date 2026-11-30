import { useCallback, useMemo } from 'react'
import { useSearchParams } from 'react-router'
import { formatDate, formatValue, humanize } from '../../../shared/format'
import type { TableColumn } from '../types'

export type Op =
  | 'contains'
  | 'eq'
  | 'ne'
  | 'in'
  | 'not_in'
  | 'gt'
  | 'gte'
  | 'lt'
  | 'lte'
  | 'between'
  | 'before'
  | 'after'
  | 'empty'
  | 'not_empty'

/** One condition. All filters must match; "in" matches any of its values. */
export interface Filter {
  field: string
  op: Op
  value?: string | string[]
}

export const OP_LABELS: Record<Op, string> = {
  contains: 'contains',
  eq: 'is',
  ne: 'is not',
  in: 'is any of',
  not_in: 'is none of',
  gt: 'is more than',
  gte: 'is at least',
  lt: 'is less than',
  lte: 'is at most',
  between: 'is between',
  before: 'is before',
  after: 'is after',
  empty: 'is empty',
  not_empty: 'is not empty',
}

export const needsNoValue = (op: Op) => op === 'empty' || op === 'not_empty'
export const needsList = (op: Op) => op === 'in' || op === 'not_in'
export const needsTwo = (op: Op) => op === 'between'

/** Operators for a field in the editor. "Is any of" needs a list of values to pick from. */
export function operatorsFor(field: TableColumn): Op[] {
  return (field.operators as Op[]).filter((op) => !needsList(op) || Boolean(field.options?.length))
}

export function isComplete(f: Filter): boolean {
  if (needsNoValue(f.op)) return true
  if (needsList(f.op)) return Array.isArray(f.value) && f.value.length > 0
  if (needsTwo(f.op)) return Array.isArray(f.value) && f.value.length === 2 && f.value.every((v) => v.trim())
  return typeof f.value === 'string' && f.value.trim() !== ''
}

function show(value: string, field: TableColumn | undefined): string {
  if (!field) return value
  if (field.type === 'date') return formatDate(value)
  if (field.type === 'enum') return humanize(value)
  if (field.type === 'percent') return `${value}%`
  return value
}

/** "Category is any of Rent, Travel" — the chip text and its accessible name. */
export function describe(f: Filter, field: TableColumn | undefined): string {
  const name = field?.label ?? f.field
  const op = OP_LABELS[f.op]
  if (needsNoValue(f.op)) return `${name} ${op}`
  if (Array.isArray(f.value)) {
    if (needsTwo(f.op)) return `${name} ${op} ${show(f.value[0], field)} and ${show(f.value[1], field)}`
    const shown = f.value.slice(0, 3).map((v) => show(v, field))
    const more = f.value.length > 3 ? ` +${f.value.length - 3}` : ''
    return `${name} ${op} ${shown.join(', ')}${more}`
  }
  return `${name} ${op} ${show(f.value ?? '', field)}`
}

/** The filters live in the URL (?filters=…), so a filtered view can be shared and the back
 * button works. Other parameters (the tab) are kept. */
export function useReportFilters() {
  const [params, setParams] = useSearchParams()
  const raw = params.get('filters')
  const filters = useMemo<Filter[]>(() => parse(raw), [raw])
  const setFilters = useCallback(
    (next: Filter[], options?: { replace?: boolean }) =>
      setParams((p) => {
        const copy = new URLSearchParams(p)
        if (next.length) copy.set('filters', JSON.stringify(next))
        else copy.delete('filters')
        return copy
      }, options),
    [setParams],
  )
  return { filters, setFilters, raw: filters.length ? JSON.stringify(filters) : undefined }
}

function parse(raw: string | null): Filter[] {
  if (!raw) return []
  try {
    const value: unknown = JSON.parse(raw)
    return Array.isArray(value)
      ? (value.filter((f) => f && typeof f.field === 'string' && typeof f.op === 'string') as Filter[])
      : []
  } catch {
    return []
  }
}

export const formatTotal = (value: number | null, field: TableColumn) =>
  formatValue(value, field.type === 'currency' ? 'currency' : field.type === 'percent' ? 'percent' : 'number')

/** The report's date range: its "<field> is between" filter, so the key figures, graphs, records
 * and export all follow it. '' and '' means all dates. */
export function useDateRange(field = 'date') {
  const { filters, setFilters } = useReportFilters()
  const at = filters.findIndex((f) => f.field === field && f.op === 'between' && Array.isArray(f.value))
  const [from, to] = at >= 0 ? (filters[at].value as string[]) : ['', '']
  const setRange = useCallback(
    (low: string, high: string) => {
      const others = filters.filter((_, i) => i !== at)
      if (!low && !high) return setFilters(others)
      const range: Filter = { field, op: 'between', value: [low, high] }
      setFilters(at >= 0 ? filters.map((f, i) => (i === at ? range : f)) : [...filters, range])
    },
    [at, field, filters, setFilters],
  )
  return { from, to, setRange }
}
