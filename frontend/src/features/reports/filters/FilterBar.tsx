import { useState } from 'react'
import { Filter as FilterIcon, Plus, X } from '../../../shared/icons/index'
import { useFields, useRecords } from '../api'
import { FilterEditor } from './FilterEditor'
import { FilterPopover } from './FilterPopover'
import { describe, useReportFilters, type Filter } from './model'

/** One set of filters for the whole report: the dashboard and the records both use it.
 * rangeField has its own date range control: it is not offered here, and its range chip shows
 * only when showRange is set (where that control is out of sight). */
export function FilterBar({
  reportId,
  rangeField,
  showRange = false,
}: {
  reportId: string
  rangeField?: string
  showRange?: boolean
}) {
  const fields = useFields(reportId)
  const { filters, setFilters, raw } = useReportFilters()
  // page_size 1: only the count of matching records is needed here.
  const matching = useRecords(reportId, { page_size: 1, filters: raw }, Boolean(raw))
  const [editing, setEditing] = useState<number | 'new' | null>(null)
  const list = fields.data?.fields ?? []
  const byKey = new Map(list.map((f) => [f.key, f]))

  function replace(index: number, next: Filter | null) {
    const copy = [...filters]
    if (next) copy[index] = next
    else copy.splice(index, 1)
    setFilters(copy)
    setEditing(null)
  }

  const total = fields.data?.total
  const matched = matching.data?.total
  return (
    <section className="filter-bar" aria-label="Filters">
      <FilterIcon aria-hidden="true" className="filter-bar-icon" />
      <ul className="filter-chips">
        {filters.map((f, i) => {
          if (!showRange && f.field === rangeField && f.op === 'between') return null
          const text = describe(f, byKey.get(f.field))
          return (
            <li key={`${f.field}-${i}`} className="chip-filter">
              <FilterPopover
                open={editing === i}
                onOpenChange={(o) => setEditing(o ? i : null)}
                label={`Change filter: ${text}`}
                trigger={
                  <button type="button" className="chip-filter-edit" aria-label={`Change filter: ${text}`}>
                    {text}
                  </button>
                }
              >
                <FilterEditor
                  fields={list}
                  initial={f}
                  onApply={(n) => replace(i, n)}
                  onRemove={() => replace(i, null)}
                />
              </FilterPopover>
              <button
                type="button"
                className="chip-filter-remove"
                aria-label={`Remove filter: ${text}`}
                onClick={() => replace(i, null)}
              >
                <X aria-hidden="true" />
              </button>
            </li>
          )
        })}
        <li>
          <FilterPopover
            open={editing === 'new'}
            onOpenChange={(o) => setEditing(o ? 'new' : null)}
            label="Add a filter"
            trigger={
              <button type="button" className="btn btn-ghost filter-add" disabled={list.length === 0}>
                <Plus aria-hidden="true" />
                Add filter
              </button>
            }
          >
            <FilterEditor
              fields={list.filter((f) => f.key !== rangeField)}
              onApply={(n) => {
                setFilters([...filters, n])
                setEditing(null)
              }}
            />
          </FilterPopover>
        </li>
      </ul>
      {filters.length > 0 && (
        <button type="button" className="btn btn-ghost filter-clear" onClick={() => setFilters([])}>
          Remove all filters
        </button>
      )}
      <p className="filter-count" role="status">
        {total === undefined
          ? ''
          : filters.length === 0
            ? `${total.toLocaleString('en-GB')} ${total === 1 ? 'record' : 'records'}`
            : matched === undefined
              ? ''
              : `${matched.toLocaleString('en-GB')} of ${total.toLocaleString('en-GB')} records match`}
      </p>
    </section>
  )
}
