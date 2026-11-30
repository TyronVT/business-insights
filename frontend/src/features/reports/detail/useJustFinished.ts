import { useEffect, useRef, useState } from 'react'
import { isFinal, type ReportStatus } from '../types'

/** True right after this report finishes processing while the user watches it, so the
 * result can arrive with a short rise. Switching to an already finished report stays instant. */
export function useJustFinished(id: string, status: ReportStatus | undefined): boolean {
  const seen = useRef<{ id: string; status?: ReportStatus }>({ id, status })
  const [finished, setFinished] = useState(false)
  useEffect(() => {
    const before = seen.current
    seen.current = { id, status }
    if (before.id !== id) setFinished(false)
    else if (before.status && !isFinal(before.status) && status && isFinal(status)) setFinished(true)
  }, [id, status])
  return finished
}
