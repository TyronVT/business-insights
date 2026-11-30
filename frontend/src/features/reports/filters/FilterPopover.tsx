import { Popover } from '@base-ui/react/popover'
import type { ReactElement, ReactNode } from 'react'

interface Props {
  open: boolean
  onOpenChange: (open: boolean) => void
  /** The button that opens it (rendered by Base UI, so it gets the right ARIA). */
  trigger: ReactElement
  label: string
  children: ReactNode
}

/** A popup anchored under its trigger, growing from it, like the selects and date pickers. */
export function FilterPopover({ open, onOpenChange, trigger, label, children }: Props) {
  return (
    <Popover.Root open={open} onOpenChange={onOpenChange}>
      <Popover.Trigger render={trigger} />
      <Popover.Portal>
        <Popover.Positioner
          className="select-positioner"
          side="bottom"
          align="start"
          sideOffset={6}
          collisionPadding={8}
        >
          <Popover.Popup className="select-popup filter-popup" aria-label={label}>
            {children}
          </Popover.Popup>
        </Popover.Positioner>
      </Popover.Portal>
    </Popover.Root>
  )
}
