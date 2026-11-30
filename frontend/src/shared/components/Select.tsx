import { Select as Base } from '@base-ui/react/select'
import { Check, ChevronDown } from '../icons/index'

export interface SelectOption {
  value: string
  label: string
}

interface Props {
  label: string
  value: string
  options: SelectOption[]
  onChange: (value: string) => void
  className?: string
}

/** Styled, accessible select (Base UI). The list opens below its trigger, aligned to the
 * trigger's left edge, and grows from that corner (--transform-origin), so a list wider than
 * a narrow sidebar unfolds to the right. Use '' as the value of an "All" option. */
export function Select({ label, value, options, onChange, className }: Props) {
  return (
    <Base.Root items={options} value={value} onValueChange={(v) => onChange(v ?? '')}>
      <div className={className ? `field ${className}` : 'field'}>
        <Base.Label className="field-label">{label}</Base.Label>
        <Base.Trigger className="select-trigger">
          <Base.Value className="select-value" />
          <Base.Icon className="select-icon">
            <ChevronDown aria-hidden="true" />
          </Base.Icon>
        </Base.Trigger>
      </div>
      <Base.Portal>
        <Base.Positioner
          className="select-positioner"
          side="bottom"
          align="start"
          sideOffset={4}
          collisionPadding={8}
          alignItemWithTrigger={false}
        >
          <Base.Popup className="select-popup">
            <Base.List className="select-list">
              {options.map((o) => (
                <Base.Item key={o.value} value={o.value} className="select-item">
                  <Base.ItemIndicator className="select-check">
                    <Check aria-hidden="true" />
                  </Base.ItemIndicator>
                  <Base.ItemText>{o.label}</Base.ItemText>
                </Base.Item>
              ))}
            </Base.List>
          </Base.Popup>
        </Base.Positioner>
      </Base.Portal>
    </Base.Root>
  )
}
