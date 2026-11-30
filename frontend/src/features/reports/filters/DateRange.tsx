import { useState } from 'react'
import { DatePicker } from '../../../shared/components/DatePicker'
import { useDateRange } from './model'

/** From and To in one joined field, like a booking form. first and last are the dates with
 * data: one open side is filled from them, and the whole span means all dates. field: the date
 * field the range filters ("date", or "due_date" for projects). */
export function DateRange({ first, last, field = 'date' }: { first: string; last: string; field?: string }) {
  const { from, to, setRange } = useDateRange(field)
  // Picking From opens To on that month, so the range is two clicks in a row. The picked date
  // is kept here: the URL (and so `from`) updates after To has opened.
  const [justPicked, setJustPicked] = useState('')
  const [toOpen, setToOpen] = useState(false)

  function change(nextFrom: string, nextTo: string) {
    if (!nextFrom && !nextTo) return setRange('', '')
    const low = nextFrom || first
    const high = nextTo || last
    setRange(...(low === first && high === last ? (['', ''] as const) : ([low, high] as const)))
  }

  return (
    <div className="date-range">
      <div className="date-range-box" role="group" aria-label="Date range">
        <DatePicker
          label="From"
          value={from}
          min={first}
          max={last}
          defaultMonth={from || first}
          onChange={(v) => {
            // A From after the old To starts a new range; To opens to finish it.
            change(v, v && to < v ? '' : to)
            if (!v) return
            setJustPicked(v)
            setToOpen(true)
          }}
        />
        <DatePicker
          label="To"
          value={to}
          min={from || first}
          max={last}
          anchor={(toOpen && justPicked) || from}
          // Its own month, except straight after From is picked: then From's month.
          defaultMonth={(toOpen && justPicked) || to || last}
          open={toOpen}
          onOpenChange={(open) => {
            setToOpen(open)
            if (!open) setJustPicked('')
          }}
          onChange={(v) => change(from, v)}
        />
      </div>
      {from && (
        <button type="button" className="btn btn-ghost date-range-clear" onClick={() => setRange('', '')}>
          Show all dates
        </button>
      )}
    </div>
  )
}
