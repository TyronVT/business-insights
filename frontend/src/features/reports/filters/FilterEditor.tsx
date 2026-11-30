import { useId, useState } from 'react'
import { DatePicker } from '../../../shared/components/DatePicker'
import { Select } from '../../../shared/components/Select'
import { humanize } from '../../../shared/format'
import type { TableColumn } from '../types'
import { isComplete, needsList, needsNoValue, needsTwo, OP_LABELS, operatorsFor, type Filter, type Op } from './model'

interface Props {
  fields: TableColumn[]
  initial?: Filter
  /** Open on this field, e.g. from a column header. */
  fieldKey?: string
  onApply: (filter: Filter) => void
  onRemove?: () => void
}

const NUMERIC = ['number', 'currency', 'percent']

/** Field, then condition, then a value input that fits the field's type. */
export function FilterEditor({ fields, initial, fieldKey, onApply, onRemove }: Props) {
  const start = fields.find((f) => f.key === (initial?.field ?? fieldKey)) ?? fields[0]
  const [key, setKey] = useState(start?.key ?? '')
  const field = fields.find((f) => f.key === key)
  const ops = field ? operatorsFor(field) : []
  const [op, setOp] = useState<Op>(initial?.op ?? defaultOp(start))
  const [value, setValue] = useState<string | string[] | undefined>(initial?.value)
  const draft: Filter = { field: key, op, value: needsNoValue(op) ? undefined : value }

  function pickField(next: string) {
    const f = fields.find((x) => x.key === next)
    setKey(next)
    setOp(defaultOp(f))
    setValue(undefined)
  }

  function pickOp(next: Op) {
    // Keep a typed value when it still fits; reset when the shape changes (one / two / list).
    const shape = (o: Op) => (needsList(o) ? 'list' : needsTwo(o) ? 'two' : needsNoValue(o) ? 'none' : 'one')
    if (shape(next) !== shape(op)) setValue(needsTwo(next) ? ['', ''] : undefined)
    setOp(next)
  }

  const reportFields = fields.filter((f) => f.source === 'report')
  const fileFields = fields.filter((f) => f.source === 'file')

  return (
    <form
      className="filter-editor"
      onSubmit={(e) => {
        e.preventDefault()
        if (isComplete(draft)) onApply(draft)
      }}
    >
      <Select
        label="Field"
        value={key}
        onChange={pickField}
        options={[
          ...reportFields.map((f) => ({ value: f.key, label: f.label })),
          ...fileFields.map((f) => ({ value: f.key, label: `${f.label} (your column)` })),
        ]}
      />
      {field && (
        <Select
          label="Condition"
          value={op}
          onChange={(v) => pickOp(v as Op)}
          options={ops.map((o) => ({ value: o, label: OP_LABELS[o] }))}
        />
      )}
      {field && !needsNoValue(op) && <ValueInput field={field} op={op} value={value} onChange={setValue} />}
      <div className="filter-actions">
        {onRemove && (
          <button type="button" className="btn btn-ghost" onClick={onRemove}>
            Remove
          </button>
        )}
        <button type="submit" className="btn btn-primary" disabled={!isComplete(draft)}>
          {initial ? 'Update filter' : 'Add filter'}
        </button>
      </div>
    </form>
  )
}

function defaultOp(field: TableColumn | undefined): Op {
  if (!field) return 'eq'
  const ops = operatorsFor(field)
  if (field.options?.length && ops.includes('in')) return 'in'
  if (field.type === 'text') return 'contains'
  if (field.type === 'date') return 'between'
  return ops.includes('gte') ? 'gte' : ops[0]
}

function ValueInput({
  field,
  op,
  value,
  onChange,
}: {
  field: TableColumn
  op: Op
  value: string | string[] | undefined
  onChange: (v: string | string[]) => void
}) {
  if (needsList(op)) return <Checklist field={field} value={Array.isArray(value) ? value : []} onChange={onChange} />
  if (needsTwo(op)) {
    const [low, high] = Array.isArray(value) ? value : ['', '']
    return (
      <div className="filter-range">
        <Single
          field={field}
          label="From"
          value={low ?? ''}
          max={field.type === 'date' ? high : undefined}
          onChange={(v) => onChange([v, high ?? ''])}
        />
        <Single
          field={field}
          label="To"
          value={high ?? ''}
          min={field.type === 'date' ? low : undefined}
          onChange={(v) => onChange([low ?? '', v])}
        />
      </div>
    )
  }
  return <Single field={field} label="Value" value={typeof value === 'string' ? value : ''} onChange={onChange} />
}

function Single({
  field,
  label,
  value,
  onChange,
  min,
  max,
}: {
  field: TableColumn
  label: string
  value: string
  onChange: (v: string) => void
  min?: string
  max?: string
}) {
  const id = useId()
  if (field.type === 'date') {
    return <DatePicker label={label} value={value} min={min || undefined} max={max || undefined} onChange={onChange} />
  }
  const numeric = NUMERIC.includes(field.type)
  return (
    <label className="field" htmlFor={id}>
      <span className="field-label">{label}</span>
      <input
        id={id}
        className="input"
        inputMode={numeric ? 'decimal' : undefined}
        placeholder={numeric ? 'For example 1,000' : 'Type a value'}
        value={value}
        onChange={(e) => onChange(e.target.value)}
      />
    </label>
  )
}

function Checklist({
  field,
  value,
  onChange,
}: {
  field: TableColumn
  value: string[]
  onChange: (v: string[]) => void
}) {
  const [q, setQ] = useState('')
  const options = field.options ?? []
  const shown = options.filter((o) => label(field, o).toLowerCase().includes(q.trim().toLowerCase()))
  const picked = new Set(value)
  return (
    <fieldset className="filter-checklist">
      <legend className="field-label">Values</legend>
      {options.length > 8 && (
        <input
          className="input"
          type="search"
          aria-label="Find a value"
          placeholder="Find a value"
          value={q}
          onChange={(e) => setQ(e.target.value)}
        />
      )}
      <div className="checklist-scroll">
        {shown.map((o) => (
          <label key={o} className="check">
            <input
              type="checkbox"
              checked={picked.has(o)}
              onChange={(e) => onChange(e.target.checked ? [...value, o] : value.filter((v) => v !== o))}
            />
            <span>{label(field, o)}</span>
          </label>
        ))}
        {shown.length === 0 && <p className="muted">No value matches.</p>}
      </div>
    </fieldset>
  )
}

const label = (field: TableColumn, o: string) => (field.type === 'enum' ? humanize(o) : o)
