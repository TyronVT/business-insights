import { Tooltip } from '@base-ui/react/tooltip'
import { useLayoutEffect, useRef, useState, type ReactElement, type ReactNode } from 'react'

const tip = Tooltip.createHandle<{ text: string }>()

/** One tooltip for the whole app. Every Tip is a trigger of this one root, so after a tooltip
 * shows, moving to the next item shows its tooltip at once, without delay or animation. */
export function TooltipLayer({ children }: { children: ReactNode }) {
  return (
    <Tooltip.Provider delay={500} timeout={600}>
      {children}
      <Tooltip.Root handle={tip}>
        {({ payload }) => (
          <Tooltip.Portal>
            <Tooltip.Positioner className="tooltip-positioner" sideOffset={6} collisionPadding={8}>
              <Tooltip.Popup className="tooltip">{payload?.text}</Tooltip.Popup>
            </Tooltip.Positioner>
          </Tooltip.Portal>
        )}
      </Tooltip.Root>
    </Tooltip.Provider>
  )
}

/** Whether the element's text is cut off, kept current as its size changes. */
function useCutOff(enabled: boolean) {
  const ref = useRef<HTMLElement>(null)
  const [cut, setCut] = useState(false)
  useLayoutEffect(() => {
    const el = ref.current
    if (!enabled || !el) return
    const check = () => setCut(el.scrollWidth > el.clientWidth || el.scrollHeight > el.clientHeight)
    check()
    const observer = new ResizeObserver(check)
    observer.observe(el)
    return () => observer.disconnect()
  }, [enabled])
  return { ref, cut }
}

interface TipProps {
  text: string
  /** The element truncates its text: show the tooltip only when the text is cut off. */
  truncated?: boolean
  className?: string
  /** Element to render in place of a span, e.g. <time dateTime="…" />. */
  render?: ReactElement
  children: ReactNode
}

/** Hover tooltip. Pointer only: the same text must also be available without it (a table,
 * an accessible name, or the full value elsewhere). */
export function Tip({ text, truncated = false, className, render, children }: TipProps) {
  const { ref, cut } = useCutOff(truncated)
  return (
    <Tooltip.Trigger
      handle={tip}
      payload={{ text }}
      disabled={truncated && !cut}
      ref={ref as React.Ref<HTMLButtonElement>}
      className={className}
      render={render ?? <span />}
    >
      {children}
    </Tooltip.Trigger>
  )
}
