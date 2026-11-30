import { useId, useRef, type KeyboardEvent, type ReactNode } from 'react'

export interface TabItem {
  key: string
  label: ReactNode
  content: ReactNode
}

interface Props {
  className?: string
  label: string
  tabs: TabItem[]
  active: string
  onChange: (key: string) => void
}

/** WAI-ARIA tabs: arrow keys move between tabs, Home/End jump, Tab moves into the panel. */
export function Tabs({ className, label, tabs, active, onChange }: Props) {
  const id = useId()
  const refs = useRef<(HTMLButtonElement | null)[]>([])
  const current = tabs.find((t) => t.key === active) ?? tabs[0]

  function onKeyDown(e: KeyboardEvent, index: number) {
    const last = tabs.length - 1
    const next =
      e.key === 'ArrowRight'
        ? index === last
          ? 0
          : index + 1
        : e.key === 'ArrowLeft'
          ? index === 0
            ? last
            : index - 1
          : e.key === 'Home'
            ? 0
            : e.key === 'End'
              ? last
              : null
    if (next === null) return
    e.preventDefault()
    onChange(tabs[next].key)
    refs.current[next]?.focus()
  }

  return (
    <div className={className ? `tabs ${className}` : 'tabs'}>
      <div role="tablist" aria-label={label} className="tablist">
        {tabs.map((t, i) => {
          const selected = t.key === current.key
          return (
            <button
              key={t.key}
              ref={(el) => {
                refs.current[i] = el
              }}
              type="button"
              role="tab"
              id={`${id}-tab-${t.key}`}
              aria-selected={selected}
              aria-controls={`${id}-panel-${t.key}`}
              tabIndex={selected ? 0 : -1}
              className="tab"
              onClick={() => onChange(t.key)}
              onKeyDown={(e) => onKeyDown(e, i)}
            >
              {t.label}
            </button>
          )
        })}
      </div>
      <div
        role="tabpanel"
        id={`${id}-panel-${current.key}`}
        aria-labelledby={`${id}-tab-${current.key}`}
        tabIndex={0}
        className="tabpanel"
      >
        {current.content}
      </div>
    </div>
  )
}
