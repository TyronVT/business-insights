import { Popover } from '@base-ui/react/popover'
import { useId, useState } from 'react'
import { DayPicker } from 'react-day-picker'
import { formatDate } from '../format'
import { Calendar, ChevronDown } from '../icons/index'

interface Props {
  label: string
  /** ISO date (yyyy-mm-dd) or '' for no limit. */
  value: string
  onChange: (iso: string) => void
  /** Days outside this range cannot be picked (keeps From before To). */
  min?: string
  max?: string
  /** Month to open on; else the picked date's month. */
  defaultMonth?: string
  className?: string
  /** The start of a range (To's From). The calendar shows the range, and hovering a later day
   * previews the range up to it, like a booking form; on or before the start, only the start. */
  anchor?: string
  /** Control the popover from outside, e.g. to open To right after From is picked. */
  open?: boolean
  onOpenChange?: (open: boolean) => void
}

const toDate = (iso: string) => new Date(`${iso}T00:00:00`)
const toIso = (d: Date) =>
  `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`

/** Calendar date field (react-day-picker in a Base UI popover). Opens below the field from
 * its left corner, like the selects; arrow keys move by day, Page Up/Down by month. */
export function DatePicker({ label, value, onChange, min, max, defaultMonth, className, anchor, ...control }: Props) {
  const [ownOpen, setOwnOpen] = useState(false)
  const open = control.open ?? ownOpen
  const [hovered, setHovered] = useState<Date>()
  const setOpen = (next: boolean) => {
    if (!next) setHovered(undefined)
    ;(control.onOpenChange ?? setOwnOpen)(next)
  }
  const labelId = useId()
  const valueId = useId()
  const selected = value ? toDate(value) : undefined
  const start = anchor ? toDate(anchor) : undefined
  const end = hovered && start ? (hovered > start ? hovered : start) : selected
  const ends = start && end && end >= start ? [start, end] : undefined
  const disabled = [...(min ? [{ before: toDate(min) }] : []), ...(max ? [{ after: toDate(max) }] : [])]

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <div className={className ? `field ${className}` : 'field'}>
        <span id={labelId} className="field-label">
          {label}
        </span>
        <Popover.Trigger className="select-trigger date-trigger" aria-labelledby={`${labelId} ${valueId}`}>
          <Calendar aria-hidden="true" className="date-icon" />
          <span id={valueId} className={value ? 'select-value' : 'select-value date-empty'}>
            {value ? formatDate(value) : 'Any date'}
          </span>
          <span className="select-icon" aria-hidden="true">
            <ChevronDown />
          </span>
        </Popover.Trigger>
      </div>
      <Popover.Portal>
        <Popover.Positioner
          className="select-positioner"
          side="bottom"
          align="start"
          sideOffset={4}
          collisionPadding={8}
        >
          <Popover.Popup
            className="select-popup date-popup"
            aria-label={`${label}: choose a date`}
            // Hover is read from the day cell, so days that cannot be picked count too.
            onMouseOver={(e) => {
              const day = (e.target as HTMLElement).closest<HTMLElement>('[data-day]')?.dataset.day
              setHovered(day ? toDate(day) : undefined)
            }}
            onMouseLeave={() => setHovered(undefined)}
          >
            <DayPicker
              mode="single"
              // While a range is previewed, the old end gives way to the hovered day.
              selected={hovered ? undefined : selected}
              modifiers={
                ends && {
                  range_start: ends[0],
                  range_end: ends[1],
                  // after >= before would mean every day outside the interval.
                  range_middle: ends[0] < ends[1] ? { after: ends[0], before: ends[1] } : [],
                }
              }
              modifiersClassNames={{ range_start: 'range-start', range_end: 'range-end', range_middle: 'range-middle' }}
              onSelect={(d) => {
                onChange(d ? toIso(d) : '')
                setOpen(false)
              }}
              defaultMonth={defaultMonth ? toDate(defaultMonth) : selected}
              disabled={disabled}
              weekStartsOn={1}
              showOutsideDays
              // Always six weeks: the popup keeps one height, so the month arrows never move.
              fixedWeeks
              autoFocus
              animate
            />
            <div className="date-footer">
              <button
                type="button"
                className="btn btn-ghost date-clear"
                disabled={!value}
                onClick={() => {
                  onChange('')
                  setOpen(false)
                }}
              >
                Clear
              </button>
            </div>
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
